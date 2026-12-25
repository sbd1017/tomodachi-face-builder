# Generated from driver/calibration/scripts/hairpick.py by tools/sync_copier.py: change that, then sync.
"""The hair candidates the console tries: varied, not one fringe with five backs. On the 158 benchmark uploads with
a fringe and back, the right fringe is first 65 times by the re-ranking, but its list holds only ~10 distinct
fringes; by silhouette alone it's in the first 6 distinct fringes 63 times, first 20 72 (2026-11-13)."""
import numpy as np

from . import hair as H
from . import hairlines as PL


def candidates(frame, valid, bg, k=6, sets=2):
    rr = [c for _, c in H.reranked(frame, valid, bg, top=50)]
    full = [c for _, c in H.ranked(frame, valid, bg, top=0)]
    out = [rr[0]]
    seen_f = {rr[0][1]} if rr[0][0] == "pair" else set()
    seen_s = {rr[0][1]} if rr[0][0] == "set" else set()
    for c in rr[1:] + full:  # re-ranked first, then the silhouette's order
        if len(out) >= k:
            break
        if c[0] == "pair" and c[1] not in seen_f:
            seen_f.add(c[1]); out.append(c)
        elif c[0] == "set" and c[1] not in seen_s and len(seen_s) < sets:
            seen_s.add(c[1]); out.append(c)
    return out


def _paintable(frame, valid, bg, n, missing, extra, eyes):
    """The n best hairs, a different fringe or set each: hair of ours where the picture has none counts `extra` a pixel
    (`eyes` over the brows and eyes), the picture's hair that ours lacks `missing`."""
    (sid, S), (fid, F), (bid, B) = H.library()
    pm = H.auto_mask(frame, valid, bg)
    over = np.full(pm.shape, extra, np.float32)
    over[285:410, 115:313] = eyes
    best: dict = {}
    for dy in H.SHIFTS:
        M = H._small(H._up(pm, dy)).ravel().astype(np.float32)
        V = H._small(H._up(valid, dy)).ravel().astype(np.float32)
        E = H._up(over, dy)[::H.DOWN, ::H.DOWN].ravel()
        g = V * (E * (1 - M) - missing * M)  # only where the picture has pixels
        base = missing * float(M.sum())
        for c, x in zip(base + S @ g, sid):
            k = ("set", x[0]) + (("flip",) if x[1] else ())
            if x[0] and (k not in best or c < best[k]):
                best[k] = float(c)
        fg = F * g
        cost = base + fg.sum(1)[:, None] + (B @ g)[None] - fg @ B.T
        for j in np.argpartition(cost, 300, axis=None)[:300]:
            i, q = divmod(int(j), cost.shape[1])
            x, y = fid[i], bid[q]
            if len(y) > 2:
                tail = (("flip", x[1], y[1]), ("tie", y[2]))
            else:
                tail = (("flip", x[1], y[1]),) if x[1] or y[1] else ()
            k = ("pair", x[0], y[0]) + tail
            if k not in best or cost[i, q] < best[k]:
                best[k] = float(cost[i, q])
    out, seen = [], set()
    for c in sorted(best, key=best.get):
        if (c[0], c[1]) not in seen:
            seen.add((c[0], c[1])); out.append(c)
        if len(out) == n:
            break
    return out


def paintable(frame, valid, bg):
    """Hairs for a copy that's painted afterwards: paint never shows over hair, so hair of ours where the picture has
    none counts 1.5 a pixel and the picture's hair that ours lacks, which paint draws, 0.5. On 22 saved copies these
    three took the shortlist's best look-alike from 0.739 to 0.769 (2026-11-24). Two more each with the brows and eyes
    kept clear and with the lacking hair counted nearer fully: on 25 saved copies the best of them went from 0.747 to
    0.779 (7 better, none worse), for about one more trial (2026-11-25)."""
    out = _paintable(frame, valid, bg, 3, 0.5, 1.5, 1.5)
    for c in _paintable(frame, valid, bg, 2, 0.5, 1.5, 5) + _paintable(frame, valid, bg, 2, 0.7, 1.5, 1.5):
        if c not in out:
            out.append(c)
    return out


def backs(frame, valid, bg, c, k=3):
    """The chosen fringe with the k backs that fit best when all of the picture that isn't background or face counts as
    hair: a back is drawn in the hair's shade, often too dark for the hair's colour (and not joined to it). On 21 saved
    copies with a fringe, the file's back was first for 13 of them against 6, and no longer 43rd to 60th for Jessie,
    71761 and 83129 (2026-11-25). [] for a set."""
    if c[0] != "pair":
        return []
    _, (fid, F), (bid, B) = H.library()
    fl = bool(len(c) > 3 and c[3][1])
    f = F[fid.index((c[1], fl))]
    hm = H.head_mask(frame, valid, bg)
    hm[400:, 150:280] = False  # a beard isn't hair
    pm = H.auto_mask(frame, valid, bg) | hm
    best = np.zeros(len(bid))
    for dy in H.SHIFTS:
        M = H._small(H._up(pm, dy)).ravel().astype(np.float32)
        V = H._small(H._up(valid, dy)).ravel().astype(np.float32)
        u = f * V + B * (V * (1 - f))  # the fringe and each back, where the picture has pixels
        i = u @ M
        best = np.maximum(best, i / np.maximum(u.sum(1) + M.sum() - i, 1))
    out, seen = [], set()
    for q in np.argsort(-best):
        y = bid[q]
        if y[0] in seen:
            continue
        seen.add(y[0])
        tail = (("flip", fl, y[1]), ("tie", y[2])) if len(y) > 2 else ((("flip", fl, y[1]),) if fl or y[1] else ())
        out.append(("pair", c[1], y[0]) + tail)
        if len(out) == k:
            break
    return out


