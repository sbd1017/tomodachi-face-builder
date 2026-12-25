"""Read the creator's state off a screenshot: open category, selected tab, scroll, grid cursor.

All positions come from `screen:` in menu_map.yaml (measured on the console, 1280x720). Each
reader returns None when it can't tell, so the runner can fall back to asking.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image


def _bright_tile(p) -> bool:
    return p[2] > 170  # the open category's tile is near-white; the bar itself is yellow (blue ~0)


def _selected_orange(p) -> bool:
    return p[0] > 235 and 95 < p[1] < 150 and p[2] < 50


def _hover(p) -> bool:
    return p[0] > 235 and 165 < p[1] < 215 and 45 < p[2] < 135


def _thumb(p) -> bool:
    return p[0] > 240 and 150 < p[1] < 215 and p[2] < 120


@dataclass
class GridCursor:
    row: int  # visible row (0 = top of the visible window)
    col: int
    on_selected: bool  # the cursor sits on the chosen item (no hover colour shows there)


class Vision:
    def __init__(self, screen: dict):
        self.s = screen

    def active_category(self, img: Image.Image) -> int | None:
        """Index of the open category in the left bar."""
        scores = []
        for y in self.s["bar_slots_y"]:
            px = [img.getpixel((x, yy)) for x in range(14, 70, 2) for yy in range(y - 24, y + 24, 2)]
            scores.append(sum(1 for p in px if _bright_tile(p)) / len(px))
        best = max(range(len(scores)), key=scores.__getitem__)
        return best if scores[best] > 0.4 else None

    def bar_cursor(self, img: Image.Image) -> int | None:
        """Slot the hand cursor is on in the left bar (its white glove pokes out right of the bar), or None."""
        counts = []
        for y in self.s["bar_slots_y"]:
            px = [img.getpixel((x, yy)) for x in range(74, 100, 2) for yy in range(y, min(y + 45, img.height - 1), 2)]
            counts.append(sum(1 for p in px if min(p) > 238))
        best = max(range(len(counts)), key=counts.__getitem__)
        return best if counts[best] > 40 else None

    def in_right_column(self, img: Image.Image, has_palette: bool) -> bool:
        """The cursor's hover highlight is on the right-hand column's top item: the palette button, or
        the first row of adjustment buttons when there's no colour (skin presets below it look alike)."""
        y0, y1 = (155, 225) if has_palette else (262, 318)
        n = sum(1 for x in range(1092, 1272, 3) for y in range(y0, y1, 3) if _hover(img.getpixel((x, y))))
        if n > 40:
            return True
        if has_palette:
            # A greyed-out palette button (an option with no colour) shows only the hand, whose dark
            # outline sticks out right of and below the colour swatch (swatch colours never reach there).
            pts = [(x, y) for x in range(1250, 1270, 2) for y in range(190, 230, 2)]
            pts += [(x, y) for x in range(1222, 1250, 2) for y in range(208, 230, 2)]
            return sum(1 for p in pts if max(img.getpixel(p)) < 90) >= 40
        # A greyed-out button (a slider at its lowest) shows no highlight, only the hand: look for the
        # glove's dark outline in the gap right of the top-left button and just below it.
        pts = [(x, y) for x in range(1172, 1186, 2) for y in range(262, 330, 2)]
        pts += [(x, y) for x in range(1135, 1190, 2) for y in range(318, 334, 2)]
        return sum(1 for p in pts if max(img.getpixel(p)) < 90) >= 10

    def active_tab(self, img: Image.Image, xs: list[int]) -> int | None:
        pts = [x for y in range(62, 140, 2) for x in range(420, 1180, 2) if _selected_orange(img.getpixel((x, y)))]
        if len(pts) < 20:
            return None
        cx = sum(pts) / len(pts)
        best = min(range(len(xs)), key=lambda i: abs(xs[i] - cx))
        return best if abs(xs[best] - cx) < 40 else None

    def scroll_offset(self, img: Image.Image, rows: int, tabbed: bool) -> int | None:
        """First visible row of the option grid, from the scrollbar thumb."""
        g = self.s["grid"]
        visible = g["visible_rows"]
        if rows <= visible:
            return 0
        top, bottom = g["track"]["tabbed" if tabbed else "untabbed"]
        x = g["scrollbar_x"]
        ys = [y for y in range(top - 6, bottom + 6) if _thumb(img.getpixel((x, y)))]
        if not ys:
            return None
        t0, t1 = ys[0], ys[-1]
        free = (bottom - top) - (t1 - t0)
        if free <= 0:
            return 0
        frac = min(max((t0 - top) / free, 0.0), 1.0)
        return round(frac * (rows - visible))

    def grid_cursor(self, img: Image.Image, tabbed: bool) -> GridCursor | None:
        g = self.s["grid"]
        y0 = g["rows_y"]["tabbed" if tabbed else "untabbed"]
        pitch = g["row_pitch"]
        xs = g["cols_x"]
        col_pitch = (xs[-1] - xs[0]) / (len(xs) - 1)

        def locate(test, minimum):
            pts = [(x, y) for y in range(140, 690, 3) for x in range(520, 1046, 3) if test(img.getpixel((x, y)))]
            if len(pts) < minimum:
                return None
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            col = round((cx - xs[0]) / col_pitch)
            row = round((cy - y0) / pitch)
            if not (0 <= col < len(xs) and 0 <= row < g["visible_rows"]):
                return None
            return row, col

        hit = locate(_hover, 150)
        if hit:
            return GridCursor(hit[0], hit[1], False)
        hit = locate(_selected_orange, 150)
        if hit:
            return GridCursor(hit[0], hit[1], True)
        return None

    def button_enabled(self, img: Image.Image, row: int, col: int, palettes_above: int = 1) -> bool:
        """An adjustment button is enabled when its dark-blue icon shows (greyed out at a limit)."""
        b = self.s["buttons"]
        x = b["cols_x"][col]
        y = b["rows_y"][row] + b.get("shift_per_extra_palette", 0) * max(0, palettes_above - 1)
        # top half of the button: the icon's dot can be on either side; the hand cursor sits bottom right
        px = [img.getpixel((xx, yy)) for xx in range(x - 34, x + 34) for yy in range(y - 24, y + 1)]
        return sum(1 for (r, g, bl) in px if bl > r + 30 and r < 90) > 25

    def palette_screen_colours(self, img: Image.Image) -> tuple[list[str], list[str]]:
        """(100 grid colours, preset colours) read off an open palette."""
        ps = self.s["palette_screen"]
        (gx0, gx1), (gy0, gy1) = ps["grid_x"], ps["grid_y"]

        def med(x: int, y: int) -> tuple[int, int, int]:
            pts = [img.getpixel((x + dx, y + dy)) for dx in range(-6, 7, 2) for dy in range(-6, 7, 2)]
            return tuple(sorted(p[i] for p in pts)[len(pts) // 2] for i in range(3))

        grid = []
        for r in range(10):
            for c in range(10):
                grid.append("#%02x%02x%02x" % med(round(gx0 + c * (gx1 - gx0) / 9), round(gy0 + r * (gy1 - gy0) / 9)))
        presets = []
        xs = ps["presets_x"]
        bg = med(xs[0], ps["preset_y0"])
        two_cols = abs(bg[0] - 255) + abs(bg[1] - 245) + abs(bg[2] - 230) > 40  # something drawn in the first column
        for r in range(12):
            y = round(ps["preset_y0"] + r * ps["preset_pitch"])
            row = []
            for x in (xs if two_cols else xs[1:]):
                p = med(x, y)
                if abs(p[0] - 254) + abs(p[1] - 246) + abs(p[2] - 226) < 30:  # panel background: no swatch
                    continue
                row.append("#%02x%02x%02x" % p)
            if not row:
                break
            presets += row
        return grid, presets

    def palette_open(self, img: Image.Image) -> bool:
        """The palette screen is showing: its first and last grid swatches have the expected colours."""
        corners = self.s["palette_screen"].get("corners")
        if not corners:
            return True
        grid, _ = self.palette_screen_colours(img)
        rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
        return all(sum((a - b) ** 2 for a, b in zip(rgb(grid[i]), rgb(want))) ** 0.5 < 40
                   for i, want in ((0, corners[0]), (99, corners[1])))

    def tick_box_on(self, img: Image.Image) -> bool:
        """Hair's Sub colour box: filled orange when ticked, white when not."""
        x, y = self.s["tick_box"]
        orange = 0
        for dx in (-14, -12, 12, 14):
            for dy in (-14, -12, 12, 14):
                r, g, b = img.getpixel((x + dx, y + dy))[:3]
                orange += r > 200 and b < 90 and g < 150
        return orange >= 2

    def palette_button_colour(self, img: Image.Image, button: int = 0) -> str:
        x, y = self.s["palette_button"]
        y += button * int(self.s.get("palette_pitch", 69))
        px = [img.getpixel((x + dx, y + dy)) for dx in range(-12, 13, 3) for dy in range(-6, 7, 3)]
        med = [sorted(p[i] for p in px)[len(px) // 2] for i in range(3)]
        return "#%02x%02x%02x" % tuple(med)
