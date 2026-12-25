"""A stand-in for the game's paint editor, driven by sys-botbase touch commands.

It copies the behaviour measured on the console (docs/creator-layout.md): taps paint one canvas
pixel, drags only draw once they've moved 12 screen px from touch-down, tapping the selected colour
slot opens its colour editor, and the picker's square follows the measured (non-linear) tables.
Plain shapes only; nothing from the game.
"""

from __future__ import annotations

import colorsys
import random

from PIL import Image, ImageDraw

ORANGE = (255, 183, 0)
CREAM = (255, 242, 203)
RING = (250, 130, 0)
ORANGE_TAB = (255, 129, 0)
FACE = (246, 219, 192)  # a skin colour, as the Mii's head shows under an empty canvas
DEFAULT_SLOTS = [(0, 0, 0), (255, 255, 255), (139, 90, 26), (220, 40, 10), (250, 170, 40),
                 (150, 210, 20), (0, 150, 20), (0, 70, 190), (100, 0, 200)]


def _interp_value(table, pos):
    """Value at `pos` in a [position, value] table (positions ascending)."""
    if pos <= table[0][0]:
        return table[0][1]
    for (p1, v1), (p2, v2) in zip(table, table[1:]):
        if p1 <= pos <= p2:
            return v1 + (pos - p1) * (v2 - v1) / (p2 - p1)
    return table[-1][1]


