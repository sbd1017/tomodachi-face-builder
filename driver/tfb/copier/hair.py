# Generated from driver/calibration/scripts/porthair.py by tools/sync_copier.py: change that, then sync.
"""Hair from a picture of a Mii: its hair silhouette, in the catalogue's frame, against every hair set and every
fringe-and-back pair from the catalogue's front pictures (overlap over union).

ranked(frame, valid) -> [(iou, ("set", n) | ("pair", fringe, back))], best first.
"""
from __future__ import annotations

import glob
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image
from . import data as _data

CAT = _data.cat()
DOWN = 2          # work at half the catalogue frame: 224 x 280
SHOULDERS = 500   # catalogue y below which it's the shirt
TOP = 70          # above this the catalogue pictures show the game's L badge


def _rgb(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(np.int16)


def _small(m: np.ndarray) -> np.ndarray:
    return cv2.resize(m.astype(np.uint8), (448 // DOWN, 560 // DOWN), interpolation=cv2.INTER_AREA).astype(bool)


@lru_cache(maxsize=1)
def _bald():
    return _rgb(os.path.join(CAT, "front", "bald.jpg"))


def part_mask(path: str) -> np.ndarray:
    """What a hair part adds to the bald head: pixels clearly different from it, above the shoulders."""
    d = np.abs(_rgb(path) - _bald()).sum(axis=2) > 60
    d[SHOULDERS:] = False
    d[:TOP] = False
    d = cv2.morphologyEx(d.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    return _small(d)


def _flip(m: np.ndarray) -> np.ndarray:
    """Mirrored about the face's centre line (catalogue x 214, which is 53.5 at a quarter)."""
    w = m.shape[1]
    out = np.zeros_like(m)
    c = 214 / DOWN
    for x in range(w):
        src = int(round(2 * c - x))
        if 0 <= src < w:
            out[:, x] = m[:, src]
    return out


TIE_DIR = os.path.join(CAT, "front", "hair_back_tie")


@lru_cache(maxsize=1)
def _sweep_fringe() -> np.ndarray:
    """The default fringe the tying captures show (tiesweep.py) and the catalogue's back pictures don't."""
    cap = np.abs(_rgb(os.path.join(TIE_DIR, "060_t0.jpg")) - _bald()).sum(axis=2) > 60
    base = np.abs(_rgb(os.path.join(CAT, "front", "hair_back", "060.jpg")) - _bald()).sum(axis=2) > 60
    return cv2.dilate((cap & ~base).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)


@lru_cache(maxsize=None)
def _tie_file(n: int, tying: int, flipped: bool) -> str:
    """The capture for a tying style. A one-side tie (2) unmirrored puts the ponytail on the picture's right (measured
    on the console 2026-11-13, and the fringe's mirror doesn't move it); the capture script's mirror count went out of
    step on its check run (backs 60 and 93 swapped), so one-side captures are told apart by where the tie is."""
    a = os.path.join(TIE_DIR, f"{n:03d}_t{tying}.jpg")
    if tying != 2:
        return a
    b = os.path.join(TIE_DIR, f"{n:03d}_t{tying}_f.jpg")
    base = np.abs(_rgb(os.path.join(CAT, "front", "hair_back", f"{n:03d}.jpg")) - _bald()).sum(axis=2) > 60
    m = (np.abs(_rgb(a) - _bald()).sum(axis=2) > 60) & ~_sweep_fringe() & ~base
    a_right = m[:, 214:].sum() > m[:, :214].sum()
    return (b if a_right else a) if flipped else (a if a_right else b)


@lru_cache(maxsize=None)
def tie_full(n: int, tying: int, flipped: bool):
    """A long back in a tying style (1 both sides, 2 one side): its capture and hair mask, full size, fringe out."""
    img = _rgb(_tie_file(n, tying, flipped))
    m = (np.abs(img - _bald()).sum(axis=2) > 60) & ~_sweep_fringe()
    m[SHOULDERS:] = False
    m[:TOP] = False
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    return img.astype(np.uint8), m


def tie_entries():
    """(id, small mask) for every captured tying style that visibly changes the back: id (option, flipped, tying)."""
    out = []
    for p in sorted(glob.glob(os.path.join(TIE_DIR, "*_t[12]*.jpg"))):
        b = os.path.basename(p)[:-4]
        n, ty, fl = int(b[:3]), int(b[5]), b.endswith("_f")
        _, m = tie_full(n, ty, fl)
        base = np.abs(_rgb(os.path.join(CAT, "front", "hair_back", f"{n:03d}.jpg")) - _bald()).sum(axis=2) > 60
        if (m & ~base).sum() > 1500:  # the tie adds hair; short backs show no change
            out.append(((n, fl, ty), _small(m)))
    return out


@lru_cache(maxsize=1)
def library():
    def load(folder):
        """Each part as drawn, then mirrored (the hair tab's flip button): ids are (option, flipped)."""
        fs = sorted(glob.glob(os.path.join(CAT, folder, "*.jpg")))
        ms = [part_mask(f) for f in fs]
        ids = [(int(os.path.basename(f)[:3]), False) for f in fs] + [(int(os.path.basename(f)[:3]), True) for f in fs]
        return ids, np.stack([m.ravel() for m in ms] + [_flip(m).ravel() for m in ms]).astype(np.float32)
    bid, B = load(os.path.join("front", "hair_back"))
    if os.environ.get("HAIR_TIES", "1") == "1" and os.path.isdir(TIE_DIR):
        te = tie_entries()
        if te:
            bid = bid + [i for i, _ in te]
            B = np.concatenate([B, np.stack([m.ravel() for _, m in te]).astype(np.float32)])
    return load("hair"), load(os.path.join("front", "hair_fringe")), (bid, B)


def background(pic: np.ndarray) -> np.ndarray:
    """A picture's background colour: the commonest colour round its edge (before it's moved into the frame)."""
    edge = np.concatenate([pic[:4].reshape(-1, 3), pic[-4:].reshape(-1, 3), pic[:, :4].reshape(-1, 3), pic[:, -4:].reshape(-1, 3)]).astype(int)
    q = (edge // 16)
    keys, counts = np.unique(q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2], return_counts=True)
    top = keys[counts.argmax()]
    sel = (q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]) == top
    return edge[sel].mean(axis=0)


SKIN_FROM = os.environ.get("HAIR_SKIN", "band")  # for the hair masks: band (eye level to nose) | box (cheeks to chin) | eyes
BAND_Y = tuple(int(v) for v in os.environ.get("HAIR_BAND", "365,420").split(","))
EYE_PATCHES = ((198, 345, 230, 372), (128, 384, 162, 398), (266, 384, 300, 398))  # x0, y0, x1, y1


def lab_space(img) -> bool:
    return img.dtype == np.float32  # face_fill passes Lab as float32; the others pass RGB as int16


def skin_of(img: np.ndarray, face_box=(150, 380, 280, 470), mode: str | None = None) -> np.ndarray:
    """The skin's colour (in img's own colour space): the median of the face box, or of small patches between and
    under the eyes, which a beard doesn't reach."""
    mode = mode or SKIN_FROM
    if mode == "band":
        # the commonest colour from eye level to the nose (beards rarely reach it; eyes and blush are smaller)
        px = img[BAND_Y[0]:BAND_Y[1], 135:295].reshape(-1, img.shape[2]).astype(float)
        if px.shape[1] == 3 and img is not None:
            light = px[:, 0] > 45 if lab_space(img) else px.max(axis=1) > 45  # ink, black hair and pupils aren't skin
            if light.sum() > 200:
                px = px[light]
        q = (px // 16).astype(int)
        key = q[:, 0] * 65536 + q[:, 1] * 256 + q[:, 2]
        ks, cs = np.unique(key, return_counts=True)
        c = px[key == ks[cs.argmax()]].mean(axis=0)
        near = px[np.abs(px - c).sum(axis=1) < 40]
        return np.median(near, axis=0)
    if mode == "eyes":
        px = np.concatenate([img[y0:y1, x0:x1].reshape(-1, img.shape[2]) for x0, y0, x1, y1 in EYE_PATCHES])
        return np.median(px, axis=0)
    x0, y0, x1, y1 = face_box
    return np.median(img[y0:y1, x0:x1].reshape(-1, img.shape[2]), axis=0)


def picture_mask(frame: np.ndarray, valid: np.ndarray, bg: np.ndarray, face_box=(150, 380, 280, 470)) -> np.ndarray:
    """Pixels of a picture (already in the catalogue frame) that are neither its background nor its skin."""
    f = frame.astype(np.int16)
    x0, y0, x1, y1 = face_box
    skin = skin_of(f, face_box)
    far = lambda c: np.abs(f - c).sum(axis=2) > 70
    m = valid & far(bg) & far(skin)
    m[SHOULDERS:] = False
    m[:TOP] = False
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)
    return m


def hair_colour_mask(frame: np.ndarray, valid: np.ndarray, bg: np.ndarray, face_box=(150, 380, 280, 470)) -> np.ndarray:
    """The hair by its own colour: the commonest colour above the face that isn't background or skin, every pixel
    near it (shading included), only the big connected pieces (eyes and brows are small and separate), grown a
    little to take in the outline."""
    f = frame.astype(np.int16)
    x0, y0, x1, y1 = face_box
    skin = skin_of(f, face_box)
    other = valid & (np.abs(f - bg).sum(axis=2) > 70) & (np.abs(f - skin).sum(axis=2) > 70)
    if os.environ.get("HAIR_CHROMA", "1") == "1":
        # pale blond hair is within 70 of pale skin by brightness, but not by its balance of colours (2026-11-27: 97266's
        # yellow hair left 2k of 120k hair pixels and the copy went bald). On the 214-upload benchmark the right fringe
        # and back pair went from unranked to first (49072) and second (74263); no pair ranking fell, colours unchanged
        cf = np.stack([f[..., 0] - f[..., 1], f[..., 1] - f[..., 2]], -1)
        cs = np.array([skin[0] - skin[1], skin[1] - skin[2]])
        other = other | (valid & (np.abs(f - bg).sum(axis=2) > 70) & (np.abs(cf - cs).sum(axis=2) > 50))
    if os.environ.get("HAIR_NEUTRAL", "1") == "1" and skin.max() - skin.min() >= 40:
        # silver or white hair on tinted skin (2026-12-01): 99744's silver (227, 222, 210) is within 70 of her pale skin
        # (255, 224, 198) and within 50 by its balance of colours, so only her black headband was hair and the copy
        # went bald in dark grey. A grey has almost no spread between its channels where the skin has 40 or more. On the
    # 50 known placements 78188's white hair went from 50 to the file's 10 as well; no other colour or hair rank moved
        sp_ = f.max(axis=2) - f.min(axis=2)
        other = other | (valid & (np.abs(f - bg).sum(axis=2) > 70) & (sp_ < 0.4 * (skin.max() - skin.min())) & (f.min(axis=2) >= 120))
    if os.environ.get("HAIR_HUE", "10") != "0":
        # pink hair on pale skin (2026-12-02): 64805's pink (255, 198, 190) is within 70 of her skin (255, 224, 198) and
        # within 50 by its balance of colours, so only her brown headband was hair and the copy went bald. In Lab the
        # pink sits 12-13 from the skin by hue (a, b) alone. On the 50 known placements at 10 two more hair colours came
        # right (92763's, 71479's), none was lost; 64805 took the file's colour 9 anywhere from 8 to 12
        lab_ = cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
        sl_ = cv2.cvtColor(np.clip(skin, 0, 255).astype(np.uint8)[None, None], cv2.COLOR_RGB2LAB).astype(np.float32)[0, 0]
        dab = np.sqrt(((lab_[..., 1:] - sl_[1:]) ** 2).sum(axis=2))
        other = other | (valid & (np.abs(f - bg).sum(axis=2) > 70) & (dab > float(os.environ.get("HAIR_HUE", "10"))))
    band = other.copy()
    band[:TOP] = False
    band[320:] = False
    px = f[band]
    if len(px) < 50:
        return picture_mask(frame, valid, bg, face_box)
    q = px // 24
    keys, counts = np.unique(q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2], return_counts=True)
    top = keys[counts.argmax()]
    hair = px[(q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2]) == top].mean(axis=0)
    dh, ds = np.abs(f - hair).sum(axis=2), np.abs(f - skin).sum(axis=2)
    near = valid & (dh < 110) & (dh < ds)  # blond hair on pale or yellow skin: the face isn't hair
    if os.environ.get("HAIR_SHADE", "1") == "1" and hair.max() > 80:
        # the hair's shaded parts: the same colour darker (Jessie's pink hair has a maroon underside, which the mask
        # missed, so a thin band of fringe fitted best; 2026-11-13)
        hf = hair.astype(float)
        s = np.clip((f.astype(float) @ hf) / (hf @ hf), 0.3, 1.0)
        dshade = np.abs(f - s[..., None] * hf).sum(axis=2)
        shade = valid & (s < 0.9) & (dshade < 45) & (dshade < ds) & (np.abs(f - bg).sum(axis=2) > 70)
        shade[SHOULDERS:] = False
        shade[:TOP] = False
        # only shaded patches that touch the hair's bright part (outlines and painted shadows elsewhere hurt: right
        # fringe first 65 -> 61 of 158 when every shaded pixel counted)
        n_, lb, st_, _ = cv2.connectedComponentsWithStats(shade.astype(np.uint8))
        touch = np.unique(lb[cv2.dilate(near.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & shade])
        big = [i for i in touch if i and st_[i, cv2.CC_STAT_AREA] >= 300]
        near |= np.isin(lb, big)
    near[SHOULDERS:] = False
    near[:TOP] = False
    near = cv2.morphologyEx(near.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(near)
    if n <= 1:
        return near.astype(bool)
    areas = st[1:, cv2.CC_STAT_AREA]
    keep = [i + 1 for i, a in enumerate(areas) if a >= 0.15 * areas.max()]
    m = np.isin(lbl, keep).astype(np.uint8)
    m = cv2.dilate(m, np.ones((7, 7), np.uint8)).astype(bool) & (other | m.astype(bool))
    return m


def face_fill(frame: np.ndarray, valid: np.ndarray, face_box=(150, 380, 280, 470), tol: float = 18.0) -> np.ndarray:
    """The face: grown from the cheeks through pixels close to the skin's colour (Lab), so it stops at the dark
    line the game draws round the hairline even when hair and skin are close in colour; holes (eyes, brows, nose,
    mouth, glasses inside the face) filled."""
    lab = cv2.cvtColor(frame.astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    x0, y0, x1, y1 = face_box
    skin = skin_of(lab, face_box)
    close = (np.sqrt(((lab - skin) ** 2).sum(axis=2)) < tol) & valid
    n, lbl = cv2.connectedComponents(close.astype(np.uint8), connectivity=4)
    seeds = np.unique(lbl[y0:y1, x0:x1][close[y0:y1, x0:x1]])
    face = np.isin(lbl, seeds[seeds > 0]).astype(np.uint8)
    face = cv2.morphologyEx(face, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    cs, _ = cv2.findContours(face, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(face)
    if cs:
        cv2.drawContours(filled, [max(cs, key=cv2.contourArea)], -1, 1, -1)
    return filled.astype(bool)


def head_mask(frame: np.ndarray, valid: np.ndarray, bg: np.ndarray, face_box=(150, 380, 280, 470)) -> np.ndarray:
    """The hair as everything that isn't background or face, above the shoulders."""
    fg = valid & (np.abs(frame.astype(np.int16) - bg).sum(axis=2) > 60)
    m = fg & ~face_fill(frame, valid, face_box)
    m[SHOULDERS:] = False
    m[:TOP] = False
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        areas = st[1:, cv2.CC_STAT_AREA]
        m = np.isin(lbl, [i + 1 for i, a in enumerate(areas) if a >= 0.1 * areas.max()])
    return m.astype(bool)


def second_colour(frame, valid, bg, cm):
    """Hair in a second colour or deep shade beside the hair's own colour (Miku's blue tips, Jessie's maroon back):
    big pieces that are neither background (or its shadow), skin nor face, touching the hair along a good length,
    outside the face and above the shoulders."""
    f = frame.astype(np.float32)
    bgf = np.asarray(bg, np.float32)
    s = np.clip((f @ bgf) / max(1.0, float(bgf @ bgf)), 0.3, 1.6)
    back = np.abs(f - s[..., None] * bgf).sum(axis=2) < 60  # the background, darker or lighter
    skin = skin_of(frame.astype(np.int16))
    ss = np.clip((f @ skin.astype(np.float32)) / float(skin @ skin), 0.4, 1.2)
    skinny = np.abs(f - ss[..., None] * skin).sum(axis=2) < 60
    rest = valid & ~back & ~skinny & ~cm & ~face_fill(frame, valid)
    rest[SHOULDERS:] = False; rest[:TOP] = False
    rest[430:, 160:270] = False  # the neck and collar
    rest = cv2.morphologyEx(rest.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(rest)
    near = cv2.dilate(cm.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    out = np.zeros(cm.shape, bool)
    hair = np.median(f[cm], axis=0) if cm.sum() > 200 else None
    shade = None
    if hair is not None and hair.max() > 80:
        hs = np.clip((f @ hair) / float(hair @ hair), 0.25, 0.95)
        shade = np.abs(f - hs[..., None] * hair).sum(axis=2) < 70
    for i in range(1, n):
        m = lbl == i
        a = st[i, cv2.CC_STAT_AREA]
        # touching the hair, or (Jessie's back hair, cut off from it by her ears and earrings) its own shade
        if (a >= 700 and (m & near).sum() >= 60) or (a >= 400 and shade is not None and shade[m].mean() > 0.6):
            out |= m
    return cv2.dilate(out.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & valid & ~back if out.any() else out


USE_SUB = False  # count a second hair colour as hair (copycore.second_hairs)
AUTO_SHARE = float(os.environ.get("HAIR_AUTO", "0.5"))


def auto_mask(frame, valid, bg):
    """The hair by colour, or with the head's outline as well when the colour finds much less than the outline holds
    (pale blond hair close to the skin: only its shading was found)."""
    cm = hair_colour_mask(frame, valid, bg)
    if USE_SUB:
        cm = cm | second_colour(frame, valid, bg, cm)
    hm = head_mask(frame, valid, bg)
    hm[400:, 150:280] = False  # a beard isn't hair; long hair hangs outside this
    return cm | hm if cm.sum() < AUTO_SHARE * hm.sum() else cm


MASK = os.environ.get("HAIR_MASK", "auto")  # auto | colour | head | both (the union)


# The hair sits on the skull, and the 16 face shapes have 5 skull heights; the catalogue's hair is on face shape 1.
# Measured on the console (5 sets on one shape of each height): the hair only moves up or down, by these px
# (scale 1.00, overlap 0.86 to 0.99 once moved, against 0.15 to 0.92 unmoved).
HEAD_SHIFT = {0: 8, 2: 8, 5: 8, 7: 8, 4: 4, 1: 0, 3: 0, 6: 0, 8: 0, 9: 0, 14: -7, 15: -7, 10: -14, 11: -14, 12: -14, 13: -14}
SHIFTS = (0, 4, 8, -7, -14)
BEST_SHIFT: dict = {}  # candidate -> the head shift its best overlap came from, in the last ranking


def _up(a: np.ndarray, dy: int) -> np.ndarray:
    """The picture moved up by dy px (down when negative), so hair on another skull lines up with the catalogue's."""
    if dy == 0:
        return a
    out = np.zeros_like(a)
    if dy > 0:
        out[:-dy] = a[dy:]
    else:
        out[-dy:] = a[:dy]
    return out


def ranked(frame: np.ndarray, valid: np.ndarray, bg: np.ndarray, top: int = 20, by_colour: bool = True):
    (sid, S), (fid, F), (bid, B) = library()
    if not by_colour:
        pm = picture_mask(frame, valid, bg)
    elif MASK == "head":
        pm = head_mask(frame, valid, bg)
    elif MASK == "both":
        pm = head_mask(frame, valid, bg) | hair_colour_mask(frame, valid, bg)
    elif MASK == "auto":
        pm = auto_mask(frame, valid, bg)
    else:
        pm = hair_colour_mask(frame, valid, bg)
    best: dict = {}
    for dy in (SHIFTS if os.environ.get("HAIR_SHIFTS", "1") == "1" else (0,)):
        for v, c in _overlaps(_up(pm, dy), _up(valid, dy), (sid, S), (fid, F), (bid, B)):
            if c not in best or v > best[c][0]:
                best[c] = (v, dy)
    BEST_SHIFT.clear()
    BEST_SHIFT.update({c: dy for c, (v, dy) in best.items()})
    out = sorted(((v, c) for c, (v, dy) in best.items()), key=lambda t: -t[0])
    return out[:top] if top else out


def _overlaps(pm, valid, sets, fringes, backs):
    (sid, S), (fid, F), (bid, B) = sets, fringes, backs
    M = _small(pm).ravel().astype(np.float32)
    V = _small(valid).ravel().astype(np.float32)
    S, F, B = S * V, F * V, B * V  # only where the picture has pixels
    m = M.sum()
    out = []
    inter = S @ M
    union = S.sum(1) + m - inter
    out += [(float(i / u), ("set", s[0]) + (("flip",) if s[1] else ())) for i, u, s in zip(inter, union, sid)]
    FM, BM = F @ M, B @ M
    FB = F @ B.T
    FBM = (F * M) @ B.T
    inter2 = FM[:, None] + BM[None, :] - FBM
    area = F.sum(1)[:, None] + B.sum(1)[None, :] - FB
    union2 = area + m - inter2
    iou2 = inter2 / np.maximum(union2, 1)
    for i, fi in enumerate(fid):
        for j, bj in enumerate(bid):
            if len(bj) > 2:  # a tied back: ("pair", fringe, back, ("flip", f, b), ("tie", style))
                tail = (("flip", fi[1], bj[1]), ("tie", bj[2]))
            else:
                tail = (("flip", fi[1], bj[1]),) if fi[1] or bj[1] else ()
            out.append((float(iou2[i, j]), ("pair", fi[0], bj[0]) + tail))
    return out


@lru_cache(maxsize=1)
def face_library():
    """Each face shape's skin below the eye line (catalogue y 348 to the shoulders), at full size."""
    from . import face as portface
    out = {}
    for f in sorted(glob.glob(os.path.join(CAT, "face_shape", "*.jpg"))):
        k = int(os.path.basename(f)[:3])
        m = portface._skin_mask(np.asarray(Image.open(f).convert("RGB"))).astype(bool)
        m[:348] = False
        m[SHOULDERS + 10:] = False
        out[k] = m
    return out


def face_mask(frame: np.ndarray, valid: np.ndarray, face_box=(150, 380, 280, 470), mode: str = "box") -> np.ndarray:
    """The face's skin, holes filled: what face_ranked compares with each shape."""
    f = frame.astype(np.int16)
    x0, y0, x1, y1 = face_box
    skin = skin_of(f, face_box, mode)  # face shapes: the band was worse (top three 131 -> 110 of 214)
    m = valid & (np.abs(f - skin).sum(axis=2) < 60)
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    # the eyes, nose, mouth and beard leave holes the bald heads don't have: fill them
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    m = np.zeros_like(m)
    if cs:
        cv2.drawContours(m, [max(cs, key=cv2.contourArea)], -1, 1, -1)
    return m.astype(bool)


def jaw_distance(frame: np.ndarray, valid: np.ndarray, render: np.ndarray) -> float:
    """1 - overlap over union of the picture's and a render's jaw (face skin below y 400): face_ranked's measure on
    a console render, which has the hair and the face shape's own skull as they really are."""
    a = face_mask(frame, valid)
    b = face_mask(render, np.ones(render.shape[:2], bool))
    care = valid.copy()
    care[:400] = False
    care[SHOULDERS + 10:] = False
    a, b = a & care, b & care
    return float(1 - (a & b).sum() / max(1, (a | b).sum()))


def face_ranked(frame: np.ndarray, valid: np.ndarray, face_box=(150, 380, 280, 470), head_shift: int | None = None):
    """Face shapes by how well their lower outline fits the picture's skin (overlap over union).

    head_shift: the skull height the hair fitted best (BEST_SHIFT of ranked()'s first); shapes with that skull get
    0.05 more (on 214 uploads: first 27% -> 40%, top 3 61% -> 66%)."""
    # only the jaw (from y 400): the cheeks above are often under hair (shape right 20% -> 27%, top 3 53% -> 61%)
    care = valid.copy()
    care[:400] = False
    care[SHOULDERS + 10:] = False

    def rank(m):
        out = []
        for k, fm in face_library().items():
            a, b = fm & care, m & care
            v = float((a & b).sum() / max(1, (a | b).sum()))
            if head_shift is not None and HEAD_SHIFT.get(k) == head_shift:
                v += 0.05
            out.append((v, k))
        return sorted(out, reverse=True)
    out = rank(face_mask(frame, valid, face_box))
    if out[0][0] < 0.1:
        # no skin found in the box (2026-11-22: Mario's moustache, a white clown face: every shape scored 0 and the
        # order was just the numbers backwards): the skin from the band under the eyes instead
        out = rank(face_mask(frame, valid, face_box, "band"))
    return out


def _lab(c) -> np.ndarray:
    c = np.clip(np.asarray(c, float), 0, 255).astype(np.uint8)[None, None]
    return cv2.cvtColor(c, cv2.COLOR_RGB2LAB)[0, 0].astype(float) * [100 / 255, 1, 1]


def _near(a, b) -> float:
    """How far apart two colours look: in Lab (2026-12-01). In RGB 72466's ginger hair (commonest shade 211, 136, 43)
    was nearest the pale tan 21, which the eye reads as blond; in Lab its own 41. On the kept copies whose hair took
    the nearest colour, Lab came closer to the file's on 4 of 5 (one exact) and further on 1."""
    if os.environ.get("HAIR_NEAR_LAB", "1") == "1":
        return float(np.linalg.norm(_lab(a) - _lab(b)))
    return float(np.linalg.norm(np.asarray(a, float) - b))


def colours(frame: np.ndarray, valid: np.ndarray, bg: np.ndarray, hair_mask: np.ndarray | None = None) -> dict:
    """Skin and hair colour from a picture in the catalogue frame, with tfb.portrait's palette votes."""
    from .. import portrait as P
    grid, skin = P._palette()
    f = frame.astype(float)
    notbg = valid & (np.linalg.norm(f - bg, axis=2) >= 40)
    if hair_mask is None:
        hair_mask = np.zeros(valid.shape, bool)
        hair_mask[90:300, 90:360] = True
    px = f[hair_mask & notbg]
    hair = None
    alt = None  # the vote's runner-up when close: the copier tries it on the console
    if len(px):
        dark = px[px.max(axis=1) < 110]
        if len(dark) > 0.25 * len(px) and (dark.max(axis=1) < 20).mean() > P.BLACK_SHARE:
            hair = P.BLACK
        else:
            hv = P._votes(px[px.max(axis=1) >= 20], grid)
            hair = hv.most_common(1)[0][0] if hv else None
            lit = px[px.max(axis=1) >= 20]
            if len(hv) > 1:
                (a_, na), (b_, nb) = hv.most_common(2)
                alt = b_ if nb >= float(os.environ.get("HAIR_ALT_SHARE", "0.3")) * na else None
            if hair not in (None, P.BLACK) and hv[hair] < 0.2 * len(lit):
                # painted hair in none of the palette's colours: the few pixels that match one are its edges and lines
                # (68813's orange hair came out maroon on 1.2% of it). The nearest to its commonest colour instead: of
                # 28 saved copies 5 are this thin, and one of those with hair of its own goes from wrong to the file's
                q = (lit // 16).astype(int)
                q = q[:, 0] * 65536 + q[:, 1] * 256 + q[:, 2]
                ks, cs = np.unique(q, return_counts=True)
                most = lit[q == ks[cs.argmax()]].mean(axis=0)
                voted, hair = hair, min(grid, key=lambda i: _near(P._render(grid[i]), most))
                # and the vote's own colour is tried on the console (2026-11-30): 68822's pink hair won the vote 8 to 1
                # (19, the file's) on 12% of it and the nearest took 29, orange; 45939's, 9 to 1 on 11%, had the file's
                # from the nearest (41, not 92). No share or lead parts them, so the whole head judges
                alt = voted if os.environ.get("HAIR_ALT_VOTED", "1") == "1" else None
    # skin from the middle of the face, cheeks to chin (2026-11-13: the lower box 400-480 took a painted blush for
    # the skin; on the 214 benchmark uploads, default skin counted as 101: right 75% -> 79%, unpainted 75% -> 90%)
    box = np.zeros(valid.shape, bool)
    box[330:460, 150:280] = True
    # inside the face box nearly nothing is background, and pale skin sits close to the creator's cream (default
    # skin 35 from it: Vanellope's face was dropped as background and her irises voted), so only near-exact
    # background is left out here
    near_bg = valid & (np.linalg.norm(f - bg, axis=2) >= 12)
    sv = P._votes(f[box & near_bg], {i: c for i, c in {**grid, **skin}.items() if i != P.BLACK})
    s = max(sv, key=lambda i: sv[i] * (P.PRESET_LEAN if i >= 100 else 1)) if sv else None
    px = f[box & near_bg]
    if len(px) and sum(sv.values()) < 0.05 * len(px) and os.environ.get("PC_SKIN_NEAREST", "1") == "1":
        # a painted face in none of the palette's colours (99398's green alien, 71353's near-black): under 5% of the box
        # matched any, and those few (edges, highlights) voted white. The nearest to its commonest colour instead: of
        # 30 saved copies only those two are this thin (the next 15%), and both go from white to a near neighbour of
        # their files' (light green for green 25, dark teal for black 90; 2026-11-26)
        q = (px // 16).astype(int)
        q = q[:, 0] * 65536 + q[:, 1] * 256 + q[:, 2]
        ks, cs = np.unique(q, return_counts=True)
        most = px[q == ks[cs.argmax()]].mean(axis=0)
        cands = {i: c for i, c in {**grid, **skin}.items() if i != P.BLACK}
        s = min(cands, key=lambda i: float(np.linalg.norm(P._render(cands[i]) - most)))
    return {"skin": s, "hair": hair, "hair_alt": alt if alt != hair else None}



def _edge(rgb: np.ndarray) -> np.ndarray:
    g = cv2.cvtColor(rgb.astype(np.uint8), cv2.COLOR_RGB2GRAY)
    return cv2.GaussianBlur(cv2.Canny(cv2.GaussianBlur(g, (3, 3), 0), 25, 80).astype(np.float32), (0, 0), 1.5)


@lru_cache(maxsize=None)
def _cat_img(folder: str, n: int, flip: bool) -> np.ndarray:
    img = _rgb(os.path.join(CAT, folder, f"{n:03d}.jpg")).astype(np.uint8)
    if flip:
        img = cv2.warpAffine(img, np.array([[-1.0, 0, 2 * 214], [0, 1.0, 0]]), (448, 560), borderMode=cv2.BORDER_REPLICATE)
    return img


def _render_of(c) -> tuple[np.ndarray, np.ndarray]:
    """A candidate's catalogue picture (fringe drawn over back for a pair) and its hair mask, full size."""
    fb = c[3][1:] if len(c) > 3 else (False, False)  # ("flip", fringe, back)
    if c[0] == "set":
        img = _cat_img("hair", c[1], len(c) > 2)
        return img, np.abs(img.astype(np.int16) - _bald()).sum(axis=2) > 60
    fr = _cat_img(os.path.join("front", "hair_fringe"), c[1], fb[0])
    mf = np.abs(fr.astype(np.int16) - _bald()).sum(axis=2) > 60
    if len(c) > 4:
        bk, mb = tie_full(c[2], c[4][1], fb[1])
    else:
        bk = _cat_img(os.path.join("front", "hair_back"), c[2], fb[1])
        mb = np.abs(bk.astype(np.int16) - _bald()).sum(axis=2) > 60
    img = np.where(mf[..., None], fr, bk)
    return img, mf | mb


def reranked(frame: np.ndarray, valid: np.ndarray, bg: np.ndarray, top: int = 50) -> list:
    """The silhouette's best few again, by the hair's inner lines too (strands and highlights don't depend on
    colour): the mean of overlap and the edges' correlation inside the candidate's hair."""
    first = ranked(frame, valid, bg, top=top)
    edges = _edge(frame)
    shifts = dict(BEST_SHIFT)
    out = []
    for iou, c in first:
        dy = shifts.get(c, 0)
        pe, va = _up(edges, dy), _up(valid, dy)
        img, m = _render_of(c)
        m = m & va
        m[:TOP] = False
        m[SHOULDERS:] = False
        if m.sum() < 100:
            out.append((iou, c)); continue
        a, b = pe[m], _edge(img)[m]
        a, b = a - a.mean(), b - b.mean()
        ncc = float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6))
        out.append(((iou + ncc) / 2, c))
    return sorted(out, key=lambda t: -t[0])
