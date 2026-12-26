# Generated from driver/calibration/scripts/portpaint.py by tools/sync_copier.py: change that, then sync.
"""Face paint from a picture (prototype). The paint canvas (256 x 256) maps onto the creator's front view; the map
is measured from a painted grid of dots (paintmap.py). For a copy, the paint is the picture where it differs from
our own build: the parts draw over the paint, so that's what the original's paint must have been.

fit_map() -> saves catalogue_var/paintmap.json (polynomial maps both ways, catalogue frame)
paint_from(frame, valid, render) -> RGBA 256 x 256 canvas image
"""
from __future__ import annotations

import json
import os

import cv2
import numpy as np
from . import data as _data

VAR = _data.var()
PREVIEW = (72, 60, 520, 620)
GRID = list(range(8, 256, 20))
COLS = [(230, 0, 0), (0, 170, 0), (0, 0, 230)]
DEG = 3


def _terms(x, y):
    x, y = np.asarray(x, float) / 256, np.asarray(y, float) / 256
    return np.stack([x ** i * y ** j for i in range(DEG + 1) for j in range(DEG + 1 - i)], axis=-1)


def _fit(src, dst):
    A = _terms(src[:, 0], src[:, 1])
    cx, *_ = np.linalg.lstsq(A, dst[:, 0], rcond=None)
    cy, *_ = np.linalg.lstsq(A, dst[:, 1], rcond=None)
    return cx, cy


def _apply(c, x, y):
    T = _terms(x, y)
    return T @ c[0], T @ c[1]


def find_dots(front: np.ndarray):
    """[(x, y, colour index)] of the painted dots in the frame (catalogue px)."""
    f = front.astype(int)
    out = []
    for ci, col in enumerate(COLS):
        m = (np.abs(f - np.array(col)).sum(axis=2) < 150).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        n, lbl, st, cen = cv2.connectedComponentsWithStats(m)
        for i in range(1, n):
            if 4 <= st[i, cv2.CC_STAT_AREA] <= 200:
                out.append((cen[i][0], cen[i][1], ci))
    return out




# Measured offline (2026-11-12) from 74 painted uploads, canvas against the exactly placed picture: the canvas is
# scaled 1.39 (IQR 0.01), centred at x 213.8 (IQR 1 px), and moves up and down with the skull like the parts:
# canvas row 0 at 162.4 + 1.10 * skull shift (median miss 2.8 px, 90% within 9).
LIN_SCALE, LIN_CX, LIN_TOP, LIN_SLOPE = 1.39, 213.8, 162.4, 1.10


def linear_map(face_shape: int = 1) -> dict:
    from .hair import HEAD_SHIFT
    top = LIN_TOP + LIN_SLOPE * HEAD_SHIFT.get(face_shape, 0)
    return {"linear": (LIN_SCALE, LIN_CX - 127.5 * LIN_SCALE, top), "canvas_seen": [0, 0, 255, 255]}


def load_map(face_shape: int = 1) -> dict:
    p = os.path.join(VAR, "paintmap.json")
    if not os.path.exists(p) or os.environ.get("PAINT_MAP") == "linear":
        return linear_map(face_shape)
    m = json.load(open(p, encoding="utf-8"))
    m["forward"] = [np.array(c) for c in m["forward"]]
    m["backward"] = [np.array(c) for c in m["backward"]]
    return m


def canvas_to_frame(m, cx, cy):
    if "linear" in m:
        s, dx, dy = m["linear"]
        return np.asarray(cx, float) * s + dx, np.asarray(cy, float) * s + dy
    return _apply(m["forward"], cx, cy)


def paint_from(frame: np.ndarray, valid: np.ndarray, render: np.ndarray, threshold: float = 70.0,
               region: np.ndarray | None = None, face_shape: int = 1) -> np.ndarray:
    """The canvas: the picture's colour where it differs from our render (blurred, summed RGB difference over
    `threshold`), transparent elsewhere. `region` (frame mask) limits where paint may go."""
    m = load_map(face_shape)
    ys, xs = np.mgrid[0:256, 0:256]
    fx, fy = canvas_to_frame(m, xs.ravel(), ys.ravel())
    fx, fy = fx.reshape(256, 256).astype(np.float32), fy.reshape(256, 256).astype(np.float32)
    lo, hi = m["canvas_seen"][:2], m["canvas_seen"][2:]
    seen = (xs >= lo[0] - 10) & (xs <= hi[0] + 10) & (ys >= lo[1] - 10) & (ys <= hi[1] + 10)
    b = lambda a: cv2.GaussianBlur(a.astype(np.float32), (0, 0), 1.2)
    diff = (np.abs(b(frame) - b(render)).sum(axis=2) > threshold).astype(np.uint8)
    diff = cv2.morphologyEx(diff, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    keep = diff.astype(bool) & valid
    if region is not None:
        keep &= region
    pick = lambda a: cv2.remap(a, fx, fy, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    rgb = pick(frame.astype(np.uint8))
    k = pick(keep.astype(np.uint8)) > 0
    out = np.zeros((256, 256, 4), np.uint8)
    out[..., :3] = rgb
    out[..., 3] = np.where(k & seen, 255, 0)
    return out
