"""Photograph every option of every part on the Mii itself, so options can be chosen by what they
look like instead of by number.

Runs on a throwaway Mii (Add a Mii > From scratch): the other parts are set to None first, each part
is put back afterwards, and it never presses + or -. Pictures go to driver/calibration/catalogue/,
which is gitignored: they're screenshots of the game, so they stay out of the repo. An interrupted
run carries on from the pictures it already has.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw

from . import config as cfg
from .inputs import Step
from .planner import grid_pos, grid_rows, set_gaps
from .runner import Abort, Runner
from .sysbot import SysBot

CATALOGUE = cfg.CALIBRATION / "catalogue"

# The Mii in the creator's left-hand preview, with room for big hair and a chin (1280x720).
PREVIEW = (72, 60, 520, 620)

# What each sheet zooms in on, inside the head (screen px). Anything else shows the whole preview.
ZOOM = {
    "face_shape": (140, 215, 435, 575),
    "eyebrows": (150, 290, 425, 420),
    "eyes": (150, 320, 425, 470),
    "eyelashes_upper": (150, 320, 425, 470),
    "eyelashes_lower": (150, 320, 425, 470),
    "eyelids": (150, 320, 425, 470),
    "eye_bags": (150, 320, 425, 470),
    "eye_area": (150, 320, 425, 470),
    "eye_highlights": (150, 320, 425, 470),
    "nose": (190, 380, 385, 520),
    "mouth": (170, 420, 405, 560),
    "ears": (100, 300, 475, 500),
    "glasses": (130, 300, 445, 480),
    "face_features": (140, 215, 435, 575),
    "face_features_lower": (140, 380, 435, 575),
    "facial_hair": (140, 380, 435, 590),
    "facial_hair_b": (140, 380, 435, 590),
    "facial_hair_c": (140, 380, 435, 590),
    "mole": (140, 215, 435, 575),
    "makeup": (140, 215, 435, 575),
    "cheeks": (140, 215, 435, 575),
}

BLANK = ("hair", "eyebrows", "eyes", "nose", "mouth")  # None or bald while photographing anything else
NEEDS_EYES = ("eyelashes_upper", "eyelashes_lower", "eyelids", "eye_bags", "eye_area", "eye_highlights")
PLAIN_EYES = 21  # an ordinary pair, to show what the other eye tabs do to them
RESTORE = {"face_shape": 1}  # a new Mii's default; everything else goes back to its first option


class CatalogueError(Exception):
    pass


def option_path(root: Path, feature: str, index: int) -> Path:
    return root / feature / f"{index:03d}.jpg"


def catalogue_features(menu_map: dict) -> list[str]:
    """Every part with a grid of options, in the creator's order."""
    features = menu_map["features"]
    return [f for f in features if (features[f].get("options") or {}).get("count") and features[f].get("bar")
            and not features[f].get("tick_box")]  # hair sub colour is a colour on hair's own grid


class Cataloguer:
    def __init__(self, bot: SysBot, menu_map: dict, *, root: Path = CATALOGUE, out: Callable[[str], None] = print,
                 settle: float = 0.9) -> None:
        self.bot = bot
        self.map = menu_map
        self.root = root
        self.out = out
        self.settle = settle
        set_gaps(menu_map.get("meta") or {})
        # Unattended: anything that doesn't look right stops the run, and a rerun carries on.
        self.runner = Runner(bot, [], menu_map, run_dir=root / "run", ask=lambda p: "a", out=lambda s: None)
        self.runner.run_dir.mkdir(parents=True, exist_ok=True)
        self.bar_order = list(menu_map["bar"]["order"])
        self.open_feature: str | None = None
        self.short: dict[str, int] = {}  # parts whose grid ended early: how many options they really have
        self.seen = None  # the last photograph's whole screen, while nothing has been pressed since

    def check_creator(self) -> None:
        img = self.bot.screenshot()
        v = self.runner.vision
        if v.active_category(img) is None:
            raise CatalogueError("the Mii creator isn't on screen: open Add a Mii > From scratch first")

    def open(self, feature: str) -> None:
        """Open the part's category and tab, with the cursor in its grid."""
        fmap = self.map["features"][feature]
        r = self.runner
        r._bar(Step("bar", category=feature, target={"index": self.bar_order.index(fmap["bar"]), "name": fmap["bar"],
                                                     "count": len(self.bar_order), "assume": None}))
        tab = fmap.get("tab")
        if tab:
            r._tab(Step("tab", category=feature, target=tab))
            self.bot.click("Y")
            self.bot.pause(0.3)
        self.bot.click("DRIGHT")
        self.bot.pause(0.3)
        self.open_feature = feature

    def choose(self, feature: str, index: int) -> None:
        if self.open_feature != feature:
            self.seen = None
            self.open(feature)
        # the screen as last photographed, with nothing pressed since: the grid cursor is where that shows it
        self.runner.seen, self.seen = self.seen, None
        fmap = self.map["features"][feature]
        opts = fmap["options"]
        count = int(opts["count"])
        row, col = grid_pos(index, opts)
        self.runner._seek(Step("seek", category=feature, target={
            "index": index, "row": row, "col": col, "rows": grid_rows(count, opts), "count": count,
            "tabbed": bool(fmap.get("tab"))}))
        self.bot.click("A")
        self.bot.sync()

    def photograph(self, feature: str, index: int) -> None:
        self.bot.pause(self.settle)  # the Mii reacts to a new part before it settles
        self.seen = self.bot.screenshot().convert("RGB")
        img = self.seen.crop(PREVIEW)
        path = option_path(self.root, feature, index)
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(path, quality=92)

    def blank_face(self) -> None:
        self.out("Clearing the face first...")
        for feature in BLANK:
            self.choose(feature, 0)

    def run_feature(self, feature: str) -> int:
        opts = self.map["features"][feature]["options"]
        count = int(opts["count"])
        todo = [i for i in range(count) if not option_path(self.root, feature, i).exists()]
        if not todo:
            self.out(f"{feature}: all {count} done already")
            return 0
        self.out(f"{feature}: {len(todo)} of {count} to go")
        if feature in NEEDS_EYES:
            self.choose("eyes", PLAIN_EYES)
        rows = grid_rows(count, opts)
        taken = 0
        for n, i in enumerate(todo, 1):
            try:
                self.choose(feature, i)
            except Abort:
                if grid_pos(i, opts)[0] != rows - 1:
                    raise
                # The grid's last row is shorter than the menu map says: measured, not guessed.
                self.short[feature] = i
                self.out(f"  {feature}: the grid ends after {i} options, but the menu map says {count}")
                break
            self.photograph(feature, i)
            taken += 1
            if n % 25 == 0:
                self.out(f"  {feature}: {n}/{len(todo)}")
        self.choose(feature, RESTORE.get(feature, 0))
        if feature in ("hair_fringe", "hair_back"):  # the first of these isn't bald: it would hide the eyebrows
            self.choose("hair", 0)
        if feature in NEEDS_EYES:
            self.choose("eyes", 0)
        return taken

    def run(self, features: list[str]) -> int:
        self.check_creator()
        self.blank_face()
        taken = 0
        for feature in features:
            taken += self.run_feature(feature)
        return taken


