# Generated from driver/calibration/scripts/paintregion.py by tools/sync_copier.py: change that, then sync.
"""Where a copy may paint (catalogue frame): the picture's Mii, never its clothes or background. Used by portcopy
--paint; tried offline on a copy's saved inputs with `paintregion.py id`.

Rules, from the copies of 2026-11-12/13 (Shrek, Jessie, Vanellope):
- the picture's own pixels only (not its background);
- above the higher chin (the picture's or our build's: the bottom of each face's convex outline, cut off from the neck
  and collar by the chin line), anything;
- below it, beside the jaw only the hair's own shades from just above the chin (long hair; a picture's floor or the
  shirt joined up with the hair otherwise), and under the jaw, down to the lower chin, only the colours just above the
  picture's chin (where our face is longer than the picture's, our extra chin gets the picture's chin and neck shade,
  never the collar).
"""
import os

import cv2
import numpy as np

from .faceregion import face_area


def _shades(frame, where, k=4):
    ref = frame[where].reshape(-1, 3).astype(np.float32)
    if len(ref) < 200:
        return []
    _, _, c = cv2.kmeans(ref, min(k, len(ref)), None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0), 3,
                         cv2.KMEANS_PP_CENTERS)
    return list(c)


def _near(frame, centres, tol=60):
    f = frame.astype(np.float32)
    m = np.zeros(frame.shape[:2], bool)
    for c in centres:
        m |= np.abs(f - c).sum(axis=2) < tol
    return m


def paint_region(frame, valid, bg, ren, out=print):
    f_, b_ = frame.astype(np.float32), np.asarray(bg, np.float32)
    fg = (np.abs(f_ - b_).sum(axis=2) > 60) & valid
    # nor a darker or lighter shade of the background (a drop shadow round the Mii) where our Mii isn't: Miku's was
    # painted between her tails
    s_ = np.clip((f_ @ b_) / max(1.0, float(b_ @ b_)), 0.3, 1.6)
    pf, rf = face_area(frame), face_area(ren)
    ours = np.abs(ren.astype(float) - np.array([255, 241, 202.0])).sum(axis=2) > 60
    sane = rf is not None and not rf[:120].any() and not rf[520:].any()  # 58052's and 71914's ran to the frame's edges
    if sane and os.environ.get("PC_PAINT_OURFACE", "1") == "1":
        # pale skin is within 60 of the creator's cream (73961's 255,217,178 is 48 off), so our own chin was read as
        # off our Mii and its paint dropped below (2026-11-29): our face's outline is always ours
        ours |= rf
    fg &= ~((np.abs(f_ - s_[..., None] * b_).sum(axis=2) < 70) & ~cv2.erode(ours.astype(np.uint8), np.ones((17, 17), np.uint8)).astype(bool))
    # a mouth painted over the middle of the face leaves no face colour to start from (54009, 2026-11-25): the two are
    # lined up, so our build's outline stands in for the picture's
    pf = rf if pf is None else pf
    if pf is not None and rf is not None:  # inside both faces nothing is background: an eye's highlight was its colour
        fg |= cv2.erode((pf & rf).astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool) & valid
    region = fg.copy()
    if pf is None or rf is None:
        out("  couldn't find the face's outline: no paint below the mouth")
        region[430:] = False
        return region
    pc = int(np.where(pf.any(axis=1))[0].max())
    rc = int(np.where(rf.any(axis=1))[0].max())
    top = min(pc, rc)
    cols = np.where(pf[max(0, pc - 25):pc].any(axis=0))[0]
    j0, j1 = max(0, cols.min() - 4), cols.max() + 4
    side = np.zeros(fg.shape, bool)
    side[max(0, pc - 60):pc] = True
    side[:, j0:j1] = False
    hshades = _shades(frame, side & fg & ~pf)
    hair = _near(frame, hshades)
    hair[:, j0:j1] = False
    chinband = np.zeros(fg.shape, bool)
    chinband[max(0, pc - 30):pc, j0:j1] = True
    neck = np.zeros(fg.shape, bool)
    if rc > pc:  # our chin is lower: the picture's chin and neck shades down to it
        neck[pc:rc + 2, j0:j1] = _near(frame[pc:rc + 2, j0:j1], _shades(frame, chinband & fg))
        if sane and os.environ.get("PC_PAINT_BEARD", "1") == "1":
            # and the hair's own shades: a beard cuts the picture's face off above its mouth (73961's chin was read
            # at row 415, ours 484), and only its skin-coloured middle was painted, not the beard (2026-11-29). A
            # collar isn't in the hair's shades (68813's, 74 rows under its chin, stays unpainted)
            neck[pc:rc + 2, j0:j1] |= _near(frame[pc:rc + 2, j0:j1], hshades)
    low = hair | neck
    region[top + 2:] &= low[top + 2:]
    # beside the jaw and off our own Mii, only pieces in the hair's shades (read above the jaw): a scarf's tail level
    # with the chin was painted in the air (2026-11-24). Earrings sit mostly on the Mii, so they stay
    above = np.zeros(fg.shape, bool)
    above[:max(0, pc - 100)] = True
    hairy = _near(frame, _shades(frame, above & fg & ~pf), 50)
    diff = region & ~pf & (np.abs(f_ - ren).sum(axis=2) > 40)
    diff[:max(0, pc - 60)] = False
    n, lab = cv2.connectedComponents(diff.astype(np.uint8))
    share = lambda m: np.bincount(lab.ravel(), weights=m.ravel(), minlength=n) / np.maximum(1, np.bincount(lab.ravel(), minlength=n))
    drop = (share(~ours) > 0.4) & (share(hairy) < 0.5)
    drop[0] = False
    region &= ~(drop[lab] & ~ours)  # only its part off our Mii: 45779's scar was joined to an ear and the hair behind it
    out(f"  paint: the picture's chin row {pc}, ours {rc}; below {top + 2} only hair shades beside the jaw "
        f"(outside columns {j0}-{j1}) and, under it, the picture's chin shades down to row {rc + 2}")
    return region




