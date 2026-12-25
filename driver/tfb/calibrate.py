"""Measure what the menu map still has as TODO(calibrate), by driving the creator and reading it.

The creator's layout is known (docs/creator-layout.md), so instead of a question-and-answer
walkthrough these tools press buttons and read the screen:

- sliders: press each adjustment button until it greys out -> range and default
- palette: open the palette -> the category's presets (count and colours)
- status:  what's still TODO

Results go straight into config/menu_map.yaml with small text edits, so its comments survive.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from . import config as cfg
from .inputs import Step, is_todo
from .planner import option_steps, to_right_column
from .runner import Runner
from .sysbot import SysBot
from .vision import Vision

Out = Callable[[str], None]


class CalibrateError(Exception):
    pass


# What each row of the 5x2 adjustment buttons does (left button / right button).
ROW_NAMES = {0: "vertical", 1: "spacing", 2: "rotation", 3: "size", 4: "stretch"}


def feature_map(menu_map: dict, feature: str) -> dict:
    fmap = (menu_map.get("features") or {}).get(feature)
    if not fmap or fmap.get("manual"):
        raise CalibrateError(f"{feature}: not a feature the driver navigates (see config/menu_map.yaml)")
    return fmap


def todo_status(menu_map: dict) -> list[str]:
    lines = []
    for fid, f in (menu_map.get("features") or {}).items():
        if f.get("manual"):
            continue
        if is_todo((f.get("options") or {}).get("count", 0)):
            lines.append(f"{fid}: option count")
        col = f.get("colour") or {}
        if col and is_todo(col.get("presets")):
            lines.append(f"{fid}: colour presets  ->  tfb calibrate palette {fid}")
        bad = [sid for sid, s in (f.get("sliders") or {}).items()
               if not s.get("wraps") and (is_todo(s.get("max")) or is_todo(s.get("default")))]
        if bad:
            lines.append(f"{fid}: sliders {', '.join(bad)}  ->  tfb calibrate sliders {fid}")
    return lines


# -- writing back -----------------------------------------------------------------


def _feature_block(text: str, feature: str) -> tuple[int, int]:
    m = re.search(rf"^  {re.escape(feature)}:\n", text, re.M)
    if not m:
        raise CalibrateError(f"{feature}: not found in the menu map")
    nxt = re.search(r"^  \S[^\n]*:\n|^\S", text[m.end():], re.M)
    return m.end(), m.end() + (nxt.start() if nxt else len(text) - m.end())


def set_slider(text: str, feature: str, sid: str, max_: int, default: int) -> str:
    a, b = _feature_block(text, feature)
    block = text[a:b]
    pat = re.compile(rf"^(\s+{re.escape(sid)}: \{{row: \d+), max: [^,]+, default: [^}}]+\}}", re.M)
    if not pat.search(block):
        raise CalibrateError(f"{feature}.sliders.{sid}: line not found")
    block = pat.sub(lambda m: f"{m.group(1)}, max: {max_}, default: {default}}}", block, count=1)
    return text[:a] + block + text[b:]


def set_presets(text: str, feature: str, count: int) -> str:
    a, b = _feature_block(text, feature)
    block = text[a:b]
    pat = re.compile(r"(colour: \{presets: )[^,]+(,)")
    if not pat.search(block):
        raise CalibrateError(f"{feature}.colour: line not found")
    block = pat.sub(lambda m: f"{m.group(1)}{count}{m.group(2)}", block, count=1)
    return text[:a] + block + text[b:]


# -- driving ------------------------------------------------------------------------


class Measurer:
    def __init__(self, bot: SysBot, menu_map: dict, *, out: Out = print, ask=input, run_dir: Path | None = None):
        self.bot = bot
        self.mm = menu_map
        self.out = out
        self.vision = Vision(menu_map["screen"])
        self.settle = float((menu_map.get("meta") or {}).get("settle", 0.5) or 0)
        self.runner = Runner(bot, [], menu_map, run_dir=run_dir or cfg.RUNS / "calibrate", vision=self.vision, ask=ask, out=out)

    def look(self, extra: float = 0.0):
        """extra: a button greys only once the part has finished moving, and rotation moves slowly."""
        self.bot.sync()
        self.bot.pause(self.settle + extra)
        return self.bot.screenshot()

    def steps(self, steps: list[Step]) -> None:
        self.runner.run_dir.mkdir(parents=True, exist_ok=True)
        self.runner._run_steps(steps)

    def open(self, feature: str, option: int | None = None) -> dict:
        """Open the feature's category and tab (and choose an option first if asked)."""
        fmap = feature_map(self.mm, feature)
        order = self.mm["bar"]["order"]
        steps = [Step("bar", category=feature, target={"index": order.index(fmap["bar"]), "name": fmap["bar"],
                                                       "count": len(order), "assume": None})]
        tab = fmap.get("tab")
        if tab:
            steps.append(Step("tab", category=feature, target={"index": tab["index"], "count": tab["count"], "xs": tab["xs"]}))
            steps.append(Step("click", button="Y", category=feature))
        if option is not None:
            steps += option_steps(fmap, option, fmap.get("label", feature), feature)
        self.steps(steps)
        return fmap

    def sliders(self, feature: str, option: int | None = None, cap: int = 40,
                discover: bool = False) -> dict[str, tuple[int, int] | None]:
        """Measure the listed sliders (or, with discover, every row of buttons that's there)."""
        fmap = self.open(feature, option)
        above = int(fmap.get("palettes_above", 1 if fmap.get("colour") else 0))

        def to_buttons():
            self.steps(to_right_column(fmap, feature, feature))
            self.bot.click("DDOWN", above)

        # Reset first, so the count down to the left limit is the default, not whatever was set.
        to_buttons()
        self.bot.click("DDOWN", 5)
        self.bot.click("A")
        self.bot.pause(0.8)  # a press during Reset's animation can be dropped
        self.bot.click("Y")
        to_buttons()
        img = self.look()
        smaps = fmap.get("sliders") or {}
        if discover:
            names = {**ROW_NAMES, **({1: "horizontal"} if feature == "mole" else {})}
            rows = [(r, names[r]) for r in range(5)
                    if self.vision.button_enabled(img, r, 0, above) or self.vision.button_enabled(img, r, 1, above)]
        else:
            rows = sorted((int(s["row"]), sid) for sid, s in smaps.items() if not s.get("wraps"))
        if not rows:
            self.bot.click("Y")
            raise CalibrateError(f"{feature}: no sliders listed in the menu map, and none showing")
        if not any(self.vision.button_enabled(img, r, c, above) for r, _ in rows for c in (0, 1)):
            self.bot.click("Y")
            raise CalibrateError(f"{feature}: the adjustment buttons are greyed out; choose an option that has them (--option N)")
        results: dict[str, tuple[int, int] | None] = {}
        cur = 0
        for row, sid in rows:
            self.bot.click("DDOWN", row - cur)
            cur = row
            if not (self.vision.button_enabled(img, row, 0, above) or self.vision.button_enabled(img, row, 1, above)):
                self.out(f"  {sid}: no buttons in row {row + 1}")
                results[sid] = None
                continue
            down = 0
            while self.vision.button_enabled(self.look(extra=0.5), row, 0, above) and down < cap:
                self.bot.click("A")
                down += 1
            self.bot.click("DRIGHT")
            span = 0
            while self.vision.button_enabled(self.look(extra=0.5), row, 1, above) and span < cap * 2:
                self.bot.click("A")
                span += 1
            self.bot.click("DLEFT")
            if down >= cap or span >= cap * 2:
                self.out(f"  {sid}: no limit within {cap} presses: it turns all the way round (wraps)")
                results[sid] = "wraps"
            else:
                self.out(f"  {sid}: 0-{span}, default {down}")
                results[sid] = (span, down)
        self.bot.click("DDOWN", 5 - cur)  # Reset, below the last row of buttons
        self.bot.click("A")
        self.bot.pause(0.8)  # a press during Reset's animation can be dropped
        self.bot.click("Y")
        return results

    def palette(self, feature: str, option: int | None = None) -> tuple[list[str], list[str]]:
        fmap = self.open(feature, option)
        if not fmap.get("colour"):
            raise CalibrateError(f"{feature}: has no colour in the menu map")
        self.steps(to_right_column(fmap, feature, feature))
        self.bot.click("A")
        img = self.look()
        self.bot.click("B")
        self.bot.click("Y")
        return self.vision.palette_screen_colours(img)


