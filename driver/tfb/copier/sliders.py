# Generated from driver/calibration/scripts/portsliders.py by tools/sync_copier.py: change that, then sync.
"""Sliders for a chosen face part, read from a picture (prototype, 2026-11-19).

The console part trials compared every candidate at its default sliders. In the uploads almost every part has
moved sliders (of 8 test Miis, 29 of 32 eyes/brows/mouths/noses), so the right option at the wrong size lost to a
wrong one that happened to fill the same area. Here an option's catalogue picture is slid over the picture at
every size and stretch its sliders allow (and, for eyes, every swept rotation): the best fit gives size, stretch
(and rotation) directly, and its place gives vertical and spacing, from the steps measured on the console
(config/part_geometry.yaml, canvas px; the canvas is 1.39 frame px per px, portpaint.LIN_SCALE).

fit(frame, valid, part, option, face_shape) -> ({slider: steps from default}, match score)
"""
from __future__ import annotations

import glob
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

from . import parts as Q
from .hair import HEAD_SHIFT
from . import data as _data

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _data.root()
LIN = 1.39  # frame px per canvas px
SKULL = 1.10  # parts move with the skull: frame px per px of HEAD_SHIFT (portpaint)


@lru_cache(maxsize=1)
def geometry():
    import yaml
    g = yaml.safe_load(open(os.path.join(ROOT, "config", "part_geometry.yaml"), encoding="utf-8"))["sliders"]
    m = yaml.safe_load(open(os.path.join(ROOT, "config", "menu_map.yaml"), encoding="utf-8"))["features"]
    g = {**g, **extras_geometry()}
    return g, m


SC = (1.372, 1.387)  # screen px per canvas px (fitgeom.py)
PAIRED_X = {"eyelashes_upper", "eyelashes_lower", "eyelids", "eye_bags", "makeup", "cheeks", "ears"}


def extras_geometry():
    """The extras' slider steps from geomx.py's sweeps (practice/geom/<part>.json), in part_geometry's form: per
    slider dx, dy per step (canvas px) and the width and height at each value against the default."""
    out = {}
    out.update(_data.extras_geometry())
    return out


def _range(part, sid):
    g, m = geometry()
    s = m[part]["sliders"].get(sid) or {}
    if sid not in g.get(part, {}) or s.get("max") is None:
        return None
    return s["default"], s["max"]


@lru_cache(maxsize=None)
def template(part: str, option: int, rot: int = 0):
    """(maps or None, edges, default centre x, y) for the option's catalogue picture (left eye/brow only)."""
    if rot:
        f = os.path.join(Q.VAR, f"{part}_r{rot}", "%03d.jpg" % option)
    else:
        f = os.path.join(Q.CAT, part, "%03d.jpg" % option)
    if not os.path.exists(f):
        return None
    img = np.asarray(Image.open(f).convert("RGB"))
    d = Q._near_part(np.abs(img.astype(np.int16) - Q._bald()).sum(axis=2) > 50, part)
    if part in Q.LEFT_ONLY:
        d[:, Q.MID:] = False
    ys, xs = np.nonzero(d)
    if len(xs) < 15:
        return None
    pad = 6
    x0, x1, y0, y1 = max(0, xs.min() - pad), xs.max() + pad, max(0, ys.min() - pad), ys.max() + pad
    maps = Q._maps(img, Q._bald()[340, Q.MID])[y0:y1, x0:x1]
    return maps, Q._edges(img)[y0:y1, x0:x1], (x0 + x1) / 2, (y0 + y1) / 2


