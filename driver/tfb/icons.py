"""Read the game's "Features that ... uses" screen, which people upload when they share a Mii.

Each part's icon on it is the same drawing as in the creator's grid, so a picture of the grid's icons
tells which option it is. Those pictures are the game's art, so they stay on the user's machine:
`tfb icons` takes them from their own console, and config has none.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from PIL import Image

from . import config as cfg
from .planner import grid_pos, grid_rows, plan
from .runner import Runner
from .sysbot import SysBot
from .vision import Vision

ICONS = cfg.CALIBRATION / "icons"
PW, PH = 805, 617  # the panel on a 1280x720 screen
SLOTS = {"face": (0.175, 0.10), "hair": (0.175, 0.275), "brows": (0.175, 0.448), "eyes": (0.175, 0.641), "nose": (0.175, 0.876),
         "mouth": (0.668, 0.10), "ears": (0.668, 0.275), "glasses": (0.668, 0.44), "extras": (0.668, 0.641)}
MAIN = {"face_shape": "face", "eyebrows": "brows", "nose": "nose", "mouth": "mouth", "ears": "ears", "glasses": "glasses"}
EYE_BLOCK = ("eyelashes_upper", "eyelashes_lower", "eyelids", "eye_bags", "eye_highlights")
EXTRAS = ("face_features", "face_features_lower", "facial_hair", "facial_hair_b", "facial_hair_c", "mole", "makeup", "cheeks")
SCALES = (0.95, 1.0, 1.05, 1.1, 1.15, 1.2)
# Eye details and extras: over 370 known uploads, 0.80 / 0.89 left 1 / 7 parts added that the Mii hasn't (10 / 13 at
# 0.75 / 0.88), for one eye detail lost; above these, right reads start going too.
SURE = {"eye_block": 0.80, "extras": 0.89,
        # Glasses read right scored 0.91 or more on 23 known uploads; None slots the word-colour check missed (grey
        # "None", or a panel laid out a little differently) scored 0.81 at most, on 14. Below this it's None.
        "glasses": 0.86}
# Long mouths and ears run past the right of their slot's usual window; a wider one reads more of them right
# (known uploads: mouths 323 -> 331 of 344, ears 217 -> 224 of 230; the other slots don't change).
WIDE, WIDE_LEFT, WIDE_RIGHT = ("mouth", "ears"), 110, 170
NONE_UNLESS = {"glasses": 0.85}  # a slot that looks like None, but matches a part this well, is that part
DONE = ".done"  # in a part's folder once every icon of it is pictured, the orange tile put right too
PANEL_DIR = "panel"  # <icons>/panel/<feature>/NNN.png: the same parts pictured off the Features panel
CREAM = np.array([255, 243, 208])


def grid_parts(menu_map: dict) -> dict[str, int]:
    """The parts whose icons are pictured, with how many options each has."""
    return {f: int(m["options"]["count"]) for f, m in menu_map["features"].items()
            if (m.get("options") or {}).get("count") and f != "hair_sub_colour"}


def part_done(folder: Path, n: int) -> bool:
    """Every icon of a part pictured: marked so at the end of its run, or (from before the mark) all there."""
    return (folder / DONE).exists() or all((folder / f"{o:03d}.png").exists() for o in range(n))


def ready(menu_map: dict, root: Path = ICONS) -> bool:
    """Picture the parts has finished: every part's icons, and the face shapes off the Features panel."""
    shapes = int(menu_map["features"]["face_shape"]["options"]["count"])
    return (all(part_done(root / f, n) for f, n in grid_parts(menu_map).items())
            and all((root / PANEL_DIR / "face_shape" / f"{k:03d}.png").exists() for k in range(shapes)))


