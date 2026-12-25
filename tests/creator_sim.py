"""A simulated Mii creator for the mock sys-botbase.

It follows the behaviour observed on the console (docs/creator-layout.md) and draws the cues
tfb.vision reads: the open category's white tile, the orange selected tab, the scrollbar thumb,
the hover and selected grid cells, and the palette button's colour. Tests drive a whole character
through it and then check what got chosen.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from PIL import Image, ImageDraw

COLS = 5
VISIBLE = 5
BG = (255, 245, 205)
BAR = (255, 200, 0)
TILE = (255, 255, 250)
ORANGE = (255, 128, 0)
HOVER = (254, 190, 90)
THUMB = (250, 185, 60)


@dataclass
class Tab:
    feature: str
    count: int
    colour: dict | None = None
    sliders: dict = field(default_factory=dict)
    palettes_above: int = 0
    selection: int = 0
    colour_index: int = 100
    values: dict = field(default_factory=dict)
    colour_feature: str = ""
    # A second palette button (glasses lens colour), usable only for some options.
    lens: dict | None = None
    lens_index: int = 100
    lens_feature: str = ""

    short_rows: dict = field(default_factory=dict)

    def row_of(self, index: int) -> tuple[int, int]:
        row, left = 0, index
        while left >= (n := self.short_rows.get(row, COLS)):
            left -= n
            row += 1
        return row, left

    def index_of(self, row: int, col: int) -> int:
        return sum(self.short_rows.get(r, COLS) for r in range(row)) + col

    @property
    def rows(self) -> int:
        return max(1, self.row_of(self.count - 1)[0] + 1) if self.count else 1

    def row_len(self, r: int) -> int:
        return min(self.short_rows.get(r, COLS), self.count - self.index_of(r, 0))


class CreatorSim:
    def __init__(self, menu_map: dict, palettes: dict | None = None, hold_threshold: float = 0.4):
        self.mm = menu_map
        self.screen = menu_map["screen"]
        self.palettes = palettes or {}
        self.hold_threshold = hold_threshold
        self.bars: list[str] = list(menu_map["bar"]["order"])
        # the Mii in the preview: facing forwards, or turned away (as on the back hair tab) until Face forwards
        # (the right stick) is pressed; lost_presses: how many presses it misses first, as while it's turning
        self.facing, self.lost_presses = True, 0
        self.tabs: dict[str, list[Tab]] = {b: [] for b in self.bars}
        self.tab_xs: dict[str, list[int]] = {}
        merged: dict[str, Tab] = {}
        self.feature_tab: dict[str, Tab] = {}
        for fid, f in (menu_map.get("features") or {}).items():
            bar = f.get("bar")
            if bar not in self.tabs or f.get("manual") or f.get("tick_box"):
                continue
            count = ((f.get("options") or {}).get("count") or f.get("grid_count") or 0) + int((f.get("options") or {}).get("extra", 0))
            colour = f.get("colour")
            sliders = {k: v for k, v in (f.get("sliders") or {}).items() if isinstance(v.get("max"), int) or v.get("wraps")}
            above = f.get("palettes_above", 1 if colour else 0)
            tab = f.get("tab")
            if tab:
                lst = self.tabs[bar]
                while len(lst) <= tab["index"]:
                    lst.append(None)
                lst[tab["index"]] = Tab(fid, count, colour, sliders, above, colour_feature=fid)
                self.feature_tab[fid] = lst[tab["index"]]
                self.tab_xs[bar] = tab["xs"]
            else:
                t = merged.get(bar)
                if t is None:
                    t = merged[bar] = Tab(fid, count, colour, sliders, above, colour_feature=fid if colour else "",
                                          short_rows=(f.get("options") or {}).get("short_rows") or {})
                    self.tabs[bar].append(t)
                else:  # e.g. face shape + skin colour on one screen
                    t.count = t.count or count
                    if colour and int(f.get("palette_button", 0)) == 1:
                        t.lens, t.lens_feature = colour, fid
                    elif colour and not t.colour:
                        t.colour, t.colour_feature = colour, fid
                    t.sliders = t.sliders or sliders
                    t.palettes_above = max(t.palettes_above, above)
                self.feature_tab[fid] = t
        for b in self.bars:
            if not self.tabs[b]:
                self.tabs[b].append(Tab(b, 0))
            for t in self.tabs[b]:
                t.values = {k: int(v.get("default", 0)) for k, v in t.sliders.items()}
        self.active = 0
        self.bar_cursor = 0
        self.tab_of = {b: 0 for b in self.bars}
        self.focus = "bar"  # bar | grid | right | palette
        self.row = self.col = 0
        self.offset = 0
        self.right = ("top", 0, 0)  # (kind, row, col): kind palette | button | reset
        self.pal_zone, self.pal_r, self.pal_c = "presets", 0, 0
        self.pal_button = 0  # which palette button opened the palette
        self.tinted = set(range(20, 25))  # glasses options whose lens colour can be set (sim's assumption)
        self.finished = False
        self.gave_up = False
        self._stick_since: dict[str, tuple[float, int, int]] = {}
        self.log: list[str] = []

    # -- helpers ----------------------------------------------------------

    @property
    def bar(self) -> str:
        return self.bars[self.active]

    @property
    def tab(self) -> Tab:
        return self.tabs[self.bar][self.tab_of[self.bar]]

    def selection_of(self, feature: str) -> Tab:
        return self.feature_tab[feature]

    def _centre(self) -> None:
        t = self.tab
        sel_row = t.row_of(t.selection)[0]
        self.offset = min(max(sel_row - 2, 0), max(0, t.rows - VISIBLE))

    def _follow(self) -> None:
        if self.row < self.offset:
            self.offset = self.row
        elif self.row > self.offset + VISIBLE - 1:
            self.offset = self.row - VISIBLE + 1

    def _right_items(self) -> int:
        return self.tab.palettes_above

    # -- input --------------------------------------------------------------

    def command(self, line: str) -> None:
        parts = line.split()
        if not parts:
            return
        if parts[0] == "click":
            self.click(parts[1])
        elif parts[0] == "press" and parts[1].startswith("D"):
            self.click(parts[1])
        elif parts[0] == "setStick" and parts[1] == "LEFT":
            x, y = int(parts[2]), int(parts[3])
            now = time.monotonic()
            if x == 0 and y == 0:
                if "LEFT" in self._stick_since:
                    t0, sx, sy = self._stick_since.pop("LEFT")
                    self.stick(sx, sy, now - t0)
            else:
                self._stick_since["LEFT"] = (now, x, y)

    def click(self, b: str) -> None:
        self.log.append(b)
        if b == "RSTICK":
            if self.lost_presses:
                self.lost_presses -= 1
            else:
                self.facing = True
            return
        if b == "PLUS":
            self.finished = True
            return
        if b == "MINUS":
            self.gave_up = True
            return
        if self.focus == "palette":
            self._palette_click(b)
            return
        if b == "Y":
            self.focus = "bar"
            self.bar_cursor = self.active
            return
        if b in ("L", "R"):
            tabs = self.tabs[self.bar]
            if len(tabs) > 1:
                i = (self.tab_of[self.bar] + (1 if b == "R" else -1)) % len(tabs)
                self.tab_of[self.bar] = i
                t = self.tab
                self.focus = "grid"
                self.row, self.col = t.row_of(t.selection)
                self._centre()
            return
        getattr(self, f"_{self.focus}_click")(b)

    def _bar_click(self, b: str) -> None:
        n = len(self.bars)
        if b == "DDOWN":
            self.bar_cursor = (self.bar_cursor + 1) % n
        elif b == "DUP":
            self.bar_cursor = (self.bar_cursor - 1) % n
        elif b == "A":
            self.active = self.bar_cursor
            self._centre()
        elif b == "DRIGHT" and self.tab.count:
            self.focus = "grid"
            self.row, self.col = self.offset, 0

    def _grid_click(self, b: str) -> None:
        t = self.tab
        if b == "DDOWN":
            if self.row == t.rows - 1:
                self.row = 0
            else:
                self.row += 1
            self.col = min(self.col, t.row_len(self.row) - 1)
            self._follow()
        elif b == "DUP":
            if self.row == 0:
                self.row = t.rows - 1
                self.col = t.row_len(self.row) - 1
            else:
                self.row -= 1
            self._follow()
        elif b == "DRIGHT":
            if self.col + 1 < t.row_len(self.row):
                self.col += 1
            else:
                self.focus = "right"
                self.right = ("palette", 0, 0) if self._right_items() else ("button", 0, 0)
        elif b == "DLEFT":
            if self.col == 0:
                self.focus = "bar"
                self.bar_cursor = self.active
            else:
                self.col -= 1
        elif b == "A":
            t.selection = t.index_of(self.row, self.col)

    def _right_click(self, b: str) -> None:
        kind, r, c = self.right
        pals = self._right_items()
        t = self.tab
        if b == "DDOWN":
            if kind == "palette":
                self.right = ("palette", r + 1, 0) if r + 1 < pals else ("button", 0, 0)
            elif kind == "button":
                self.right = ("button", r + 1, c) if r < 4 else ("reset", 0, 0)
        elif b == "DUP":
            if kind == "reset":
                self.right = ("button", 4, 0)
            elif kind == "button":
                if r > 0:
                    self.right = ("button", r - 1, c)
                elif pals:
                    self.right = ("palette", pals - 1, 0)
            elif kind == "palette" and r > 0:
                self.right = ("palette", r - 1, 0)
        elif b == "DRIGHT" and kind == "button":
            self.right = ("button", r, 1)
        elif b == "DLEFT":
            if kind == "button" and c == 1:
                self.right = ("button", r, 0)
            else:
                self.focus = "grid"
                self.row = self.offset
                self.col = t.row_len(self.row) - 1
        elif b == "A":
            if kind == "palette" and r == 1 and t.lens:
                if t.selection in self.tinted:  # greyed out otherwise: A does nothing
                    self.focus, self.pal_button = "palette", 1
                    self._palette_to(t.lens_index)
            elif kind == "palette" and t.colour:
                self.focus, self.pal_button = "palette", 0
                self._palette_to(t.colour_index)
            elif kind == "button":
                for sid, sm in t.sliders.items():
                    if sm["row"] == r:
                        v = t.values[sid] + (1 if c == 1 else -1)
                        t.values[sid] = v if sm.get("wraps") else min(max(v, 0), sm["max"])
            elif kind == "reset":
                t.values = {k: int(v.get("default", 0)) for k, v in t.sliders.items()}

    # -- palette ------------------------------------------------------------

    def _presets(self) -> tuple[int, int]:
        c = (self.tab.lens if self.pal_button == 1 else self.tab.colour) or {}
        n = c.get("presets") if isinstance(c.get("presets"), int) else 8
        return n, int(c.get("preset_cols", 1))

    def _palette_to(self, idx: int) -> None:
        n, pc = self._presets()
        if idx >= 100:
            self.pal_zone = "presets"
            self.pal_r, self.pal_c = divmod(idx - 100, pc)
        else:
            self.pal_zone = "grid"
            self.pal_r, self.pal_c = divmod(idx, 10)

    def _palette_step(self, dx: int, dy: int, stick: bool) -> None:
        n, pc = self._presets()
        prow = math.ceil(n / pc)
        if self.pal_zone == "presets":
            self.pal_r = min(max(self.pal_r + dy, 0), prow - 1)
            nc = self.pal_c + dx
            if nc >= pc:
                if stick:  # only the stick crosses from the presets into the grid
                    self.pal_zone, self.pal_c, self.pal_r = "grid", 0, min(self.pal_r, 9)
            else:
                self.pal_c = max(nc, 0)
            # presets column may be ragged
            while self.pal_zone == "presets" and self.pal_r * pc + self.pal_c >= n:
                self.pal_r -= 1
        else:
            self.pal_r = min(max(self.pal_r + dy, 0), 9)
            nc = self.pal_c + dx
            if nc < 0:
                if stick:
                    self.pal_zone, self.pal_c = "presets", pc - 1
                    self.pal_r = min(self.pal_r, prow - 1)
            else:
                self.pal_c = min(nc, 9)

    def _palette_click(self, b: str) -> None:
        moves = {"DUP": (0, -1), "DDOWN": (0, 1), "DLEFT": (-1, 0), "DRIGHT": (1, 0)}
        if b in moves:
            self._palette_step(*moves[b], stick=False)
        elif b == "A":
            n, pc = self._presets()
            idx = 100 + self.pal_r * pc + self.pal_c if self.pal_zone == "presets" else self.pal_r * 10 + self.pal_c
            if self.pal_button == 1:
                self.tab.lens_index = idx
            else:
                self.tab.colour_index = idx
        elif b == "B":
            self.focus = "right"
            self.right = ("palette", self.pal_button, 0)

    def stick(self, x: int, y: int, seconds: float) -> None:
        self.log.append(f"stick({x},{y},{seconds:.2f})")
        if self.focus != "palette":
            return
        dx = (x > 16000) - (x < -16000)
        dy = (y < -16000) - (y > 16000)  # stick up (positive y) moves up
        steps = 1 if seconds < self.hold_threshold else 40
        for _ in range(steps):
            self._palette_step(dx, dy, stick=True)

    # -- drawing ------------------------------------------------------------

    def _hex_of(self, idx: int) -> tuple[int, int, int]:
        pals = self.palettes.get("palettes") or {}
        aliases = self.palettes.get("aliases") or {}
        name = (self.tab.lens_feature if self.pal_button == 1 else self.tab.colour_feature) or self.tab.feature
        slot = name if name in pals else aliases.get(name)
        seen = set()
        while slot and slot not in seen:
            seen.add(slot)
            for e in (pals.get(slot) or {}).get("entries") or []:
                if e.get("index") == idx:
                    h = e["hex"]
                    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
            slot = (pals.get(slot) or {}).get("extends")
        return (90, 60, 40)

    def render(self, _commands=None) -> Image.Image:
        img = Image.new("RGB", (1280, 720), BG)
        d = ImageDraw.Draw(img)
        # the Mii's body at the foot of the preview (72, 60) to (520, 620): narrower and off centre turned away
        x0, x1 = (72 + 131, 72 + 297) if self.facing else (72 + 166, 72 + 250)
        d.rectangle([x0, 590, x1, 619], fill=(110, 110, 110))
        d.rectangle([0, 0, 71, 720], fill=BAR)  # the bar ends where the preview (72, 60) starts
        y = self.screen["bar_slots_y"][self.active]
        d.rectangle([12, y - 28, 72, y + 28], fill=TILE)
        if self.focus == "bar":  # the hand cursor's glove pokes out to the right of the bar
            gy = self.screen["bar_slots_y"][self.bar_cursor]
            d.rectangle([74, gy + 5, 96, gy + 40], fill=(255, 255, 255))
        t = self.tab
        tabbed = len(self.tabs[self.bar]) > 1
        if tabbed:
            x = self.tab_xs[self.bar][self.tab_of[self.bar]]
            d.rectangle([x - 25, 75, x + 25, 125], fill=ORANGE)
        g = self.screen["grid"]
        y0 = g["rows_y"]["tabbed" if tabbed else "untabbed"]
        for vis in range(VISIBLE):
            r = self.offset + vis
            if r >= t.rows:
                break
            for c in range(t.row_len(r)):
                cx, cy = g["cols_x"][c], round(y0 + vis * g["row_pitch"])
                idx = t.index_of(r, c)
                fill = None
                if idx == t.selection:
                    fill = ORANGE
                elif self.focus == "grid" and (r, c) == (self.row, self.col):
                    fill = HOVER
                if fill:
                    d.rectangle([cx - 40, cy - 40, cx + 40, cy + 40], fill=fill)
                else:
                    d.ellipse([cx - 20, cy - 25, cx + 20, cy + 25], outline=(0, 0, 0), width=3)
        if t.rows > VISIBLE:
            top, bottom = g["track"]["tabbed" if tabbed else "untabbed"]
            length = max(40, round((bottom - top) * VISIBLE / t.rows))
            y1 = top + round(self.offset / (t.rows - VISIBLE) * (bottom - top - length))
            x = g["scrollbar_x"]
            d.rectangle([x - 5, y1, x + 5, y1 + length], fill=THUMB)
        if self.focus == "palette":
            self._render_palette(d)
            return img
        b = self.screen["buttons"]
        shift = b["shift_per_extra_palette"] * max(0, t.palettes_above - 1)
        if self.focus == "right":
            kind, r, c = self.right
            if kind == "palette":
                d.rectangle([1095, 160 + 67 * r, 1265, 218 + 67 * r], fill=HOVER)
            elif kind == "button":
                x, y = b["cols_x"][c], b["rows_y"][r] + shift
                sm = next(((sid, s) for sid, s in t.sliders.items() if s["row"] == r), None)
                greyed = sm is not None and not sm[1].get("wraps") and (
                    t.values[sm[0]] <= 0 if c == 0 else t.values[sm[0]] >= sm[1]["max"])
                if greyed:  # a greyed-out button shows no highlight, only the hand's glove
                    d.rectangle([x + 5, y, x + 50, y + 38], fill=(255, 255, 255), outline=(20, 30, 60), width=3)
                else:
                    d.rectangle([x - 38, y - 28, x + 38, y + 28], fill=HOVER)
        if t.colour:
            px, py = self.screen["palette_button"]
            keep = self.pal_button
            self.pal_button = 0
            d.rectangle([px - 35, py - 15, px + 35, py + 15], fill=self._hex_of(t.colour_index))
            if t.lens:
                self.pal_button = 1
                py += self.screen.get("palette_pitch", 69)
                d.rectangle([px - 35, py - 15, px + 35, py + 15], fill=self._hex_of(t.lens_index))
            self.pal_button = keep
        for sid, sm in t.sliders.items():
            y = b["rows_y"][sm["row"]] + shift
            wraps = sm.get("wraps")
            for c, enabled in ((0, wraps or t.values[sid] > 0), (1, wraps or t.values[sid] < sm["max"])):
                if enabled:
                    x = b["cols_x"][c]
                    d.ellipse([x - 22, y - 16, x - 2, y + 2], fill=(0, 30, 80))
        return img

    def _render_palette(self, d: ImageDraw.ImageDraw) -> None:
        ps = self.screen["palette_screen"]
        d.rectangle([520, 70, 1280, 700], fill=(254, 246, 226))
        n, pc = self._presets()
        xs = ps["presets_x"] if pc == 2 else ps["presets_x"][1:]
        for i in range(n):
            r, c = divmod(i, pc)
            x, y = xs[c], round(ps["preset_y0"] + r * ps["preset_pitch"])
            d.rectangle([x - 20, y - 18, x + 20, y + 18], fill=self._hex_of(100 + i) if self._has(100 + i) else (20, 20, 20))
        (gx0, gx1), (gy0, gy1) = ps["grid_x"], ps["grid_y"]
        for i in range(100):
            r, c = divmod(i, 10)
            x, y = round(gx0 + c * (gx1 - gx0) / 9), round(gy0 + r * (gy1 - gy0) / 9)
            d.rectangle([x - 20, y - 20, x + 20, y + 20], fill=self._hex_of(i))

    def _has(self, idx: int) -> bool:
        return self._hex_of(idx) != (90, 60, 40)