def search_labels(labels: dict, words: list[str]) -> list[tuple[int, dict]]:
    """Options whose label and tags contain every word."""
    hits = []
    for i in sorted(labels):
        text = " ".join([str(labels[i].get("label", ""))] + [str(t) for t in labels[i].get("tags") or []]).lower()
        if all(w.lower() in text for w in words):
            hits.append((i, labels[i]))
    return hits


def contact_sheet(root: Path, feature: str, indexes: list[int], path: Path, *, cols: int = 6, cell: int = 170) -> bool:
    """One numbered sheet of chosen options, zoomed in on that part. False if there are no pictures."""
    files = [option_path(root, feature, i) for i in indexes]
    files = [f for f in files if f.exists()]
    if not files:
        return False
    box = ZOOM.get(feature)
    if box:
        box = (box[0] - PREVIEW[0], box[1] - PREVIEW[1], box[2] - PREVIEW[0], box[3] - PREVIEW[1])
    ims = [Image.open(f).convert("RGB") for f in files]
    if box:
        ims = [im.crop(box) for im in ims]
    h = round(cell * ims[0].height / ims[0].width)
    sheet = Image.new("RGB", (cols * cell, -(-len(ims) // cols) * (h + 18)), "white")
    d = ImageDraw.Draw(sheet)
    for n, (im, f) in enumerate(zip(ims, files)):
        x, y = (n % cols) * cell, (n // cols) * (h + 18)
        sheet.paste(im.resize((cell, h), Image.LANCZOS), (x, y))
        d.text((x + 4, y + h + 3), f"{feature} {int(f.stem)}", fill="black")
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)
    return True


def contact_sheets(root: Path, features: list[str], *, per_page: int = 30, cols: int = 6, cell: int = 170) -> list[Path]:
    """Numbered pages of a part's options (0-based, as in a spec), zoomed in on that part."""
    pages = []
    for feature in features:
        files = sorted((root / feature).glob("*.jpg")) if (root / feature).exists() else []
        box = ZOOM.get(feature)
        if box:
            box = (box[0] - PREVIEW[0], box[1] - PREVIEW[1], box[2] - PREVIEW[0], box[3] - PREVIEW[1])
        for page in range(0, len(files), per_page):
            batch = files[page:page + per_page]
            ims = [Image.open(f).convert("RGB") for f in batch]
            if box:
                ims = [im.crop(box) for im in ims]
            w = cell
            h = round(w * ims[0].height / ims[0].width)
            rows = -(-len(ims) // cols)
            sheet = Image.new("RGB", (cols * w, rows * (h + 18)), "white")
            d = ImageDraw.Draw(sheet)
            for i, (im, f) in enumerate(zip(ims, batch)):
                x, y = (i % cols) * w, (i // cols) * (h + 18)
                sheet.paste(im.resize((w, h), Image.LANCZOS), (x, y))
                d.text((x + 4, y + h + 3), f"{feature} {int(f.stem)}", fill="black")
            path = root / "sheets" / f"{feature}-{page // per_page + 1:02d}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            sheet.save(path)
            pages.append(path)
    return pages
