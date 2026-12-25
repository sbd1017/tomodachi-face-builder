# Generated from driver/calibration/scripts/portbeard.py by tools/sync_copier.py: change that, then sync.
"""Facial hair from a picture of a Mii in the catalogue frame: beards (facial_hair), moustaches (facial_hair_b) and
chin beards (facial_hair_c), matched as silhouettes. The picture's facial hair is what's near the hair colour (or
dark) and far from the skin in the lower face; the best single piece is taken, then pieces of the other two parts
are added while they raise the overlap. None when there's too little facial hair to count.
read(frame, valid, bg, hair_rgb) -> {part: option or None}"""
from __future__ import annotations

import glob
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image
from . import data as _data

CAT = _data.cat()
PARTS = ("facial_hair", "facial_hair_b", "facial_hair_c")
Y0, Y1 = 380, 545  # the lower face and chin, catalogue frame
MIN_AREA = 2000    # px of facial hair before any counts
MIN_IOU = 0.35  # on 214 uploads: suggests it for 14 of the 29 with facial hair and 23 without; the console decides


@lru_cache(maxsize=1)
def _bald():
    return np.asarray(Image.open(os.path.join(CAT, "front", "bald.jpg")).convert("RGB")).astype(np.int16)


@lru_cache(maxsize=None)
def library(part: str) -> dict[int, np.ndarray]:
    out = {}
    for f in sorted(glob.glob(os.path.join(CAT, part, "*.jpg"))):
        k = int(os.path.basename(f)[:3])
        img = np.asarray(Image.open(f).convert("RGB")).astype(np.int16)
        m = np.abs(img - _bald()).sum(axis=2) > 60
        m[:Y0] = False
        m[Y1:] = False
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
        if m.sum() >= 40:
            out[k] = m
    return out


@lru_cache(maxsize=None)
def _moved(part: str, k: int) -> list[np.ndarray]:
    m = library(part)[k].astype(np.uint8)
    out = []
    for dy in range(-16, 17, 4):
        for sc in (0.9, 1.0, 1.1):
            M = np.array([[sc, 0, 214 * (1 - sc)], [0, sc, 460 * (1 - sc) + dy]], float)
            out.append(cv2.warpAffine(m, M, (448, 560), flags=cv2.INTER_NEAREST).astype(bool))
    return out


@lru_cache(maxsize=1)
def _where() -> np.ndarray:
    """Where facial hair can be: every catalogue piece's area, grown a little."""
    u = np.zeros((560, 448), np.uint8)
    for p in PARTS:
        for m in library(p).values():
            u |= m.astype(np.uint8)
    return cv2.dilate(u, np.ones((9, 9), np.uint8)).astype(bool)


@lru_cache(maxsize=None)
def _face(shape: int) -> np.ndarray:
    """The face shape's own outline (filled), grown a little: facial hair sits on the face, long hair beside it and
    the shirt below don't (the rare long beards over the shirt are lost)."""
    from . import face as portface
    m = portface._skin_mask(np.asarray(Image.open(os.path.join(CAT, "face_shape", f"{shape:03d}.jpg")).convert("RGB")))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros_like(m)
    cv2.drawContours(out, [max(cs, key=cv2.contourArea)], -1, 1, -1)
    return cv2.dilate(out, np.ones((9, 9), np.uint8)).astype(bool)


SKIN_BOXES = ((150, 380, 280, 470), (175, 250, 255, 300), (135, 385, 175, 425), (253, 385, 293, 425),
              (185, 470, 245, 500), (110, 420, 150, 460), (278, 420, 318, 460))


