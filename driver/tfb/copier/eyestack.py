# Generated from driver/calibration/scripts/eyestack.py by tools/sync_copier.py: change that, then sync.
"""The eyes of a Mii drawn offline, part by part (2026-11-23): an eye shape with its upper and lower lashes, eyelid
crease, eye bag and highlight, each with its own sliders, in the catalogue's frame, and a search for the stack that
draws what a picture shows.

Measured on the console (eyemeas.py): the details sit in the eye's own frame and move, grow, stretch and turn with it.
Positions, sizes and turns are one fixed step per press; each eye shape has its own default for each detail
(eye_XX_n pictures)."""
from __future__ import annotations

import json
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image
from . import data as _data

CAT = _data.cat()
VAR = _data.var()


def picture(n):
    return np.asarray(Image.open(os.path.join(VAR, "eye_stack", n + ".png")).convert("RGB")).astype(np.float32)


def alpha(a, none, white=False):
    """How much of each pixel a detail covers, from its picture and the same without it."""
    v = ((a - none) if white else (none - a)).sum(-1) / np.maximum(1, ((765 - none.sum(-1)) if white else none.sum(-1)))
    v = np.clip(v, 0, 1); v[:150] = 0; v[480:] = 0; v[:, :60] = 0; v[:, 214:] = 0
    v[v < 0.06] = 0
    return v


def aff(P, rot=0.0, sx=1.0, sy=1.0, dx=0.0, dy=0.0):
    """About P: stretch, then turn (degrees, + clockwise on screen for the left eye), then move."""
    t = np.deg2rad(rot); c, s = np.cos(t), np.sin(t)
    A = np.array([[c, -s], [s, c]]) @ np.diag([sx, sy])
    b = np.array(P) + np.array([dx, dy]) - A @ np.array(P)
    return np.array([[A[0, 0], A[0, 1], b[0]], [A[1, 0], A[1, 1], b[1]], [0, 0, 1]])


DETAILS = ("eyelashes_upper", "eyelashes_lower", "eyelids", "eye_bags", "eye_highlights")
REP = {"eyelashes_upper": 5, "eyelashes_lower": 1, "eyelids": 1, "eye_bags": 2, "eye_highlights": 1}
COUNT = {"eyelashes_upper": 6, "eyelashes_lower": 2, "eyelids": 3, "eye_bags": 3, "eye_highlights": 10}
MIDX = 214.0
EPIV = {"size": (200.4, 347.4), "rotation": (202.4, 347.4), "stretch": (200.4, 347.4)}
ESTEP = {"vertical": -8.11, "spacing": -6.64, "rotation": 11.1, "size": 0.1545, "stretch": 0.1202}
# a detail's own steps, in the eye's frame: position px per press, turn per press, stretch per press, and the size
# step against the tiny eye's default size
PIV = {"eyelashes_upper": (164.4, 337.9), "eyelashes_lower": (164.7, 359.6), "eyelids": (164.8, 335.5),
       "eye_bags": (164.7, 362.2), "eye_highlights": (166.5, 349.5)}
DSTEP = {"vertical": -2.64, "spacing": -2.98, "rotation": 11.25, "stretch": 0.124}
DSIZE = {"eyelashes_upper": 0.0825, "eyelashes_lower": 0.1, "eyelids": 0.0925, "eye_bags": 0.125, "eye_highlights": 0.19}
W, HT = 448, 560
# how far each face shape moves the face parts (config/part_geometry.yaml's shape_dy; 10.1 seen on Miku's console build)
SHAPE_DY = {0: 9.9, 2: 9.9, 5: 9.9, 7: 9.9, 4: 4.9, 10: -14.4, 11: -14.4, 12: -14.4, 13: -14.4, 14: -7.0, 15: -7.0}


@lru_cache(maxsize=None)
def numbers():
    """Measured once on the console (eyenumbers.py): where each eye shape puts each detail, which lash it comes with,
    and the big pictures' scale."""
    f = os.path.join(_data.measured(), "eye_details.json")
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {"defaults": {}, "own_lash": {}, "big": {}}


def defaults():
    return numbers()["defaults"]


def own_lash(e):
    """The upper lash an eye shape comes with (0 for none)."""
    return numbers()["own_lash"].get(str(e), 0)