def solid_only(frame, ren, region, threshold=40):
    """The region without the slivers along our own outlines: a copy a pixel or two out differs from the picture all
    along the hair's and jaw's edges, and painting that drew ragged lines (Jessie's fringe and chin). Kept: solid
    patches (earrings, hair strands), and thin lines that aren't beside an edge of ours (painted brows and marks)."""
    b = lambda a: cv2.GaussianBlur(a.astype(np.float32), (0, 0), 0.8)
    d = ((np.abs(b(frame) - b(ren)).sum(axis=2) > threshold) & region).astype(np.uint8)
    core = cv2.morphologyEx(d, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    core = cv2.dilate(core, np.ones((7, 7), np.uint8)).astype(bool) & d.astype(bool)
    edges = cv2.Canny(cv2.GaussianBlur(ren.astype(np.uint8), (0, 0), 1.0), 40, 90)
    near = cv2.dilate(edges, np.ones((11, 11), np.uint8)).astype(bool)
    thin = d.astype(bool) & ~core & ~near
    return region & shifted_out(frame, ren, d.astype(bool) & (core | thin))


def shifted_out(frame, ren, todo, reach=8, tol=45, share=0.75):
    """The differences without the pieces our own parts explain by sitting a few pixels out: a piece whose colours our
    render has within `reach` px there is a misplaced edge (slivers round Jessie's ears), one it hasn't is something
    of its own (her earrings) or longer than a misplacement (a hair strand)."""
    f, r = frame.astype(np.int16), ren.astype(np.int16)
    found = np.zeros(todo.shape, bool)
    ys, xs = np.where(todo)
    if not len(ys):
        return todo
    for oy in range(-reach, reach + 1, 2):
        for ox in range(-reach, reach + 1, 2):
            if oy * oy + ox * ox > reach * reach:
                continue
            y2, x2 = np.clip(ys + oy, 0, todo.shape[0] - 1), np.clip(xs + ox, 0, todo.shape[1] - 1)
            found[ys, xs] |= np.abs(f[ys, xs] - r[y2, x2]).sum(axis=1) < tol
    n, lab = cv2.connectedComponents(todo.astype(np.uint8), connectivity=8)
    area = np.bincount(lab.ravel(), minlength=n)
    ours = np.bincount(lab.ravel(), weights=found.ravel(), minlength=n)
    drop = ours >= share * np.maximum(1, area)
    drop[0] = False
    return todo & ~drop[lab]


def _from_edges(canvas, solid, step=20.0):
    """The solid pixels reached from the canvas sides and bottom through neighbours whose colours differ by under
    `step` (summed RGB): a shape the edge cuts and its shading, stopping at sharp changes of colour."""
    from collections import deque
    c = canvas[..., :3].astype(np.float32)
    h, w = solid.shape
    seen = np.zeros(solid.shape, bool)
    q = deque([(h - 1, x) for x in np.nonzero(solid[-1])[0]] + [(y, x) for x in (0, w - 1) for y in np.nonzero(solid[:, x])[0]])
    for p in q:
        seen[p] = True
    while q:
        y, x = q.popleft()
        for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= yy < h and 0 <= xx < w and solid[yy, xx] and not seen[yy, xx] and np.abs(c[yy, xx] - c[y, x]).sum() < step:
                seen[yy, xx] = True
                q.append((yy, xx))
    return seen


def drop_cut_shapes(canvas):
    """Leave out solid shapes that run off the canvas sides or bottom: they'd be cut square there (a ponytail became a
    black box). Judged with thin lines peeled off (opened by 5 px), so a hair outline touching the edge doesn't take an
    eye and a cheek with it (Vanellope lost her right eye that way, 2026-11-13). The top edge sits inside the hair."""
    a = (canvas[..., 3] > 0).astype(np.uint8)
    solid = cv2.morphologyEx(a, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lbl = cv2.connectedComponents(solid)
    edge = set(np.unique(np.concatenate([lbl[-1], lbl[:, 0], lbl[:, -1]]))) - {0}
    drop = np.isin(lbl, list(edge))
    drop = cv2.dilate(drop.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & a.astype(bool)
    if os.environ.get("PC_CUT_INTERIOR", "1") == "1" and drop.any():
        # but not the pieces inside such a shape that the cut doesn't reach (2026-12-01): a picture filling the frame
        # (a close-up, a pony, a puppet) is one shape joined by its outlines, and all of it went, eyes, cheeks and
        # mouth with the cut hair (74225 painted 1394 of 34k pixels, 72449's pony eyes and 99398's whole face went).
        # The cut part is what's reached from the edge through gentle changes of colour (shading); what's left is
        # split at sharp changes of colour, and a piece comes back when it keeps 20 px from the cut sides and bottom
        # and under a quarter of its outline touches the cut part. On 62 kept copies' inputs it changed 15, all
        # pictures filling the frame; eyes came back on 8
        ab = a.astype(bool)
        cut = cv2.dilate(_from_edges(canvas, solid.astype(bool)).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ab
        rest = drop & ~cut
        cc = canvas[..., :3].astype(np.float32)
        g = np.zeros(ab.shape, np.float32)
        g[:, :-1] = np.maximum(g[:, :-1], np.abs(cc[:, 1:] - cc[:, :-1]).sum(-1))
        g[:-1] = np.maximum(g[:-1], np.abs(cc[1:] - cc[:-1]).sum(-1))
        n2, lb2, st2, _ = cv2.connectedComponentsWithStats((rest & ~(g > 90)).astype(np.uint8), connectivity=4)
        ring = cv2.dilate(cut.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        h, w = ab.shape
        # a piece may also come within 8 px of a cut side when only a tip enters the 20 px band (at most 12 rows or
        # columns, 2026-12-01): the close-ups 106268 and 103418 lost a right eye whose liner tip ran into the band. On
        # the 67 kept copies' inputs it changed 7: those two eyes and a pony's horn came back; no square-cut block did
        # (an 8 px margin alone let in 103559's and 97266's tall hair strips cut at the side)
        mg = int(os.environ.get("PC_CUT_MARGIN", "8"))
        TIP = int(os.environ.get("PC_CUT_TIP", "12"))
        back = np.zeros(ab.shape, bool)
        for i in range(1, n2):
            x, y, bw, bh, ar = st2[i]
            if ar < 20 or x < mg or x + bw > w - mg or y + bh > h - mg:
                continue
            m = lb2 == i
            if x < 20 or x + bw > w - 20 or y + bh > h - 20:
                # within 20 px of a cut side only by a tip: rows (or columns) entering that band
                side = np.zeros(m.shape, bool); side[:, :20] = True; side[:, w - 20:] = True
                bot = np.zeros(m.shape, bool); bot[h - 20:] = True
                if max(np.any(m & side, axis=1).sum(), np.any(m & bot, axis=0).sum()) > TIP:
                    continue
            rim = m & ~cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
            if (rim & ring).sum() < 0.25 * rim.sum():
                back |= cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool) & rest
        drop &= ~back
    out = canvas.copy()
    out[drop, 3] = 0
    return out, int(drop.sum())
