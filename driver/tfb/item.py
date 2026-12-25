"""Own items in the Palette House: a photo cut out for the canvas, and the screens that finish a painted food."""

from __future__ import annotations

import time
from typing import Callable

import cv2
import numpy as np
from PIL import Image

from .paint import PaintError

TASTES = ["neutral", "sweet", "spicy", "salty", "sour", "oily", "awful"]
TYPES = ["none", "vegetarian", "meat", "fish", "egg", "rice", "noodle", "bread", "sweet treat", "fruit", "drink"]
TEMPERATURES = ["room", "hot", "cold"]
SIZES = ["tiny", "small", "medium", "large"]
TRAITS = ["not set", "funny", "mystical", "fierce", "unusual", "fascinating", "charming"]
MOVEMENTS = ["trotting", "hopping", "floating", "crawling", "gliding"]
TREASURE_TRAITS = ["not set", "funny", "mysterious", "terrifying", "unusual", "puzzling", "embarrassing"]
CONTENTS = ["not set", "upbeat", "emotional", "full-on", "educational", "challenging", "charming"]
MUSIC_VIBES = ["not set", "elegant", "intense", "cool", "dancy", "chill", "8-bit", "lively", "cheerful", "poppy"]
VIBES = ["not set", "shiny", "delightful", "striking", "suspicious", "old-fashioned", "unapproachable", "energetic"]
# Books, Videos and Video games (seen 2026-11-07): the same Content list; a Vibe list per kind, read across.
SCREEN_CONTENTS = ["not set", "funny", "emotional", "terrifying", "educational", "challenging", "embarrassing"]
SCREEN_VIBES = {
    "video": ["none in particular", "kiddy", "terrifying", "nostalgic", "fantasy", "mystery", "nature", "variety show", "educational", "action"],
    "game": ["not set", "retro", "fighting", "puzzle", "terrifying", "racing", "sports", "dance", "cosy", "adventure"],
}
BLURBS = ["(no book text)", "What follows is 100% true.", "Thanks for everything, Nan.", "WARNING: DO NOT READ.",
          "Knowledge lights the dark.", "What makes a friend a friend?", "'Snot hard to quit nosepicking!", "News that shook the world."]
# The part of the 256 x 256 canvas the picture shows on, (x0, y0, x1, y1); the rest is greyed out.
# Canvas areas that show the picture: the rest is the base's own (a book's sides, a frame's wood).
AREAS = {"book": (38, 0, 218, 256), "video": (0, 63, 256, 194), "game": (0, 56, 256, 200), "frame": (21, 21, 235, 235)}


def has_transparency(img: Image.Image) -> bool:
    if img.mode not in ("RGBA", "LA", "PA"):
        return False
    return img.convert("RGBA").getchannel("A").getextrema()[0] < 128


