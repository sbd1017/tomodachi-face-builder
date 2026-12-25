# Generated from driver/calibration/scripts/portface.py by tools/sync_copier.py: change that, then sync.
"""Line a picture of a Mii up with the catalogue's frame (the creator's preview cropped to catalogue.PREVIEW).

The jaw and cheeks of each of the 16 face shapes (from the catalogue's bald heads) are matched against the
picture's edges at every scale and position: chamfer distance, the mean distance from the outline's points to
the nearest edge. Returns the best face shape, scale (picture px per catalogue px) and offset.

usage: portface.py picture.png [--show out.png]
"""
from __future__ import annotations

import glob
import os
import cv2
import numpy as np
from PIL import Image
from . import data as _data

CAT = _data.cat()


def _skin_mask(img: np.ndarray) -> np.ndarray:
    """The bald head's skin in a catalogue picture (the background is pale cream, the shirt grey)."""
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(int)
    # skin is redder and darker than the cream background (a* 136 against 127, L 227 against 243, 8-bit Lab)
    m = ((lab[..., 1] >= 131) & (lab[..., 0] < 237) & (np.abs(lab[..., 2] - lab[340, 214, 2]) < 12)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m)
    keep = lbl[340, 214]
    return (lbl == keep).astype(np.uint8)


def masks() -> dict[int, np.ndarray]:
    """Each face shape's whole outline (closed polygon), in catalogue px."""
    out = {}
    for f in sorted(glob.glob(os.path.join(CAT, "face_shape", "*.jpg"))):
        k = int(os.path.basename(f)[:3])
        m = _skin_mask(np.asarray(Image.open(f).convert("RGB")))
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        out[k] = max(cs, key=cv2.contourArea)[:, 0, :].astype(float)
    return out


def region_score(lab: np.ndarray, poly: np.ndarray) -> float:
    """Below the eye line, inside the face should be one colour and just outside the jaw something else."""
    h, w = lab.shape[:2]
    inside = np.zeros((h, w), np.uint8)
    cv2.fillPoly(inside, [poly.astype(np.int32)], 1)
    top = poly[:, 1].min(); bottom = poly[:, 1].max(); eye = top + (bottom - top) * 0.45
    inside[: max(0, int(eye))] = 0
    k = max(3, int((bottom - top) * 0.06)) | 1
    ring = cv2.dilate(inside, np.ones((k, k), np.uint8)) - inside
    ring[: max(0, int(eye))] = 0
    ii, rr = inside.astype(bool), ring.astype(bool)
    if ii.sum() < 50 or rr.sum() < 20:
        return -1.0
    med = np.median(lab[ii], axis=0)
    near = lambda px: (np.abs(px - med).sum(axis=1) < 30).mean()
    return float(near(lab[ii]) - near(lab[rr]))


