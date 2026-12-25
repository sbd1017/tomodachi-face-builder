# Generated from driver/calibration/scripts/portlines.py by tools/sync_copier.py: change that, then sync.
"""Which fringe or one-piece hair a picture shows, by its strand lines and shine alone (2026-11-25): they don't depend
on the hair's colour or on what's painted round it. On 214 uploads whose files are known, the file's fringe or set was
first for 107 (the silhouette's six and the painters' few hold 71 of the 158 with a fringe); with a lead of 0.08 the
first is right 90 times of 90, and 78 of 78 with the pictures up to 7 px, 5% out of place. The rest mostly have a bare
hairline (or none) under a painted head."""
import os
from functools import lru_cache

import cv2
import numpy as np

from . import hair as H

STEP, X0, X1 = 2, 40, 388
SMALLEST = 12000  # px of hair: a tuft's outline is mostly the skull's, which every picture has
SURE, LEAD = 0.35, 0.08


@lru_cache(maxsize=1)
def library():
    """Each fringe and set as drawn and mirrored: ids, and their bands' weight, edges and hair as flat rows."""
    bald = H._bald()
    ids, U, E, HM = [], [], [], []
    (sid, _), (fid, _), _ = H.library()
    for kind, folder, idl in (("pair", os.path.join("front", "hair_fringe"), fid), ("set", "hair", sid)):
        for n, fl in idl:
            if kind == "set" and n == 0:
                continue
            img = H._cat_img(folder, n, fl)
            m = np.abs(img.astype(np.int16) - bald).sum(axis=2) > 60
            m[:H.TOP] = False; m[H.SHOULDERS:] = False
            if m.sum() < SMALLEST:
                continue
            ids.append((kind, n, fl))
            U.append(_flat(cv2.dilate(m.astype(np.uint8), np.ones((7, 7), np.uint8))))
            E.append(_flat(H._edge(img))); HM.append(_flat(m))
    U, E, HM = (np.stack(a).astype(np.float32) for a in (U, E, HM))
    E /= 255
    return ids, U, U * E, U * E * E, HM


def _flat(a):
    return a[H.TOP:H.SHOULDERS:STEP, X0:X1:STEP].ravel()


def scores(frame, valid, bg, scales=(1.0,), dxs=(0,), cover=0.3):
    """For each fringe and set: (score, lines, where it fitted best) with score = the lines' correlation in its band
    + cover x the share of the picture's hair it covers."""
    ids, U, UE, UE2, HM = library()
    pe0, pm0 = H._edge(frame) / 255, H.auto_mask(frame, valid, bg).astype(np.float32)
    va0 = valid.astype(np.float32)
    best = [(-9, 0, None)] * len(ids)
    for s in scales:
        for dx in dxs:
            M = np.array([[s, 0, 214 * (1 - s) + dx], [0, s, 300 * (1 - s)]])
            if (s, dx) == (1.0, 0):
                pe1, pm1, va1 = pe0, pm0, va0
            else:
                pe1, pm1, va1 = (cv2.warpAffine(a.astype(np.float32), M, (448, 560)) for a in (pe0, pm0, va0))
            for dy in H.SHIFTS:
                p, v = _flat(H._up(pe1, dy)), (_flat(H._up(va1, dy)) > 0.5).astype(np.float32)
                h = _flat(H._up(pm1, dy)) * v
                p = p * v
                n = np.maximum(U @ v, 1)
                sp, spp = U @ p, U @ (p * p)
                se, see, spe = UE @ v, UE2 @ v, UE @ p
                cov = spe - sp * se / n
                r = cov / np.sqrt(np.maximum((spp - sp * sp / n) * (see - se * se / n), 1e-6))
                q = (HM @ h) / max(1.0, float(h.sum()))
                t = r + cover * q
                for i in np.flatnonzero(t > [b[0] for b in best]):
                    best[i] = (float(t[i]), float(r[i]), (s, dx, dy))
    return dict(zip(ids, best))


def ranked(frame, valid, bg, **kw):
    """Fringes and sets by their lines, best first, each once: [((kind, option, flipped), score, lines, where)],
    whether the first is sure, and every one's score."""
    out, seen, every = [], set(), scores(frame, valid, bg, **kw)
    for c, (t, r, w) in sorted(every.items(), key=lambda x: -x[1][0]):
        if c[:2] not in seen:
            seen.add(c[:2]); out.append((c, t, r, w))
    sure = out[0][2] > SURE and out[0][1] - out[1][1] >= LEAD
    return out, sure, {c: t for c, (t, _, _) in every.items()}
