"""Screen recognition: does a screenshot contain a calibrated header template?"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def to_gray(img: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2GRAY)


def match_score(screenshot: Image.Image, template: Image.Image, region: list[int] | None = None) -> float:
    """Best normalised correlation (-1..1) of `template` inside `screenshot` (optionally a region of it)."""
    shot = to_gray(screenshot)
    tpl = to_gray(template)
    if region:
        x, y, w, h = region
        # Give the template a little slack around its calibrated position.
        pad = 24
        x0, y0 = max(0, x - pad), max(0, y - pad)
        shot = shot[y0 : y + h + pad, x0 : x + w + pad]
    if shot.shape[0] < tpl.shape[0] or shot.shape[1] < tpl.shape[1]:
        return -1.0
    if float(tpl.std()) < 1e-3:
        # Flat template: correlation is undefined, compare mean brightness instead.
        diff = abs(float(shot.mean()) - float(tpl.mean())) / 255.0
        return 1.0 - diff
    result = cv2.matchTemplate(shot, tpl, cv2.TM_CCOEFF_NORMED)
    return float(result.max())


def crop(img: Image.Image, region: list[int]) -> Image.Image:
    x, y, w, h = region
    return img.crop((x, y, x + w, y + h))


class ScreenChecker:
    def __init__(self, screens_dir: Path, threshold: float = 0.8, region: list[int] | None = None):
        self.screens_dir = screens_dir
        self.threshold = threshold
        self.region = region

    def template_path(self, name: str) -> Path:
        return self.screens_dir / name

    def check(self, screenshot: Image.Image, template_name: str | None) -> tuple[bool | None, float | None]:
        """(matched, score). matched is None when there's no template to check against."""
        if not template_name:
            return None, None
        path = self.template_path(template_name)
        if not path.exists():
            return None, None
        tpl = Image.open(path)
        score = match_score(screenshot, tpl, self.region)
        return score >= self.threshold, score
