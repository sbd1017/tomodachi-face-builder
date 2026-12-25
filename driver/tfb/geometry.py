"""Where parts land on the paint canvas, and which sliders put a part where you want it.

The numbers were measured on the console (config/part_geometry.yaml). Canvas positions don't depend
on the face shape: it slides parts and paint together. Sizes come from each option's box at its
default sliders, so sizes other than the default are close but not exact.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import config as cfg

MIRROR_X = 128.0  # paired parts mirror about this canvas column


@dataclass
class Box:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def w(self) -> float:
        return self.x1 - self.x0

    @property
    def h(self) -> float:
        return self.y1 - self.y0


class Geometry:
    def __init__(self, data: dict | None = None, menu_map: dict | None = None) -> None:
        self.d = data or cfg.load_yaml(cfg.CONFIG / "part_geometry.yaml")
        self.map = menu_map or cfg.load_yaml(cfg.MENU_MAP)

    def _slider(self, feature: str, sid: str) -> tuple[dict, dict]:
        return self.d["sliders"][feature][sid], self.map["features"][feature]["sliders"][sid]

    def box(self, feature: str, option: int, sliders: dict | None = None) -> Box:
        """The part's box on the canvas (the left one of a pair)."""
        x0, y0, x1, y1 = self.d["options"][feature][option]
        cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        for sid, value in (sliders or {}).items():
            if sid not in self.d["sliders"][feature]:
                continue
            g, s = self._slider(feature, sid)
            steps = value - s["default"]
            cx += g["dx"] * steps
            cy += g["dy"] * steps
            w *= g["w"][value] / g["w"][s["default"]]
            h *= g["h"][value] / g["h"][s["default"]]
        return Box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)

    def mirrored(self, box: Box) -> Box:
        return Box(2 * MIRROR_X - box.x1, box.y0, 2 * MIRROR_X - box.x0, box.y1)

    def fit(self, feature: str, option: int, cx: float, cy: float, w: float | None = None) -> dict:
        """Slider values that put the part's centre at (cx, cy) and, if given, make it w wide."""
        have = self.d["sliders"][feature]
        sliders: dict = {}
        if w is not None and "size" in have:
            _, s = self._slider(feature, "size")
            base = self.box(feature, option).w
            sliders["size"] = min(range(s["max"] + 1), key=lambda v: abs(base * have["size"]["w"][v] / have["size"]["w"][s["default"]] - w))
        for sid, axis, want in (("vertical", "y", cy), ("spacing", "x", cx)):
            if sid not in have:
                continue
            g, s = self._slider(feature, sid)
            box = self.box(feature, option, sliders)
            step = g["dy"] if axis == "y" else g["dx"]
            now = box.cy if axis == "y" else box.cx
            sliders[sid] = max(0, min(s["max"], s["default"] + round((want - now) / step)))
        return sliders
