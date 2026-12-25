"""Fit a copy's sizes and positions to a screenshot of the Mii, by rendering candidates on the console.

The summary's Parts list (Y) shows the Mii exactly as the Features screenshots people upload do: same camera, same
size, same place. So a copy that's still on the summary can be compared with the upload's picture pixel for pixel.
Each try sets the sliders in the creator (Edit face), goes back to the summary (I'm done!), opens the Parts list
and scores the face against the upload. One slider at a time moves a step either way while the face gets closer.

The creator's own preview, on any part with Face forwards (R stick) pressed, is the same render at the same scale,
67 pixels to the right, and it holds still. So tries are scored there, without the trip to the summary, and the
Parts list is only used to line the two up at the start and to check the result at the end.

Measured on the console (2026-11-10): from the default sliders, Michael Jackson's 17 face sliders all came back to
his file's values from his upload's picture alone (7 of 17 right before), in 77 tries: 33 minutes scoring on the
Parts list, 16 scoring in the creator, about 10 seconds a try.

Safety: + is only pressed after the creator is seen on the screen (on the summary + is Add Mii), and A only when
the summary's Edit face is lit. Nothing is ever saved or added here.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from PIL import Image

from . import portrait as P
from . import shared as S

# The face in the portrait strip (portrait.cut): no clothes and little background, which only add noise.
FACE = (110, 290, 350, 550)
# What's tried, in order. Eye-detail sliders follow the eyes in the game, so they're left as they are.
ORDER = ("eyeY", "eyeX", "eyeScale", "eyeAspect", "eyeRotate",
         "eyebrowY", "eyebrowX", "eyebrowScale", "eyebrowAspect", "eyebrowRotate",
         "mouthY", "mouthScale", "mouthAspect", "noseY", "noseScale", "earY", "earScale",
         "glassY", "glassScale", "glassAspect", "moleY", "moleX", "moleScale")
NAMES = {"eyeY": "eyes up/down", "eyeX": "eyes apart", "eyeScale": "eye size", "eyeAspect": "eye stretch",
         "eyeRotate": "eye tilt", "eyebrowY": "brows up/down", "eyebrowX": "brows apart", "eyebrowScale": "brow size",
         "eyebrowAspect": "brow stretch", "eyebrowRotate": "brow tilt", "mouthY": "mouth up/down", "mouthScale": "mouth size",
         "mouthAspect": "mouth stretch", "noseY": "nose up/down", "noseScale": "nose size", "earY": "ears up/down",
         "earScale": "ear size", "glassY": "glasses up/down", "glassScale": "glasses size", "glassAspect": "glasses stretch",
         "moleY": "mole up/down", "moleX": "mole across", "moleScale": "mole size"}
MARGIN = 0.4   # a step is kept when the face gets this much closer (the Mii's idle movement is about 1 on its own)


class FitError(RuntimeError):
    pass


def creator(im: Image.Image) -> bool:
    """The Mii creator, any part open, cursor on the bar or in a grid: the yellow bar's edge and the orange I give up."""
    side, give = im.getpixel((4, 300)), im.getpixel((975, 31))
    return side[0] > 240 and side[2] < 60 and give[0] > 215 and 100 < give[1] < 170 and give[2] < 80


def summary(im: Image.Image) -> bool:
    """Does everything look good?: the orange Add Mii button."""
    p = im.getpixel((900, 630))
    return p[0] > 240 and 100 < p[1] < 160 and p[2] < 40


def edit_face_lit(im: Image.Image) -> bool:
    p = im.getpixel((620, 75))
    return p[0] > 240 and p[1] > 200 and p[2] < 130


def face(img) -> np.ndarray | None:
    """The face from a Features screenshot or the Parts list, lightly blurred, or None if the Mii isn't shown."""
    s = P.cut(np.asarray(img.convert("RGB") if isinstance(img, Image.Image) else img))
    if s is None:
        return None
    x0, y0, x1, y1 = FACE
    return cv2.GaussianBlur(s[y0:y1, x0:x1].astype(np.float32), (5, 5), 0)


