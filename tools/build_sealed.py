"""Sealed Pokemon products from TCGplayer (via tcgcsv.com): barcode (UPC), name, set and market price.
Used by the app to recognise a sealed product from its barcode and to price it."""
import re
import time

import requests

TC = 'https://tcgcsv.com/tcgplayer/3'
S = requests.Session()
S.headers['User-Agent'] = 'field-unit-sealed/1'


def get(url, tries=4):
    for t in range(tries):
        try:
            r = S.get(url, timeout=40)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except Exception:
            pass
        time.sleep(1 + t * 2)
    return None


def build():
    """Returns [[productId, name, groupName, market, upcs], ...] for sealed products."""
    groups = (get(TC + '/groups') or {}).get('results', [])
    out = []
    for g in groups:
        gid = g['groupId']
        prods = (get('%s/%s/products' % (TC, gid)) or {}).get('results', [])
        sealed = []
        for p in prods:
            ext = {e.get('name'): e.get('value') for e in (p.get('extendedData') or [])}
            if 'Number' in ext or 'Rarity' in ext:
                continue  # a single card
            upcs = [re.sub(r'\D', '', u) for u in re.split(r'[,;/ ]+', ext.get('UPC') or '') if re.sub(r'\D', '', u)]
            sealed.append((p, upcs))
        if not sealed:
            continue
        prices = {}
        for pr in (get('%s/%s/prices' % (TC, gid)) or {}).get('results', []):
            m = pr.get('marketPrice') or pr.get('midPrice')
            if m and pr['productId'] not in prices:
                prices[pr['productId']] = round(m, 2)
        for p, upcs in sealed:
            out.append([p['productId'], p['name'], g.get('name', ''), prices.get(p['productId']), upcs])
        time.sleep(0.1)
    return out


if __name__ == '__main__':
    r = build()
    print(len(r), 'sealed;', sum(1 for x in r if x[4]), 'with UPC')