def outlines() -> dict[int, np.ndarray]:
    """For each face shape: points on its outline below the eye line (y >= 348), in catalogue px."""
    out = {}
    for f in sorted(glob.glob(os.path.join(CAT, "face_shape", "*.jpg"))):
        k = int(os.path.basename(f)[:3])
        img = np.asarray(Image.open(f).convert("RGB"))
        m = _skin_mask(img)
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        c = max(cs, key=cv2.contourArea)[:, 0, :]
        c = c[c[:, 1] >= 348]
        out[k] = c[:: max(1, len(c) // 160)].astype(float)
    return out


def edges(pic: np.ndarray) -> np.ndarray:
    g = cv2.cvtColor(pic, cv2.COLOR_RGB2GRAY)
    g = cv2.GaussianBlur(g, (3, 3), 0)
    e = cv2.Canny(g, 40, 110)
    return cv2.distanceTransform((e == 0).astype(np.uint8), cv2.DIST_L2, 3)


def align(pic: np.ndarray, shapes: dict[int, np.ndarray] | None = None, keep: int = 2500):
    """Best (score, face shape, scale, dx, dy): picture point = catalogue point * scale + (dx, dy).

    The edge search keeps its best few hundred placements; the region test picks among them."""
    shapes = shapes or outlines()
    polys = masks()
    dt = edges(pic)
    lab = cv2.cvtColor(pic, cv2.COLOR_RGB2LAB).astype(int)
    h, w = dt.shape
    import heapq
    heap: list = []
    for scale in np.exp(np.linspace(np.log(0.35), np.log(3.0), 46)):
        for k, pts in shapes.items():
            p = pts * scale
            span_x, span_y = p[:, 0].max() - p[:, 0].min(), p[:, 1].max() - p[:, 1].min()
            if span_x > w or span_y > h * 1.2:
                continue
            step = max(2, int(4 * scale))
            for dx in range(int(-p[:, 0].min()), int(w - p[:, 0].max()), step):
                xs = (p[:, 0] + dx).astype(int)
                for dy in range(int(-p[:, 1].min()), int(h - p[:, 1].max()), step):
                    ys = (p[:, 1] + dy).astype(int)
                    c = dt[ys, xs].mean() / scale  # in catalogue px, so scales compare fairly
                    if len(heap) < keep:
                        heapq.heappush(heap, (-c, k, scale, dx, dy))
                    elif -heap[0][0] > c:
                        heapq.heapreplace(heap, (-c, k, scale, dx, dy))
    best = (-1e9, None, None, None, None)
    for negc, k, scale, dx, dy in heap:
        r = region_score(lab, polys[k] * scale + (dx, dy))
        s = r - 0.01 * (-negc)
        if s > best[0]:
            best = (s, k, scale, dx, dy)
    return best


def to_frame(pic: np.ndarray, scale: float, dx: float, dy: float) -> np.ndarray:
    """The picture redrawn in the catalogue's frame (448 x 560); outside the picture is left black."""
    M = np.array([[1 / scale, 0, -dx / scale], [0, 1 / scale, -dy / scale]])
    return cv2.warpAffine(pic, M, (448, 560), flags=cv2.INTER_AREA if scale > 1 else cv2.INTER_LINEAR)



def finer_place(pic: np.ndarray, render: np.ndarray, init, bg, valid_of=None):
    """refine_place's last step is 2 px and 1.5% of scale; this goes to half a pixel and a quarter of a per cent, with
    big differences (hair we lack, paint) counted no more than 250. Returns (place, how much better, 0-1)."""
    r = cv2.GaussianBlur(render.astype(np.float32), (0, 0), 1.5)
    ren_fg = np.abs(r - np.array([255, 241, 202.0])).sum(axis=2) > 60
    white = np.full(pic.shape[:2] + (3,), 255, np.uint8)
    b = np.asarray(bg, float)

    def loss(s, dx, dy):
        f = cv2.GaussianBlur(to_frame(pic, s, dx, dy).astype(np.float32), (0, 0), 1.5)
        v = to_frame(white, s, dx, dy)[..., 0] > 128
        m = v & (ren_fg | (np.abs(f - b).sum(axis=2) > 60))
        m[:60] = False
        m[500:] = False
        return float(np.minimum(np.abs(f - r).sum(axis=2), 250)[m].mean()) if m.sum() >= 20000 else 1e9

    best = start = (loss(*init), *init)
    cx, cy = 214, 347  # the face's middle stays put while the scale changes
    for scales, step, reach in ((np.linspace(0.97, 1.03, 7), 2.0, 4.0), (np.linspace(0.995, 1.005, 5), 0.5, 1.5)):
        _, sb, xb, yb = best
        for f in scales:
            s = sb * f
            bx, by = xb + cx * (sb - s), yb + cy * (sb - s)
            for ox in np.arange(-reach, reach + .1, step):
                for oy in np.arange(-reach, reach + .1, step):
                    c = loss(s, bx + ox * s, by + oy * s)
                    if c < best[0]:
                        best = (c, s, bx + ox * s, by + oy * s)
    return best[1:], 1 - best[0] / max(start[0], 1e-6)




# Where 12 face-detector landmarks sit in the catalogue frame (median over 11 uploads placed by their Features
# picture; leave-one-out error 2 to 9% of the face's width on 10 of 11, against 9 to 82% from the outline alone).
LM_IDX = [33, 133, 362, 263, 1, 13, 152, 234, 454, 10, 61, 291]
LM_REF = [(144.2, 359.1), (189.1, 364.8), (240.9, 365.0), (286.2, 357.9), (216.0, 410.4), (212.9, 438.8),
          (212.8, 489.6), (114.5, 376.8), (318.9, 371.0), (215.3, 284.8), (179.3, 442.1), (245.9, 442.1)]


def place_by_landmarks(points, ref=LM_REF) -> tuple[float, float, float]:
    """(scale, dx, dy) with picture = catalogue * scale + (dx, dy), from the detector's landmarks (picture px)."""
    p = np.asarray(points, float)[LM_IDX]
    r = np.asarray(ref, float)
    A = np.vstack([np.c_[r[:, 0], np.ones(len(r)), np.zeros(len(r))], np.c_[r[:, 1], np.zeros(len(r)), np.ones(len(r))]])
    s, dx, dy = np.linalg.lstsq(A, np.r_[p[:, 0], p[:, 1]], rcond=None)[0]
    return float(s), float(dx), float(dy)


# The eyes' middles and the chin in the catalogue frame (from LM_REF), for a face marked by hand: where no reader finds
# one (masks, helmets, drawn-on eyes), three clicks place the picture. Clicked on each picture's own pupils and chin
# (MediaPipe's iris points, within 3 px of the dark pupil, and 152) up to 5 px out, on the 26 copies with a Features
# truth whose landmarks are right, the placement is a median 12 px off and over 25 on about 1 in 6: those are Miis
# whose eyes sit high or low (from 325 to 382 here, 7.4 px a step of the eyes' height), which three clicks can't tell
# from a smaller or bigger face. Fitting the scale from the eyes' spacing or the eyes-to-chin height alone was no
# better (12-13 px). The copier without them ends a median 26 px off (2026-12-10; an earlier check that kept every
# Mii's eyes within 10 px of the usual said 4). The chin point is where the jaw meets the neck: on the bald face shapes
# that is 485-490, as here; on Tickles (54179) the edge of her white face paint, 23 px higher, was 19 px out against
# 11 for the neck
MARK_REF = [((144.2 + 189.1) / 2, (359.1 + 364.8) / 2), ((240.9 + 286.2) / 2, (365.0 + 357.9) / 2), (212.8, 489.6)]


def place_by_marks(marks, ref=MARK_REF) -> tuple[float, float, float]:
    """(scale, dx, dy) from the picture's eyes (each eye's middle, its left first) and chin, marked by hand."""
    p = np.asarray(marks, float)
    r = np.asarray(ref, float)
    A = np.vstack([np.c_[r[:, 0], np.ones(len(r)), np.zeros(len(r))], np.c_[r[:, 1], np.zeros(len(r)), np.ones(len(r))]])
    s, dx, dy = np.linalg.lstsq(A, np.r_[p[:, 0], p[:, 1]], rcond=None)[0]
    return float(s), float(dx), float(dy)


def drift(a, b) -> float:
    """How far placement a puts the eyes and chin from where placement b does: the largest gap, in catalogue px."""
    pts = np.array([[144, 359], [286, 358], [213, 490]], float)
    return float(np.abs(pts * a[0] + np.array(a[1:]) - pts * b[0] - np.array(b[1:])).max() / b[0])


def refine_place(pic: np.ndarray, render: np.ndarray, init, bg=None, span=0.16, shift=40, bounds=None, anchor=None):
    """Tighten (scale, dx, dy) by matching the picture against our own render of a close copy (catalogue frame).

    Both show the same head outline and hair even when the parts differ, so the colour difference over the head,
    blurred, is lowest at the true placement. Coarse grid, then finer around the best. bounds: (lowest, highest) scale
    allowed, if any; anchor: (placement, px), the eyes and chin kept within px of where that placement puts them."""
    r = cv2.GaussianBlur(render.astype(np.float32), (0, 0), 3.0)
    cream = np.array([255, 241, 202.0])
    ren_fg = np.abs(r - cream).sum(axis=2) > 60
    white = np.full(pic.shape[:2] + (3,), 255, np.uint8)
    pic_bg = None if bg is None else np.asarray(bg, float)

    def loss(s, dx, dy):
        f = cv2.GaussianBlur(to_frame(pic, s, dx, dy).astype(np.float32), (0, 0), 3.0)
        v = to_frame(white, s, dx, dy)[..., 0] > 128
        fg = ren_fg if pic_bg is None else ren_fg | (np.abs(f - pic_bg).sum(axis=2) > 60)
        m = v & fg
        m[:60] = False
        if m.sum() < 20000:
            return 1e9
        return float(np.abs(f - r).sum(axis=2)[m].mean())

    s0, dx0, dy0 = init
    best = (loss(s0, dx0, dy0), s0, dx0, dy0)
    for scales, step, reach in ((np.linspace(1 - span, 1 + span, 9), 8, shift), (np.linspace(0.97, 1.03, 5), 2, 8)):
        _, sb, xb, yb = best
        cx, cy = 214, 380  # keep the face centre fixed while the scale changes
        for f in scales:
            s = sb * f
            if bounds and not bounds[0] <= s <= bounds[1]:
                continue
            bx, by = xb + cx * (sb - s), yb + cy * (sb - s)
            for ox in range(-reach, reach + 1, step):
                for oy in range(-reach, reach + 1, step):
                    if anchor and drift((s, bx + ox * s, by + oy * s), anchor[0]) > anchor[1]:
                        continue
                    c = loss(s, bx + ox * s, by + oy * s)
                    if c < best[0]:
                        best = (c, s, bx + ox * s, by + oy * s)
    return best[1], best[2], best[3]
