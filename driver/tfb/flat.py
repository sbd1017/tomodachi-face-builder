"""Flat artwork for the face paint canvas: clean shapes in a few exact colours, drawn in canvas pixels.

For what the game's parts can't do. The game draws its parts on top of the paint, so paint sits
behind them: painted eye whites with a small dot eye for pupils, a painted muzzle under a mouth part.
Nothing here is antialiased, because every in-between colour would need a slot of its own.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

RGB = tuple[int, int, int]


def rgb(colour: str | RGB) -> RGB:
    if isinstance(colour, str):
        c = colour.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    return colour


class Flat:
    def __init__(self, size: int = 256) -> None:
        self.size = size
        self.img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def _c(self, colour) -> tuple[int, int, int, int]:
        return (*rgb(colour), 255)

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, colour) -> "Flat":
        self.d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=self._c(colour))
        return self

    def rect(self, x0: float, y0: float, x1: float, y1: float, colour) -> "Flat":
        self.d.rectangle([x0, y0, x1, y1], fill=self._c(colour))
        return self

    def poly(self, points: list[tuple[float, float]], colour) -> "Flat":
        self.d.polygon(points, fill=self._c(colour))
        return self

    def line(self, points: list[tuple[float, float]], colour, width: int = 3) -> "Flat":
        self.d.line(points, fill=self._c(colour), width=width, joint="curve")
        return self

    def arc(self, cx: float, cy: float, rx: float, ry: float, a0: float, a1: float, colour, width: int = 3) -> "Flat":
        """Angles in degrees: 0 is right, 90 is down."""
        n = max(2, int(abs(a1 - a0) / 4))
        pts = [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
                cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
        return self.line(pts, colour, width)

    def blob(self, ellipses: list[tuple[float, float, float, float]], fill, outline=None, width: int = 3) -> "Flat":
        """A union of ellipses filled in one colour, with one outline round the whole shape."""
        n = self.size
        Y, X = np.mgrid[:n, :n]
        mask = np.zeros((n, n), bool)
        for cx, cy, rx, ry in ellipses:
            mask |= ((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2 <= 1
        a = np.array(self.img)
        a[mask] = self._c(fill)
        if outline is not None:
            inner = mask.copy()
            for _ in range(width):
                inner[1:-1, 1:-1] = inner[1:-1, 1:-1] & inner[:-2, 1:-1] & inner[2:, 1:-1] & inner[1:-1, :-2] & inner[1:-1, 2:]
            a[mask & ~inner] = self._c(outline)
        self.img = Image.fromarray(a, "RGBA")
        self.d = ImageDraw.Draw(self.img)
        return self

    def clear(self, mask: np.ndarray) -> "Flat":
        a = np.array(self.img)
        a[mask] = 0
        self.img = Image.fromarray(a, "RGBA")
        self.d = ImageDraw.Draw(self.img)
        return self

    def mirror(self, axis: float = 128) -> "Flat":
        """Copy the left of the axis onto the right."""
        a = np.array(self.img)
        n = self.size
        for x in range(n):
            mx = round(2 * axis - x)
            if x < axis and 0 <= mx < n:
                a[:, mx] = a[:, x]
        self.img = Image.fromarray(a, "RGBA")
        self.d = ImageDraw.Draw(self.img)
        return self

    def colours(self) -> list[RGB]:
        a = np.array(self.img)
        return [tuple(int(v) for v in c) for c in np.unique(a[a[..., 3] > 0][:, :3], axis=0)]

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.img.save(path)
