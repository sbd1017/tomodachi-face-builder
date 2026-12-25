# Generated from driver/calibration/scripts/portextras.py by tools/sync_copier.py: change that, then sync.
"""The face's extras from a picture, against our build on the console: eyelashes, eyelid creases, eye bags, eye
make-up, cheeks (blush, freckles) and wrinkles. In 370 known uploads these are common (eye bags 54%, eyelids 52%,
cheeks 52%, upper lashes 50%, make-up 39%, lower lashes 37%, wrinkles about 20%), and the copier tried none of them.

Offline only a shortlist is made: where the picture still differs from our render (the residual), each option's own
ink (its catalogue picture against none) should fall. The console decides (portcopy.py --extras).
usage: portextras.py id   (offline: shortlist against the copy's saved render)"""
from __future__ import annotations

import glob
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image
from . import data as _data

CAT = _data.cat()
EXTRAS = ("eyelashes_upper", "eyelashes_lower", "eyelids", "eye_bags", "makeup", "cheeks", "face_features",
          "face_features_lower")
COLOURED = {"makeup", "cheeks"}
GROW = 9  # px: the original's position sliders and our eyes' place move the ink a little


def _load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(np.int16)


@lru_cache(maxsize=None)
def library(part: str) -> dict[int, np.ndarray]:
    """option -> where it draws (catalogue frame), against the same Mii with none."""
    files = sorted(glob.glob(os.path.join(CAT, part, "*.jpg")))
    base = _load(files[0])
    out = {}
    for f in files[1:]:
        m = np.abs(_load(f) - base).sum(axis=2) > 40
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        if m.sum() >= 20:
            out[int(os.path.basename(f)[:3])] = cv2.dilate(m, np.ones((GROW, GROW), np.uint8)).astype(bool)
    return out


@lru_cache(maxsize=None)
def box(part: str) -> tuple[int, int, int, int]:
    """The part's area over all its options (both sides), grown a little: where it's scored on the console."""
    u = np.zeros((560, 448), bool)
    for m in library(part).values():
        if m.sum() < 20000:  # upper lashes 005's catalogue shot changed the whole frame (a capture fault)
            u |= m
    ys, xs = np.nonzero(u)
    return (max(0, xs.min() - 12), max(0, ys.min() - 16), min(448, xs.max() + 12), min(560, ys.max() + 16))


def residual(frame: np.ndarray, valid: np.ndarray, render: np.ndarray, thr: float = 50) -> np.ndarray:
    b = lambda a: cv2.GaussianBlur(a.astype(np.float32), (0, 0), 1.5)
    return valid & (np.abs(b(frame) - b(render)).sum(axis=2) > thr)


def shortlist(frame, valid, render, part, n=3, res=None):
    """[(fit, option)] best first: how much of the option's ink lands on the residual (precision) times how much of
    the residual in its area it covers. Empty when nothing in the part's area differs."""
    res = residual(frame, valid, render) if res is None else res
    x0, y0, x1, y1 = box(part)
    area = np.zeros_like(res); area[y0:y1, x0:x1] = True
    r = res & area
    if r.sum() < 60:
        return []
    out = []
    for k, m in library(part).items():
        hit = (m & r).sum()
        prec = hit / max(1, m.sum())
        rec = hit / max(1, r.sum())
        out.append((round(float(prec * rec) ** 0.5, 3), k))
    out.sort(reverse=True)
    return out[:n]


def strands(frame: np.ndarray, valid: np.ndarray, hair: np.ndarray, tol: float = 45) -> np.ndarray:
    """Pixels of the hair's colour joined to the hair (porthair.hair_colour_mask): painted strands over the face too."""
    if hair.sum() < 100:
        return np.zeros(hair.shape, bool)
    rgb = np.median(frame[hair].astype(float), axis=0)
    near = valid & (np.abs(frame.astype(float) - rgb).sum(axis=2) < tol)
    _, lab = cv2.connectedComponents(near.astype(np.uint8), connectivity=8)
    keep = np.unique(lab[near & hair])
    return np.isin(lab, keep[keep > 0]) & near


def hair_share(frame, valid, render, part, option, strand) -> float:
    """How much of what the option would be read from (its ink where the picture differs from our render) is the
    picture's hair. 45779's painted strands over her eyes read as make-up in her hair colour twice (2026-11-25):
    0.55-0.70 for its three options, where the seven saved copies whose files have make-up are all 0.41 or less."""
    m = library(part)[option] & residual(frame, valid, render, 30)
    return float((m & strand).sum() / m.sum()) if m.sum() >= 30 else 0.0


def colour_of(frame, valid, render, part, option, palette) -> int | None:
    """Grid index nearest the picture where the option draws and the picture differs from our render."""
    m = library(part)[option] & residual(frame, valid, render, 30)
    if m.sum() < 30:
        return None
    rgb = np.median(frame[m].astype(float), axis=0)
    # palette is {index: colour}: going over it bare compared rgb with the numbers, and every colour read was 99
    return int(min(palette, key=lambda i: float(np.abs(np.asarray(palette[i], float) - rgb).sum())))
