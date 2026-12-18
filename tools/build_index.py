import io, json, random, re, sys, time, concurrent.futures as cf
import numpy as np, requests
from PIL import Image, ImageEnhance, ImageFilter
sys.path.insert(0, 'tools')
from cardhash import base, fp, W, H

API = 'https://api.tcgdex.net/v2/en'
S = requests.Session()
S.headers['User-Agent'] = 'field-unit-index/1'


def get(url, tries=4):
    for t in range(tries):
        try:
            r = S.get(url, timeout=30)
            if r.status_code == 200:
                return r
            if r.status_code == 404:
                return None
        except Exception:
            pass
        time.sleep(1 + t * 2)
    return None


POCKET = re.compile(r'^(A\d|B\d|P-A)')
allc = [c for c in get(API + '/cards').json() if not POCKET.match(c['id']) and '/tcgp/' not in (c.get('image') or '')]
cards = [c for c in allc if c.get('image')]
print('cards', len(allc), 'with images', len(cards), flush=True)

# --- cards TCGdex has no picture for (Shiny Vault, Classic Collection, trainer kits...):
# borrow the picture from pokemontcg.io, matched by set name and card name/number.
ALT = {}
norm = lambda t: re.sub(r'[^a-z0-9]', '', (t or '').lower())
digits = lambda t: (re.sub(r'\D', '', t or '').lstrip('0') or '0')
try:
    tsets = {x['id']: x['name'] for x in get(API + '/sets').json()}
    PT = 'https://api.pokemontcg.io/v2'
    psets = get(PT + '/sets?pageSize=250').json()['data']
    pbyname = {norm(x['name']): x['id'] for x in psets}
    pbyid = {norm(x['id']): x['id'] for x in psets}
    missing = {}
    for c in allc:
        if not c.get('image'):
            missing.setdefault(c['id'].rsplit('-', 1)[0], []).append(c)
    print('sets with missing pictures', len(missing), flush=True)
    for sid, lst in missing.items():
        nm = norm(tsets.get(sid, ''))
        pid = pbyname.get(nm) or pbyid.get(norm(re.sub(r'(?<=[a-z])0+(?=\d)', '', sid)).replace('5', 'pt5') if '.5' in sid else norm(re.sub(r'(?<=[a-z])0+(?=\d)', '', sid)))
        if not pid:
            continue
        pc_, page = [], 1
        while True:
            r = get(PT + '/cards?q=set.id:%s&pageSize=250&page=%d&select=id,name,number,images' % (pid, page))
            if not r:
                break
            d = r.json().get('data', [])
            pc_ += d
            if len(d) < 250:
                break
            page += 1
        hit = 0
        for c in lst:
            same = [x for x in pc_ if norm(x['name']) == norm(c['name'])]
            m = [x for x in same if norm(x['number']) == norm(c['localId'])] or [x for x in same if digits(x['number']) == digits(c['localId'])] or (same if len(same) == 1 else [])
            if m:
                ALT[c['id']] = m[0]['images']['small']
                hit += 1
        print('alt', sid, '->', pid, hit, '/', len(lst), flush=True)
except Exception as e:
    print('alt pictures failed', e, flush=True)
print('alt pictures', len(ALT), flush=True)
cards += [{'id': k, 'image': v, 'alt': True} for k, v in ALT.items()]


def work(c):
    r = get(c['image'] if c.get('alt') else c['image'] + '/low.webp')
    if not r:
        return None
    try:
        im = Image.open(io.BytesIO(r.content))
        w, a, col = fp(base(im))
        return [c['id'], '%016x' % w, '%016x' % a, col]
    except Exception:
        return None


out = []
with cf.ThreadPoolExecutor(32) as ex:
    for i, r in enumerate(ex.map(work, cards)):
        if r:
            out.append(r)
        if i % 2000 == 0:
            print(i, len(out), flush=True)
print('indexed', len(out), flush=True)
SEALED = []
try:
    import build_sealed
    SEALED = build_sealed.build()
    print('sealed products', len(SEALED), 'with UPC', sum(1 for x in SEALED if x[4]), flush=True)
except Exception as e:
    print('sealed failed', e, flush=True)
# sealed price history: one snapshot per run (weekly), kept for about 6 months.
# TCGCSV's own price archive is offline, so the history is built up here.
SH = {'d': [], 'm': {}}
try:
    SH = json.load(open('cards-index.json')).get('sh') or SH
except Exception:
    pass