def capture(bot: SysBot, menu_map: dict, *, root: Path = ICONS, out: Callable[[str], None] = print) -> int:
    """Picture every option's icon from the open creator. It moves the cursor, and chooses only the neighbours of the parts a new Mii starts with, to picture those unselected.
    Eyes get chosen once, because their sub-tabs don't exist while the eyes are None."""
    vision = Vision(menu_map["screen"])
    grid = menu_map["screen"]["grid"]

    def run(steps) -> str:
        return Runner(bot, steps, menu_map, run_dir=root / "run", ask=lambda p: "a", out=lambda s: None,
                      done_shots=False).run().status

    def go(feature: str, option: int) -> str:
        keep = []
        for s in plan({"features": {feature: {"option": option}}}, menu_map, only=[feature]):
            if s.kind == "click" and s.button == "A":
                break
            keep.append(s)
        return run(keep)

    run(plan({"features": {"eyes": {"option": 21}}}, menu_map, only=["eyes"]))
    total = 0
    features = [f for f, m in menu_map["features"].items() if (m.get("options") or {}).get("count") and f != "hair_sub_colour"]
    for feature in features:
        fm = menu_map["features"][feature]
        opts = fm["options"]
        n, tabbed, rows = opts["count"], bool(fm.get("tab")), grid_rows(opts["count"], opts)
        y0 = grid["rows_y"]["tabbed" if tabbed else "untabbed"]
        folder = root / feature
        if part_done(folder, n):  # pictured in full on an earlier run: carry on from the next part
            out(f"{feature}: done already")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        pos = {grid_pos(o, opts): o for o in range(n)}
        got: set[int] = set()
        row = 0
        while len(got) < n and row < rows:
            in_row = sum(1 for k in pos if k[0] == row)
            for col in (0, in_row - 1):
                if go(feature, pos[(row, col)]) != "completed":
                    continue
                time.sleep(0.5)
                img = bot.screenshot().convert("RGB")
                top = vision.scroll_offset(img, rows, tabbed) if rows > grid["visible_rows"] else 0
                if top is None:
                    continue
                for vis in range(grid["visible_rows"]):
                    for c in range(5):
                        opt = pos.get((top + vis, c))
                        # The cursor's cell is only used when nothing else can show it.
                        if opt is None or opt in got or ((top + vis, c) == (row, col) and in_row > 1):
                            continue
                        x, y = grid["cols_x"][c], y0 + grid["row_pitch"] * vis
                        img.crop((int(x - 48), int(y - 48), int(x + 48), int(y + 48))).save(folder / f"{opt:03d}.png")
                        got.add(opt)
                bot.click("Y")
                bot.pause(0.3)
            missing = [o for o in range(n) if o not in got]
            if not missing:
                break
            next_row = grid_pos(missing[0], opts)[0]
            row = next_row if next_row != row else row + 1
        # The part a new Mii starts with sits on an orange tile, which loses its fill. Choose its
        # neighbour in the same row, then picture it again unselected.
        for opt in sorted(got):
            tile = np.asarray(Image.open(folder / f"{opt:03d}.png").convert("RGB"))
            if ((tile[..., 0] > 230) & (tile[..., 2] < 90)).sum() <= 2000:
                continue
            r, c = grid_pos(opt, opts)
            alt = next((o for o in (opt + 1, opt - 1) if 0 <= o < n and grid_pos(o, opts)[0] == r), None)
            if alt is None or run(plan({"features": {feature: {"option": alt}}}, menu_map, only=[feature])) != "completed":
                continue
            time.sleep(0.5)
            img = bot.screenshot().convert("RGB")
            top = vision.scroll_offset(img, rows, tabbed) if rows > grid["visible_rows"] else 0
            if top is not None and 0 <= r - top < grid["visible_rows"]:
                x, y = grid["cols_x"][c], y0 + grid["row_pitch"] * (r - top)
                img.crop((int(x - 48), int(y - 48), int(x + 48), int(y + 48))).save(folder / f"{opt:03d}.png")
        out(f"{feature}: {len(got)} of {n}")
        total += len(got)
        if len(got) == n:
            (folder / DONE).touch()
    return total


# Where the panel's four dashed lines sit in the normalised picture, and how far they run.
LINE_Y = (109, 218, 322, 468)
LINE_X = (2, 805)