@lru_cache(maxsize=None)
def shape(p, o):
    """The detail's drawing, left eye: (alpha from its big picture, the matrix onto the tiny eye's frame)."""
    white = p == "eye_highlights"
    return alpha(picture(f"{p}_{o}"), picture("none60" if white else "none"), white), np.array(numbers()["big"][p])


# Where each eye shape's default sits on each slider (0 = the left limit): the sliders' ranges and the files' wrapped
# offsets follow from it. Scales and places are the same grid for every eye shape; eye 21's defaults are the menu map's.
SMIN = {"eyelashes_upper": 0.506, "eyelashes_lower": 0.5, "eyelids": 0.722, "eye_bags": 1.0, "eye_highlights": 1.0}
NPOS = {"eyelashes_upper": (32, 18, 19), "eyelashes_lower": (32, 6, 12), "eyelids": (37, 26, 12), "eye_bags": (37, 11, 12),
        "eye_highlights": (33, 16, 16)}  # vertical values, eye 21's vertical and spacing defaults


@lru_cache(maxsize=None)
def index(e, p):
    """{slider: (default value, values)} of detail p on eye shape e; rotation turns all the way round."""
    d, r = defaults().get(str(e), {}).get(p), defaults().get("21", {}).get(p)
    nv, v21, s21 = NPOS[p]
    ns = 32 if p != "eye_highlights" else 33
    if not d or not r:
        return {"vertical": (v21, nv), "spacing": (s21, ns), "size": (4, 15), "stretch": (3, 7)}
    if p == "eyelashes_lower":
        r = defaults()["21"]["eye_bags"]
    q = 1 if p != "eye_highlights" else -1
    return {"vertical": (int(np.clip(round(v21 + (r[1] - d[1]) / 2.64), 0, nv - 1)), nv),
            "spacing": (int(np.clip(round(s21 + q * (r[0] - d[0]) / 2.98), 0, ns - 1)), ns),
            "size": (int(np.clip(round((d[2] - SMIN[p]) / DSIZE[p]), 0, 14)), 15),
            "stretch": (int(np.clip((4 if p == "eye_bags" else 3) + round((d[3] - 1) / 0.124), 0, 6)), 7)}


def unwrap(e, p, sl):
    """A file's slider offsets (wrapped round) as presses from the eye shape's default, inside the slider's range."""
    out = dict(sl)
    for sid, (d, n) in index(e, p).items():
        if sid in out:
            out[sid] = (d + out[sid]) % n - d
    return out


def ready():
    """The eye pictures are there, and the numbers."""
    return "21" in defaults() and os.path.exists(os.path.join(VAR, "eye_stack", "none.png"))


def span(e, p, sid):
    if sid == "rotation":
        return -16, 15
    d, n = index(e, p)[sid]
    return -d, n - 1 - d


X0, Y0, RW, RH = 60, 230, 308, 250  # the region drawn: both eyes, brows to cheeks (x symmetric about MIDX)
OFF = np.array([[1, 0, -X0], [0, 1, -Y0], [0, 0, 1.0]])
MIR = np.array([[-1, 0, 2 * MIDX], [0, 1, 0], [0, 0, 1.0]])


@lru_cache(maxsize=None)
def blank():
    a = picture("none")
    return np.median(a[300:330, 200:228].reshape(-1, 3), axis=0)


