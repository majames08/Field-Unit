"""Picture fingerprints for every card, used by the app's scanner.
Must stay identical to fpFrom() in index.html."""
import numpy as np
from PIL import Image

W, H = 64, 88
ART = (4, 8, 60, 48)  # x0,y0,x1,y1 inside the 64x88 card: the artwork box


def dct_mat(n):
    k = np.arange(n)[:, None]; i = np.arange(n)[None, :]
    return np.cos(np.pi * (2 * i + 1) * k / (2 * n))


def phash(g):
    h, w = g.shape
    c = dct_mat(h)[:8] @ g @ dct_mat(w)[:8].T  # 8x8 low frequencies
    f = c.flatten()
    med = np.median(f[1:])
    bits = (f > med).astype(np.uint8)
    bits[0] = 0
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


def base(img):
    return np.asarray(img.convert('RGB').resize((W, H), Image.BOX), dtype=np.float64)


def fp(rgb):
    g = rgb[..., 0] * .299 + rgb[..., 1] * .587 + rgb[..., 2] * .114
    g2 = (g[0::2, 0::2] + g[1::2, 0::2] + g[0::2, 1::2] + g[1::2, 1::2]) / 4  # 32x44
    x0, y0, x1, y1 = ART
    a = rgb[y0:y1, x0:x1]
    ga = g[y0:y1, x0:x1]
    col = ''
    gh, gw = (y1 - y0) // 4, (x1 - x0) // 4
    for yy in range(4):
        for xx in range(4):
            m = a[yy * gh:(yy + 1) * gh, xx * gw:(xx + 1) * gw].reshape(-1, 3).mean(0)
            col += ''.join('%x' % min(15, int(v) >> 4) for v in m)
    return phash(g2), phash(ga), col
