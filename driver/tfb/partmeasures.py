"""Turn the catalogue's pictures of each hair set into measurements the web app can match a photo
against, written to config/part_measures.json.

The pictures are screenshots of the game, so they stay out of the repo. What goes in is numbers only:
for each hair set, how far the hair starts and ends along rays from the middle of the Mii's head.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from . import config as cfg
from .catalogue import CATALOGUE, PREVIEW

OUTPUT = cfg.CONFIG / "part_measures.json"

# The catalogue picture's frame (the creator's preview, cropped to catalogue.PREVIEW). Face shape 1,
# which the catalogue uses: width from docs/creator-layout.md, eye line and chin in screen px.
FRAME = {
    "width": PREVIEW[2] - PREVIEW[0],
    "height": PREVIEW[3] - PREVIEW[1],
    "centre_x": 214,
    "centre_y": 340,
    "eye_y": 348,
    "chin_y": 498,
    "half_width": 118,
}
ANGLES = 48
MAX_RADIUS = 340
STEP = 4

# Hair a photo's outline can't tell apart from something else, so it's only offered when asked for.
SPECIAL = {"pigtails", "braids", "bun", "buns", "topknot", "rolls", "ringlets", "updo", "novelty", "tuft", "ponytail", "side-ponytail", "wild", "mushroom", "spiral"}
CURLY = {"curly", "afro", "ringlets", "curl"}
# Big or boxy looks that match plenty of other hair's outlines, so the outline alone isn't enough.
BOLD = CURLY | {"spiky", "flat-top"}
# Fringes and backs that make a tidy pair for long hair. The rest are for choosing by eye.
NOT_PLAIN = BOLD | {"jagged", "zigzag-fringe", "messy", "ragged", "notched", "blocky", "volume", "lock", "curl", "scalloped", "ripple", "headband", "wispy", "band"}


def hair_mask(path: Path, bald: np.ndarray, threshold: int = 40) -> np.ndarray:
    """Pixels that differ from the same Mii with no hair."""
    picture = np.asarray(Image.open(path).convert("RGB"), dtype=int)
    mask = np.abs(picture - bald).sum(axis=2) > threshold
    mask[:60, 360:] = False  # the L button's prompt in the corner
    mask[:12, :] = False  # now and then a bar along the top of the screen
    return mask


def rays(mask: np.ndarray, angles: int = ANGLES) -> tuple[list[int], list[int]]:
    """Where hair starts and ends along each ray, clockwise from straight up. 0, 0 = no hair there."""
    height, width = mask.shape
    radii = np.arange(4, MAX_RADIUS, STEP)
    inner, outer = [], []
    for i in range(angles):
        theta = 2 * np.pi * i / angles
        xs = (FRAME["centre_x"] + radii * np.sin(theta)).astype(int)
        ys = (FRAME["centre_y"] - radii * np.cos(theta)).astype(int)
        inside = (xs >= 0) & (ys >= 0) & (xs < width) & (ys < height)
        hits = np.zeros(radii.shape, dtype=bool)
        hits[inside] = mask[ys[inside], xs[inside]]
        where = np.flatnonzero(hits)
        inner.append(int(radii[where[0]]) if len(where) else 0)
        outer.append(int(radii[where[-1]]) + STEP if len(where) else 0)
    return inner, outer


def build(catalogue: Path = CATALOGUE) -> dict:
    labels = cfg.load_yaml(cfg.CONFIG / "part_labels.yaml")["hair"]
    bald = np.asarray(Image.open(catalogue / "hair" / "000.jpg").convert("RGB"), dtype=int)
    hair = {}
    for path in sorted((catalogue / "hair").glob("*.jpg")):
        index = int(path.stem)
        inner, outer = rays(hair_mask(path, bald))
        tags = set(labels[index].get("tags") or [])
        special = bool(tags & SPECIAL) or {"bowl", "volume"} <= tags
        hair[str(index)] = {"inner": inner, "outer": outer, "special": special, "curly": bool(tags & CURLY), "bold": bool(tags & BOLD)}
    data = {"frame": FRAME, "angles": ANGLES, "max_radius": MAX_RADIUS, "step": STEP, "hair": hair}
    front = catalogue / "front"
    if (front / "bald.jpg").exists():
        data["fringe"] = pieces(front, "hair_fringe")
        data["back"] = pieces(front, "hair_back")
    return data


def pieces(front: Path, part: str) -> dict:
    """Fringes or backs, photographed facing forwards. Back pictures sit on the plainest fringe, and fringe
    pictures on the plainest back, so laying a fringe and a back together only slightly overstates them."""
    labels = cfg.load_yaml(cfg.CONFIG / "part_labels.yaml")[part]
    bald = np.asarray(Image.open(front / "bald.jpg").convert("RGB"), dtype=int)
    out = {}
    for path in sorted((front / part).glob("*.jpg")):
        index = int(path.stem)
        inner, outer = rays(hair_mask(path, bald))
        tags = set(labels[index].get("tags") or [])
        out[str(index)] = {"inner": inner, "outer": outer, "plain": not (tags & SPECIAL or tags & NOT_PLAIN)}
        if part == "hair_fringe":
            # Reaches down the sides without covering half the face, so it goes with a long back on an open forehead.
            out[str(index)]["long"] = bool(tags & {"long", "medium"}) and "asymmetric" not in tags
    return out


def write(catalogue: Path = CATALOGUE, output: Path = OUTPUT) -> int:
    data = build(catalogue)
    output.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(data["hair"])