PAINT_LIMIT = 0.05  # share of the face's middle a copy's face paint may cover before the fit is skipped


def paint_cover(face_paint: dict | None) -> float:
    """How much of the middle of the face (the canvas's centre, where eyes, nose and mouth sit) a spec's face paint
    covers, 0 to 1. The fit reads paint as parts: on a Mii whose drawn face covered a fifth of it (Eric Cartman) it
    shrank the eyes, brows and mouth to hide them, and got 2 sliders right instead of 6, and on one with half its face
    painted it gained nothing. Small marks such as blush stay under the limit."""
    if not face_paint or not face_paint.get("image"):
        return 0.0
    try:
        a = np.asarray(Image.open(face_paint["image"]).convert("RGBA").resize((256, 256)))[..., 3] > 0
    except (OSError, ValueError):
        return 0.0
    return float(a[64:218, 51:205].mean())


def limits(tables: dict, field: str) -> tuple[int, int] | None:
    for sls in tables["sliders"].values():
        for sl in sls.values():
            if sl["field"] == field and "k" in sl and "ring" not in sl:
                a, z = sl["k"], sl["k"] + sl["sign"] * sl["max"]
                return min(a, z), max(a, z)
    return None


class Fitter:
    def __init__(self, bot, spec: dict, tables: dict, menu_map: dict, palettes: dict | None, run_dir: Path,
                 out: Callable[[str], None] = print, frames: int = 1) -> None:
        self.bot, self.spec, self.tables, self.menu_map, self.palettes = bot, spec, tables, menu_map, palettes
        self.run_dir, self.out, self.frames = run_dir, out, frames
        self.tries = 0

    def _shot(self) -> Image.Image:
        return self.bot.screenshot().convert("RGB")

    def _wait(self, test: Callable[[Image.Image], bool], secs: float = 6.0) -> bool:
        end = time.monotonic() + secs
        while True:
            im = self._shot()
            if test(im) or time.monotonic() > end:
                return test(im)
            self.bot.pause(0.4)

    def to_creator(self) -> None:
        if not self._wait(summary):
            raise FitError("the summary isn't showing")
        self.bot.click("DUP")
        self.bot.pause(0.4)
        self.bot.click("DLEFT")
        self.bot.pause(0.4)
        if not self._wait(lambda im: summary(im) and edit_face_lit(im), 2.0):
            raise FitError("couldn't get to Edit face on the summary")
        self.bot.click("A")
        if not self._wait(creator):
            raise FitError("the creator didn't open from Edit face")

    def to_parts(self) -> None:
        if not creator(self._shot()):
            raise FitError("not in the creator, so + (which is Add Mii on the summary) wasn't pressed")
        self.bot.click("Y")  # out of a parts grid, if the cursor is in one
        self.bot.pause(0.6)
        if not creator(self._shot()):
            raise FitError("not in the creator, so + (which is Add Mii on the summary) wasn't pressed")
        self.bot.click("PLUS")  # I'm done!: back to the summary
        if not self._wait(summary):
            raise FitError("the summary didn't come back")
        self.bot.pause(0.5)
        self.bot.click("Y")  # the Parts list
        if not self._wait(lambda im: not summary(im) and P.cut(np.asarray(im)) is not None):
            raise FitError("the Parts list didn't open")
        self.bot.pause(1.0)

    def from_parts(self) -> None:
        self.bot.click("B")
        if not self._wait(summary):
            raise FitError("the summary didn't come back from the Parts list")

    def read(self, want: dict) -> dict | None:
        return S.read_live(self.bot, want, self.tables)

    def set(self, want: dict) -> list[str]:
        """Put the creator's record at `want`, checked against memory; returns what's still different."""
        from .planner import plan
        from .runner import Runner

        for _ in range(2):
            got = self.read(want)
            if got is None:
                raise FitError("couldn't read the creator's memory")
            fix = S.correction(self.spec, want, got, self.tables)
            if not fix["features"]:
                return []
            steps = plan(fix, self.menu_map, only=[k for k in self.menu_map["order"] if k in fix["features"]], palettes=self.palettes)
            Runner(self.bot, steps, self.menu_map, run_dir=self.run_dir, ask=lambda p: "", out=lambda s: None).run()
        got = self.read(want)
        return S.compare(want, got, self.tables) if got else ["unread"]

    # -- scoring in the creator: its preview, on Face with the face turned forwards, is the Parts list's render
    #    moved sideways (same scale), so tries don't need the trip to the summary and back.

    def face_bar(self) -> None:
        from .inputs import Step
        from .runner import Runner

        order = list((self.menu_map.get("bar") or {}).get("order") or [])
        steps = [Step("bar", comment="open face", category="face_shape",
                      target={"index": order.index("face"), "name": "face", "count": len(order)}),
                 Step("click", button="Y", comment="back to the bar", category="face_shape")]
        Runner(self.bot, steps, self.menu_map, run_dir=self.run_dir, ask=lambda p: "", out=lambda s: None).run()
        self.bot.click("RSTICK")  # Face forwards
        self.bot.pause(1.2)

    def calibrate(self) -> None:
        """From the summary: how the creator's preview lines up with the Parts list. Ends in the creator, on Face."""
        from .icons import _align

        self.bot.click("Y")
        if not self._wait(lambda im: not summary(im) and P.cut(np.asarray(im)) is not None):
            raise FitError("the Parts list didn't open")
        self.bot.pause(1.0)
        parts = np.asarray(self._shot()).astype(np.float32)
        m = _align(parts.astype(np.uint8))
        self.from_parts()
        self.to_creator()
        self.face_bar()
        shot = self._shot()
        try:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            shot.save(self.run_dir / "fit-creator.png")
        except OSError:
            pass
        made = np.asarray(shot).astype(np.float32)
        tmpl = parts[300:560, 110:330]  # the face on the Parts list, in screen pixels
        r = cv2.matchTemplate(made, tmpl, cv2.TM_SQDIFF)
        low, _, (x, y), _ = cv2.minMaxLoc(r)
        dx, dy = x - 110, y - 300
        err = float(np.abs(made[y:y + 260, x:x + 220] - tmpl).sum(axis=2).mean())
        if err > 45:
            raise FitError(f"the creator's preview doesn't line up with the Parts list (off by {err:.0f})")
        m = m.copy()
        m[0, 2] -= P.X0
        m[1, 2] -= P.Y0
        shift = np.array([[1, 0, -dx], [0, 1, -dy], [0, 0, 1]], dtype=np.float64)
        self.creator_matrix = (np.vstack([m, [0, 0, 1]]) @ shift)[:2]
        self.out(f"  The creator's preview lines up with the Parts list ({dx:+d}, {dy:+d} pixels; off by {err:.0f}).")

    def creator_strip(self, img: Image.Image | None = None) -> np.ndarray:
        return cv2.warpAffine(np.asarray(self._shot() if img is None else img), self.creator_matrix, (P.W, P.H), flags=cv2.INTER_AREA)

    def creator_face(self) -> np.ndarray:
        s = cv2.warpAffine(np.asarray(self._shot()), self.creator_matrix, (P.W, P.H), flags=cv2.INTER_AREA)
        x0, y0, x1, y1 = FACE
        return cv2.GaussianBlur(s[y0:y1, x0:x1].astype(np.float32), (5, 5), 0)

    def creator_score(self, target: np.ndarray) -> float:
        best = None
        for i in range(self.frames):
            if i:
                self.bot.pause(0.6)
            d = float(np.abs(self.creator_face() - target).sum(axis=2).mean())
            best = d if best is None else min(best, d)
        return best

    def score(self, target: np.ndarray, frames: int = 3) -> float:
        """On the Parts list, where the Mii sways: the best of a few frames."""
        best = None
        for i in range(frames):
            if i:
                self.bot.pause(0.6)
            f = face(self._shot())
            if f is None:
                raise FitError("the Parts list doesn't show the Mii")
            d = float(np.abs(f - target).sum(axis=2).mean())
            best = d if best is None else min(best, d)
        return best

    def fit(self, target_img, start: dict, passes: int = 2) -> tuple[dict, float]:
        """From the summary: the record (from `start`) whose render is closest to the picture. Ends on the summary
        with that record set."""
        target = face(target_img)
        if target is None:
            raise FitError("the picture doesn't show the Mii beside the panel")
        rel = set(S.relevant_fields(start, self.tables))
        order = [f for f in ORDER if f in rel and limits(self.tables, f)]
        cache: dict[tuple, float] = {}

        def evaluate(rec: dict) -> float:
            key = tuple(rec[f] for f in order)
            if key not in cache:
                left = self.set(rec)
                self.bot.click("Y")  # back to the bar
                self.bot.pause(0.3)
                self.bot.click("RSTICK")  # Face forwards: the preview the creator matrix was measured on
                self.bot.pause(1.0)
                cache[key] = self.creator_score(target)
                self.tries += 1
                if left:
                    self.out(f"    (not everything could be set: {', '.join(left)})")
            return cache[key]

        self.calibrate()
        cur = dict(start)
        best = evaluate(cur)
        self.out(f"  Fitting {len(order)} sizes and positions to the picture: {best:.1f} to start with")
        for p in range(passes):
            moved = False
            for fld in order:
                lo, hi = limits(self.tables, fld)
                for d in (1, -1):
                    stepped = False
                    while lo <= cur[fld] + d <= hi:
                        cand = dict(cur, **{fld: cur[fld] + d})
                        sc = evaluate(cand)
                        if sc >= best - MARGIN:
                            break
                        cur, best, moved, stepped = cand, sc, True, True
                        self.out(f"    {NAMES.get(fld, fld)} {cand[fld] - start[fld]:+d} from where it started: closer ({sc:.1f})")
                    if stepped:
                        break
            self.out(f"  Pass {p + 1}: {best:.1f} after {self.tries} tries")
            if not moved:
                break
        # Leave the best one set, and check it on the Parts list itself.
        self.set(cur)
        self.to_parts()
        self.final = self.score(target)
        self.from_parts()
        return cur, best