def cut_out(img: Image.Image, size: int = 256, tolerance: float = 14, margin: int = 4) -> Image.Image:
    """The subject of a photo on a plain background, on transparency, filling a size x size square. The background
    is what's connected to the photo's edges and close to their colour; GrabCut then settles the outline. A busy
    background needs the web app's tap-to-cut-out instead."""
    rgb = img.convert("RGB")
    rgb.thumbnail((640, 640))
    a = np.asarray(rgb)
    lab = cv2.cvtColor(a, cv2.COLOR_RGB2Lab).astype(np.float32)
    edges = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    near = (np.linalg.norm(lab - np.median(edges, axis=0), axis=2) < tolerance).astype(np.uint8)
    _, labels = cv2.connectedComponents(near, connectivity=4)
    touching = set(labels[0]) | set(labels[-1]) | set(labels[:, 0]) | set(labels[:, -1])
    touching.discard(0)
    background = np.isin(labels, list(touching))
    mask = np.where(background, cv2.GC_BGD, cv2.GC_PR_FGD).astype(np.uint8)
    if (~background).mean() > 0.03:
        cv2.grabCut(cv2.cvtColor(a, cv2.COLOR_RGB2BGR), mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    keep = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    keep = cv2.morphologyEx(keep, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    count, parts, stats, _ = cv2.connectedComponentsWithStats(keep, connectivity=8)
    if count <= 1:
        raise PaintError("couldn't find anything to cut out in the photo")
    biggest = stats[1:, cv2.CC_STAT_AREA].max()
    wanted = stats[:, cv2.CC_STAT_AREA] >= biggest * 0.15  # specks go; a second strawberry stays
    wanted[0] = False
    keep = wanted[parts].astype(np.uint8)
    ys, xs = np.nonzero(keep)
    rgba = np.dstack([a, keep * 255])[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.uint8)
    return fit_square(Image.fromarray(rgba), size, margin)


def fit_area(img: Image.Image, area: tuple[int, int, int, int], size: int = 256) -> Image.Image:
    """Fill a canvas area (a book cover, a TV or game screen) with the picture, cropped to its shape."""
    x0, y0, x1, y1 = area
    w, h = x1 - x0, y1 - y0
    img = img.convert("RGBA")
    scale = max(w / img.width, h / img.height)
    big = img.resize((max(w, round(img.width * scale)), max(h, round(img.height * scale))), Image.LANCZOS)
    left, top = (big.width - w) // 2, (big.height - h) // 2
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(big.crop((left, top, left + w, top + h)), (x0, y0))
    return out


def fit_square(img: Image.Image, size: int = 256, margin: int = 4) -> Image.Image:
    """Scale a cut-out picture to fill a square, keeping its shape, on transparency."""
    img = img.convert("RGBA")
    box = img.getchannel("A").getbbox()
    if box:
        img = img.crop(box)
    scale = min((size - margin * 2) / img.width, (size - margin * 2) / img.height)
    img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
    return out


def grid_moves(start: int, target: int, columns: int = 2) -> list[str]:
    """The d-pad presses from one option to another in a list read across, then down."""
    moves = []
    sr, sc = divmod(start, columns)
    tr, tc = divmod(target, columns)
    moves += ["DDOWN" if tr > sr else "DUP"] * abs(tr - sr)
    moves += ["DRIGHT" if tc > sc else "DLEFT"] * abs(tc - sc)
    return moves


class FoodFinisher:
    """From the paint editor's I'm done! to the item being ready, for a food or a pet. It checks the screen before
    every step and stops if it isn't the expected one, because stray presses on the next screens would go shopping."""

    def __init__(self, bot, mm: dict, out: Callable[[str], None] = print, run_dir=None, timeout: float = 12):
        self.bot = bot
        self.mm = mm
        self.out = out
        self.run_dir = run_dir
        self.timeout = timeout
        self.after = mm["after_face"]
        self.item = mm["paint"]["item"]

    def _picture(self, name: str) -> None:
        if self.run_dir:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            self.bot.screenshot().convert("RGB").save(self.run_dir / f"{name}.png")

    def _score(self, img, points: list) -> float:
        ok = 0
        for x, y, r, g, b in points:
            p = img.getpixel((x, y))[:3]
            ok += abs(p[0] - r) + abs(p[1] - g) + abs(p[2] - b) < self.after["tolerance"]
        return ok / len(points)

    def wait_for(self, screen: str, also: str = "") -> None:
        points = [self.after["screens"]["keyboard"] if screen == "keyboard" else self.item["screens"][screen]]
        if also:
            points.append(self.item["screens"][also])
        end = time.monotonic() + self.timeout / max(getattr(self.bot, "speed", 1), 1)
        while True:
            self.bot.sync()
            img = self.bot.screenshot().convert("RGB")
            if any(self._score(img, p) >= 0.66 for p in points):
                self.bot.pause(0.3)
                return
            if time.monotonic() > end:
                self._picture("stopped")
                raise PaintError(f"expected the item's {screen} screen, so I stopped pressing buttons")
            self.bot.pause(0.4)

    def _press(self, button: str, wait: float = 0.4) -> None:
        self.bot.click(button)
        self.bot.pause(wait)

    def _type(self, text: str) -> None:
        from .afterface import key_taps

        try:
            taps = key_taps(text, self.after["keyboard"])
        except KeyError as e:
            raise PaintError(f"the keyboard map has no key for {e.args[0]!r}") from None
        for x, y in taps:
            self.bot.touch(x, y)
            self.bot.pause(0.5)
        self.bot.sync()

    def _choose(self, default: int, target: int, columns: int = 2, screen: str = "describe") -> None:
        """Open the description row the cursor is on and choose an option. Choosing closes the list."""
        if target == default:
            return
        self._press("A", 1.0)
        for move in grid_moves(default, target, columns):
            self._press(move, 0.35)
        self._press("A", 1.0)
        self.wait_for(screen)

    def _name_it(self, name: str, plural: bool) -> None:
        self._press("PLUS", 1.0)  # I'm done!
        self.wait_for("keyboard")
        self.bot.pause(0.8)  # touches are lost while it slides in
        self._type(name)
        self.bot.pause(0.5)
        self._press("PLUS", 0.8)  # takes the suggestion
        self._press("PLUS", 0.8)
        self.wait_for("dialog")
        if plural:
            self.bot.touch(*self.item["plural"])
            self.bot.pause(0.8)
            self.bot.sync()
            r, g, b = self.bot.screenshot().convert("RGB").getpixel(tuple(self.item["plural_tick"]))[:3]
            if not (r > 200 and g < 150 and b < 80):
                self._picture("stopped")
                raise PaintError("Plural didn't take, so I stopped pressing buttons")
        self._press("PLUS", 0.8)  # Okay
        self.wait_for("name")
        self._press("PLUS", 0.8)  # Next

    def _ready(self) -> None:
        self.bot.sync()
        self._picture("described")
        self._press("PLUS", 0.8)  # That's right
        self.wait_for("done", also="choice")
        self._picture("finished")

    def finish_music(self, name: str, plural: bool = False, content: str = "not set", vibe: str = "not set") -> None:
        """A record: the canvas is its sleeve. Its vibe is a kind of music, and that list stays open until Okay."""
        self._name_it(name, plural)
        self.wait_for("describe_treasure")
        self._choose(0, CONTENTS.index(content), screen="describe_treasure")
        self._press("DDOWN")
        target = MUSIC_VIBES.index(vibe)
        if target:
            self._press("A", 1.0)
            for move in grid_moves(0, target):
                self._press(move, 0.35)
            self._press("A", 1.0)
            self._press("PLUS", 1.0)
            self.wait_for("describe_treasure")
        self._ready()

    def _pick_open_list(self, target: int) -> None:
        """A list that stays open after a choice (Vibe, Blurb): choose, then Okay (+) until it closes."""
        if not target:
            return
        self._press("A", 1.0)
        for move in grid_moves(0, target):
            self._press(move, 0.35)
        self._press("A", 1.0)
        for _ in range(3):
            self._press("PLUS", 1.2)
            try:
                self.wait_for("describe_treasure")
                return
            except PaintError:
                continue
        self.wait_for("describe_treasure")

    def finish_screen(self, kind: str, name: str, plural: bool = False, content: str = "not set", vibe: str = "") -> None:
        """A video or video game: Content, then a Vibe list that stays open until Okay."""
        self._name_it(name, plural)
        self.wait_for("describe_treasure")
        self._choose(0, SCREEN_CONTENTS.index(content), screen="describe_treasure")
        self._press("DDOWN")
        self._pick_open_list(SCREEN_VIBES[kind].index(vibe or SCREEN_VIBES[kind][0]))
        self._ready()

    def finish_book(self, name: str, plural: bool = False, content: str = "not set", blurb: str = BLURBS[0]) -> None:
        """A book: Content, then Blurb (a line printed in it; a list that stays open until Okay). Cover style,
        colour and lighting are left as they are."""
        self._name_it(name, plural)
        self.wait_for("describe_treasure")
        self._choose(0, SCREEN_CONTENTS.index(content), screen="describe_treasure")
        self._press("DDOWN")
        self._pick_open_list(BLURBS.index(blurb))
        self._ready()

    def finish_treasure(self, name: str, plural: bool = False, trait: str = "not set", vibe: str = "not set") -> None:
        self._name_it(name, plural)
        self.wait_for("describe_treasure")
        self._choose(0, TREASURE_TRAITS.index(trait), screen="describe_treasure")
        self._press("DDOWN")
        self._choose(0, VIBES.index(vibe), screen="describe_treasure")
        self._ready()

    def finish_pet(self, name: str, plural: bool = False, trait: str = "not set", movement: str = "trotting", sound: str = "") -> None:
        self._name_it(name, plural)
        self.wait_for("describe_pet")
        self._choose(0, TRAITS.index(trait), screen="describe_pet")
        self._press("DDOWN")
        self._choose(0, MOVEMENTS.index(movement), screen="describe_pet")
        self._press("DDOWN")
        if sound:
            self._press("A", 1.0)  # the sound is a word the game says, typed on the keyboard
            self.wait_for("keyboard")
            self.bot.pause(0.8)
            self._type(sound)
            self.bot.pause(0.5)
            self._press("PLUS", 0.8)
            self._press("PLUS", 1.0)
            self.wait_for("describe_pet")
        self._ready()

    def finish(self, name: str, plural: bool = False, taste: str = "neutral", kind: str = "none",
               temperature: str = "room", size: str = "medium") -> None:
        self._name_it(name, plural)
        self.wait_for("describe")
        self._choose(0, TASTES.index(taste))
        self._press("DDOWN")
        self._choose(0, TYPES.index(kind))
        self._press("DDOWN")
        self._choose(0, TEMPERATURES.index(temperature))
        self._press("DDOWN")
        self._choose(2, SIZES.index(size), columns=4)
        self._ready()