class PaintSim:
    # The console's screenshots are quality-90 JPEGs that halve colour only vertically, in row pairs
    # the canvas lines up with, so each canvas pixel keeps its colour; 4:4:4 is the nearest PIL has.
    jpeg_options = {"quality": 90, "subsampling": 0}

    def __init__(self, pcfg: dict, drop_rate: float = 0.0, seed: int = 1, face=None):
        self.c = pcfg
        n = pcfg["canvas"]["size"]
        self.canvas: list[list[tuple | None]] = [[None] * n for _ in range(n)]
        self.slots = list(DEFAULT_SLOTS)
        self.selected = 0
        self.pen_selected = True
        self.pen_size = 3
        self.hard_pen = True
        self.screen = "paint"  # paint | pen_menu | colour_editor | creator
        self.picker = False
        self.hue = 0.0
        self.thumb = 700
        self.nudge = 5
        self.rng = random.Random(seed)
        self.drop_rate = drop_rate  # chance a tap or drag is lost (to test the check-and-fix pass)
        self.log: list[str] = []
        self.face = face  # (x0, y0, x1, y1) in canvas px: an oval "head" that shows where unpainted

    # -- input

    def command(self, line: str) -> None:
        parts = line.split()
        if not parts:
            return
        if parts[0] == "click":
            self.click(parts[1])
        elif parts[0] == "touch":
            nums = list(map(int, parts[1:]))
            for i in range(0, len(nums) - 1, 2):
                self.tap(nums[i], nums[i + 1])
        elif parts[0] == "touchDraw":
            nums = list(map(int, parts[1:]))
            self.drag(list(zip(nums[::2], nums[1::2])))

    def click(self, b: str) -> None:
        self.log.append(b)
        if b in ("ZL", "ZR") and self.screen == "colour_editor" and self.picker:
            self.hue = (self.hue + (self.nudge if b == "ZL" else -self.nudge)) % 360
        if b == "B" and self.screen in ("pen_menu", "colour_editor"):
            self.screen = "paint"
        elif b == self.c["done"] and self.screen == "paint":
            self.screen = "creator"

    def _cell(self, x: int, y: int):
        cv = self.c["canvas"]
        cx, cy = (x - cv["x0"]) // cv["scale"], (y - cv["y0"]) // cv["scale"]
        if 0 <= cx < cv["size"] and 0 <= cy < cv["size"]:
            return cx, cy
        return None

    def _paint(self, cell) -> None:
        cx, cy = cell
        self.canvas[cy][cx] = self.slots[self.selected]

    def tap(self, x: int, y: int) -> None:
        self.log.append(f"tap {x} {y}")
        if self.screen == "paint":
            sx = self.c["slots_x"]
            for i, sy in enumerate(self.c["slots_y"]):
                if abs(x - sx) < 28 and abs(y - sy) < 26:
                    if i == self.selected:
                        self.screen, self.picker = "colour_editor", False
                    self.selected = i
                    return
            px, py = self.c["pen_tool"]
            if abs(x - px) < 34 and abs(y - py) < 34:
                if self.pen_selected:
                    self.screen = "pen_menu"
                self.pen_selected = True
                return
            cell = self._cell(x, y)
            if cell and self.pen_selected and self.rng.random() >= self.drop_rate:
                self._paint(cell)
        elif self.screen == "pen_menu":
            pm = self.c["pen_menu"]
            # Tapping the option that's already chosen closes the menu, as on the console.
            if abs(x - pm["size_1px"][0]) < 30 and abs(y - pm["size_1px"][1]) < 30:
                if self.pen_size == 1:
                    self.screen = "paint"
                self.pen_size = 1
            if abs(x - pm["hard_pen"][0]) < 70 and abs(y - pm["hard_pen"][1]) < 25:
                if self.hard_pen:
                    self.screen = "paint"
                self.hard_pen = True
        elif self.screen == "colour_editor":
            ce, pk = self.c["colour_editor"], self.c["picker"]
            if abs(x - ce["picker_tab"][0]) < 110 and abs(y - ce["picker_tab"][1]) < 30:
                self.picker = True
            elif self.picker and abs(y - pk["hue_y"]) < 16 and 440 <= x <= 960:
                if abs(x - self.thumb) > 25:  # a tap on the wide handle doesn't move it
                    self.thumb = x
                    self.hue = _interp_value(pk["hue"], x)
            elif self.picker and 420 <= x <= 985 and 250 <= y <= 555:  # taps outside the square do nothing
                self._sv = (x, y)
                self._apply_sv()  # the swatch only shows a new hue once the square is tapped

    def _apply_sv(self) -> None:
        if not hasattr(self, "_sv"):
            return
        pk = self.c["picker"]
        s = _interp_value(pk["saturation"], self._sv[0])
        v = _interp_value(pk["brightness"], self._sv[1])
        r, g, b = colorsys.hsv_to_rgb((self.hue % 360) / 360, s, v)
        self.slots[self.selected] = (round(r * 255), round(g * 255), round(b * 255))

    def drag(self, pts: list[tuple[int, int]]) -> None:
        self.log.append(f"drag {pts[0]}..{pts[-1]}")
        if self.screen != "paint" or not pts or self.rng.random() < self.drop_rate:
            return
        start = self._cell(*pts[0])
        if start:
            self._paint(start)
        moving = False
        prev = pts[0]
        for p in pts[1:]:
            if not moving and max(abs(p[0] - pts[0][0]), abs(p[1] - pts[0][1])) < 12:
                continue  # inside the dead zone: nothing drawn yet
            if not moving:
                moving, prev = True, pts[0]
            self._line(prev, p)
            prev = p

    def _line(self, a, b) -> None:
        steps = max(abs(b[0] - a[0]), abs(b[1] - a[1]), 1)
        for i in range(steps + 1):
            cell = self._cell(round(a[0] + (b[0] - a[0]) * i / steps), round(a[1] + (b[1] - a[1]) * i / steps))
            if cell:
                self._paint(cell)

    def _on_face(self, x: int, y: int) -> bool:
        if not self.face:
            return False
        x0, y0, x1, y1 = self.face
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1

    # -- screen

    def render(self, _commands=None) -> Image.Image:
        img = Image.new("RGB", (1280, 720), CREAM)
        d = ImageDraw.Draw(img)
        if self.screen == "creator":
            return img
        dim = self.screen == "colour_editor"
        d.rectangle([0, 0, 1280, 110], fill=(127, 90, 0) if dim else ORANGE)
        d.rectangle([720, 25, 790, 95], fill=(255, 129, 0) if self.pen_selected else (255, 255, 255))
        cv = self.c["canvas"]
        n, s = cv["size"], cv["scale"]
        for y in range(n):
            for x in range(n):
                col = self.canvas[y][x] or (FACE if self._on_face(x, y) else
                                            (201, 205, 204) if ((x // 6) + (y // 6)) % 2 else (232, 236, 235))
                d.rectangle([cv["x0"] + s * x, cv["y0"] + s * y, cv["x0"] + s * x + s - 1, cv["y0"] + s * y + s - 1], fill=col)
        sx = self.c["slots_x"]
        for i, sy in enumerate(self.c["slots_y"]):
            d.ellipse([sx - 30, sy - 26, sx + 30, sy + 26], fill=RING if i == self.selected else (255, 255, 255))
            d.ellipse([sx - 22, sy - 20, sx + 26, sy + 22], fill=self.slots[i])
        if self.screen == "pen_menu":
            pm = self.c["pen_menu"]
            d.rectangle([310, 120, 970, 690], fill=(255, 247, 211))
            d.rectangle([385, 383, 630, 413], fill=(254, 225, 145))
            for x, y in pm["unticked"]:
                d.rectangle([x - 12, y - 12, x + 12, y + 12], fill=(255, 255, 255))
            hx, hy = pm["hard_pen"]
            d.rectangle([hx - 70, hy - 25, hx + 70, hy + 25], fill=RING if self.hard_pen else (255, 255, 255))
            tx, ty = pm["size_1px"]
            d.rectangle([tx - 30, ty - 30, tx + 30, ty + 30], fill=RING if self.pen_size == 1 else (255, 255, 255))
        if self.screen == "colour_editor":
            d.rectangle([230, 120, 1160, 710], fill=(255, 247, 211))
            mx, my = self.c["colour_editor"]["marker"]
            d.rectangle([mx - 12, my - 12, mx + 12, my + 12], fill=(0, 33, 58))
            px, py = self.c["colour_editor"]["picker_marker"]
            d.rectangle([px - 20, py - 12, px + 20, py + 12], fill=ORANGE_TAB if self.picker else (255, 220, 120))
            for i, sy in enumerate(self.c["slots_y"]):  # the slots stay bright over the editor
                d.ellipse([sx - 30, sy - 26, sx + 30, sy + 26], fill=RING if i == self.selected else (255, 255, 255))
                d.ellipse([sx - 22, sy - 20, sx + 26, sy + 22], fill=self.slots[i])
        return img