def colour_votes(made: np.ndarray, target: np.ndarray, rec: dict, tables: dict) -> dict[str, int]:
    """Hair and skin colours to try, from the picture where the copy's own render shows its hair and skin. Both are
    portrait strips (portrait.cut's coordinates). {field: raw value}, only where a clear majority disagrees."""
    grid, skin = P._palette()
    raw_grid = tables["colours"]["grid"]
    raw_skin = tables["colours"]["skin_presets"]
    idx_of = {**{r: i for i, r in enumerate(raw_grid)}}
    out: dict[str, int] = {}
    for field, cands, area in (("hairColor0", grid, (20, 150, 430, 560)), ("facelineColor", {**grid, **skin}, FACE)):
        raw = rec.get(field)
        if field == "facelineColor" and raw in raw_skin:
            cur = 100 + raw_skin.index(raw)
        else:
            cur = idx_of.get(raw)
        if cur is None or cur not in cands:
            continue
        x0, y0, x1, y1 = area
        m = made[y0:y1, x0:x1].astype(float)
        mine = np.linalg.norm(m - P._render(cands[cur]), axis=2) < P.NEAR
        if mine.sum() < 300:
            continue
        px = target[y0:y1, x0:x1].astype(float)[mine]
        votes = P._votes(px, {i: c for i, c in cands.items() if not (field == "facelineColor" and i == P.BLACK)})
        if not votes:
            continue
        best, n = votes.most_common(1)[0]
        if best != cur and n > 0.4 * mine.sum():
            out[field] = raw_grid[best] if best < 100 else raw_skin[best - 100]
    return out