def skin_of(px):
    """The commonest colour that isn't near-white, very dark or the picture's yellow background (16-step bins).
    portparts._skin_of takes anything with every channel above 200 for white, so pale skin (e.g. 250, 225, 205) was
    passed over for the hair, and the whole face counted as ink (45779, 49556)."""
    q = (px.reshape(-1, 3).astype(int) // 16) * 16 + 8
    vals, counts = np.unique(q, axis=0, return_counts=True)
    for i in np.argsort(-counts):
        v = vals[i]
        white = v.min() > 232 and v.max() - v.min() < 20
        dark = v.max() <= 90
        yellow_bg = v[0] > 230 and v[1] > 170 and v[2] < 40
        if not (white or dark or yellow_bg):
            return v
    return vals[np.argmax(counts)]


def options(part):
    """The part's options with a catalogue picture, none (0) left out."""
    return [int(os.path.basename(f)[:3]) for f in glob.glob(os.path.join(Q.CAT, part, "*.jpg")) if not f.endswith("000.jpg")]


def _areas(frame, valid, part, margin=40, hair=None):
    x0, y0, x1, y1 = Q.SEARCH[part]
    x0, y0, x1, y1 = max(0, x0 - margin), max(0, y0 - margin), x1 + margin, min(560, y1 + margin)
    if part in Q.LEFT_ONLY:
        x1 = min(x1, Q.MID)
    if hair is not None:
        # the hair painted over in skin colour, so a fringe's edge can't pass for a brow
        nx0, ny0, nx1, ny1 = Q.SEARCH["nose"]
        nb, nv = frame[ny0:ny1, nx0:nx1], valid[ny0:ny1, nx0:nx1]
        frame = frame.copy()
        frame[hair] = skin_of(nb[nv] if nv.any() else nb)
    e_all = Q._edges(frame) * valid
    # the skin from the nose's area (mostly cheek): over the eyes' grown box the hair can be the commonest colour,
    # and then the whole face counted as ink (65056, blonde)
    nx0, ny0, nx1, ny1 = Q.SEARCH["nose"]
    nb, nv = frame[ny0:ny1, nx0:nx1], valid[ny0:ny1, nx0:nx1]
    skin = skin_of(nb[nv] if nv.any() else nb)
    out = []
    sides = [(x0, x1, False)] + ([(2 * Q.MID - x1, 2 * Q.MID - x0, True)] if part in Q.LEFT_ONLY else [])
    for a, b, flip in sides:
        box = frame[y0:y1, a:b]
        m = Q._maps(box, skin)
        e = e_all[y0:y1, a:b]
        if flip:
            m = None if m is None else m[:, ::-1].copy()
            e = e[:, ::-1].copy()
        out.append((m, e, x0 if flip else a, y0))  # the mirrored side, flipped, is in the left side's coordinates
    return out


MODE = os.environ.get("PS_MODE", "ncc")  # dice (overlap) was worse on 120 uploads; "both" about equal
PAD = int(os.environ.get("PS_PAD", "8"))
PRIOR = float(os.environ.get("PS_PRIOR", "0.06"))
# mouths mostly have moved sizes (16% at the default size and stretch): there the pull cost Shrek's mouth (3 up, 3
# flatter) the trial; on 120 uploads mouth stretch was exact 29% with no pull against 16% with it
PRIORS = {"mouth": {"size": float(os.environ.get("PS_MOUTH_SIZE", "0.02")), "stretch": float(os.environ.get("PS_MOUTH_STRETCH", "0"))}}  # 120 uploads: eye rotation exact 41% -> 79%, size 43 -> 54%, stretch 30 -> 50%


def _dice(m, t):
    """Overlap of the option's white and ink maps with the picture's, over the option's box grown by PAD: what the
    option draws and the picture hasn't, and what the picture has around it that the option doesn't cover, both
    count against it (normalised correlation let small options fit inside anything)."""
    tp = cv2.copyMakeBorder(t, PAD, PAD, PAD, PAD, cv2.BORDER_CONSTANT, value=0)
    num = cv2.matchTemplate(m, tp, cv2.TM_CCORR)
    tt = float((tp ** 2).sum())
    k = (tp.shape[1], tp.shape[0])
    pp = cv2.boxFilter((m ** 2).sum(axis=2), -1, k, normalize=False, anchor=(0, 0))
    pp = pp[: num.shape[0], : num.shape[1]]
    return 2 * num / (tt + pp + 1e-6)


def fit(frame, valid, part, option, face_shape=1, rots=None, bg=None):
    g, _ = geometry()
    if part not in Q.SEARCH:  # an extra: its area over all its options (portextras), left side for pairs
        from . import extras as E
        Q.SEARCH[part] = tuple(int(v) for v in E.box(part))
        if part in PAIRED_X:
            Q.LEFT_ONLY.add(part)
    size = _range(part, "size")
    stretch = _range(part, "stretch")
    sizes = range(size[1] + 1) if size else [None]
    stretches = range(stretch[1] + 1) if stretch else [None]
    if rots is None:
        rots = [0] + ([r for r in (-3, -2, -1, 1, 2, 3) if os.path.isdir(os.path.join(Q.VAR, f"{part}_r{r}"))]
                      if part == "eyes" else [])
    hair = None
    if part == "eyebrows" and bg is not None and os.environ.get("PS_BROW_HAIR", "1") == "1":
        from . import hair as H
        hair = H.hair_colour_mask(frame, valid, np.asarray(bg, float))
    if part == "eyebrows" and os.environ.get("PS_BROW_EYES", "1") == "1":
        # and the eyes: their top outline and lashes passed for a brow (heights 4 steps low). Brows have no white,
        # eyes do: everything near the eyes' whites is painted over too
        a = frame.astype(np.int16)
        white = (a.min(axis=2) > 215) & (a.max(axis=2) - a.min(axis=2) < 25) & valid
        white[:250] = False; white[460:] = False
        white = cv2.morphologyEx(white.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        near = cv2.dilate(white, np.ones((int(os.environ.get("PS_EYE_GROW", "25")),) * 2, np.uint8)).astype(bool)
        hair = near if hair is None else (hair | near)
    areas = _areas(frame, valid, part, hair=hair)
    best = None
    for rot in rots:
        t = template(part, option, rot)
        if t is None:
            continue
        tm, te, cx0, cy0 = t
        for sv in sizes:
            for st in stretches:
                fw = g[part]["size"]["w"][sv] if sv is not None else 1.0
                fh = g[part]["size"]["h"][sv] if sv is not None else 1.0
                if st is not None:
                    fh *= g[part]["stretch"]["h"][st]
                w, h = max(4, int(round(te.shape[1] * fw))), max(4, int(round(te.shape[0] * fh)))
                total, locs = 0.0, []
                for m, e, ax, ay in areas:
                    if w + 2 * PAD >= e.shape[1] or h + 2 * PAD >= e.shape[0]:
                        total = -9; break
                    if MODE in ("dice", "both"):
                        r = _dice(m, cv2.resize(tm, (w, h)))
                        off = PAD
                        if MODE == "both":
                            n = cv2.matchTemplate(e, cv2.resize(te, (w, h)), cv2.TM_CCOEFF_NORMED)
                            n = n + cv2.matchTemplate(m, cv2.resize(tm, (w, h)), cv2.TM_CCOEFF_NORMED)
                            # the NCC map is indexed by the unpadded box: align it with the padded one
                            n = n[PAD: PAD + r.shape[0], PAD: PAD + r.shape[1]]
                            r = r[: n.shape[0], : n.shape[1]] + 0.5 * n
                    else:
                        r = cv2.matchTemplate(e, cv2.resize(te, (w, h)), cv2.TM_CCOEFF_NORMED)
                        if part in Q.INK:
                            r = r + cv2.matchTemplate(m, cv2.resize(tm, (w, h)), cv2.TM_CCOEFF_NORMED)
                        off = 0
                    r = np.nan_to_num(r, nan=-9)
                    _, v, _, loc = cv2.minMaxLoc(r)
                    total += v
                    locs.append((ax + loc[0] + off + w / 2, ay + loc[1] + off + h / 2))
                total /= len(areas)
                # a little against each step from the default (most uploads leave stretch and rotation alone)
                pr = PRIORS.get(part, {})
                total -= (pr.get("size", PRIOR) * (abs(sv - size[0]) if size else 0)
                          + pr.get("stretch", PRIOR) * (abs(st - stretch[0]) if stretch else 0) + PRIOR * abs(rot))
                if best is None or total > best[0]:
                    best = (total, rot, sv, st, locs)
    if best is None:
        return None, None
    score, rot, sv, st, locs = best
    tm, te, cx0, cy0 = template(part, option, rot)
    cx = float(np.mean([x for x, _ in locs]))
    cy = float(np.mean([y for _, y in locs]))
    out = {}
    dx_canvas = (cx - cx0) / LIN
    dy_canvas = (cy - cy0 - SKULL * HEAD_SHIFT.get(face_shape, 0)) / LIN
    if size:
        out["size"] = sv - size[0]
        dx_canvas -= g[part]["size"]["dx"] * out["size"]
        dy_canvas -= g[part]["size"]["dy"] * out["size"]
    if stretch:
        out["stretch"] = st - stretch[0]
    if rot:
        out["rotation"] = rot
    vr = _range(part, "vertical")
    if vr and abs(g[part]["vertical"]["dy"]) > 0.5:
        out["vertical"] = int(np.clip(round(dy_canvas / g[part]["vertical"]["dy"]), -vr[0], vr[1] - vr[0]))
        if part == "mouth" and out["vertical"] <= -4:
            # a mouth fitted 4 or more steps down has locked onto the chin's outline (2026-11-23): 1 of 344 files has
            # a mouth that low, and of 21 such fits on the benchmark none was; their files' mouths sit around 0.
            # Left at the default height: exact 88 -> 94 of 187, within a step 142 -> 153. On 83398 a mouth at -5
            # drew a black line along his chin and won by 0.2
            out["vertical"] = 0
    sr = _range(part, "spacing")
    if sr and abs(g[part]["spacing"]["dx"]) > 0.5:  # a centred extra's spacing doesn't move its centre
        out["spacing"] = int(np.clip(round(dx_canvas / g[part]["spacing"]["dx"]), -sr[0], sr[1] - sr[0]))
    return {k: int(v) for k, v in out.items() if v}, round(float(score), 3)