def add_slider(text: str, feature: str, sid: str, row: int, max_: int, default: int) -> str:
    """Add a slider line to a feature that doesn't list it yet (creating its sliders: block)."""
    a, b = _feature_block(text, feature)
    block = text[a:b]
    line = f"      {sid}: {{row: {row}, max: {max_}, default: {default}}}\n"
    if re.search(r"^    sliders:", block, re.M):
        body = block.rstrip("\n") + "\n" + line
    else:
        body = block.rstrip("\n") + "\n    sliders:\n" + line
    trailing = block[len(block.rstrip("\n")):]
    return text[:a] + body + trailing[1:] + text[b:]


def set_wraps(text: str, feature: str, sid: str, row: int | None) -> str:
    """Mark a slider as having no limits (replacing its line, or adding one)."""
    a, b = _feature_block(text, feature)
    block = text[a:b]
    pat = re.compile(rf"^(\s+){re.escape(sid)}: \{{row: (\d+)[^}}]*\}}[^\n]*", re.M)
    m = pat.search(block)
    if m:
        block = block[:m.start()] + f"{m.group(1)}{sid}: {{row: {m.group(2)}, wraps: true}}" + block[m.end():]
        return text[:a] + block + text[b:]
    if row is None:
        raise CalibrateError(f"{feature}.sliders.{sid}: don't know its row")
    text = add_slider(text, feature, sid, row, 0, 0)
    return set_wraps(text, feature, sid, row)


def write_sliders(feature: str, results: dict, path: Path | None = None) -> int:
    path = path or cfg.MENU_MAP
    text = path.read_text(encoding="utf-8")
    n = 0
    for sid, res in results.items():
        if not res:
            continue
        row = {v: k for k, v in ROW_NAMES.items()}.get(sid, 1 if sid == "horizontal" else None)
        if res == "wraps":
            text = set_wraps(text, feature, sid, row)
            n += 1
            continue
        try:
            text = set_slider(text, feature, sid, res[0], res[1])
        except CalibrateError:
            if row is None:
                raise
            text = add_slider(text, feature, sid, row, res[0], res[1])
        n += 1
    path.write_text(text, encoding="utf-8")
    return n


def write_presets(feature: str, count: int, path: Path | None = None) -> None:
    path = path or cfg.MENU_MAP
    path.write_text(set_presets(path.read_text(encoding="utf-8"), feature, count), encoding="utf-8")
