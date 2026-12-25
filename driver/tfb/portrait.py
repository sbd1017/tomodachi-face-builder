"""Colours from the Mii shown beside the Features panel.

A full screenshot of the Features screen shows the finished Mii to the left of the panel. The game
draws its lit areas in the palette's own colours (within a few units), so skin and hair colours can be
read straight off it. Where face paint covers the face or hair, what shows is the paint, so that is
what's read: the copy then looks like the picture even though the file's colour differs.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache

import cv2
import numpy as np

from . import config as cfg
from .icons import _align

# The portrait in panel-normalised coordinates (the panel is 0..805 x 0..617): a 450x710 strip
# left of it, the whole height of the screen.
X0, Y0, W, H = -450, -70, 450, 710
SKIN_BOX = (175, 440, 265, 525)   # x0, y0, x1, y1 in the strip: cheeks, nose, mouth and chin
HAIR_BOX = (100, 150, 340, 330)   # the top of the head and the sides of the face
BACKGROUND = np.array([255, 196, 0.0])
NEAR = 14            # a pixel this close to a rendered palette colour votes for it
PRESET_LEAN = 1.3    # skin presets win near-ties: most Miis use them
BLACK_SHARE = 0.35   # dark hair this mostly near-black is black (90), not near-black 80
# Rendered = a * palette + b per channel, fitted on 132 portraits whose file is known.
FIT = ((0.9947, 3.90), (1.0137, 3.10), (1.0055, 4.51))
BLACK = 90           # grid index of #000000


@lru_cache(maxsize=1)
def _palette() -> tuple[dict[int, np.ndarray], dict[int, np.ndarray]]:
    pal = cfg.load_yaml(cfg.PALETTE)["palettes"]

    def rgb(h: str) -> np.ndarray:
        return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)

    grid = {e["index"]: rgb(e["hex"]) for e in pal["grid"]["entries"]}
    skin = {e["index"]: rgb(e["hex"]) for e in pal["skin"]["entries"]}
    return grid, skin


def _render(c: np.ndarray) -> np.ndarray:
    return np.clip([a * c[i] + b for i, (a, b) in enumerate(FIT)], 0, 255)


def cut(a: np.ndarray) -> np.ndarray | None:
    """The Mii strip from a Features screenshot (RGB array), or None if the picture doesn't show it."""
    m = _align(a)
    if m is None:
        return None
    m = m.copy()
    m[0, 2] -= X0
    m[1, 2] -= Y0
    strip = cv2.warpAffine(a, m, (W, H), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    v = strip.astype(int)
    out = v.sum(axis=2) == 0
    # A crop may cut off the top or side of the strip; what matters is that the boxes read are in the picture.
    if any(out[y0:y1, x0:x1].mean() > 0.5 for x0, y0, x1, y1 in (SKIN_BOX, HAIR_BOX)):
        return None
    yellow = np.linalg.norm(v - BACKGROUND, axis=2) < 60
    if (~out & ~yellow).sum() <= 0.12 * (~out).sum():  # no Mii there, only the yellow background
        return None
    return strip


def _votes(px: np.ndarray, cands: dict[int, np.ndarray]) -> Counter:
    ids = list(cands)
    rendered = np.array([_render(cands[i]) for i in ids])
    d = np.linalg.norm(px[:, None, :] - rendered[None], axis=2)
    j = d.argmin(axis=1)
    ok = d[np.arange(len(px)), j] < NEAR
    ok &= np.linalg.norm(px - BACKGROUND, axis=1) >= 40
    return Counter(ids[x] for x in j[ok])


def _box(strip: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return strip[y0:y1, x0:x1].reshape(-1, 3).astype(float)


def read(strip: np.ndarray) -> dict:
    """{"skin": palette_index or None, "hair": palette_index or None} read from a portrait strip.
    Skin may be a preset (100+) or a grid colour; hair is a grid colour."""
    grid, skin = _palette()
    px = _box(strip, HAIR_BOX)
    px = px[np.linalg.norm(px - BACKGROUND, axis=1) >= 40]
    dark = px[px.max(axis=1) < 110]
    if len(dark) > 0.25 * len(px) and (dark.max(axis=1) < 20).mean() > BLACK_SHARE:
        hair = BLACK
    else:
        hv = _votes(px[px.max(axis=1) >= 20], grid)  # near-black is outline, unless the hair is black
        hair = hv.most_common(1)[0][0] if hv else None
    # The face box also holds outlines, and a black beard or moustache: black skin is too rare to
    # let them outvote it.
    sv = _votes(_box(strip, SKIN_BOX), {i: c for i, c in {**grid, **skin}.items() if i != BLACK})
    s = max(sv, key=lambda i: sv[i] * (PRESET_LEAN if i >= 100 else 1)) if sv else None
    return {"skin": s, "hair": hair}


# The main eye icon on the normalised panel: its iris is drawn in the Mii's eye colour.
EYE_ICON = (95, 360, 175, 430)
PATTERN = (10, 12)   # grid colours the panel's faint background pattern passes for
EYE_MIN = 40         # coloured pixels needed to call an iris colour
DARK_BROWN = 80      # grid #2e2526: an iris dark enough to pass for black at a glance


def _off_outline(px: np.ndarray) -> np.ndarray:
    """Distance from the black-to-cream line: an icon's anti-aliased outline pixels sit on it."""
    from .icons import CREAM

    u = CREAM.astype(float) / np.linalg.norm(CREAM)
    t = px @ u
    return np.linalg.norm(px - t[:, None] * u[None], axis=1)


def eye_colour(panel: np.ndarray) -> int | None:
    """The eye colour (grid index) from a normalised panel, or None when the slot says None or holds
    no icon. White irises read as black: the icon can't tell them from the eye's white (19 of 315)."""
    from .icons import CREAM, Reader

    x0, y0, x1, y1 = EYE_ICON
    region = panel[y0:y1, x0:x1]
    if Reader.says_none(region):
        return None
    px = region.reshape(-1, 3).astype(float)
    px = px[np.abs(px - CREAM).sum(axis=1) > 70]
    if len(px) < 30:
        return None
    grid, _ = _palette()
    ids = list(grid)
    col = px[_off_outline(px) > 30]
    if len(col) >= 20:
        d = np.linalg.norm(col[:, None] - np.array([grid[i] for i in ids])[None], axis=2)
        v = Counter(ids[j] for j, ok in zip(d.argmin(axis=1), d.min(axis=1) < 35) if ok and ids[j] not in PATTERN)
        if v and v.most_common(1)[0][1] >= EYE_MIN:
            return v.most_common(1)[0][0]
    dark = px[px.max(axis=1) < 90]
    return DARK_BROWN if len(dark) and (np.linalg.norm(dark - grid[DARK_BROWN], axis=1) < 20).mean() > 0.25 else BLACK


def colours(image) -> dict[str, int]:
    """Colours a Features screenshot shows: {"skin", "hair"} from the Mii beside the panel when the
    picture includes it, and {"eyes"} from the panel. Palette indexes; features it can't see are left out."""
    from .icons import normalised_panel

    a = np.asarray(image.convert("RGB"))
    out: dict[str, int] = {}
    strip = cut(a)
    if strip is not None:
        out.update({k: v for k, v in read(strip).items() if v is not None})
    panel = normalised_panel(a)
    if panel is not None:
        e = eye_colour(panel)
        if e is not None:
            out["eyes"] = e
    return out