def _dashed_lines(a: np.ndarray) -> list[tuple[int, int, int]]:
    """Rows that turn gold and back many times: (y, first x, last x) of each dashed line."""
    v = a.astype(int)
    m = (v[..., 0] > 215) & (v[..., 1] > 165) & (v[..., 1] < 228) & (v[..., 2] > 70) & (v[..., 2] < 175) & (v[..., 0] - v[..., 2] > 60)
    changes = np.abs(np.diff(m.astype(int), axis=1)).sum(axis=1)
    rows = np.where(changes >= max(14, changes.max() * 0.5))[0]
    groups: list[list[int]] = []
    for r in rows:
        if groups and r - groups[-1][-1] <= 3:
            groups[-1].append(int(r))
        else:
            groups.append([int(r)])
    out = []
    for g in groups:
        xs = np.where(m[g[0]:g[-1] + 1].any(axis=0))[0]
        out.append((int(np.mean(g)), int(xs.min()), int(xs.max())))
    return out


GAP_X = 402  # the middle of the gap between the panel's two columns of dashed lines (median of 271 uploads)
ISO = 1.0  # width scale over height scale for a panel that wasn't stretched, as on a 1280x720 screenshot


def _column_gap(a: np.ndarray, lines: list[tuple[int, int, int]], sx: float) -> float | None:
    """Where the gap between the two columns of dashed lines is, in picture pixels: the gap of the right width
    that most of the lines share."""
    v = a.astype(int)
    found = []
    for y, _, _ in lines:
        band = v[max(y - 1, 0):y + 2]
        g = ((band[..., 0] > 215) & (band[..., 1] > 165) & (band[..., 1] < 228) & (band[..., 2] > 70)
             & (band[..., 2] < 175) & (band[..., 0] - band[..., 2] > 60)).any(axis=0)
        xs = np.where(g)[0]
        d = np.diff(xs) * sx
        found.append([(xs[i] + xs[i + 1]) / 2 for i in range(len(d)) if 30 <= d[i] <= 90])
    best, votes = None, 1
    for c in {c for f in found for c in f}:
        n = sum(any(abs(c - o) <= 6 / sx for o in f) for f in found)
        if n > votes or (n == votes and best is not None and c < best):
            best, votes = c, n
    if best is None or votes < 3:
        return None
    return float(np.median([o for f in found for o in f if abs(best - o) <= 6 / sx]))


def _align(a: np.ndarray) -> np.ndarray | None:
    """A matrix taking the picture to the normalised panel, from its dashed lines, or None if four
    lines with the right spacing aren't there. People crop and stretch these pictures, and put the
    Mii beside the panel, so the lines say more than the panel's outline does."""
    from itertools import combinations

    found = _dashed_lines(a)
    gaps = [(LINE_Y[i + 1] - LINE_Y[i]) / (LINE_Y[3] - LINE_Y[0]) for i in range(3)]
    best, err = None, 0.035
    for four in combinations(found, 4):
        span = four[3][0] - four[0][0]
        if span < 100:
            continue
        e = max(abs((four[i + 1][0] - four[i][0]) / span - gaps[i]) for i in range(3))
        if e < err:
            best, err = four, e
    if best is None:
        return None
    span = best[3][0] - best[0][0]
    sy = (LINE_Y[3] - LINE_Y[0]) / span
    edge = max(3, int(0.025 * a.shape[1]))  # crops often leave a few pixels of margin
    if any(l[1] <= edge or l[2] >= a.shape[1] - 1 - edge for l in best):
        # A line runs off the picture, so its end isn't the panel's: a crop cut the panel. Place it by the gap
        # between its two columns of lines instead, which no crop moves.
        gx = _column_gap(a, best, ISO * sy)
        if gx is not None:
            sx = ISO * sy
            return np.array([[sx, 0, GAP_X - gx * sx], [0, sy, LINE_Y[0] - best[0][0] * sy]], dtype=np.float64)
    ends = sorted(l[2] for l in best)
    x1 = ends[1]  # a stray bit of background can reach further out on one line
    width_iso = span * (LINE_X[1] - LINE_X[0]) / (LINE_Y[3] - LINE_Y[0])
    starts = [l[1] for l in best if 0.8 * width_iso <= x1 - l[1] <= 1.05 * width_iso]
    x0 = max(starts) if starts else x1 - width_iso
    sx = (LINE_X[1] - LINE_X[0]) / (x1 - x0)
    return np.array([[sx, 0, LINE_X[0] - x0 * sx], [0, sy, LINE_Y[0] - best[0][0] * sy]], dtype=np.float64)


