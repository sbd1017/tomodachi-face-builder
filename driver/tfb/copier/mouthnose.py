# Generated from driver/calibration/scripts/mouthnose.py by tools/sync_copier.py: change that, then sync.
"""Mouths and noses by their colours (2026-11-25): each option's picture laid over the picture's face at every size,
stretch and height, with the mouth's lips on or off and upside down, and how much closer it makes it than bare skin.

The ranker and the slider fit (portparts, portsliders) compare outlines: a smile with white teeth (73942) never made the
shortlist, and a scar between the eyes passed for a nose (102748). Here the colour difference, capped, is what counts,
with a pull towards what shared files use: the option, its size, stretch and height, the lips, upside down
(part_priors.json, counts over 370 files). On 187 exactly placed uploads the file's mouth came first 99 times (ranker
74, slider fit 62), its size, stretch and height within a step for 78, 77 and 82%; on 108 the file's nose came first 76
times (ranker 48, slider fit 66), its size and height within a step for 88%.

rank(frame, valid, part, face_shape) -> [(score, option, {slider: steps}, {"lip": bool, "up": bool})], best first
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

from . import hair as H
from . import parts as Q
from . import sliders as PS
from . import data as _data

VAR = _data.var()
CAP, D, BLUR = 150.0, 2, 1.0  # colour differences capped; half size; blurred a pixel
BOX = {"mouth": (110, 370, 320, 500), "nose": (110, 290, 320, 470)}  # frame x0, y0, x1, y1
LAM = {"mouth": 300.0, "nose": 600.0}  # the pull on sliders, and on the option (per nat)
MU = {"mouth": 300.0, "nose": 600.0}
PIVOT = {"mouth": (214, 437), "nose": (214, 389)}  # sized, stretched and turned about here (frame px, default height); 300 saved renders
# no higher than this: a nose 5 or more up is a scar or the brows (5 of 175 files). Noses no higher than 2 (2026-11-28):
# at 4 the colour fit put 13 of 108 exactly placed noses 3 or 4 up, right option for 3 (files: 7 of 370 that high),
# and 52703's fringe pulled nose 11 up between her eyes on the console. At 2 the file's nose came first for 80
# (was 78; at 3, 78), in the top 3 for 89 (89), its size within a step for 93 (94)
TOP = {"mouth": 13, "nose": int(os.environ.get("MN_NOSE_TOP", "2"))}


@lru_cache(maxsize=1)
def priors() -> dict:
    f = os.path.join(_data.measured(), "part_priors.json")
    return json.load(open(f, encoding="utf-8"))


def _nll(counts: dict, rng, a: float = 1.0) -> np.ndarray:
    c = np.array([counts.get(str(v), 0) + a for v in rng], float)
    return -np.log(c / c.sum())


@lru_cache(maxsize=None)
def slider_prior(part: str) -> tuple:
    p = priors()[part]
    size, stretch, vert = _nll(p["size"], range(-4, 5)), _nll(p["stretch"], range(-3, 4)), _nll(p["vertical"], range(-16, 16), 0.2)
    if not PS._range(part, "stretch"):
        stretch = np.zeros(7)
    return size, stretch, vert


@lru_cache(maxsize=None)
def option_prior(part: str) -> dict:
    opts = sorted(PS.options(part))
    return dict(zip(opts, _nll(priors()[part]["option"], opts)))


def lip_prior(o: int, pressed: bool) -> float:
    """-log p of the lip button pressed for this mouth: the file counts, pulled to the overall share (1 in 7 for the
    mouths seldom used)."""
    p = priors()["mouth"]
    n, k = p["option"].get(str(o), 0), p["lip"].get(str(o), 0)
    q = (k + 0.45) / (n + 3.0)
    return float(-np.log(q if pressed else 1 - q))


def up_prior(up: bool) -> float:
    r = priors()["mouth"]["rotation"]
    q = (r.get("-16", 0) + 0.5) / (sum(r.values()) + 1)
    return float(-np.log(q if up else 1 - q))


def lip_picture(o: int) -> str:
    """The mouth with its lip button pressed (copier/capture.py's "lips" set)."""
    return os.path.join(VAR, "mouth_lip", f"{o:02d}.png")


@lru_cache(maxsize=None)
def template(part: str, o: int, lip: bool = False):
    """(RGBA in frame px, centre x, centre y) of what the option draws, or None."""
    f = lip_picture(o) if lip else os.path.join(Q.CAT, part, f"{o:03d}.jpg")
    if not os.path.exists(f):
        return None
    img = np.asarray(Image.open(f).convert("RGB")).astype(np.float32)
    d = np.abs(img - Q._bald().astype(np.float32)).sum(axis=2)
    m = Q._near_part(d > 50, part)
    n, lb, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    for i in range(1, n):
        if st[i, 4] < 8:
            m[lb == i] = False
    if m.sum() < 15:
        return None
    ys, xs = np.nonzero(m)
    x0, x1, y0, y1 = xs.min() - 5, xs.max() + 6, ys.min() - 5, ys.max() + 6
    a = np.clip((d - 25) / 60, 0, 1) * (cv2.dilate(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    return np.dstack([img, a * 255])[y0:y1, x0:x1], (x0 + x1) / 2, (y0 + y1) / 2


@lru_cache(maxsize=1)
def bald_skin() -> np.ndarray:
    return np.asarray(H.skin_of(Q._bald().astype(np.int16)), np.float32)


@lru_cache(maxsize=None)
def _jaw(fs: int, n: int) -> np.ndarray:
    """The face shape's own inside, open at the top."""
    lib = H.face_library()
    m = lib.get(fs, lib[1]).astype(np.uint8)
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros_like(m)
    cv2.drawContours(out, [max(cs, key=cv2.contourArea)], -1, 1, -1)
    out[:348 + n] = out[348 + n + 1]
    return cv2.erode(out, np.ones((n, n), np.uint8)).astype(bool)


def inside(frame, valid, fs: int, box, n: int = 9) -> np.ndarray:
    """The picture's face, shrunk so the chin's outline can't pass for a mouth; where no face is found (a beard, a
    mask), the face shape's."""
    f = cv2.morphologyEx(H.face_fill(frame, valid).astype(np.uint8), cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
    f = cv2.erode(f, np.ones((n, n), np.uint8)).astype(bool)
    x0, y0, x1, y1 = box
    return f if f[y0:y1, x0:x1].mean() > 0.3 else _jaw(fs, n)


def variants(part: str, o: int) -> list[tuple[bool, bool]]:
    if part != "mouth":
        return [(False, False)]
    lips = [False] + ([True] if os.path.exists(lip_picture(o)) else [])
    ups = [False, True] if os.environ.get("MN_UP", "1") == "1" else [False]
    return [(lip, up) for lip in lips for up in ups]


def rank(frame, valid, part: str, face_shape: int, opts=None) -> list[tuple]:
    g = PS.geometry()[0][part]
    box = BOX[part]
    x0, y0, x1, y1 = box
    skin = np.asarray(H.skin_of(frame.astype(np.int16)), np.float32)
    ok = valid.copy()
    if part == "mouth":
        ok &= inside(frame, valid, face_shape, box)
    pic = cv2.GaussianBlur(frame.astype(np.float32), (0, 0), BLUR)[y0:y1:D, x0:x1:D]
    okf = ok[y0:y1:D, x0:x1:D].astype(np.float32)
    base = np.minimum(np.abs(pic - skin).sum(axis=2), CAP) * okf
    sz, st, vr = (PS._range(part, s) for s in ("size", "stretch", "vertical"))
    ps, pt, pv = slider_prior(part)
    op = option_prior(part)
    moved = PS.SKULL * H.HEAD_SHIFT.get(face_shape, 0)
    out = []
    for o in (opts or sorted(PS.options(part))):
        best = None
        for lip, up in variants(part, o):
            t = template(part, o, lip)
            if t is None:
                continue
            tp, cx0, cy0 = t
            fx, fy = cx0 - PIVOT[part][0], cy0 - PIVOT[part][1]
            if part == "nose":  # a nose's shades follow the skin's
                tp = tp.copy()
                tp[..., :3] = np.clip(tp[..., :3] * (skin / bald_skin()), 0, 255)
            if up:
                tp, fx, fy = tp[::-1, ::-1], -fx, -fy
            extra = MU[part] * op[o]
            if part == "mouth":
                extra += LAM[part] * up_prior(up) + (LAM[part] * lip_prior(o, lip) if os.path.exists(lip_picture(o)) else 0)
            for sv in range(sz[1] + 1):
                # noses no bigger than 2 up (2026-11-27): the colour fit's pick was 3 or 4 up for 15 of 108 exactly placed
                # uploads and right for 2 (files: 6 of 175 noses are that big); a big nose covers hair or eye lines
                # between the eyes and gains by its area alone (52703's fringe took nose 11 at 4 up, 4 high). Capped,
                # the file's nose came first for 78 (was 76), in the top 3 for 89 (90), its size within a step for 94 (95)
                if part == "nose" and sv - sz[0] > int(os.environ.get("MN_NOSE_SMAX", "2")):
                    continue
                # mouths too (2026-11-27): the pick was 4 up for 34 of 187 exactly placed uploads and wrong for 32 (files: 8
                # of 187 that big); a dark chin, moustache or line under the lips gains by area. Capped at 2, the file's mouth
                # came first for 101 (was 99), the pick's size 5+ steps off for 8 (25), mean size error 1.02 (1.34)
                if part == "mouth" and sv - sz[0] > int(os.environ.get("MN_MOUTH_SMAX", "2")):
                    continue
                fw = g["size"]["w"][sv]
                for tv in range(st[1] + 1) if st else [0]:
                    fh = g["size"]["h"][sv] * (g["stretch"]["h"][tv] if st else 1.0)
                    w, h = max(3, int(round(tp.shape[1] * fw / D))), max(3, int(round(tp.shape[0] * fh / D)))
                    if h >= pic.shape[0] or w >= pic.shape[1]:
                        continue
                    r = tp.astype(np.float32)
                    r = np.dstack([r[..., :3] * (r[..., 3:] / 255), r[..., 3]])
                    r = cv2.GaussianBlur(r, (0, 0), max(BLUR / max(fw, fh), 0.3))
                    r = cv2.resize(r, (w, h), interpolation=cv2.INTER_AREA)
                    comp = r[..., :3] + (1 - r[..., 3:] / 255) * skin
                    tx = int(round((PIVOT[part][0] + fx * fw - x0) / D - w / 2))
                    if tx < 0 or tx + w > pic.shape[1]:
                        continue
                    for v in range(-vr[0], min(vr[1] - vr[0], TOP[part]) + 1):
                        pull = extra + LAM[part] * (ps[sv - sz[0] + 4] + pt[(tv - st[0] if st else 0) + 3] + pv[v + 16])
                        if best is not None and pull - base.sum() > best[0]:
                            continue
                        for e in (-4, -2, 0, 2, 4):
                            ty = int(round((PIVOT[part][1] + fy * fh + moved + PS.LIN * g["vertical"]["dy"] * v + e - y0) / D - h / 2))
                            if ty < 0 or ty + h > pic.shape[0]:
                                continue
                            s = (slice(ty, ty + h), slice(tx, tx + w))
                            gain = float((np.minimum(np.abs(pic[s] - comp).sum(axis=2), CAP) * okf[s]).sum() - base[s].sum())
                            sc = gain + abs(e) * 30 + pull
                            if best is None or sc < best[0]:
                                sl = {"size": sv - sz[0], "stretch": tv - st[0] if st else 0, "vertical": v}
                                best = (sc, o, {a: b for a, b in sl.items() if b}, {"lip": lip, "up": up}, gain)
        if best:
            out.append(best)
    return sorted(out, key=lambda t: t[0])
