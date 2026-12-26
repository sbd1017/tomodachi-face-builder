# Generated from driver/calibration/scripts/portparts.py by tools/sync_copier.py: change that, then sync.
"""Eyes, eyebrows, nose and mouth from a picture of a Mii in the catalogue's frame.

Each catalogue option's outline (one eye or brow, the left one; or the whole nose or mouth) is slid over the
picture's outlines at a range of sizes and stretches, as the sliders would move it: normalised cross-correlation
of blurred edge maps. ranked(frame, part) -> [(score, option)], best first.

Eyes and noses also match a colour-blind pair of maps, "white" (the eye's white, highlights) and "ink" (anything
neither skin nor white: outlines, lashes, the iris whatever its colour). The catalogue's eyes are the default black,
uploads' are any colour, so edges and plain colour both misled. On 214 uploads placed exactly, true option in the
top 10: eyes 34% -> 56% (both eyes scored), noses 78% -> 83%; brows and mouths stay on edges (38% and 62% that way,
against 55% and 71%).
"""
from __future__ import annotations

import glob
import json
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image
from . import data as _data

CAT = _data.cat()
VAR = _data.var()  # rotsweep.py: <part>_r<rot>/
MID = 214  # the face's centre line in the catalogue frame
# where each part can be in the frame (x0, y0, x1, y1), with room for the sliders
SEARCH = {"eyes": (60, 250, 230, 450), "eyebrows": (60, 200, 230, 400), "nose": (130, 300, 300, 500), "mouth": (110, 360, 320, 540),
          "glasses": (40, 250, 390, 450)}
LEFT_ONLY = {"eyes", "eyebrows"}
INK = {"eyes", "nose", "glasses"}  # parts matched on white + ink maps as well as edges
SCALES = np.exp(np.linspace(np.log(0.55), np.log(1.7), 13))
ASPECTS = (0.75, 0.87, 1.0, 1.15, 1.3)


def _edges(rgb: np.ndarray) -> np.ndarray:
    g = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2GRAY)
    e = cv2.Canny(cv2.GaussianBlur(g, (3, 3), 0), 30, 90).astype(np.float32)
    return cv2.GaussianBlur(e, (0, 0), 2.0)


def _maps(rgb: np.ndarray, skin) -> np.ndarray:
    a = rgb.astype(np.float32)
    mn, mx = a.min(axis=2), a.max(axis=2)
    white = ((mn > 205) & (mx - mn < 30)).astype(np.float32)
    ink = ((np.abs(a - np.asarray(skin, np.float32)).sum(axis=2) > 90) & (white == 0)).astype(np.float32)
    return np.dstack([cv2.GaussianBlur(white, (0, 0), 1.5), cv2.GaussianBlur(ink, (0, 0), 1.5)])


