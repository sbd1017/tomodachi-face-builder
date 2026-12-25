# Generated from driver/calibration/scripts/porteyecol.py by tools/sync_copier.py: change that, then sync.
"""Eye colour from a picture: the iris is where the catalogue's eye (default black iris) is dark, inside its outline.
In 370 known uploads 252 set an eye colour; the copier set none before 2026-11-17.
Tried and dropped (2026-11-17): the picture iris's median colour (dark pupil and skin crept in: within 100 of the
file's colour on 55 of 214 against 78 for the votes) and choosing on the console by the eye box's score."""
from __future__ import annotations

import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image
from . import data as _data

HERE = os.path.dirname(os.path.abspath(__file__))
CAT = os.path.join(_data.cat(), "eyes")
DEFAULT_RGB = (20, 20, 20)


@lru_cache(maxsize=None)
def iris(option: int) -> np.ndarray:
    """The catalogue eye's dark inside (iris and pupil), its outline eroded away."""
    im = np.asarray(Image.open(os.path.join(CAT, "%03d.jpg" % option)).convert("RGB")).astype(np.int16)
    base = np.asarray(Image.open(os.path.join(CAT, "000.jpg")).convert("RGB")).astype(np.int16)
    eye = np.abs(im - base).sum(axis=2) > 40
    eye[:200] = False; eye[480:] = False
    # fill the eye shape, then keep its dark inside away from the outline
    filled = cv2.morphologyEx(eye.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    inner = cv2.erode(filled, np.ones((int(os.environ.get("ER", "7")),) * 2, np.uint8)).astype(bool)
    return inner & (im.sum(axis=2) < 150)


def read(frame: np.ndarray, valid: np.ndarray, option: int, n: int = 1):
    """Palette index of the iris, or None (keep the default) when it reads as black/near-default; with n > 1 the n
    best-voted indexes (a list, possibly empty).
    On 214 benchmark uploads with the file's eye option: nearer the file's colour than the default on 66, further on
    42 (the iris is a few px across, and shading spreads the votes), so the console decides (portcopy)."""
    from .. import portrait as P
    grid, _ = P._palette()
    m0 = iris(option)
    if m0.sum() < 30:
        return [] if n > 1 else None
    f = frame.astype(np.int16)
    best = None
    # the picture's eyes sit a few px off the catalogue's (position sliders): take the shift where the iris area is
    # least like skin/white, i.e. most covered by the picture's iris
    for dx in range(-12, 13, 3):
        for dy in range(-12, 13, 3):
            m = np.roll(np.roll(m0, dy, axis=0), dx, axis=1) & valid
            px = f[m]
            if len(px) < 30:
                continue
            bright = (px.min(axis=1) > 190).mean()
            if best is None or bright < best[0]:
                best = (bright, px)
    px = best[1].astype(float)
    px = px[px.min(axis=1) <= 190]  # highlights out
    if len(px) < 20 or np.median(px.max(axis=1)) < int(os.environ.get("DARK", "45")):
        return [] if n > 1 else None
    v = P._votes(px[px.max(axis=1) >= 40], {i: c for i, c in grid.items()})
    top = [i for i, _ in v.most_common(n)] if v else []
    return top if n > 1 else (top[0] if top else None)