def skin_of(frame: np.ndarray, valid: np.ndarray, hair_rgb=None) -> np.ndarray:
    """The face's skin colour. SKIN_MODE=box: the lower-face box only (a full beard fills it: Gandalf's read as his
    beard, so no beard was found). Otherwise the flattest of a few patches (lower face, forehead, both cheeks)."""
    f = frame.astype(np.int16)
    if os.environ.get("SKIN_MODE") == "box":
        x0, y0, x1, y1 = SKIN_BOXES[0]
        return np.median(f[y0:y1, x0:x1].reshape(-1, 3), axis=0)
    best = None
    for x0, y0, x1, y1 in SKIN_BOXES:
        px = f[y0:y1, x0:x1][valid[y0:y1, x0:x1]]
        if len(px) < 200:
            continue
        med = np.median(px, axis=0)
        near = np.abs(px - med).sum(axis=1) < 40
        share = near.mean()  # how much of the patch is one flat colour
        if hair_rgb is not None and np.abs(med - np.asarray(hair_rgb)).sum() < 50:
            share -= 0.5  # a patch the colour of the hair is beard or fringe
        if med.sum() < 200:
            share -= 0.5  # a black moustache is flat too (Mario's filled the lower-face box)
        if med[1] < 0.45 * med[0]:
            share -= 0.5  # a red cap over the forehead (Mario): skin is never that red, even dark brown skin
        if best is None or share > best[0]:
            best = (share, med)
    return best[1] if best else np.median(f[380:470, 150:280].reshape(-1, 3), axis=0)


def picture_mask(frame: np.ndarray, valid: np.ndarray, hair_rgb, face_box=None, shape: int = 1) -> np.ndarray:
    f = frame.astype(np.int16)
    if face_box:
        x0, y0, x1, y1 = face_box
        skin = np.median(f[y0:y1, x0:x1].reshape(-1, 3), axis=0)
    else:
        skin = skin_of(frame, valid, hair_rgb)
    ds = np.abs(f - skin).sum(axis=2)
    dh = np.abs(f - np.asarray(hair_rgb, np.int16)).sum(axis=2) if hair_rgb is not None else np.full(ds.shape, 999)
    dark = f.sum(axis=2) < 150  # moustaches are often black whatever the hair
    near = (dh < 90) & (dh < ds)
    area = valid & _where() & _face(shape)
    if os.environ.get("BEARD_OWN", "1") == "1":
        # the facial hair's own colour: grey beards are often lighter than the hair (Gandalf's 160 grey beside 124
        # hair): the commonest colour far from the skin in the lower face, if one flat colour covers enough of it
        lo = area & (ds > 90) & ~dark
        lo[:420] = False
        if lo.sum() > 1500:
            own = np.median(f[lo], axis=0)
            do = np.abs(f - own).sum(axis=2)
            if (do[lo] < 30).mean() > 0.5:
                near = near | ((do < 45) & (do < ds))
    m = area & (ds > 90) & (near | dark)
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)).astype(bool)
    return m


LAST: dict = {}  # the last read's overlap and facial hair area, for tuning


def read(frame: np.ndarray, valid: np.ndarray, hair_rgb, shape: int = 1) -> dict:
    pm = picture_mask(frame, valid, hair_rgb, shape=shape)
    out = {p: None for p in PARTS}
    LAST.clear()
    LAST.update(area=int(pm.sum()), iou=0.0)
    if pm.sum() < MIN_AREA:
        return out
    iou = lambda m: (m & pm & valid).sum() / max(1, ((m & valid) | pm).sum())
    cur = np.zeros_like(pm)
    best_v = 0.0
    for _ in range(3):
        pick = None
        for p in PARTS:
            if out[p] is not None:
                continue
            for k, m0 in library(p).items():
                for m in _moved(p, k):  # the position sliders: a little up, down and sideways
                    v = iou(cur | m)
                    if v > best_v + 0.03:
                        best_v, pick = v, (p, k, m)
        if not pick:
            break
        out[pick[0]] = pick[1]
        cur = cur | pick[2]
    cov = pm & cur & valid
    if cov.sum() >= 30:  # the facial hair's colour: the picture where the picked pieces and its mask agree
        LAST["px"] = frame[cov].astype(float)
    LAST.update(iou=float(best_v), picked=dict(out))
    if best_v < MIN_IOU:
        return {p: None for p in PARTS}
    return out


def colour_vote() -> int | None:
    """The last read's facial hair colour as a palette index (tfb.portrait's votes), black when most of it is near
    black. On 10 uploads whose files give a facial hair colour this was right for 3, the hair colour for 2, so the
    console chooses between the two (portcopy)."""
    px = LAST.get("px")
    if px is None or not len(px):
        return None
    from .. import portrait as P
    grid, _ = P._palette()
    dark = px[px.max(axis=1) < 110]
    if len(dark) > 0.5 * len(px) and (dark.max(axis=1) < 20).mean() > P.BLACK_SHARE:
        return P.BLACK
    v = P._votes(px[px.max(axis=1) >= 60], grid)
    return v.most_common(1)[0][0] if v else None