def front(c):
    """A hair's fringe or set, with its mirroring: (kind, option, flipped)."""
    return (c[0], c[1], bool(c[3][1]) if c[0] == "pair" and len(c) > 3 else c[0] == "set" and len(c) > 2)


def by_lines(frame, valid, bg, k=2):
    """The k hairs whose strand lines and shine the picture shows best (hairlines.py), each fringe with the back that
    fits it best; whether the first is sure; and what each hair's lines are worth on hair_score, by front(). 45779's
    file paints strands over a bare forehead: by its silhouette its fringe (26) was in none of the lists, by its lines
    it's first. On 44 saved copies' hair trials, taking 110 x the lines above 0.4 off the score picked the file's fringe
    or set 21 times of the 22 it was tried, against 15, and the hair's likeness to the file's 0.735 -> 0.757; the same
    from 100 to 150 (2026-11-25)."""
    out, sure, every = PL.ranked(frame, valid, bg, scales=(0.96, 1.0, 1.04), dxs=(-5, 0, 5))
    cands = []
    for (kind, n, fl), _, lines, _ in out[:k]:
        if lines < 0.3:
            continue
        if kind == "set":
            cands.append(("set", n) + (("flip",) if fl else ()))
        else:
            c = ("pair", n, 0, ("flip", fl, False))
            cands.append((backs(frame, valid, bg, c, k=1) or [c])[0])
    return cands, sure and bool(cands), {c: 110 * max(0.0, t - 0.4) for c, t in every.items()}


BARE = (0, 1, 40)  # bare hairlines: the files that paint their hair use 1, 0 and 40 (87 of 214 uploads)
PAINTED_BELOW = 0.35


def painted(frame, valid, bg):
    """Whether the picture's hair is painted over a bare hairline: no fringe or set's strand lines fit it (the best
    under 0.35). Of the 214 uploads, 37 are under 0.25 and 33 of those files have a bare hairline. With the fringe of
    the paintable pick swapped for bare 1, keeping its back, the hair's likeness to the file's went 0.418 -> 0.555 on
    them, and 0.485 -> 0.521 on the four that aren't bare (paintbare.py, 2026-11-25). Raised from 0.25 on 7 December:
    with the whole rule (a set becomes bare_for_set), the paintable pick's likeness to the file's hair went
    0.48 -> 0.65 on the 16 pictures from 0.25 to 0.3 (12 closer, 3 further) and 0.41 -> 0.57 on the 19 from 0.3 to
    0.35 (13 closer, 3 further); from 0.35 to 0.4 it was even (0.53 -> 0.55, 11 and 11), so the line stops there
    (work/hair7/barethr2.py). 28 of the 36 files there have a bare hairline. Among the losses, 71761's own fringe 26
    (0.285) gives way to bare 1 and paint; no second signal (the lines' lead, the silhouette) told her and the other
    real fringes from the bare ones. Pictures up to 7 px or 5% out of place drop about 0.02 (median), so a few more
    are flagged on the console: 6 of the 214 whose exact score is 0.5 or more (benchlines.pkl). On the frames 86 console
    copies really used (conslines.py, consswap.py) the line catches 16 more, 8 of them bare files: against the files'
    hair the console's own picks 0.59 -> swapped 0.64 (bare files 0.62 -> 0.77, real fringes 0.57 -> 0.51; 6 closer, 6
    further). That counts hair masks only: on a painted copy the paint draws the picture's fringe where ours isn't, so a
    wrong fringe costs more than a bare hairline does."""
    out, _, _ = PL.ranked(frame, valid, bg, scales=(0.96, 1.0, 1.04), dxs=(-5, 0, 5))
    return bool(out) and out[0][2] < PAINTED_BELOW, (out[0][2] if out else 0.0)


def bare_for_set(frame, valid, bg):
    """For painted hair picked as a whole hairstyle (a set): bare hairline 1 with a back, so the paint draws the strands
    the set's own would hide. The back of the first untied pair among the paintable hairs, else the untied back that
    fits best (painted copies never tie: copycore.no_ties). On the 214 uploads, the 13 flagged painted (lines under
    0.25) whose paintable pick is a set went 0.19 -> 0.68 in likeness to the file's hair, 11 closer and none further
    (the other two are bald in their files); 9 of the 13 files are bare hairlines (setbare4.py, 2026-12-03)."""
    untied = lambda c: not any(x[0] == "tie" for x in c[3:])
    for c in paintable(frame, valid, bg):
        if c[0] == "pair" and untied(c):
            return bare(c)
    for c in backs(frame, valid, bg, ("pair", 1, 0), k=12):
        if untied(c):
            fl = c[3] if len(c) > 3 and c[3][0] == "flip" else ("flip", False, False)
            return ("pair", 1, c[2]) + ((("flip", False, True),) if fl[2] else ())
    return None


def bare(c, f=1):
    """The pair with its fringe swapped for bare hairline f, the back (its flip and tying) kept; None for a set."""
    if c[0] != "pair":
        return None
    fl = c[3] if len(c) > 3 and c[3][0] == "flip" else ("flip", False, False)
    tie = tuple(x for x in c[3:] if x[0] == "tie")
    if tie:
        return ("pair", f, c[2], ("flip", False, fl[2])) + tie
    return ("pair", f, c[2]) + ((("flip", False, True),) if fl[2] else ())
