# Generated from driver/calibration/scripts/portcheeks.py by tools/sync_copier.py: change that, then sync.
"""Blush, freckles and face marks (cheeks) by their colours (2026-11-25): each option's picture, taken in black so how
strongly it covers the skin is known, laid on the picture's skin at every size, stretch, height and spacing, in the
colour the picture shows there.

Half of the shared files (191 of 369) have cheeks and the copier found them on 2 of about 40 tries: it tried every option
at its default place, and blush is never there. The head is round, so a cheek moved out gets narrower and is cut by the
jaw: the pictures are taken with the pair together (spacing -6) and unrolled off a cylinder (R), and 36 console pictures
of one option in black gave the steps. On 88 exactly placed uploads with blush the file's option came first 48 times and
in the first three 73; the rest are mostly the same shape covering more or less.
(34 files use the solid one in white, up at the eyes, as eye whites: not looked for here.)

rank(frame, valid, face_shape, mask, palette) -> [(score, option, {slider: steps}, colour, gain, palette row)], best first
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

from . import hair as H
from . import sliders as PS
from . import data as _data

VAR = _data.var()
MID, R, STEP, YP, D = 214.0, 98.0, 8.9, 414.5, 2  # the midline; the head's radius; px per spacing step; size's centre; half size
CAP = 120.0
DY = [27.5, 27.5, 21, 14, 7.5, 0, -8, -16, -23.5, -31.5, -40, -48, -57, -65]  # frame px down at vertical -5..8
HV = [.89, .89, .93, .95, .98, 1, 1.02, 1.03, 1.04, 1.045, 1.055, 1.06, 1.07, 1.08]  # and its height
SS = [.34, .475, .615, .735, .865, 1, 1.115, 1.21]  # size -5..2
ST = [.69, .79, .89, 1, 1.105, 1.2, 1.3]  # stretch -3..3
LAM = MU = 60.0  # the pull towards the sliders and options shared files use
FRECKLES = 6  # takes no colour
OPTIONS = range(1, 8)


def picture(o: int) -> str:
    """The option in black, the pair together (copier/capture.py's "cheeks" set); 0 is none."""
    return os.path.join(VAR, "cheeks_black", f"{o}.png")


def ready() -> bool:
    return all(os.path.exists(picture(o)) for o in (0, *OPTIONS))


@lru_cache(maxsize=None)
def _cover(o: int) -> np.ndarray:
    """How much the option covers, unrolled: rows 330-499, columns 6 px inside the pair's inner edge to 119 out."""
    load = lambda n: np.asarray(Image.open(picture(n)).convert("RGB")).astype(np.float32)
    part = 1 - load(o) / np.maximum(load(0), 1)
    a = np.clip(part.max(-1) if o == FRECKLES else part.mean(-1), 0, 1)
    if o == FRECKLES:
        a[:340] = 0; a[440:] = 0; a[:, :120] = 0; a[a < .03] = 0
    a[:300] = 0; a[500:] = 0; a[:, :60] = 0; a[:, int(MID) + 2:] = 0
    a[a < .012] = 0
    mx, my = np.meshgrid((MID - R * np.sin(np.arange(-6, 120) / R)).astype(np.float32), np.arange(330, 500, dtype=np.float32))
    return cv2.GaussianBlur(cv2.remap(a.astype(np.float32), mx, my, cv2.INTER_LINEAR), (0, 0), 1.0)


@lru_cache(maxsize=1)
def priors() -> dict:
    f = os.path.join(_data.measured(), "cheek_priors.json")
    p = json.load(open(f, encoding="utf-8"))

    def nll(k, rng):
        v = np.array([p[k].get(str(x), 0) + 1.0 for x in rng], float)
        return -np.log(v / v.sum())
    return {"option": nll("option", OPTIONS), "size": nll("size", range(-5, 3)), "stretch": nll("stretch", range(-3, 4)),
            "spacing": nll("spacing", range(-6, 1)), "vertical": nll("vertical", range(-5, 9))}


def _face(frame, valid, n=5):
    f = cv2.morphologyEx(H.face_fill(frame, valid).astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    return cv2.erode(f, np.ones((n, n), np.uint8)) > 0


def drawn(render) -> np.ndarray:
    """Where our own build draws something over the skin (eyes, nose, mouth, hair): not blush's to explain."""
    skin = H.skin_of(render.astype(np.int16), mode="box")
    m = (np.abs(render.astype(np.float32) - np.asarray(skin, np.float32)).sum(-1) > 45).astype(np.uint8)
    return cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)), np.ones((7, 7), np.uint8)) > 0


def closer(frame, valid, none, ren) -> tuple[float, float]:
    """(how much closer to the picture the cheeks make our build on the pixels they change, hundreds: negative is
    closer; the share of the difference there that goes)."""
    f, n, r = (cv2.GaussianBlur(a.astype(np.float32), (0, 0), 1.0) for a in (frame, none, ren))
    own = np.abs(r - n).sum(-1) > 8
    own[:300] = False; own[505:] = False; own[:, :60] = False; own[:, 390:] = False
    own &= valid
    if own.sum() < 40:
        return 0.0, 0.0
    a, b = np.minimum(np.abs(f - n).sum(-1), 150)[own].sum(), np.minimum(np.abs(f - r).sum(-1), 150)[own].sum()
    return float(b - a) / 100, float((a - b) / max(a, 1))


