"""Face paint: turn an image into the game's 256x256 paint layer, then draw it by touch.

The paint editor (Face paint > Add face paint) is driven with sys-botbase's touch commands. What the
game needs, measured on the console (docs/creator-layout.md, `paint:` in menu_map.yaml):

- canvas pixel (x, y) is screen (x0 + 2x, y0 + 2y); a tap paints exactly that pixel;
- drags only draw once they've moved 12 screen px from touch-down, after
  which even 1 px steps draw exactly, so one touch can snake through a whole patch of a colour;
- tapping the selected colour slot opens its colour editor, so the selected slot is read first;
- the colour picker isn't linear: its measured tables give a first guess, then the slot's swatch
  (which matches the paint) corrects it.

Nothing here saves the Mii: the paint editor's "I'm done!" only applies the paint to the creator,
and `Painter.finish` asks before pressing it.
"""

from __future__ import annotations

import base64
import colorsys
import io
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from PIL import Image

TRANSPARENT = -1
RGB = tuple[int, int, int]


class PaintError(RuntimeError):
    pass


# ---------------------------------------------------------------- the layer


@dataclass
class Layer:
    """A paint layer: one colour index per canvas pixel (TRANSPARENT = leave unpainted)."""

    size: int
    grid: list[list[int]]
    colours: list[RGB]
    pen: int = 1  # the square pen it's drawn with: the grid is in blocks of pen x pen, lined up on multiples of pen

    def counts(self) -> Counter:
        return Counter(v for row in self.grid for v in row if v != TRANSPARENT)

    def painted(self) -> int:
        return sum(self.counts().values())


def load_image(source: str | Path, base: Path | None = None) -> Image.Image:
    """An image from a file path (relative to `base`) or a data: URL (as the web app saves it)."""
    s = str(source)
    if s.startswith("data:"):
        return Image.open(io.BytesIO(base64.b64decode(s.split(",", 1)[1])))
    path = Path(s)
    if not path.is_absolute() and base is not None:
        path = base / path
    return Image.open(path)