def _panel(a: np.ndarray) -> tuple[int, int, int, int] | None:
    """The pale panel: the largest low-saturation bright area. Works on screenshots, cropped ones and
    photos of the telly, where the yellow around it stays far more saturated."""
    small = cv2.resize(a, (a.shape[1] // 2, a.shape[0] // 2), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    pale = ((hsv[..., 1] < 95) & (hsv[..., 2] > 120)).astype(np.uint8)
    pale = cv2.morphologyEx(pale, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(pale)
    if n < 2:
        return None
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h, area = stats[best]
    # Trim columns and rows the panel only just reaches, such as a stray pale background patch.
    if area < 0.2 * small.shape[0] * small.shape[1] or not 0.95 <= w / h <= 1.6:
        return None
    return int(x * 2), int(y * 2), int((x + w) * 2), int((y + h) * 2)


def _tile(path: Path) -> np.ndarray:
    a = np.asarray(Image.open(path).convert("RGB"))[4:92, 4:92].copy()
    orange = (a[..., 0] > 230) & (a[..., 2] < 90)  # the chosen option's tile
    if orange.sum() > 2000:
        a[a.sum(axis=2) > 330] = CREAM  # its edges fade through paler oranges: keep only what's dark
    return a


def _icon_count(region: np.ndarray) -> int:
    """Separate dark shapes of a fair size: one per hair icon in the hair row."""
    dark = (region.astype(int).sum(axis=2) < 200).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(cv2.dilate(dark, np.ones((3, 3), np.uint8)))
    return sum(1 for st in stats[1:] if st[cv2.CC_STAT_AREA] > 150)


def _crop_ink(a: np.ndarray) -> np.ndarray | None:
    """Tight around the icon: the largest shapes in the tile, without the background's faint pattern
    or a bit of the hand cursor at its edge."""
    ink = (np.abs(a.astype(int) - CREAM).sum(axis=2) > 70).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(cv2.dilate(ink, np.ones((5, 5), np.uint8)))
    if n < 2:
        return None
    h, w = ink.shape
    keep = np.zeros_like(ink, dtype=bool)
    for i in range(1, n):
        x, y, cw, ch, area = stats[i]
        if area < 12 or (area < 400 and (x == 0 or y == 0 or x + cw == w or y + ch == h)):
            continue
        keep |= labels == i
    ys, xs = np.where(keep & (ink > 0))
    if len(ys) < 4:
        return None
    return a[max(ys.min() - 2, 0):ys.max() + 3, max(xs.min() - 2, 0):xs.max() + 3]


def _load_refs(root: Path) -> dict[str, dict[int, np.ndarray]]:
    out: dict[str, dict[int, np.ndarray]] = {}
    if not root.is_dir():
        return out
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and p.name != PANEL_DIR):
        refs = {}
        for path in sorted(folder.glob("*.png")):
            t = _crop_ink(_tile(path))
            if t is not None:
                refs[int(path.stem)] = t
        if refs:
            out[folder.name] = refs
    return out


def normalised_panel(a: np.ndarray) -> np.ndarray | None:
    """The Features panel, PW x PH, from a picture of it (found by its dashed lines, else its outline)."""
    matrix = _align(a)
    if matrix is not None:
        return cv2.warpAffine(a, matrix, (PW, PH), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
    box = _panel(a)
    if box is None:
        return None
    x0, y0, x1, y1 = box
    return cv2.resize(a[y0:y1, x0:x1], (PW, PH), interpolation=cv2.INTER_AREA)


def panel_icon(p: np.ndarray, slot_name: str) -> np.ndarray | None:
    """A 96x96 icon picture (as the creator's are saved) of one slot's part on a normalised panel."""
    u, v = SLOTS[slot_name]
    x, y = int(u * PW), int(v * PH)
    reg = p[y - 50:y + 46, x - 52:x + 110]  # right of the slot's label, above the dashed line
    ys, xs = np.nonzero(np.abs(reg.astype(int) - CREAM).sum(axis=2) > 70)
    if len(xs) < 10:
        return None
    cx, cy = int(np.median(xs)), int(np.median(ys))
    out = np.full((96, 96, 3), CREAM, np.uint8)
    piece = reg[max(cy - 44, 0):cy + 44, max(cx - 44, 0):cx + 44]
    out[4:4 + piece.shape[0], 4:4 + piece.shape[1]] = piece
    return out


PAINT_SLOT = (0.668, 0.876)  # the face paint's slot: right column, bottom row


def paint_ink(p: np.ndarray) -> float:
    """How much of the face paint slot on a normalised panel isn't the panel's own colour."""
    x, y = int(PAINT_SLOT[0] * PW), int(PAINT_SLOT[1] * PH)
    reg = p[max(y - 62, 0):y + 62, max(x - 90, 0):x + 90].astype(int)
    return float((np.abs(reg - np.median(reg.reshape(-1, 3), axis=0)).sum(axis=2) > 60).mean())


def shows_paint(image: Image.Image) -> bool | None:
    """Whether a Features picture shows face paint big enough to change the look; None if it isn't one.
    Measured 11 December on 371 uploads that have a file: over 9% ink flagged 266 of the 338 painted faces (the
    rest are a few marks) and 2 of the 33 unpainted ones."""
    p = normalised_panel(np.asarray(image.convert("RGB")))
    if p is None or (p.min(axis=2) > 245).mean() > 0.2:  # not a Features panel (a summary screen, say), as in read()
        return None
    return paint_ink(p) > 0.09


PANEL_SLOTS = {**MAIN, "eyes": "eyes"}
# Measured on known answers (grid icons / panel icons / both averaged): face shape 307/322/340 of 366;
# eyes 289/294/290 of 321; mouth, nose, brows, ears and glasses no better. So only face shapes.
PANEL_FEATURES = ("face_shape",)


def capture_panel(bot: SysBot, menu_map: dict, *, root: Path = ICONS, out: Callable[[str], None] = print,
                  features: tuple = PANEL_FEATURES) -> int:
    """Picture parts off the Features panel itself: from an open new Mii, go on to the summary, then
    for each option number k: Edit face, choose option k of every part that has one, back to the
    summary, Y for the Parts list. Several parts per picture. Never presses Add Mii; leaves the Mii on
    the summary (B walks back to the creator, where it can be discarded)."""
    from .afterface import AfterFace

    af = AfterFace(bot, menu_map, out=lambda s: None, ask=lambda p: "")
    counts = {f: menu_map["features"][f]["options"]["count"] for f in features}

    def run(steps) -> str:
        return Runner(bot, steps, menu_map, run_dir=root / "run", ask=lambda p: "a", out=lambda s: None,
                      done_shots=False).run().status

    def have(k: int) -> bool:
        return all((root / PANEL_DIR / f / f"{k:03d}.png").exists() for f in features if k < counts[f])

    todo = [k for k in range(max(counts.values())) if not have(k)]
    if not todo:  # pictured on an earlier run: the Mii stays on the creator
        out("The Features panel: done already")
        return 0
    bot.click("PLUS")  # I'm done! on the face: on to the screens after it
    bot.pause(2.5)
    af.body(0, 0)
    af.name("Icons")
    af.gender("male", None)
    af.birthday(1, 1, 18, False)
    af.voice(0, 0)
    af.family()
    af.personality({})
    af.wait_for("summary")
    total = 0
    for k in todo:
        img = bot.screenshot().convert("RGB")
        if img.getpixel((700, 75))[2] > 200:  # Edit face isn't lit (the cursor starts on Name)
            af.press("DUP")
            af.press("DLEFT")
        af.press("A")
        bot.pause(2.5)
        spec = {"features": {f: {"option": k} for f in features if k < counts[f]}}
        if run(plan(spec, menu_map, only=list(spec["features"]))) != "completed":
            out(f"option {k}: the creator didn't take it; skipped")
        bot.click("PLUS")  # back to the summary (Edit face's I'm done!, not Add Mii)
        bot.pause(2.0)
        af.wait_for("summary")
        af.press("Y")
        bot.pause(1.8)
        p = normalised_panel(np.asarray(bot.screenshot().convert("RGB")))
        af.press("B")
        bot.pause(1.5)
        if p is None:
            out(f"option {k}: no panel found")
            continue
        for f in spec["features"]:
            icon = panel_icon(p, PANEL_SLOTS[f])
            if icon is not None:
                (root / PANEL_DIR / f).mkdir(parents=True, exist_ok=True)
                Image.fromarray(icon).save(root / PANEL_DIR / f / f"{k:03d}.png")
                total += 1
        out(f"option {k}: done")
    return total


def back_to_creator(bot, tries: int = 14) -> bool:
    """From the summary, B screen by screen back to the creator (B never adds or saves anything); True when there.
    The summary is eight screens past the creator, which users had to walk back by hand (2 December)."""
    from .fit import creator

    for _ in range(tries):
        if creator(bot.screenshot().convert("RGB")):
            return True
        bot.click("B")
        bot.pause(2.5)
    return creator(bot.screenshot().convert("RGB"))


def iris_to_ink(region: np.ndarray, iris: np.ndarray | None, near: float = 40.0) -> np.ndarray:
    """The panel draws an eye's iris in the Mii's eye colour; the reference icons were pictured with black
    eyes. Pixels near that colour become black ink, so the shape matches whatever the colour."""
    if iris is None or float(np.max(iris)) < 60:  # black or near-black eyes look like the references already
        return region
    out = region.copy()
    out[np.linalg.norm(region.astype(float) - iris, axis=2) < near] = 0
    return out


class Reader:
    def __init__(self, root: Path = ICONS) -> None:
        self.refs = _load_refs(root)
        # Icons pictured off the Features panel itself (the summary's Parts list), where they're drawn
        # the way uploads show them. Averaged with the creator's grid icons for face shapes: 307 -> 340
        # of 366 known answers (panel alone 322). See PANEL_FEATURES.
        self.panel = _load_refs(root / PANEL_DIR)

    def best(self, region: np.ndarray, feature: str, *, grey: bool = True, top: int = 3, cover_counts: bool = True, scales: tuple = SCALES) -> list[tuple[float, int]]:
        """(score, option), best first. Scored partly on how much of the slot's ink the icon explains,
        so a tiny icon can't win just by fitting inside a big one."""
        grid = self._scores(region, self.refs.get(feature, {}), grey, cover_counts, scales)
        panel = self._scores(region, self.panel.get(feature, {}), grey, cover_counts, scales) if feature in PANEL_FEATURES else {}
        out = [(round((sc + panel[opt]) / 2 if opt in panel else sc, 3), opt) for opt, sc in grid.items()]
        return sorted(out, reverse=True)[:top]

    def _scores(self, region: np.ndarray, refs: dict, grey: bool, cover_counts: bool, scales: tuple) -> dict[int, float]:
        reg = cv2.cvtColor(region, cv2.COLOR_RGB2GRAY) if grey else region
        slot_ink = (region.astype(int).sum(axis=2) < 330).sum()
        out = {}
        for opt, tmpl in refs.items():
            score, ink = -1.0, 0
            for s in scales:
                h, w = int(tmpl.shape[0] * s), int(tmpl.shape[1] * s)
                if h >= reg.shape[0] or w >= reg.shape[1] or min(h, w) < 4:
                    continue
                t = cv2.resize(tmpl, (w, h), interpolation=cv2.INTER_AREA)
                t = cv2.cvtColor(t, cv2.COLOR_RGB2GRAY) if grey else t
                if t.std() < 1:
                    continue
                r = float(cv2.matchTemplate(reg, t, cv2.TM_CCOEFF_NORMED).max())
                if r > score:
                    score, ink = r, (cv2.resize(tmpl, (w, h)).astype(int).sum(axis=2) < 330).sum()
            # A slot with no dark ink (a bald head is drawn in grey only) has nothing for an icon to explain.
            cover = min(1.0, ink / slot_ink) if slot_ink >= 20 else 1.0
            out[opt] = score * (1.0 if cover > 0.5 else 0.7 + 0.6 * cover) if cover_counts else score
        return out

    @staticmethod
    def says_none(region: np.ndarray) -> bool:
        """The slot holds the word None, in whatever language the game was in. The word is navy and
        part icons are black, which separated them on every clean screenshot with a known answer."""
        v = region.astype(int)
        dark = v.sum(axis=2) < 260
        if dark.sum() < 20:
            return False
        return float((v[dark][:, 2] - v[dark][:, 0]).mean()) > 8

    def read(self, image: Image.Image) -> dict | None:
        """{feature: (option, score)} from a Features screen (screenshot, cropped or not), or None if it isn't one."""
        p = normalised_panel(np.asarray(image.convert("RGB")))
        if p is None or (p.min(axis=2) > 245).mean() > 0.2:
            # The panel is cream; the summary screen (which some uploaders post instead) is mostly white cards.
            # Features panels were 4% white at most over 369 uploads, a summary 42%.
            return None

        def slot(name: str, w: int = 90, h: int = 62) -> np.ndarray:
            u, v = SLOTS[name]
            x, y = int(u * PW), int(v * PH)
            return p[max(y - h, 0):y + h, max(x - w, 0):x + w]

        def wide(name: str) -> np.ndarray:
            u, v = SLOTS[name]
            x, y = int(u * PW), int(v * PH)
            return p[max(y - 62, 0):y + 62, max(x - WIDE_LEFT, 0):x + WIDE_RIGHT]

        out: dict = {}
        for feature, name in MAIN.items():
            if self.says_none(slot(name)):
                # A photo of the TV can turn black rims navy. Real glasses still match their icon far
                # better than None ever does (best 0.72 over 329 known Nones; Peter Griffin's 0.88).
                strong = [x for x in self.best(slot(name), feature) if x[1] != 0] if feature in NONE_UNLESS else []
                if not (strong and strong[0][0] >= NONE_UNLESS[feature]):
                    out[feature] = (0, 1.0)
                    continue
            r = self.best(wide(name) if feature in WIDE else slot(name), feature)
            if r and feature in SURE and r[0][1] != 0 and r[0][0] < SURE[feature]:
                out[feature] = (0, r[0][0])
            elif r:
                out[feature] = (r[0][1], r[0][0])
        hy, hx = int(SLOTS["hair"][1] * PH), int(SLOTS["hair"][0] * PW)
        left, right = p[hy - 62:hy + 62, 60:hx + 52], p[hy - 66:hy + 66, hx + 35:hx + 195]
        if self.says_none(slot("hair")):
            out["hair"] = (0, 1.0)
        elif (np.abs(right.astype(int) - CREAM).sum(axis=2) > 200).sum() > 150 and _icon_count(p[hy - 66:hy + 66, 60:hx + 260]) >= 2:
            # A fringe and a back show as two icons side by side, a set as one (353 of 354 known answers).
            for feature, region in (("hair_fringe", left), ("hair_back", right)):
                r = self.best(region, feature)
                if r:
                    out[feature] = (r[0][1], r[0][0])
        else:
            r = self.best(slot("hair"), "hair")
            if r:
                out["hair"] = (r[0][1], r[0][0])
        from .portrait import _palette, eye_colour

        e = eye_colour(p)
        r = self.best(iris_to_ink(slot("eyes", w=62), _palette()[0].get(e) if e is not None else None), "eyes")
        if r:
            out["eyes"] = (r[0][1], r[0][0])
        ey, ex = int(SLOTS["eyes"][1] * PH), int(SLOTS["eyes"][0] * PW)
        block = p[ey - 76:ey + 76, ex + 40:ex + 280]
        for feature in EYE_BLOCK:
            r = self.best(block, feature, top=2, cover_counts=False, scales=(0.9, 0.95, 1.0, 1.05, 1.1))
            r = [x for x in r if x[1] != 0]
            if r and r[0][0] >= SURE["eye_block"]:
                out[feature] = (r[0][1], r[0][0])
        xy, xx = int(SLOTS["extras"][1] * PH), int(SLOTS["extras"][0] * PW)
        extras = p[xy - 72:xy + 72, xx - 70:xx + 230]
        for feature in () if self.says_none(slot("extras")) else EXTRAS:
            r = [x for x in self.best(extras, feature, grey=False, top=3, cover_counts=False, scales=SCALES) if x[1] != 0]
            if r and r[0][0] >= SURE["extras"]:
                out[feature] = (r[0][1], r[0][0])
        return out