def rank(frame, valid, fs: int, mask=None, palette=None, opts=OPTIONS) -> list[tuple]:
    skin = np.asarray(H.skin_of(frame.astype(np.int16)), np.float32)
    ok = valid & _face(frame, valid)
    if mask is not None:
        ok = ok & ~mask
    pic = cv2.GaussianBlur(frame.astype(np.float32), (0, 0), 1.0)
    m_ = int(MID)
    fold = lambda a: np.stack((a[:, :m_][:, ::-1], a[:, m_:2 * m_]), 0)[:, ::D, ::D]  # column 0 is the midline
    P, B, W = fold(pic), fold(np.broadcast_to(skin, pic.shape)), fold(ok.astype(np.float32))
    b0 = np.minimum(np.abs(P - B).sum(-1), CAP) * W
    Y = np.arange(0, frame.shape[0], D, dtype=np.float32)
    X = np.arange(P.shape[2], dtype=np.float32) * D + .5
    u = R * np.arcsin(np.clip(X / R, 0, .995)); u[X > R * .99] = 999
    moved = PS.SKULL * H.HEAD_SHIFT.get(fs, 0)
    pr = priors()
    out = []
    for o in opts:
        T, cache = _cover(o), {}

        def ev(sv, tv, sp, vi):
            key = (sv, tv, sp, vi)
            if key in cache:
                return cache[key]
            s = SS[sv]; sy = s * ST[tv] * HV[vi]
            ut, yt = (u - sp * STEP) / s + 6, YP + (Y - YP - DY[vi] - moved) / sy - 330
            xi, yi = np.nonzero((ut >= 0) & (ut < T.shape[1] - 1))[0], np.nonzero((yt >= 0) & (yt < T.shape[0] - 1))[0]
            got = None
            if len(xi) > 2 and len(yi) > 2:
                mx, my = np.meshgrid(ut[xi].astype(np.float32), yt[yi].astype(np.float32))
                a = cv2.remap(T, mx, my, cv2.INTER_LINEAR)
                sl = (slice(None), slice(yi[0], yi[-1] + 1), slice(xi[0], xi[-1] + 1))
                p, bb, w = P[sl], B[sl], W[sl]
                seen = float((a[None] * w).sum())
                if seen > .7 * float(a.sum()) and seen > 1:
                    d, c, i = p - bb, None, None
                    if o == FRECKLES:
                        c = np.zeros(3)
                    else:
                        k = (np.abs(d).sum(-1) < 300) * w * a[None]
                        den = float((k * a[None]).sum())
                        if den > 1:  # the colour that fits best there, seen through the cover
                            c = (bb * k[..., None]).sum((0, 1, 2)) / max(float(k.sum()), 1e-6) + (d * k[..., None]).sum((0, 1, 2)) / den
                            if palette is not None:
                                i = int(np.abs(palette - c).sum(1).argmin()); c = palette[i]
                            else:
                                c = np.clip(c, 0, 255)
                    if c is not None:
                        comp = bb + a[None, ..., None] * (c - bb)
                        g = float((np.minimum(np.abs(p - comp).sum(-1), CAP) * w).sum() - b0[sl].sum())
                        got = (g + LAM * (pr["size"][sv] + pr["stretch"][tv] + pr["spacing"][sp] + pr["vertical"][vi])
                               + MU * pr["option"][o - 1], g, sv, tv, sp, vi, c, i)
            cache[key] = got
            return got
        res = [e for sv in (0, 2, 3, 4, 5, 6, 7) for tv in (1, 3) for sp in range(7) for vi in range(14) if (e := ev(sv, tv, sp, vi))]
        res.sort(key=lambda t: t[0])
        best = None
        for cur in res[:4]:
            while True:
                q = []
                for i, n in enumerate((8, 7, 7, 14)):
                    for dl in (-1, 1):
                        z = list(cur[2:6]); z[i] += dl
                        if 0 <= z[i] < n:
                            q.append(tuple(z))
                for dl, ds in ((1, -1), (-1, 1), (1, 1), (-1, -1)):  # size and spacing traded
                    z = list(cur[2:6]); z[0] += dl; z[2] += ds
                    if 0 <= z[0] < 8 and 0 <= z[2] < 7:
                        q.append(tuple(z))
                n_ = min((e for e in (ev(*z) for z in q) if e), key=lambda t: t[0], default=None)
                if n_ is None or n_[0] >= cur[0] - .5:
                    break
                cur = n_
            if best is None or cur[0] < best[0]:
                best = cur
        if best:
            out.append((best[0], o, {"size": best[2] - 5, "stretch": best[3] - 3, "spacing": best[4] - 6, "vertical": best[5] - 5},
                        best[6], best[1], best[7]))
    return sorted(out, key=lambda t: t[0])