def _skin_of(px: np.ndarray):
    """The commonest colour that isn't white or very dark (16-step bins)."""
    if os.environ.get("PORT_SKIN") == "new":  # pale skin isn't white (portsliders.skin_of)
        from . import sliders as portsliders
        return portsliders.skin_of(px)
    q = (px.reshape(-1, 3).astype(int) // 16) * 16 + 8
    vals, counts = np.unique(q, axis=0, return_counts=True)
    order = np.argsort(-counts)
    for i in order:
        if vals[i].min() < 200 and vals[i].max() > 90:
            return vals[i]
    return vals[order[0]]


def _near_part(d: np.ndarray, part: str, margin: int = 20) -> np.ndarray:
    """Only differences in and around the part's search area: the creator's background is animated, so a picture
    taken at another moment differs from the bald head all over."""
    x0, y0, x1, y1 = SEARCH[part]
    keep = np.zeros_like(d)
    keep[max(0, y0 - margin):y1 + margin, max(0, x0 - margin):x1 + margin] = True
    if part not in LEFT_ONLY:
        keep[max(0, y0 - margin):y1 + margin, max(0, 2 * MID - x1 - margin):2 * MID - x0 + margin] = True
    return d & keep & _head()


@lru_cache(maxsize=1)
def _head() -> np.ndarray:
    """The bald head's face, shrunk a little: parts are always on it, and its own outline (drawn slightly
    differently from one picture to the next) stays out."""
    from . import face as portface
    m = portface._skin_mask(_bald().astype(np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros_like(m)
    cv2.drawContours(out, [max(cs, key=cv2.contourArea)], -1, 1, -1)
    return cv2.erode(out, np.ones((11, 11), np.uint8)).astype(bool)


@lru_cache(maxsize=1)
def _bald():
    return np.asarray(Image.open(os.path.join(CAT, "front", "bald.jpg")).convert("RGB")).astype(np.int16)


def _sources(part: str) -> list[tuple[object, str]]:
    """(key, picture): the swept rotations when there are any (key (option, rotation)), else the catalogue."""
    swept = sorted(glob.glob(os.path.join(VAR, f"{part}_r*", "*.jpg")))
    if swept and os.environ.get("PORT_VAR", "1") == "1":
        rots = os.environ.get("PORT_ROTS")  # e.g. "0" for the unrotated set only
        keep = None if not rots else {int(x) for x in rots.split(",")}
        out = [((int(os.path.basename(f)[:3]), int(os.path.basename(os.path.dirname(f)).split("_r")[1])), f) for f in swept]
        return [o for o in out if keep is None or o[0][1] in keep]
    return [(int(os.path.basename(f)[:3]), f) for f in sorted(glob.glob(os.path.join(CAT, part, "*.jpg")))]


@lru_cache(maxsize=None)
def ink_templates(part: str) -> dict:
    """Each option's (white + ink maps, edges), cropped to what it adds to the bald head."""
    out = {}
    skin = _bald()[340, MID]
    for k, f in _sources(part):
        img = np.asarray(Image.open(f).convert("RGB"))
        d = _near_part(np.abs(img.astype(np.int16) - _bald()).sum(axis=2) > 50, part)
        if part in LEFT_ONLY:
            d[:, MID:] = False
        ys, xs = np.nonzero(d)
        if len(xs) < 15:
            continue
        pad = 6
        x0, x1, y0, y1 = max(0, xs.min() - pad), xs.max() + pad, max(0, ys.min() - pad), ys.max() + pad
        out[k] = (_maps(img, skin)[y0:y1, x0:x1], _edges(img)[y0:y1, x0:x1])
    return out


INK_SCALES = np.exp(np.linspace(np.log(0.6), np.log(1.6), 9))
INK_ASPECTS = (0.8, 1.0, 1.2)


def _ink_ranked(frame: np.ndarray, part: str, valid: np.ndarray) -> list[tuple[float, int]]:
    x0, y0, x1, y1 = SEARCH[part]
    boxes = [(x0, x1, False)]
    if part in LEFT_ONLY:
        boxes.append((2 * MID - x1, 2 * MID - x0, True))  # the right eye, mirrored onto the left
    e_all = _edges(frame) * valid
    sides = []
    for a, b, flip in boxes:
        box = frame[y0:y1, a:b]
        v = valid[y0:y1, a:b]
        m, e = _maps(box, _skin_of(box[v] if v.any() else box)), e_all[y0:y1, a:b]
        if flip:
            m, e = m[:, ::-1].copy(), e[:, ::-1].copy()
        sides.append((m, e))
    out = []
    for k, (tm, te) in ink_templates(part).items():
        total = 0.0
        for m, e in sides:
            best = -9.0
            for s in INK_SCALES:
                for asp in INK_ASPECTS:
                    w, h = max(4, int(tm.shape[1] * s * asp)), max(4, int(tm.shape[0] * s / asp))
                    if w >= m.shape[1] or h >= m.shape[0]:
                        continue
                    r = cv2.matchTemplate(m, cv2.resize(tm, (w, h)), cv2.TM_CCOEFF_NORMED)
                    r = r + cv2.matchTemplate(e, cv2.resize(te, (w, h)), cv2.TM_CCOEFF_NORMED)
                    best = max(best, float(np.nan_to_num(r, nan=-9).max()))
            total += best
        out.append((total / len(sides), k))
    if out and isinstance(out[0][1], tuple):  # rotations: an option's best one stands for it
        best: dict = {}
        for v, (o, r) in out:
            if o not in best or v > best[o][0]:
                best[o] = (v, r)
        ROTATION.update({(part, o): r for o, (v, r) in best.items()})
        out = [(v, o) for o, (v, r) in best.items()]
    return sorted(out, reverse=True)


ROTATION: dict = {}  # (part, option) -> the best rotation step in the last ranking


@lru_cache(maxsize=None)
def templates(part: str) -> dict[int, np.ndarray]:
    """Each option's outline, cropped to what it adds to the bald head (the left half for eyes and brows)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(CAT, part, "*.jpg"))):
        k = int(os.path.basename(f)[:3])
        img = np.asarray(Image.open(f).convert("RGB"))
        d = _near_part(np.abs(img.astype(np.int16) - _bald()).sum(axis=2) > 50, part)
        if part in LEFT_ONLY:
            d[:, MID:] = False
        ys, xs = np.nonzero(d)
        if len(xs) < 15:
            continue  # "none", or too small to match
        pad = 6
        x0, x1, y0, y1 = max(0, xs.min() - pad), xs.max() + pad, max(0, ys.min() - pad), ys.max() + pad
        e = _edges(img)[y0:y1, x0:x1]
        out[k] = e
    return out


# Options that score well against anything (small dots and lines) crowd the top. Each option's score over the 214
# benchmark pictures is known (baseline_<part>.json), so:
#   mouths: half the option's mean is taken off (first pick 35% -> 40%, top 10 70% -> 71%);
#   eyes: the score as a z-score against the option's own mean and spread (with the rotated references: first pick
#   9% -> 18%, unpainted 8% -> 42%, top 3 unpainted 20% -> 48%; top 10 overall falls 56% -> 42%).
# Brows gained nothing either way, and matching them on the ink maps too (as eyes and noses are) is worse: on the 165
# benchmark brows, first pick 12% -> 9%, top 10 51% -> 37% (2026-11-12).
# glasses: half the mean over the 198 benchmark uploads without glasses (the monocles fit any round eye); with the
# 16 wearers, the right option in the first two 7 -> 9, first three 9 -> 10
NORM = {"mouth": "damp", "eyes": "z", "glasses": "damp"}


@lru_cache(maxsize=None)
def _baseline(part: str) -> dict:
    p = os.path.join(_data.measured(), f"baseline_{part}.json")
    return {int(k): v for k, v in json.load(open(p, encoding="utf-8")).items()} if os.path.exists(p) else {}


def ranked(frame: np.ndarray, part: str, valid: np.ndarray | None = None) -> list[tuple[float, int]]:
    out = _ranked(frame, part, valid)
    b = _baseline(part)
    if NORM.get(part) == "damp" and b:
        out = sorted(((v - 0.5 * b.get(k, 0.0), k) for v, k in out), reverse=True)
    elif NORM.get(part) == "z" and b:
        out = sorted((((v - b[k][0]) / max(b[k][1], 1e-6) if k in b else -9.0, k) for v, k in out), reverse=True)
    return out


def _ranked(frame: np.ndarray, part: str, valid: np.ndarray | None = None) -> list[tuple[float, int]]:
    if part in INK:
        return _ink_ranked(frame, part, valid if valid is not None else np.ones(frame.shape[:2], bool))
    x0, y0, x1, y1 = SEARCH[part]
    e = _edges(frame)
    if valid is not None:
        e = e * valid
    areas = [e[y0:y1, x0:x1]]
    # both brows, averaged (first pick 7% -> 12%, top 10 50% -> 52% on 214 uploads; the better one alone did worse)
    sides = os.environ.get("BROW_SIDES", "mean") if part in LEFT_ONLY else "left"
    if sides != "left":  # the other brow, mirrored onto the left: one is often under the fringe
        areas.append(e[y0:y1, 2 * MID - x1:2 * MID - x0][:, ::-1].copy())
    out = []
    for k, t in templates(part).items():
        per = []
        for area in areas:
            best = -1.0
            for s in SCALES:
                for a in ASPECTS:
                    w, h = max(4, int(t.shape[1] * s * a)), max(4, int(t.shape[0] * s / a))
                    if w >= area.shape[1] or h >= area.shape[0]:
                        continue
                    r = cv2.matchTemplate(area, cv2.resize(t, (w, h)), cv2.TM_CCOEFF_NORMED)
                    best = max(best, float(r.max()))
            per.append(best)
        out.append((max(per) if sides == "max" else sum(per) / len(per), k))
    return sorted(out, reverse=True)