if SEALED:
    day = time.strftime('%Y-%m-%d')
    if SH['d'] and SH['d'][-1] == day:
        k = len(SH['d']) - 1
    else:
        SH['d'].append(day)
        k = len(SH['d']) - 1
        for v in SH['m'].values():
            v.append(None)
    for x in SEALED:
        if x[3]:
            v = SH['m'].setdefault(str(x[0]), [None] * len(SH['d']))
            v[k] = x[3]
    KEEP = 27
    if len(SH['d']) > KEEP:
        cut = len(SH['d']) - KEEP
        SH['d'] = SH['d'][cut:]
        SH['m'] = {pid: v[cut:] for pid, v in SH['m'].items()}
    SH['m'] = {pid: v for pid, v in SH['m'].items() if any(y is not None for y in v)}
    print('sealed history snapshots', len(SH['d']), flush=True)
json.dump({'v': 1, 'w': W, 'h': H, 'alt': ALT, 'sealed': SEALED, 'sh': SH, 'cards': out}, open('cards-index.json', 'w'), separators=(',', ':'))

# --- accuracy check: perturbed high-res pictures, matched like the app does ---
idx = {r[0]: i for i, r in enumerate(out)}
WH = np.array([[int(r[1], 16) for r in out]], dtype=object)
wa = np.array([int(r[1], 16) for r in out], dtype=np.uint64)
aa = np.array([int(r[2], 16) for r in out], dtype=np.uint64)
cols = np.array([[int(ch, 16) for ch in r[3]] for r in out], dtype=np.int16)


def popcnt(x):
    x = x.copy(); c = np.zeros(x.shape, dtype=np.uint64)
    for _ in range(64):
        c += x & np.uint64(1); x >>= np.uint64(1)
    return c.astype(np.int32)


def score(w, a, col):
    d = popcnt(wa ^ np.uint64(w)) + popcnt(aa ^ np.uint64(a))
    cd = np.abs(cols - np.array([int(ch, 16) for ch in col], dtype=np.int16)).sum(1)
    return d + cd * 0.03


def search(im):
    best = None
    Wd, Hd = im.size
    for s in (0.94, 1.0, 1.06):
        for dx in (-0.03, 0, 0.03):
            for dy in (-0.03, 0, 0.03):
                cw, ch = Wd * s, Hd * s
                x0 = (Wd - cw) / 2 + dx * Wd; y0 = (Hd - ch) / 2 + dy * Hd
                crop = im.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch)))
                sc = score(*fp(base(crop)))
                best = sc if best is None else np.minimum(best, sc)
    return np.argsort(best)[:10]


random.seed(1)
sample = random.sample([r for r in out if r[0] not in ALT], 150)
top1 = top5 = top10 = 0
for r in sample:
    c = next(x for x in cards if x['id'] == r[0])
    g = get(c['image'] + '/high.webp')
    if not g:
        continue
    im = Image.open(io.BytesIO(g.content)).convert('RGB')
    Wd, Hd = im.size
    s = random.uniform(0.93, 1.07); dx = random.uniform(-.035, .035); dy = random.uniform(-.035, .035)
    cw, ch = Wd * s, Hd * s; x0 = (Wd - cw) / 2 + dx * Wd; y0 = (Hd - ch) / 2 + dy * Hd
    pad = Image.new('RGB', (Wd * 2, Hd * 2), (40, 40, 40)); pad.paste(im, (Wd // 2, Hd // 2))
    q = pad.crop((int(x0 + Wd / 2), int(y0 + Hd / 2), int(x0 + Wd / 2 + cw), int(y0 + Hd / 2 + ch)))
    q = ImageEnhance.Brightness(q).enhance(random.uniform(.7, 1.2))
    q = ImageEnhance.Contrast(q).enhance(random.uniform(.8, 1.1))
    q = ImageEnhance.Color(q).enhance(random.uniform(.8, 1.2))
    q = q.rotate(random.uniform(-3, 3), fillcolor=(40, 40, 40)).filter(ImageFilter.GaussianBlur(random.uniform(0, 1.5)))
    res = list(search(q))
    want = idx[r[0]]
    # count a hit if the answer or a card with identical art fingerprint is found
    if res[0] == want: top1 += 1
    if want in res[:5]: top5 += 1
    if want in res[:10]: top10 += 1
n = len(sample)
print('ACCURACY top1 %.2f top5 %.2f top10 %.2f of %d' % (top1 / n, top5 / n, top10 / n, n), flush=True)
