# Generated from driver/calibration/scripts/portpartcol.py by tools/sync_copier.py: change that, then sync.
"""A part's colour (mouth, brows) from the picture, where our chosen part draws on the console (2026-11-20).

The copier never set a mouth or brow colour: 101 of 370 uploads set a mouth colour (lipstick; default orange 59),
and many brows aren't the default. With fitted sliders our part now lands where the picture's does, so the pixels it
covers (its render against the same build with the part off) are the picture's part: skin, white (teeth) and
near-black (outline, inside of the mouth) are left out and the rest votes for a palette colour.

read(frame, valid, none_render, part_render) -> palette index or None
"""
from __future__ import annotations

import os
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def footprint(none_render, part_render, thr=60, grow=3):
    d = np.abs(cv2.GaussianBlur(part_render.astype(np.float32), (0, 0), 1.0)
               - cv2.GaussianBlur(none_render.astype(np.float32), (0, 0), 1.0)).sum(axis=2) > thr
    return cv2.dilate(d.astype(np.uint8), np.ones((grow, grow), np.uint8)).astype(bool)


def read(frame, valid, none_render, part_render, skin_rgb=None, min_px=25, dark_none=False):
    """dark_none: None when most of what isn't skin or white is very dark (a dark iris is left out with the outline,
    and its grey shading read instead: 70440's near-black 80 read as grey 70), for the iris vote to decide."""
    from .. import portrait as P
    from . import parts as Q
    grid, _ = P._palette()
    m = footprint(none_render, part_render) & valid
    if skin_rgb is None:
        x0, y0, x1, y1 = Q.SEARCH["nose"]
        skin_rgb = Q._skin_of(frame[y0:y1, x0:x1][valid[y0:y1, x0:x1]])
    px = frame[m].astype(float)
    if len(px) < min_px:
        return None
    inked = (np.abs(px - np.asarray(skin_rgb, float)).sum(axis=1) > 70) & (px.min(axis=1) < 200)
    if dark_none and inked.sum() and (px[inked].max(axis=1) <= 60).mean() > 0.5:
        return None
    keep = inked & (px.max(axis=1) > 60)
    px = px[keep]
    if len(px) < min_px:
        return None
    v = P._votes(px, {i: c for i, c in grid.items()})
    return v.most_common(1)[0][0] if v else None
