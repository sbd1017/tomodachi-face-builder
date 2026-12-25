# Generated from driver/calibration/scripts/portplace2.py by tools/sync_copier.py: change that, then sync.
"""Where a Mii's picture sits in the catalogue's frame, by how well any hairstyle fits there (2026-11-23).

The face detector's landmarks are far out on big-eyed or unusual faces (Miku's were a third too small, and the copy
read everything from a picture blown up 1.5 times). The hairstyles are a fixed size on the skull, so the best overlap
over every style peaks at the true scale: on 24 uploads placed exactly by their Features picture it peaked within one
step (10%) of the truth on 20."""
import numpy as np

from . import hair as H
from .face import to_frame

FACE = 0.5  # the jaw's share: it fixes the height, the hair fixes the size
FC = (213.0, 400.0)  # the face's middle: the scale changes round it


def _at(place, f=1.0, ox=0.0, oy=0.0):
    s0, dx, dy = place
    s = s0 * f
    return s, dx + FC[0] * (s0 - s) + ox * s, dy + FC[1] * (s0 - s) + oy * s


def search(pic, starts, bg, log=lambda *a: None, scales=(0.65, 0.75, 0.87, 1.0, 1.15, 1.32, 1.52), ev_only=None):
    """Best (overlap, placement) from the given starts. Each is tried at several scales, the best two climbed."""
    white = np.full(pic.shape[:2] + (3,), 255, np.uint8)
    cache = {}

    def ev(p):
        key = (round(p[0], 4), round(p[1], 1), round(p[2], 1))
        if key not in cache:
            fr, va = to_frame(pic, *p), to_frame(white, *p)[..., 0] > 128
            cache[key] = -1.0
            if va[230:480, 110:320].mean() > 0.8:  # the face must be in the picture
                r = H.ranked(fr, va, bg, top=1)
                if r:
                    fa = H.face_ranked(fr, va, head_shift=H.BEST_SHIFT.get(r[0][1]))
                    cache[key] = r[0][0] + FACE * min(1.0, float(fa[0][0]))
        return cache[key]
    if ev_only is not None:
        return ev(ev_only)
    h = pic.shape[0]
    cands = []
    for st in starts:
        for f in scales:
            p = _at(st, f)
            if 0.35 <= p[0] * 500 / h <= 1.9:
                cands.append((ev(p), p))
    cands.sort(key=lambda t: -t[0])
    seeds = cands[:1] + [c for c in cands[1:] if abs(np.log(c[1][0] / cands[0][1][0])) > 0.1][:1]
    best = (-1.0, starts[0])
    for v, p in seeds:
        step_s, step = 1.08, 16.0
        while step >= 4:
            moves = [(step_s, 0, 0), (1 / step_s, 0, 0), (1, step, 0), (1, -step, 0), (1, 0, step), (1, 0, -step)]
            nxt = max(((ev(q), q) for q in (_at(p, *m) for m in moves)), key=lambda t: t[0])
            if nxt[0] > v + 0.002:
                v, p = nxt
            else:
                step /= 2; step_s = 1 + (step_s - 1) / 2
        if v > best[0]:
            best = (v, p)
    log(f"hair-fit placement: overlap {best[0]:.3f}, {len(cache)} tried")
    return best