def make_layer(img: Image.Image, max_colours: int = 9, size: int = 256, smooth: int = 1,
               alpha_threshold: int = 128, cover: np.ndarray | None = None, pen: int = 1) -> Layer:
    """Fit the image into a size x size square (keeping its shape; the rest is transparent), keep
    pixels at least `alpha_threshold` opaque, and reduce them to at most `max_colours` colours (a
    picture that already has few enough keeps its exact colours).
    `smooth` passes of a 3x3 majority filter remove lone specks, which would each cost a tap.
    `cover` (a head_mask) fills the picture's see-through parts that would show the Mii's head.
    `pen` > 1 works out the picture in blocks that size, to draw with a bigger square pen: a pen of 3
    takes about half the time for a blockier picture. The grid stays size x size."""
    if pen > 1:
        fitted = _fit(img, size, cover, alpha_threshold)
        flat = len(np.unique(np.asarray(fitted)[np.asarray(fitted)[..., 3] >= alpha_threshold][:, :3], axis=0)) <= max_colours
        small = fitted.resize((size // pen, size // pen), Image.NEAREST if flat else Image.LANCZOS)  # flat art keeps its colours
        coarse = make_layer(small, max_colours, size // pen, smooth, alpha_threshold)
        rows = [[v for v in row for _ in range(pen)] + [TRANSPARENT] * (size % pen) for row in coarse.grid for _ in range(pen)]
        rows += [[TRANSPARENT] * size for _ in range(size % pen)]
        return Layer(size, rows, coarse.colours, pen)
    img = img.convert("RGBA")
    if img.size != (size, size):
        scale = min(size / img.width, size / img.height)
        w, h = max(1, round(img.width * scale)), max(1, round(img.height * scale))
        resized = img.resize((w, h), Image.LANCZOS)
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        img.paste(resized, ((size - w) // 2, (size - h) // 2))
    if cover is not None:
        img = cover_head(img, cover, alpha_threshold)
    arr = np.asarray(img, dtype=np.float64)
    mask = arr[..., 3] >= alpha_threshold
    grid = [[TRANSPARENT] * size for _ in range(size)]
    if not mask.any():
        return Layer(size, grid, [])
    rgb = arr[..., :3][mask]
    exact, inverse = np.unique(rgb, axis=0, return_inverse=True)
    if len(exact) <= max_colours:  # flat artwork: its colours are the point, so keep them as they are
        labels, pal = inverse.ravel(), exact
    else:
        if max_colours > 9:  # a photo at full detail: its fine noise only costs taps
            rgb = _calm_noise(arr[..., :3], mask)[mask]
            labels, pal = _kmeans_photo(rgb, max_colours)
        else:
            labels, pal = _kmeans_colours(rgb, max(1, max_colours))
    ys, xs = np.nonzero(mask)
    for x, y, i in zip(xs.tolist(), ys.tolist(), labels.tolist()):
        grid[y][x] = i
    for _ in range(max(0, smooth)):
        grid = _majority(grid)
    used = Counter(v for row in grid for v in row if v != TRANSPARENT)
    order = [i for i, _ in used.most_common()]  # most-used colour first: it goes on slot 1
    remap = {old: new for new, old in enumerate(order)}
    grid = [[remap.get(v, TRANSPARENT) for v in row] for row in grid]
    colours = [tuple(int(round(c)) for c in pal[i]) for i in order]
    return Layer(size, grid, colours)  # type: ignore[arg-type]


def _fit(img: Image.Image, size: int, cover: np.ndarray | None, alpha_threshold: int) -> Image.Image:
    """The picture at full canvas size with the head covered, ready to shrink to a bigger pen's blocks."""
    img = img.convert("RGBA")
    if img.size != (size, size):
        scale = min(size / img.width, size / img.height)
        w, h = max(1, round(img.width * scale)), max(1, round(img.height * scale))
        resized = img.resize((w, h), Image.LANCZOS)
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        img.paste(resized, ((size - w) // 2, (size - h) // 2))
    return cover_head(img, cover, alpha_threshold) if cover is not None else img


def _calm_noise(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """An edge-keeping blur, so skin and bread don't scatter into specks. Compared on a face and a burger: about
    the same match to the photo, up to 9% quicker, and smoother to look at. The see-through parts first
    take their nearest painted colour, or the picture's outline would pick up a dark rim."""
    _, nearest = cv2.distanceTransformWithLabels((~mask).astype(np.uint8), cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
    colour_of = np.zeros((nearest.max() + 1, 3))
    colour_of[nearest[mask]] = rgb[mask]
    filled = colour_of[nearest].astype(np.uint8)
    return cv2.bilateralFilter(filled, 5, 18, 4).astype(np.float64)


CHECKER = ((201, 205, 204), (232, 236, 235))  # the empty canvas's two greys, on the console


def head_mask(screen: Image.Image, pcfg: dict) -> np.ndarray:
    """Canvas pixels (size x size, True/False) where the Mii's head shows through, from a screenshot
    of the paint editor before painting: whatever isn't the empty canvas's checkerboard, so it works
    for any skin colour."""
    cv = pcfg["canvas"]
    n, s = cv["size"], cv["scale"]
    a = np.asarray(screen.convert("RGB"), dtype=np.float64)
    c = a[cv["y0"]: cv["y0"] + s * n, cv["x0"]: cv["x0"] + s * n]
    off = np.min([np.linalg.norm(c - np.array(g), axis=-1) for g in CHECKER], axis=0)
    # Every screen pixel of a cell must be off the checkerboard: the JPEG bleeds the cream frame just
    # outside the canvas into its edge row. Then keep the biggest blob, the head.
    head = (off.reshape(n, s, n, s).min(axis=(1, 3)) > 10).astype(np.uint8)
    head = cv2.morphologyEx(head, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(head, connectivity=4)
    if count <= 1:
        return np.zeros((n, n), bool)
    return labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))


def _pull_up(pic: np.ndarray, mask: np.ndarray, alpha_threshold: int, ears: float) -> np.ndarray:
    """Stretch the top of the picture, column by column, until it covers the head. A Mii's head is
    taller than a cat's: the picture stays as it is from about eye level down, the forehead's real
    fur and stripes reach the crown, and the ears stay where they are. `ears` (0-1) also lifts the
    notches between the ears and the head, so the crown doesn't stand up on its own as a bump."""
    n = pic.shape[0]
    opaque = pic[..., 3] >= alpha_threshold
    if not opaque.any():
        return pic
    missing = n * 2.0
    top = np.where(opaque.any(axis=0), np.argmax(opaque, axis=0), missing)
    head_top = np.where(mask.any(axis=0), np.argmax(mask, axis=0), missing)
    outline = np.minimum(top, head_top)
    cols = np.nonzero(outline < missing)[0]
    hull: list[tuple[int, float]] = []  # the outline's upper hull: its top with the notches filled in
    for p in ((int(x), float(outline[x])) for x in cols):
        while len(hull) >= 2 and ((hull[-1][1] - hull[-2][1]) * (p[0] - hull[-2][0])
                                  >= (p[1] - hull[-2][1]) * (hull[-1][0] - hull[-2][0])):
            hull.pop()
        hull.append(p)
    filled = np.interp(np.arange(n), [h[0] for h in hull], [h[1] for h in hull])
    target = outline * (1 - ears) + filled * ears
    smooth = cv2.GaussianBlur(np.where(outline < missing, target, 0).reshape(1, -1).astype(np.float32), (0, 0), 3).ravel()
    target = np.minimum(smooth, target)
    middle = np.arange(n * 2 // 5, n * 3 // 5)
    rows = np.nonzero(opaque.any(axis=1))[0]
    if not (top[middle] < missing).any():
        return pic
    crown = int(np.median(top[middle][top[middle] < missing]))
    anchor = crown + int(0.42 * (rows[-1] - crown))  # about eye level
    out = pic.copy()
    ys = np.arange(n, dtype=np.float64)
    for x in cols:
        if top[x] >= anchor or target[x] >= top[x]:
            continue
        src = np.interp(ys, [target[x], anchor, n - 1], [top[x], anchor, n - 1])
        for c in range(4):
            out[:, x, c] = np.interp(src, ys, pic[:, x, c].astype(np.float64))
        out[ys < target[x], x, 3] = 0
    return out


def cover_head(img: Image.Image, mask: np.ndarray, alpha_threshold: int = 128, ears: float = 0.15) -> Image.Image:
    """Fit a picture to the Mii's head, so the bare head doesn't show through its see-through parts
    (a cat cut-out stops at its forehead; the Mii's head is taller). Stretches the forehead up to
    the crown (_pull_up); any gap left is filled by mirroring the picture below it, then inpainting."""
    pic = np.array(img.convert("RGBA"))
    if not (mask & (pic[..., 3] < alpha_threshold)).any():
        return img
    pic = _pull_up(pic, mask, alpha_threshold, ears)
    opaque = pic[..., 3] >= alpha_threshold
    hole = mask & ~opaque
    rgb = pic[..., :3].copy()
    done = np.zeros_like(hole)
    h = pic.shape[0]
    for y, x in zip(*np.nonzero(hole)):
        below = np.nonzero(opaque[y:, x])[0]
        if not len(below):
            continue
        edge = y + below[0]
        src = 2 * edge - y
        if src < h and opaque[src, x]:
            rgb[y, x] = pic[src, x, :3]
            done[y, x] = True
    rest = hole & ~done
    if rest.any():
        rgb = cv2.inpaint(rgb, rest.astype(np.uint8), 5, cv2.INPAINT_TELEA)
    pic[..., :3] = rgb
    pic[hole, 3] = 255
    return Image.fromarray(pic, "RGBA")


def _lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0-255, shape (n, 3)) to CIE Lab (D65)."""
    c = rgb / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]).T
    xyz /= np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)


def _kmeans_colours(rgb: np.ndarray, k: int, iterations: int = 20, restarts: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Reduce colours with k-means in Lab. Colourful pixels weigh more, so small but vivid parts
    (a cat's green eyes, a pink nose) get colours of their own instead of the commonest greys
    taking every slot. Returns each pixel's colour index and the colours (mean RGB)."""
    lab = _lab(rgb)
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    weight = 1.0 + (chroma / 10.0) ** 2
    feats = lab * np.array([1.0, 1.3, 1.3])
    rng = np.random.default_rng(7)
    best, best_err = None, np.inf
    for _ in range(restarts):  # k-means depends on where it starts; keep the best of a few
        # k-means++ seeding, weighted
        centres = [feats[rng.choice(len(feats), p=weight / weight.sum())]]
        for _ in range(1, min(k, len(feats))):
            d = np.min(((feats[:, None, :] - np.array(centres)[None]) ** 2).sum(-1), axis=1) * weight
            if d.sum() <= 0:
                break
            centres.append(feats[rng.choice(len(feats), p=d / d.sum())])
        cen = np.array(centres)
        for _ in range(iterations):
            lab_idx = np.argmin(((feats[:, None, :] - cen[None]) ** 2).sum(-1), axis=1)
            new = np.array([np.average(feats[lab_idx == j], axis=0, weights=weight[lab_idx == j])
                            if (lab_idx == j).any() else cen[j] for j in range(len(cen))])
            if np.allclose(new, cen):
                break
            cen = new
        dist = ((feats[:, None, :] - cen[None]) ** 2).sum(-1)
        err = float((dist.min(axis=1) * weight).sum())
        if err < best_err:
            best, best_err = dist.argmin(axis=1), err
    lab_idx = best
    pal = np.array([rgb[lab_idx == j].mean(axis=0) if (lab_idx == j).any() else [0, 0, 0] for j in range(len(cen))])
    return lab_idx, pal


def _kmeans_photo(rgb: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Colours for a photo with plenty to spare. _kmeans_colours favours vivid pixels so a small green eye gets one of
    9 colours, but that leaves skin in blotches. Here every pixel counts the same, with hue counting a bit more than
    lightness. Compared on three faces and a burger: closer to the photo, usually no slower."""
    lab = _lab(rgb)
    feats = (lab * np.array([1.0, 1.6, 1.6])).astype(np.float32)
    rng = np.random.default_rng(7)
    sample = feats[rng.choice(len(feats), min(8000, len(feats)), replace=False)]
    cv2.setRNGSeed(7)
    k = min(k, len(sample))
    _, _, centres = cv2.kmeans(sample, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.2), 3, cv2.KMEANS_PP_CENTERS)
    labels = np.zeros(len(feats), dtype=np.int64)
    for start in range(0, len(feats), 20000):  # in pieces: every pixel against every centre adds up
        labels[start:start + 20000] = ((feats[start:start + 20000, None, :] - centres[None]) ** 2).sum(-1).argmin(1)
    pal = np.array([rgb[labels == j].mean(axis=0) if (labels == j).any() else [0, 0, 0] for j in range(k)])
    return labels, pal


def _majority(grid: list[list[int]]) -> list[list[int]]:
    """Each pixel takes the commonest value of its 3x3 neighbourhood when that value has 5+ votes.
    A painted pixel is only left unpainted when it's a speck (2 painted neighbours at most): the corner
    of a filled area has 3, and a cover or frame would otherwise lose its corners."""
    n = len(grid)
    out = [row[:] for row in grid]
    for y in range(n):
        for x in range(n):
            near = [grid[yy][xx] for yy in range(max(0, y - 1), min(n, y + 2)) for xx in range(max(0, x - 1), min(n, x + 2))]
            v, c = Counter(near).most_common(1)[0]
            if c < 5:
                continue
            if v == TRANSPARENT and grid[y][x] != TRANSPARENT and sum(p != TRANSPARENT for p in near) - 1 > 2:
                continue
            out[y][x] = v
    return out


def render(layer: Layer, scale: int = 2, checker: tuple[RGB, RGB] = ((202, 202, 202), (232, 232, 232))) -> Image.Image:
    """A preview of the layer as the canvas will show it."""
    n = layer.size
    img = Image.new("RGB", (n, n))
    p = img.load()
    for y in range(n):
        for x in range(n):
            v = layer.grid[y][x]
            p[x, y] = layer.colours[v] if v != TRANSPARENT else checker[((x // 6) + (y // 6)) % 2]
    return img.resize((n * scale, n * scale), Image.NEAREST)


# ---------------------------------------------------------------- strokes


Stroke = list[tuple[int, int]]  # touch points in canvas px, one touch from first to last; a single point is a tap
MAX_STROKE = 180  # touch points in one touchDraw: 200 has been tried, and a long command risks sys-botbase's buffer


def plan_strokes(layer: Layer, min_drag: int = 7) -> dict[int, list[Stroke]]:
    """Strokes for each colour, in drawing order (colour 0 first). A bigger pen's are in the top left
    corners of its blocks.

    One touch can go on for a long way, snaking from row to row through 1 px steps, and that costs
    one touch point per 42 ms against about 58 ms for a tap and more for a fresh stroke. So a stroke
    keeps going as long as it can reach more of its colour, over pixels that are its colour or that
    a later colour paints anyway (the commonest colour goes first, so it can run under the rest).
    The game ignores a touch until it's `min_drag` - 1 px from where it came down, then draws one
    straight line from there, so each stroke opens with a straight run that long. Whatever no stroke
    can reach is tapped."""
    pen = layer.pen
    n = layer.size // pen
    cells = [row[:n * pen:pen] for row in layer.grid[:n * pen:pen]]
    planned = {k: _colour_strokes(cells, k, -(-(min_drag - 1) // pen)) for k in range(len(layer.colours))}
    return {k: [[(x * pen, y * pen) for x, y in st] for st in strokes] for k, strokes in planned.items()}


def _colour_strokes(grid: list[list[int]], k: int, dead: int) -> list[Stroke]:
    size = len(grid)
    need = [[v == k for v in row] for row in grid]
    free = [[v != TRANSPARENT and v >= k for v in row] for row in grid]
    left = [sum(row) for row in need]

    def span(x: int, y: int) -> tuple[int, int]:
        """The stretch of row y a stroke at x can move along."""
        row, a, b = free[y], x, x
        while a > 0 and row[a - 1]:
            a -= 1
        while b < size - 1 and row[b + 1]:
            b += 1
        return a, b

    def next_row(x: int, y: int, a: int, b: int) -> tuple[int, int, int] | None:
        """Where to step off this stretch (a..b of row y) to a row above or below with work to do: (leave at, arrive at, row)."""
        for ny in (y + 1, y - 1):
            if not 0 <= ny < size or not left[ny]:
                continue
            best = None
            i = max(0, a - 1)
            while i <= min(size - 1, b + 1):
                if not free[ny][i]:
                    i += 1
                    continue
                c, d = span(i, ny)
                if any(need[ny][c:d + 1]):
                    arrive = min(max(x, max(c, a - 1)), min(d, b + 1))
                    leave = min(max(arrive, a), b)
                    if best is None or abs(leave - x) < abs(best[0] - x):
                        best = (leave, arrive, ny)
                i = d + 1
            if best:
                return best
        return None

    def walk(x: int, y: int, points: Stroke) -> None:
        """Carry the stroke on through everything it can reach."""
        while len(points) < MAX_STROKE:
            a, b = span(x, y)
            todo = [i for i in range(a, b + 1) if need[y][i]] if left[y] else []
            if todo:
                near, far = (todo[0], todo[-1]) if abs(x - todo[0]) <= abs(x - todo[-1]) else (todo[-1], todo[0])
                for end in (far,) if x <= todo[0] or x >= todo[-1] else (near, far):
                    points.append((end, y))
                    x = end
                for i in todo:
                    need[y][i] = False
                left[y] -= len(todo)
            step = next_row(x, y, a, b)
            if not step:
                return
            leave, x, y = step
            if leave != points[-1][0]:
                points.append((leave, points[-1][1]))
            points.append((x, y))
            if need[y][x]:
                need[y][x] = False
                left[y] -= 1

    strokes: list[Stroke] = []
    for y0 in range(size):
        x0 = 0
        while left[y0] and x0 < size:
            if not need[y0][x0]:
                x0 += 1
                continue
            a, b = span(x0, y0)
            if b >= x0 + dead:  # the opening has to be straight: the game ignores a touch until it's this far off,
                x1 = x0 + dead  # then draws one straight line from touch-down to wherever it's got to
            elif a <= x0 - dead:
                x1 = x0 - dead
            else:
                x0 += 1  # no room to start here, though a stroke from elsewhere may reach it
                continue
            for i in range(min(x0, x1), max(x0, x1) + 1):
                if need[y0][i]:
                    need[y0][i] = False
                    left[y0] -= 1
            points: Stroke = [(x0, y0), (x1, y0)]
            walk(x1, y0, points)
            strokes.append(points)
    taps = [[(x, y)] for y in range(size) for x in range(size) if need[y][x]]
    return strokes + taps


def _touch_points(stroke: Stroke, pen: int, max_step: int, scale: int = 2) -> int:
    """Touch points a stroke sends: long moves are split, and the last point is repeated."""
    reach = max_step // scale
    return 1 + 1 + sum((max(abs(b[0] - a[0]), abs(b[1] - a[1])) - 1) // reach for a, b in zip(stroke, stroke[1:]) if a != b) + len(stroke) - 1


def stroke_counts(strokes: dict[int, list[Stroke]]) -> tuple[int, int]:
    """(drags, taps) the strokes will take."""
    drags = sum(1 for sts in strokes.values() for st in sts if len(st) > 1)
    taps = sum(1 for sts in strokes.values() for st in sts if len(st) == 1)
    return drags, taps


def estimate_seconds(strokes: dict[int, list[Stroke]], pcfg: dict, pen: int = 1) -> float:
    st = pcfg["stroke"]
    drags, taps = stroke_counts(strokes)
    samples = sum(_touch_points(s, pen, st["max_step"]) for sts in strokes.values() for s in sts if len(s) > 1)
    colours = sum(1 for sts in strokes.values() if sts)
    # A tap can't land faster than about 0.058 s, and a colour takes about 15 s to set.
    return samples * st["point_ms"] / 1000 + drags * st["stroke_gap"] + taps * max(st["tap_gap"], 0.058) + colours * 15


# ---------------------------------------------------------------- the editor


def _orange(px) -> bool:
    """The orange of a chosen option, slot ring or tool."""
    r, g, b = px[:3]
    return r > 230 and 100 < g < 160 and b < 60


def _interp(table: list[list[float]], v: float) -> float:
    """Position for value v in a [position, value] table whose values are monotonic."""
    for (p1, v1), (p2, v2) in zip(table, table[1:]):
        if min(v1, v2) <= v <= max(v1, v2):
            return p1 + (v - v1) * (p2 - p1) / ((v2 - v1) or 1)
    return table[0][0] if abs(v - table[0][1]) < abs(v - table[-1][1]) else table[-1][0]


def _dist(a, b) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


@dataclass
class PaintResult:
    painted: int = 0
    missing: int = 0
    seconds: float = 0.0
    colours: list[RGB] = field(default_factory=list)  # what each slot was set to (read off its swatch)


class Painter:
    """Draws a Layer in the open paint editor. Every screen is checked before it's tapped on."""

    def __init__(self, bot, pcfg: dict, out: Callable[[str], None] = print, ask: Callable[[str], str] = input,
                 run_dir: Path | None = None):
        self.bot = bot
        self.c = pcfg
        self.pen = 1
        self.out = out
        self.ask = ask
        self.run_dir = run_dir
        self.last_touch: tuple[int, int] | None = None
        self.selected: int | None = None
        self.holds: dict[int, int] = {}  # which picture colour each slot holds, when there are more colours than slots

    # -- screen reading

    def look(self) -> Image.Image:
        return self.bot.screenshot().convert("RGB")

    def _px(self, img, key) -> RGB:
        return img.getpixel(tuple(key))

    def dimmed(self, img) -> bool:
        r, g, b = self._px(img, self.c["dim_probe"])
        return not (r > 230 and 150 < g < 215 and b < 60)

    def editor_shown(self, img) -> bool:
        """The paint editor with no colour editor or dialog over it (its toolbar is bright orange)."""
        return not self.dimmed(img)

    def colour_editor_open(self, img) -> bool:
        # The marker is over the canvas when the editor is shut, and dark paint there looks just like it, so the
        # toolbar must be dimmed too.
        return self.dimmed(img) and max(self._px(img, self.c["colour_editor"]["marker"])) < 70

    def _match_layout(self, img) -> None:
        """Item screens (Palette House) show the colour editor further right than face paint does. Shift what
        this painter taps once, the first time the editor turns out to be there."""
        shift = self.c.get("item_shift", 0)
        if not shift or self.colour_editor_open(img):
            return
        ce = self.c["colour_editor"]
        if self.dimmed(img) and max(self._px(img, [ce["marker"][0] + shift, ce["marker"][1]])) < 70:
            pk = self.c["picker"]
            self.c = {
                **self.c, "item_shift": 0,
                "colour_editor": {
                    "marker": [ce["marker"][0] + shift, ce["marker"][1]],
                    "picker_tab": [ce["picker_tab"][0] + shift, ce["picker_tab"][1]],
                    "picker_marker": [ce["picker_marker"][0] + shift, ce["picker_marker"][1]],
                },
                "picker": {
                    **pk,
                    "hue": [[x + shift, h] for x, h in pk["hue"]],
                    "far": [pk["far"][0] + shift, pk["far"][1] + shift],
                    "vivid": [pk["vivid"][0] + shift, pk["vivid"][1]],
                    "saturation": [[x + shift, v] for x, v in pk["saturation"]],
                },
            }

    def picker_tab(self, img) -> bool:
        r, g, b = self._px(img, self.c["colour_editor"]["picker_marker"])
        return r > 240 and 100 < g < 160 and b < 60  # the Colour picker tab is orange when it's open

    def pen_menu_open(self, img) -> bool:
        r, g, b = self._px(img, self.c["pen_menu"]["marker"])
        return r > 240 and 205 < g < 240 and 120 < b < 170

    def selected_slot(self, img) -> int | None:
        x = self.c["selected_x"]
        for i, y in enumerate(self.c["slots_y"]):
            r, g, b = img.getpixel((x, y))
            if r > 230 and 100 < g < 160 and b < 60:
                return i
        return None

    def head_mask(self) -> np.ndarray:
        """Where the Mii's head shows on the canvas; take it before painting anything."""
        return head_mask(self.look(), self.c)

    def swatch(self, img, slot: int) -> RGB:
        sw = self.c["swatch"]
        return img.getpixel((self.c["slots_x"] + sw["dx"], self.c["slots_y"][slot] + sw["dy"]))

    # -- input

    def tap(self, x: int, y: int, wait: float = 0.6) -> None:
        self.bot.touch(x, y)
        self.bot.pause(wait)

    def _canvas_xy(self, x: int, y: int) -> tuple[int, int]:
        cv = self.c["canvas"]
        return cv["x0"] + cv["scale"] * x, cv["y0"] + cv["scale"] * y

    # -- set-up

    def _pen_xy(self, x: int, y: int) -> tuple[int, int]:
        """Where to touch so that the pen's block has its top left corner on canvas pixel (x, y): its middle."""
        return self._canvas_xy(x + self.pen // 2, y + self.pen // 2)

    def check_editor(self) -> None:
        img = self.look()
        if self.pen_menu_open(img):
            self.bot.click("B"); self.bot.pause(0.8); img = self.look()
        if self.colour_editor_open(img):
            self.bot.click("B"); self.bot.pause(0.8); img = self.look()
        if not self.editor_shown(img):
            raise PaintError("the paint editor isn't on screen (Face paint > Add face paint), or a dialog is open")
        self.selected = self.selected_slot(img)

    def setup_pen(self) -> None:
        """Hard pen, the layer's square size, no line options or blending ticked."""
        pm = self.c["pen_menu"]
        size = pm["sizes"][self.pen]["at"] if self.pen > 1 else pm["size_1px"]
        for _ in range(2):  # the first tap may only select the pen tool
            if self.pen_menu_open(self.look()):
                break
            self.tap(*self.c["pen_tool"], wait=0.8)
        img = self.look()
        if not self.pen_menu_open(img):
            raise PaintError("the pen menu didn't open")
        # Tapping an option that's already chosen closes the menu (like a colour slot), and a tap
        # with the menu shut lands on the canvas, so only tap what isn't orange, menu open.
        for at in (pm["hard_pen"], size):
            if _orange(img.getpixel(tuple(at))):
                continue
            if not self.pen_menu_open(img):
                raise PaintError("the pen menu closed while choosing the pen")
            self.tap(*at, wait=0.6)
            img = self.look()
        if not self.pen_menu_open(img) or not _orange(img.getpixel(tuple(size))):
            raise PaintError(f"couldn't pick the {self.pen} px square pen")
        ticked = [p for p in pm["unticked"] if min(img.getpixel(tuple(p))) < 235]
        if ticked:
            raise PaintError(f"a pen option is ticked (boxes at {ticked}): untick Straight, Smooth, the blending "
                             "options, Outline and Alpha lock, then run again")
        self.bot.click("B"); self.bot.pause(0.8)
        if self.pen_menu_open(self.look()):
            raise PaintError("the pen menu didn't close")

    def select(self, slot: int) -> None:
        """Make `slot` the selected colour without opening its editor."""
        if self.selected == slot:
            return
        x, y = self.c["slots_x"], self.c["slots_y"][slot]
        got = None
        for _ in range(3):  # a tap can be lost, seen once in a six-colour picture
            self.tap(x, y, wait=0.5)
            img = self.look()
            if self.colour_editor_open(img):  # it was selected after all
                self.bot.click("B"); self.bot.pause(0.8); img = self.look()
            got = self.selected_slot(img)
            if got == slot:
                self.selected = slot
                return
        raise PaintError(f"tapped colour slot {slot + 1} but slot {None if got is None else got + 1} is selected")

    def set_colour(self, slot: int, target: RGB, rounds: int = 5) -> RGB:
        """Set a slot's colour with the picker; returns the colour it ended up as."""
        self.select(slot)
        self.tap(self.c["slots_x"], self.c["slots_y"][slot], wait=1.0)  # tapping the selected slot opens its editor
        img = self.look()
        self._match_layout(img)
        ce = self.c["colour_editor"]
        if not self.colour_editor_open(img):
            raise PaintError(f"colour slot {slot + 1}'s editor didn't open")
        if not self.picker_tab(img):
            self.tap(*ce["picker_tab"], wait=0.8)
            if not self.picker_tab(self.look()):
                self.bot.click("B")
                raise PaintError("the colour picker tab didn't open")
        th, ts, tv = colorsys.rgb_to_hsv(*(c / 255 for c in target))
        th *= 360
        if ts >= 0.04 and tv >= 0.05:  # a grey or black has no hue to set
            self._set_hue(th, slot)
        aim = [ts, tv]
        best: tuple[float, list[float], RGB] | None = None
        got = target
        for _ in range(rounds):
            self._tap_square(aim)
            img = self.look()
            if not self.picker_tab(img):
                self.bot.click("B")
                raise PaintError("left the colour picker unexpectedly")
            got = self.swatch(img, slot)
            err = _dist(got, target)
            if best is None or err < best[0]:
                best = (err, aim[:], got)
            if err < 6:
                break
            _, gs, gv = colorsys.rgb_to_hsv(*(c / 255 for c in got))
            aim[0] = min(1.0, max(0.0, aim[0] + ts - gs))
            aim[1] = min(1.0, max(0.0, aim[1] + tv - gv))
        assert best is not None
        if best[2] != got:  # go back to the closest one
            self._tap_square(best[1])
            got = best[2]
        got = self._refine_hue(target, th, ts, best[1], got, slot)
        return self.swatch(self._close_colour_editor(), slot)

    def _clear_controller_prompt(self) -> bool:
        """The system's "Press L + R" screen can come up mid-paint when a controller changes. A closes it."""
        pts = self.c.get("controller_prompt")
        if not pts:
            return False
        img = self.look()
        if not all(_dist(img.getpixel((x, y)), (r, g, b)) < 45 for x, y, r, g, b in pts):
            return False
        self.out("  The controller screen came up: closing it and carrying on")
        self.bot.click("A")
        self.bot.pause(2.5)
        return True

    def _close_colour_editor(self):
        """B closes it. A press can be lost, which shouldn't end a long paint, so look and try again."""
        for wait in (0.8, 1.2, 2.0, 3.0):
            self.bot.click("B"); self.bot.pause(wait)
            img = self.look()
            if not self.colour_editor_open(img) and self.editor_shown(img):
                return img
        raise PaintError("the colour editor didn't close")

    def _refine_hue(self, target: RGB, th: float, ts: float, sv: list[float], got: RGB, slot: int, nudges: int = 6) -> RGB:
        """The square shifts the hue a little at low saturation, so nudge against the actual colour."""
        if ts < 0.08:
            return got
        err = _dist(got, target)
        for _ in range(nudges):
            if err < 6:
                break
            gh, gs, _ = colorsys.rgb_to_hsv(*(c / 255 for c in got))
            e = ((th - gh * 360 + 180) % 360) - 180
            if gs < 0.03 or abs(e) < 1.5:
                break
            button = "ZL" if e > 0 else "ZR"
            self.bot.click(button); self.bot.pause(0.35)
            self._tap_square(sv)
            now = self.swatch(self.look(), slot)
            new_err = _dist(now, target)
            if new_err >= err:  # no better: put it back
                self.bot.click("ZR" if button == "ZL" else "ZL"); self.bot.pause(0.35)
                self._tap_square(sv)
                return self.swatch(self.look(), slot)
            got, err = now, new_err
        return got

    def _tap_square(self, sv: list[float]) -> None:
        pk = self.c["picker"]
        self.tap(round(_interp(pk["saturation"], sv[0])), round(_interp(pk["brightness"], sv[1])), wait=0.6)

    def _read_hue(self, slot: int) -> float | None:
        """The hue now on the bar. The swatch only shows it after a tap on the square."""
        self.tap(*self.c["picker"]["vivid"], wait=0.5)
        img = self.look()
        if not self.picker_tab(img):
            self.bot.click("B")
            raise PaintError("left the colour picker unexpectedly")
        h, s, _ = colorsys.rgb_to_hsv(*(c / 255 for c in self.swatch(img, slot)))
        return h * 360 if s > 0.3 else None

    def _set_hue(self, want: float, slot: int, nudges: int = 14) -> None:
        """Tap the bar near the hue, then nudge with ZL/ZR, reading the result. The bar's handle is
        wide and a tap on it doesn't move it, so tap somewhere far away first."""
        pk = self.c["picker"]
        x = _interp(pk["hue"], want)  # a hue off the end of the bar goes to the nearer end, then nudges
        self.tap(pk["far"][1] if x < 700 else pk["far"][0], pk["hue_y"], wait=0.3)
        self.tap(round(x), pk["hue_y"], wait=0.4)
        def off(h: float) -> float:
            return ((want - h + 180) % 360) - 180  # + means the hue needs to go up
        h = self._read_hue(slot)
        if h is None:
            return
        last = None
        for _ in range(nudges):
            e = off(h)
            if abs(e) <= 2:
                return
            button = "ZL" if e > 0 else "ZR"  # ZL raises the hue, ZR lowers it
            if last and last != button:  # gone past it: stay on whichever side is closer
                self.bot.click(button); self.bot.pause(0.35)
                back = self._read_hue(slot)
                if back is None or abs(off(back)) >= abs(e):
                    self.bot.click(last); self.bot.pause(0.35)
                return
            self.bot.click(button); self.bot.pause(0.35)
            last = button
            now = self._read_hue(slot)
            if now is None:
                return
            h = now

    # -- drawing

    def draw_strokes(self, strokes: list[Stroke]) -> None:
        """Draw the strokes in the selected colour. sys-botbase queues touch commands and runs them one
        after another, more slowly than they're sent, so wait for it to catch up every so often
        (sync) instead of letting the queue grow until a screenshot times out behind it."""
        st = self.c["stroke"]
        self.bot.configure("pollRate", st["poll_ms"])
        queued = 0.0
        for stroke in strokes:
            if len(stroke) == 1:
                self.bot.touch(*self._pen_xy(*stroke[0]))
                self.bot.pause(st["tap_gap"])
                queued += st["tap_gap"]
                self.last_touch = self._pen_xy(*stroke[0])
            else:
                pts = [self._pen_xy(*stroke[0])]
                for x, y in stroke[1:]:
                    to = self._pen_xy(x, y)
                    while abs(to[0] - pts[-1][0]) > st["max_step"]:  # only rows run this far
                        pts.append((pts[-1][0] + (st["max_step"] if to[0] > pts[-1][0] else -st["max_step"]), pts[-1][1]))
                    pts.append(to)
                pts.append(pts[-1])  # the repeat makes sure the last segment is drawn before the lift
                self.bot.touch_draw(pts)
                self.bot.sync()  # touchDraw runs on its own thread, so nothing else may be sent until its time is up:
                self.bot.pause(st["point_ms"] / 1000 * len(pts) + st["stroke_gap"])  # an overlapping stroke paints streaks
                queued = 0.0
                self.last_touch = pts[-1]
            if queued >= st.get("sync_every", 1.5):
                self.bot.sync()
                queued = 0.0
        self.bot.configure("pollRate", st.get("ui_poll_ms", 34))  # a touch this short loses keys on the Switch keyboard
        self.bot.sync()

    def missing(self, layer: Layer, img, slot_colours: dict[int, RGB], before=None,
                tolerance: float = 40, close: float = 16, loose: frozenset[int] = frozenset()) -> dict[int, list[tuple[int, int]]]:
        """Pixels not (yet) showing their colour, by layer colour; the pen icon's area is left out.
        Screenshots are JPEG, so a lone pixel's colour bleeds into its neighbours: with `before` (the
        canvas before drawing), a pixel that has moved well towards its colour also counts as done."""
        cv = self.c["canvas"]
        hide = None
        if self.last_touch:
            tx, ty = self.last_touch
            hide = (tx - 12, ty - 70, tx + 70, ty + 12)  # the pen icon sits up and right of the last touch
        out: dict[int, list[tuple[int, int]]] = {}
        for y, row in enumerate(layer.grid):
            for x, v in enumerate(row):
                if v == TRANSPARENT or v not in slot_colours:
                    continue
                sx, sy = cv["x0"] + cv["scale"] * x, cv["y0"] + cv["scale"] * y
                if hide and hide[0] <= sx <= hide[2] and hide[1] <= sy <= hide[3]:
                    continue
                at = (sx + cv["scale"] // 2, sy + cv["scale"] // 2)
                now, want = img.getpixel(at), slot_colours[v]
                was = before.getpixel(at) if before is not None else None
                if _dist(now, want) <= (tolerance if v in loose else close):
                    continue  # as good as a screenshot can show (or, drawn in an earlier run, near enough)
                if _dist(now, want) <= tolerance and (was is None or _dist(now, want) < _dist(now, was)):
                    continue  # its colour, and not just the unpainted canvas looking similar
                if was is not None and _dist(now, was) > 30 and _dist(now, want) < _dist(was, want) - 20:
                    continue
                out.setdefault(v, []).append((x, y))
        return out

    def _block_taps(self, pts: list[tuple[int, int]]) -> list[Stroke]:
        """Taps that redraw these canvas pixels, each once: a bigger pen redraws the blocks they're in."""
        pen = self.pen
        return [[(x, y)] for y, x in sorted({(y - y % pen, x - x % pen) for x, y in pts})]

    def _move_pen_icon(self, layer: Layer, away_from: tuple[int, int]) -> None:
        """Re-tap a pixel of the selected colour clear of the icon at `away_from`, so the pen icon
        moves off what it was hiding (the pixel gets the colour it should have anyway)."""
        if self.selected is None:
            return
        tx, ty = away_from
        cv = self.c["canvas"]
        colour = self.holds.get(self.selected, self.selected)
        for y, row in enumerate(layer.grid):
            for x, v in enumerate(row):
                sx, sy = cv["x0"] + cv["scale"] * x, cv["y0"] + cv["scale"] * y
                if v == colour and max(abs(sx - tx), abs(sy - ty)) > 90:  # the icon covers about 82 px
                    self.draw_strokes(self._block_taps([(x, y)]))
                    return

    def check(self, layer: Layer, slot_colours: dict[int, RGB], before,
              loose: frozenset[int] = frozenset()) -> dict[int, list[tuple[int, int]]]:
        """Missing pixels, from two screenshots with the pen icon in two places far apart, so
        every pixel is seen in at least one of them."""
        found: dict[int, set[tuple[int, int]]] = {}
        first = self.last_touch
        for _ in range(2):
            self.bot.pause(0.8)
            img = self.look()
            if not self.editor_shown(img) and self._clear_controller_prompt():
                self.selected = None
                img = self.look()
            if not self.editor_shown(img):
                raise PaintError("something covered the paint editor while drawing")
            for v, pts in self.missing(layer, img, slot_colours, before, loose=loose).items():
                found.setdefault(v, set()).update(pts)
            if self.last_touch is None:
                break
            self._move_pen_icon(layer, first or self.last_touch)
            if self.last_touch == first:
                break  # nowhere far enough to move it (a tiny layer)
        return {v: sorted(pts, key=lambda p: (p[1], p[0])) for v, pts in found.items()}

    def paint(self, layer: Layer, fix_rounds: int = 5, start: int = 0, before=None) -> PaintResult:
        """Set the colours, draw every colour from `start` (0-based) on, then check and redraw what
        didn't take. With `start` > 0 (resuming after an interruption) the slots are taken as already
        set and read from their swatches; `before` should then be a screenshot of the canvas before
        any of this picture was painted (the run folder's before.png), or the check can't tell
        unpainted light pixels from the canvas's checkerboard."""
        t0 = time.monotonic()
        self.pen = layer.pen
        strokes = plan_strokes(layer, self.c["stroke"]["min_drag"])
        self.check_editor()
        self.setup_pen()
        slot_colours: dict[int, RGB] = {}
        slots = len(self.c["slots_y"])
        swapping = len(layer.colours) > slots  # changing a slot's colour leaves what it already painted alone
        self.holds = {}

        def ready(i: int) -> None:
            """Make colour i the selected one, setting a slot to it first if that's needed."""
            if not swapping:
                self.select(i)
                return
            slot = i % slots
            if self.holds.get(slot) != i:
                try:
                    slot_colours[i] = self.set_colour(slot, layer.colours[i])
                except PaintError as exc:  # one more go: an hour's painting is worth more than a lost press
                    self.out(f"  {exc}: trying that colour again")
                    self.bot.pause(2)
                    self._clear_controller_prompt()
                    if not self.editor_shown(self.look()):
                        self._close_colour_editor()
                    self.selected = None
                    slot_colours[i] = self.set_colour(slot, layer.colours[i])
                self.holds[slot] = i
                self.out(f"  colour {i + 1}: wanted #{'%02x%02x%02x' % layer.colours[i]}, got #{'%02x%02x%02x' % slot_colours[i]}")
            self.select(slot)

        loose: frozenset[int] = frozenset()
        if swapping:
            for i in range(start):  # already drawn in an interrupted run: only their pixels are checked later
                slot_colours[i] = layer.colours[i]
            # Their slots were set then, a few units off as always, and that run's shades aren't known:
            # near enough counts, or the check taps the same pixels over and over (seen: 37 minutes).
            loose = frozenset(range(start))
            self.out(f"{len(layer.colours)} colours: setting each one just before it's drawn")
        elif start:
            img = self.look()
            for i, colour in enumerate(layer.colours):
                slot_colours[i] = got = self.swatch(img, i)
                if _dist(got, colour) > 30:
                    raise PaintError(f"slot {i + 1} is #{'%02x%02x%02x' % got}, not this picture's "
                                     f"#{'%02x%02x%02x' % colour}: resume only in the same editor session")
            self.out(f"Resuming from colour {start + 1}; the slots already hold this picture's colours")
        else:
            self.out(f"Setting {len(layer.colours)} colours...")
            for i, colour in enumerate(layer.colours):
                got = self.set_colour(i, colour)
                slot_colours[i] = got
                self.out(f"  slot {i + 1}: wanted #{'%02x%02x%02x' % colour}, got #{'%02x%02x%02x' % got} "
                         f"(off by {_dist(got, colour):.0f})")
        if before is None:
            before = self.look()
        if self.run_dir:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            before.save(self.run_dir / "before.png")
        counts = layer.counts()
        for i, sts in strokes.items():
            if not sts or i < start:
                continue
            ready(i)
            self.out(f"Colour {i + 1}/{len(layer.colours)}: {len(sts)} strokes, {counts[i]} px")
            self.draw_strokes(sts)
        missing: dict[int, list[tuple[int, int]]] = {}
        for rnd in range(fix_rounds + 1):
            previous, missing = missing, self.check(layer, slot_colours, before, loose=loose)
            n = sum(len(v) for v in missing.values())
            if n and missing == previous:
                # Tapped again with the right colour and still read the same: next to a much darker or
                # lighter pixel, the JPEG screenshot shifts a light pixel's colour a little. Within the
                # loose tolerance they're painted; only pixels still well off stay missing.
                near = self.check(layer, slot_colours, before, loose=frozenset(missing))
                kept = {v: [p for p in pts if p in set(near.get(v, []))] for v, pts in missing.items()}
                kept = {v: pts for v, pts in kept.items() if pts}
                read_off = n - sum(len(v) for v in kept.values())
                if read_off:
                    self.out(f"  {read_off} pixel(s) read slightly off after two taps (screenshot blur): counted as painted")
                missing = kept
                break
            if not n or rnd == fix_rounds:
                break
            self.out(f"Check {rnd + 1}: {n} pixels missing, tapping them again")
            for i, pts in missing.items():
                ready(i)
                self.draw_strokes(self._block_taps(pts))
        if self.run_dir:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            self.look().save(self.run_dir / "paint-done.png")
        result = PaintResult(painted=layer.painted(), missing=sum(len(v) for v in missing.values()),
                             seconds=time.monotonic() - t0, colours=[slot_colours[i] for i in sorted(slot_colours)])
        self.out(f"Painted {result.painted - result.missing}/{result.painted} pixels in {result.seconds / 60:.1f} min")
        return result

    def finish(self) -> bool:
        """Ask, then press the paint editor's I'm done! (applies the paint to the Mii being edited)."""
        reply = self.ask("  Apply the paint (the paint editor's I'm done!; the Mii itself isn't saved)? Type 'yes': ")
        if reply.strip().lower() != "yes":
            self.out("  Left the paint editor open.")
            return False
        self.bot.click(self.c["done"])
        self.bot.pause(2.5)
        if self.editor_shown(self.look()):
            raise PaintError("still in the paint editor after I'm done!")
        return True