@lru_cache(maxsize=None)
def base(e):
    """(black, white, colour) alphas of the eye shape without its details: left eye, default sliders."""
    if not e:
        z = np.zeros((HT, W), np.float32)
        return z, z, z
    a = picture(f"plain_{e:02d}")
    b = blank()
    roi = np.zeros((HT, W), bool); roi[250:450, 100:214] = True
    for y in range(400, 450):
        roi[y, :100 + int((y - 400) * .5)] = False
    dark = np.clip((b.sum() - a.sum(-1)) / b.sum(), 0, 1) * roi
    dark[dark < .08] = 0
    white = np.clip((a[..., 2] - b[2]) / (255 - b[2]), 0, 1) * roi * (a.min(-1) > b[2] + 8)
    grey = cv2.dilate((white > .5).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    white = np.where(grey, np.maximum(white, (1 - dark) * grey * (a[..., 2] > b[2])), white)
    col = np.zeros_like(dark)
    if os.path.exists(os.path.join(VAR, "eye_stack", f"red_{e:02d}.png")):
        c = picture(f"red_{e:02d}")
        col = np.clip((c[..., 0] - c[..., 1]) / 228.0, 0, 1) * roi * (dark > .4)
        col[(c[..., 0] - c[..., 1]) < 110] = 0
    return (dark * (1 - col)).astype(np.float32), white.astype(np.float32), (dark * col).astype(np.float32)


def detail_place(e, p, sl, right=False):
    """The detail's matrix from the tiny eye's drawing into the eye shape's own frame (left eye)."""
    d = defaults().get(str(e), {}).get(p) or [0, 0, 1, 1, 0, 0]
    sgn = 1 if p != "eye_highlights" else -1
    dx, dy = d[0] + sgn * DSTEP["spacing"] * sl.get("spacing", 0), d[1] + DSTEP["vertical"] * sl.get("vertical", 0)
    s = max(.15, d[2] + DSIZE[p] * sl.get("size", 0))
    st = max(.3, d[3] + DSTEP["stretch"] * sl.get("stretch", 0))
    return aff(PIV[p], d[4] + DSTEP["rotation"] * sl.get("rotation", 0), s, s * st, dx, dy)


BPIV = {"size": (200.6, 316.7), "rotation": (202.4, 316.7)}


@lru_cache(maxsize=None)
def brow_shape(o):
    """The brow's drawing, left side (its colour is a slider of its own)."""
    cat = os.path.join(CAT, "eyebrows")
    a = np.asarray(Image.open(os.path.join(cat, f"{o:03d}.jpg")).convert("RGB")).astype(np.float32)
    b = np.asarray(Image.open(os.path.join(cat, "000.jpg")).convert("RGB")).astype(np.float32)
    v = np.clip(np.abs(a - b).sum(-1) / 480.0, 0, 1)
    v[:240] = 0; v[400:] = 0; v[:, :90] = 0; v[:, 214:] = 0
    v[v < .15] = 0
    return v.astype(np.float32)


def brow_matrix(sl):
    f = 1 + .15 * sl.get("size", 0)
    m = aff(BPIV["size"], 0, f, f * (1 + .12 * sl.get("stretch", 0)))
    m = aff(BPIV["rotation"], 11.1 * sl.get("rotation", 0)) @ m
    return aff((0, 0), dx=ESTEP["spacing"] * sl.get("spacing", 0), dy=ESTEP["vertical"] * sl.get("vertical", 0)) @ m


def eye_matrix(sl):
    f = 1 + ESTEP["size"] * sl.get("size", 0)
    m = aff(EPIV["size"], 0, f, f * (1 + ESTEP["stretch"] * sl.get("stretch", 0)))
    m = aff(EPIV["rotation"], ESTEP["rotation"] * sl.get("rotation", 0)) @ m
    return aff((0, 0), dx=ESTEP["spacing"] * sl.get("spacing", 0), dy=ESTEP["vertical"] * sl.get("vertical", 0)) @ m


def highlight_matrices(e, esl, sl, dy):
    """A highlight's drawing matrices for the left and right eye. Its default place belongs to the eye shape and
    mirrors and turns with it; the sliders' move and the drawing are the same way round on both eyes and don't turn."""
    E = aff((0, 0), dy=dy) @ eye_matrix(esl)
    p = "eye_highlights"
    piv = np.array([*PIV[p], 1.0])
    at0 = detail_place(e, p, {}) @ piv
    M = detail_place(e, p, sl)
    mv = M @ piv - at0
    f = 1 + ESTEP["size"] * esl.get("size", 0)
    fy = f * (1 + ESTEP["stretch"] * esl.get("stretch", 0))
    A = np.diag([f, fy]) @ M[:2, :2]
    out = []
    for c in (E @ at0, MIR @ E @ at0):
        t = c[:2] + np.array([mv[0] * f, mv[1] * fy]) - A @ piv[:2]
        out.append(np.array([[A[0, 0], A[0, 1], t[0]], [A[1, 0], A[1, 1], t[1]], [0, 0, 1.0]]))
    return out


def _both(a, M, mirror=True, MR=None):
    """Both eyes' alpha over the region, cut to its box: (alpha, y0, y1, x0, x1); None when nothing shows."""
    L = cv2.warpAffine(a, (OFF @ M)[:2], (RW, RH))
    R = L[:, ::-1] if mirror else cv2.warpAffine(a, (OFF @ MR)[:2], (RW, RH))
    v = np.maximum(L, R)
    ys = np.flatnonzero(v.max(axis=1) > 0)
    if not len(ys):
        return None
    xs = np.flatnonzero(v.max(axis=0) > 0)
    y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
    return v[y0:y1, x0:x1].copy(), y0, y1, x0, x1


@lru_cache(maxsize=4096)
def _eye_layers(e, esl, dy):
    E = aff((0, 0), dy=dy) @ eye_matrix(dict(esl))
    bl, wh, co = base(e)
    return [(k, _both(a, E)) for k, a in (("white", wh), ("black", bl), ("colour", co))]


@lru_cache(maxsize=20000)
def _detail_layer(e, esl, p, o, sl, dy):
    E = aff((0, 0), dy=dy) @ eye_matrix(dict(esl))
    M = detail_place(e, p, dict(sl))
    a, T = shape(p, o)
    if p != "eye_highlights":
        return "black", _both(a, E @ M @ T)
    ML, MR = highlight_matrices(e, dict(esl), dict(sl), dy)
    return "white", _both(a, ML @ T, False, MR @ T)


def _left_centre(v):
    """The centre of a layer's left half (frame px), or None where it hardly draws."""
    a, y0, y1, x0, x1 = v
    a = a[:, :max(1, int(214 - X0) - x0)]
    w = float(a.sum())
    if int(214 - X0) <= x0 or w < 3:
        return None
    ys, xs = np.mgrid[:a.shape[0], :a.shape[1]]
    return float((xs * a).sum()) / w + x0, float((ys * a).sum()) / w + y0


@lru_cache(maxsize=4000)
def _eye_centre(e, esl):
    cs = [_left_centre(v) for _, v in _eye_layers(e, esl, 0.0) if v is not None]
    cs = [c for c in cs if c]
    return tuple(np.mean(cs, axis=0)) if cs else None


@lru_cache(maxsize=20000)
def offset(e, esl, p, o, sl):
    """Where a detail is drawn on the left eye, from the eye's own centre (px right, px down), or None."""
    c, v = _eye_centre(e, esl), _detail_layer(e, esl, p, o, sl, 0.0)[1]
    d = _left_centre(v) if v is not None else None
    return (d[0] - c[0], d[1] - c[1]) if c and d else None


@lru_cache(maxsize=20000)
def _brow_layer(o, sl, dy):
    return "brow", _both(brow_shape(o), aff((0, 0), dy=dy) @ brow_matrix(dict(sl)))


def _key(sl):
    return tuple(sorted((k, v) for k, v in (sl or {}).items() if v))


def layers(stack, dy=0.0):
    """[(kind, (alpha, y0, y1, x0, x1))] in drawing order over the region, both eyes. stack: {"eyes": {option,
    sliders}, detail: {...}}. dy: how far the face shape moves the eyes down (frame px)."""
    out = []
    e = stack["eyes"].get("option") or 0
    esl = _key(stack["eyes"].get("sliders"))
    if e:
        out += _eye_layers(e, esl, dy)
    for p in ("eye_highlights", "eyelashes_upper", "eyelashes_lower", "eyelids", "eye_bags"):
        d = stack.get(p)
        if not d and p != "eyelashes_upper":
            continue
        o = (d or {}).get("option")
        if o is None:
            o = own_lash(e) if p == "eyelashes_upper" and e else 0
        if o:
            out.append(_detail_layer(e, esl, p, o, _key((d or {}).get("sliders")), dy))
    b = stack.get("eyebrows")
    if b and b.get("option"):
        out.append(_brow_layer(b["option"], _key(b.get("sliders")), dy))
    return [(k, v) for k, v in out if v is not None]


def render(stack, skin, iris=(20, 20, 20), dy=0.0, brow=(60, 40, 25)):
    img_ = np.broadcast_to(np.asarray(skin, np.float32), (RH, RW, 3)).copy()
    cols = {"white": (255, 255, 255), "black": (0, 0, 0), "colour": iris, "brow": brow}
    for k, (a, y0, y1, x0, x1) in layers(stack, dy):
        a = a[..., None]
        box = img_[y0:y1, x0:x1]
        img_[y0:y1, x0:x1] = box + a * (np.asarray(cols[k], np.float32) - box)
    return img_
