# Generated from driver/calibration/scripts/copycore.py by tools/sync_copier.py: change that, then sync.
"""Copy a Mii from a picture: line it up, shortlist each part by what it looks like, then build candidates in the
open creator and keep whichever front view is closest to the picture.

copy_picture() talks to the Switch only through a console object (start, build, front, open_paint, paint), so the
same code runs from the research scripts (portcopy.py) and from the app (tfb copy-picture). It never presses + or
Add Mii and never discards: the copy is left on the creator for whoever called it.
"""
from __future__ import annotations

import glob
import os
import tempfile
import time

import cv2
import numpy as np
from PIL import Image

from . import hair as H
from . import parts as Q
from . import beard as PB
from . import eyecol as EC
from . import eyefit as EF
from . import eyestack as ES
from . import mouthnose as MN
from . import cheeks as CK
from . import extras as E
from . import place as P2
from . import partcol as PCOL
from . import sliders as PS
from .hairpick import backs as back_candidates, by_lines as lines_hairs, candidates as hair_candidates, front as hair_front, \
    paintable as paintable_hairs, painted as hair_painted, bare as bare_hair, bare_for_set, BARE
from .paintregion import drop_cut_shapes, face_area, paint_region, solid_only
from .paintmap import paint_from
from .face import to_frame, place_by_landmarks, place_by_marks, refine_place, finer_place, drift
from .. import portrait as P
from .. import config as tfbcfg

PARTS = ("eyes", "eyebrows", "mouth", "nose")
GRID, SKIN = P._palette()


def colour(i):
    rgb = (SKIN if i >= 100 else GRID)[i]
    return {"palette_index": int(i), "hex": "#%02x%02x%02x" % tuple(int(v) for v in rgb)}


def under_our_hair(ren, hc):
    """Our own hair in a render, by its colour and its shade, off the face and the creator's background. Hair draws over
    the paint (2-20% of paint on hair shows), so paint there is lost, and where it shows it is a blotch: 55446's wig
    shading was painted under bright red hair, 15k pixels, and came through as a dark square at the crown (2026-11-27)."""
    hcol = P._render(GRID[hc]).astype(np.float32)
    r = ren.astype(np.float32)
    near = (np.abs(r - hcol).sum(axis=2) < 60) | (np.abs(r - 0.72 * hcol).sum(axis=2) < 50)
    near &= np.abs(r - np.array([255, 241, 202.0], np.float32)).sum(axis=2) > 40
    fa = face_area(ren)
    if fa is not None:  # a fringe over the face is left paintable: its strands are near the face's own lines
        near &= ~cv2.dilate(fa.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    n, lab, st, _ = cv2.connectedComponentsWithStats(near.astype(np.uint8), 8)
    keep = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 1500]
    big = np.isin(lab, keep) if keep else np.zeros(near.shape, bool)
    return cv2.erode(big.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)


def nearest_grid(rgb):
    """The palette grid's colour nearest rgb."""
    return min(GRID, key=lambda i: float(np.abs(np.asarray(GRID[i], float) - np.asarray(rgb, float)).sum()))


def blur(a):
    return cv2.GaussianBlur(a.astype(np.float32), (0, 0), 2.0)


def boxes(part):
    """The part's search box(es) in the frame; eyes and brows on both sides."""
    x0, y0, x1, y1 = Q.SEARCH[part]
    out = [(x0, y0, x1, y1)]
    if part in Q.LEFT_ONLY:
        out.append((2 * Q.MID - x1, y0, 2 * Q.MID - x0, y1))
    return out


EYE_WHITE_BOXES = ((99, 320, 189, 400), (241, 320, 331, 400))  # tight round both eyes, catalogue frame


def eye_white(img, valid=None):
    a = img.astype(int); mn, mx = a.min(2), a.max(2)
    w = (mn > 200) & (mx - mn < 40)
    if valid is not None:
        w &= valid
    return sum(int(w[y0:y1, x0:x1].sum()) for x0, y0, x1, y1 in EYE_WHITE_BOXES)


CAT_WHITE = {int(os.path.basename(f_)[:3]): eye_white(np.asarray(Image.open(f_).convert("RGB")))
             for f_ in glob.glob(os.path.join(Q.CAT, "eyes", "*.jpg"))}


def _skin_mask(img, skin):
    m = np.abs(img.astype(int) - skin).sum(axis=2) < 60
    return cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(bool)


def _solid_face(img, skin, valid=None):
    """The face's own piece of the skin mask with its holes (eyes, brows, mouth) filled."""
    m = _skin_mask(img, skin)
    if valid is not None:
        m &= valid
    m[505:] = False
    n, lab, _, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    if n < 2:
        return m
    k = 1 + int(np.argmax([int((lab == i)[300:470, 150:280].sum()) for i in range(1, n)]))
    o = (lab == k).astype(np.uint8)
    edges, _ = cv2.findContours(o, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(o, edges, -1, 1, -1)
    # without the neck (a scarf hid the picture's, and the longer face that went behind it lost, 2026-11-24)
    o[430:] = cv2.morphologyEx(o[430:], cv2.MORPH_OPEN, np.ones((1, 81), np.uint8))
    return o.astype(bool)


def face_outline(frame, valid, render):
    """100 x (1 - overlap over union) of the two faces' filled outlines from the eyes down, at the best shift within
    4 px. Over 35 the picture's outline is broken (hair or glasses across it, a background in the skin's colour)."""
    a = _solid_face(frame, H.skin_of(frame.astype(np.int16), mode="band"), valid)
    b = _solid_face(render, H.skin_of(render.astype(np.int16), mode="box"))
    best = 100.0
    for oy in range(-4, 5, 2):
        for ox in range(-4, 5, 2):
            A, B = a.copy(), np.roll(np.roll(b, oy, 0), ox, 1)
            for m in (A, B):
                m[:300] = False; m[505:] = False; m[:, :60] = False; m[:, 390:] = False
                m &= valid
            best = min(best, 100.0 * (1 - float((A & B).sum() / max(1, (A | B).sum()))))
    return best


class Scorer:
    def __init__(self, frame, valid, bg):
        self.frame = frame
        self.valid = valid
        self.pic = blur(frame)
        self.mask = valid.copy()
        self.mask[:70] = False
        self.mask[505:] = False
        self.bg = bg

    def __call__(self, render, part=None):
        """Mean difference over the head (where the picture or our render isn't background); for a face part,
        over its box only, at the best of small shifts (the original's position sliders)."""
        if part == "jaw":
            # the face's skin outline from the eyes down (2026-11-22): 100 x (1 - overlap over union) of the
            # picture's skin and our render's. On saved face-shape trials it picked the file's shape 8 of 10 times
            # (the chin's colour score 7; of the three where five shapes were tried, 2 against 0)
            a = _skin_mask(self.frame, H.skin_of(self.frame.astype(np.int16), mode="band")) & self.valid
            b = _skin_mask(render, H.skin_of(render.astype(np.int16), mode="box"))
            for m in (a, b):
                m[:300] = False; m[505:] = False; m[:, :60] = False; m[:, 390:] = False
            return 100.0 * (1 - float((a & b).sum() / max(1, (a | b).sum())))
        r = blur(render)
        if part is None:
            pic_fg = np.abs(self.pic - self.bg).sum(axis=2) > 60
            ren_fg = np.abs(r - np.array([255, 241, 202.0])).sum(axis=2) > 60  # the creator's cream
            m = self.mask & (pic_fg | ren_fg)
            return float(np.abs(self.pic - r).sum(axis=2)[m].mean())
        total = 0.0
        for x0, y0, x1, y1 in boxes(part):
            best = 1e9
            for ox in range(-12, 13, 4):
                for oy in range(-16, 17, 4):
                    a = self.pic[y0:y1, x0:x1]
                    b = r[y0 + oy:y1 + oy, x0 + ox:x1 + ox]
                    m = self.mask[y0:y1, x0:x1]
                    if b.shape != a.shape or m.sum() < 500:
                        continue
                    best = min(best, float(np.abs(a - b).sum(axis=2)[m].mean()))
            total += best
        return total / len(boxes(part))


def hair_score(score, render):
    """The whole score with the hair judged for a copy that's painted afterwards (2026-11-24): paint never shows over
    hair (2-20% of the pixels painted there changed on 11 saved copies, 50-60% on skin and background), so hair of ours
    where the picture has none counts 1.5 and the picture's hair that ours lacks, which paint draws, 0.5. On 25 saved
    copies' hair trials the look-alike of the file's hair rose on 7 and fell on 2 (0.622 -> 0.636; the same from 0.4 to
    0.6). Not for bald: it has no extra hair to count, so it would win often."""
    r = blur(render)
    cream = np.array([255, 241, 202.0])
    m = score.mask & ((np.abs(score.pic - score.bg).sum(axis=2) > 60) | (np.abs(r - cream).sum(axis=2) > 60))
    if not hasattr(score, "pic_hair"):
        score.pic_hair = H.auto_mask(score.frame, score.valid, score.bg)
    ours = H.hair_colour_mask(render, np.ones(m.shape, bool), cream)
    w = np.ones(m.shape, np.float32)
    w[score.pic_hair & ~ours] = 0.5
    extra = ours & ~score.pic_hair
    w[extra] = 1.5
    extra[:300] = False; extra[410:] = False; extra[:, :115] = False; extra[:, 313:] = False
    w[extra] = 3  # over the brows and eyes the picture shows, which would be lost (on 25 saved copies: 1 better, none worse)
    return float((np.abs(score.pic - r).sum(axis=2) * w)[m].sum() / max(1, int(m.sum())))


def own_gain(frame, valid, none, ren):
    """How much closer to the picture a mouth or nose makes our build than none of it (hundreds; negative is closer),
    on the pixels it draws itself, at the best shift of 4 px up or down and 2 across (2026-11-24). The box round it
    holds hair edges and shadows that swamped a thin line: James's mouth went to a wavy one and his nose to the
    smallest. On 25 saved copies the noses' gains chose the file's nose or none 14 times against 9, and their size
    steps land on the file's."""
    f, r, n = frame.astype(np.float32), ren.astype(np.float32), none.astype(np.float32)
    own = np.abs(r - n).sum(axis=2) > 60
    own[:330] = False; own[500:] = False; own[:, :90] = False; own[:, 338:] = False
    if own.sum() < 10:
        return 0.0
    zone = cv2.dilate(own.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    f, r, n = (cv2.GaussianBlur(a, (0, 0), 1.0) for a in (f, r, n))
    best = None
    for oy in (-4, -2, 0, 2, 4):
        for ox in (-2, 0, 2):
            r_, n_, z_ = (np.roll(np.roll(a, oy, 0), ox, 1) for a in (r, n, zone))
            u = z_ & valid
            g = np.minimum(np.abs(f - r_).sum(axis=2), 250)[u].sum() - np.minimum(np.abs(f - n_).sum(axis=2), 250)[u].sum()
            best = float(g) if best is None else min(best, float(g))
    return best / 100


MIRRORED = {"hair": False, "hair_fringe": False, "hair_back": False}  # the mirror button toggles and carries over
TIED = [0]  # the back's tying style on the console now


def tied(c):
    """A hair candidate with its back tied (bunches or a ponytail)."""
    return any(isinstance(x, tuple) and x and x[0] == "tie" for x in c)


def no_ties(flags):
    """On a painted copy the hair is never tied (2026-11-28): the paint draws what sticks out at the sides, and a tie
    only stood in for it. Of 28 kept painted copies none of the files ties its hair, and the copier tied 7 (cat ears
    and side tufts read as bunches: 46860, 64921, 69971). Untied, the same pair scores worse (`work/untie.py`), so the
    tied candidates are left out rather than untied."""
    return "--paint" in flags and os.environ.get("PC_PAINT_NOTIE", "1") == "1"


def hair_spec(c):
    """The spec for a hair candidate; presses the mirror button only where its state must change."""
    if c[0] == "set":
        want = {"hair": len(c) > 2}
        out = {"hair": {"option": c[1]}}
    else:
        fl = c[3][1:] if len(c) > 3 else (False, False)
        want = {"hair_fringe": bool(fl[0]), "hair_back": bool(fl[1])}
        out = {"hair_fringe": {"option": c[1]}, "hair_back": {"option": c[2]}}
        # a tying style stays set when the next back is chosen, so untie a long back after a tied candidate
        tie = c[4][1] if len(c) > 4 else 0
        if tie or (TIED[0] and c[2] >= 54):
            out["hair_back"]["tying"] = tie
            TIED[0] = tie
    for p, w in want.items():
        if w != MIRRORED[p]:
            out[p]["flip"] = True
            MIRRORED[p] = w
    return out


def framed(pic, place):
    s, dx, dy = place
    frame = to_frame(pic, s, dx, dy)
    valid = to_frame(np.full(pic.shape[:2] + (3,), 255, np.uint8), s, dx, dy)[..., 0] > 128
    return frame, valid


COMMON_FACES = (4, 0, 2, 1)  # 167 of 214 benchmark uploads use one of these


# how many of the 370 known uploads have each face shape. The jaw's score alone is close (first and second usually
# within 2) and noisy; with -0.9 x the log of the share added, the file's shape was chosen in 21 of 46 saved runs
# against 14 (7.2 of 19 Miis against 5.1; each Mii's own file left out of the counts; 2026-11-23)
FACE_COUNT = {4: 97, 2: 73, 0: 72, 1: 51, 14: 11, 7: 10, 3: 10, 6: 8, 10: 7, 15: 7, 8: 6, 11: 6, 9: 5, 12: 3, 5: 2, 13: 2}


# with the filled outline (face_outline) read too, the jaw's score decides only where that is broken, and there the
# counts weigh 2.5 (2026-11-24): the file's shape on 17 of 24 saved runs against 13 (9.0 of 14 Miis against 7.2)
def face_prior(o, w=2.5):
    return -w * float(np.log(FACE_COUNT.get(o, 1) / 370)) if os.environ.get("PC_FACEPRIOR", "1") == "1" else 0.0


def face_shortlist(ranked, n):
    """The face shapes tried: the ranking's first n - 1, then the commonest shape it left out (2026-11-23). The
    ranking puts shape 14 first for 37 of 214 benchmark uploads and 3 have it; this way the file's shape is among
    five tried for 179 of them against 162, and the jaw score (on bald heads) picks it 96 times against 86."""
    if n < 5 or os.environ.get("PC_FACECOMMON", "1") != "1":
        return list(ranked[:n])
    return list(dict.fromkeys(list(ranked[:n - 1]) + list(COMMON_FACES) + list(ranked)))[:n]


def second_hairs(frame, valid, bg, have, say, k=3):
    """Hair candidates read with the hair's second colour or deep shade counted as hair too (Miku's blue tips,
    Jessie's maroon back). Counting it always was worse (right fringe and back in the first six 65 -> 58 of 214), so
    its own best few are only tried as well, when there's a good amount of it."""
    m = H.second_colour(frame, valid, bg, H.hair_colour_mask(frame, valid, bg))
    if os.environ.get("PC_HAIR2COL", "1") != "1" or m.sum() < 2500:
        return []
    H.USE_SUB = True
    try:
        more = [c for c in hair_candidates(frame, valid, bg, k=4) if c not in have][:k]
        # and the first few fringes with the two backs that fit best with it (Jessie's own fringe 10 came with the
        # wrong back, her own back 28 with other fringes)
        full = [c for _, c in H.ranked(frame, valid, bg, top=0)]
        for f_ in list(dict.fromkeys(c[1] for c in have + more if c[0] == "pair"))[:3]:
            backs = []
            for c in full:
                if c[0] == "pair" and c[1] == f_ and c[2] not in backs:
                    backs.append(c[2])
                    if c not in have and c not in more:
                        more.append(c)
                    if len(backs) == 2:
                        break
    finally:
        H.USE_SUB = False
    say(f"  hair in a second colour ({int(m.sum())} px): also {more}")
    return more


def copy_picture(pic, lm, con, flags=(), log=print, out_dir=None, perr=lambda place: None, marks=None):
    """Build a copy of the Mii in pic (an RGB array) in the open creator's new Mii.

    lm: the picture's face landmarks (web/src/face.ts), or None; con: the console (see the module's docstring);
    flags: the options as research flags (--parts --fitted --extras --paint ...); out_dir: where each trial's render
    and the paint files go (None: renders aren't kept); perr: how far a placement is from the truth (research only);
    marks: the eyes' middles and the chin marked by hand ([[x, y]] x 3, picture px), used instead of lm and trusted.
    Returns what was chosen and the features as built."""
    FLAGS = list(flags)
    if "--fitted" in FLAGS and "--no-ears" not in FLAGS:
        FLAGS.append("--ears")  # the fitted runs try ears too
    LINES = os.environ.get("PC_HAIRLINES", "1") == "1"
    K = int(FLAGS[FLAGS.index("--k") + 1]) if "--k" in FLAGS else 6
    # with --fitted, more candidates per part: the fitted console trial picks the right one once it's tried, and on the
    # benchmark (portparts.ranked) the right brow is in the first 10 for 59% against 31% in the first 6, mouths 78
    # against 69%, noses 88 against 81% (2026-11-20)
    KP = {"eyes": 10, "eyebrows": 10, "mouth": 10, "nose": 10} if "--fitted" in FLAGS else {}
    BUILT = {}  # every part as last entered on the console

    def say(*a):
        log(" ".join(str(x) for x in a))

    LIPS = {}  # mouth option -> its lip button pressed: the game remembers it for each option (liptest.py)

    def build(feats):
        done = {p: v for p, v in feats.items()}
        want = (feats.get("mouth") or {}).get("lip")
        if want is not None:  # the button toggles: pressed only to change it
            o, plain = feats["mouth"]["option"], {k: v for k, v in feats["mouth"].items() if k != "lip"}
            feats = {**feats, "mouth": {**plain, **({"lip_toggle": True} if want != LIPS.get(o, False) else {})}}
            done["mouth"] = {**plain, **({"lip_toggle": True} if want else {})}
        res = con.build(feats)
        if any("completed" in x for x in res):
            if want is not None:
                LIPS[o] = want
            BUILT.update(done)
        return res
    # where to start (2026-11-22). Scale is picture px per catalogue px, so it depends on the picture's size: judged
    # as scale * 500 / picture height, the 16 true placements run 0.92-1.62 (raw 0.71-1.50). The range check of the
    # 21st (raw 0.65-1.6, outline 0.75-1.45) threw away Mario's 254 px tall picture, and the outline aligner was far
    # off on most truths (0.35-0.68 where they are 0.92-1.19), so it is no longer used. With no landmarks, or landmarks
    # out of range (a cat girl's frame was all ear: 0.2), the copy starts where a face usually sits for a picture of
    # this size (the truths' medians: 1.15, centre at 0.50 across and 0.57 down; error 3.5-48 px on 13 of 16, where
    # "centred at scale 1" was 2-288) and the refinement on our render searches wider
    h_, w_ = pic.shape[:2]
    WIDE = False
    lm_start = False
    place = place_by_landmarks(lm) if lm else None
    # full-body pictures (taller than 1.3 x their width: 45939, Isabelle 51863, 48371) have small faces, and their
    # landmarks (45939 0.70) were thrown out for the head-and-shoulders start, which read the whole body as a face;
    # the bad landmarks seen were on near-square pictures (the cat girl's 0.20, 425 x 500)
    lo_ = 0.4 if h_ >= 1.3 * w_ else 0.75
    sb_lo = lo_
    # landmarks down to 0.5 are taken on any picture (2026-11-27): on the Features truths every landmark placement at
    # 0.41 or more was within 40 px (a pony's full-length picture, 1.24 tall to 1 wide, 0.57 and 20 px off, was thrown
    # out for the start, 466 px off), all under 0.35 were false faces, and of the two between with no truth, 0.58 was
    # right and 0.43 (46856) wrong
    lo_lm = lo_ if os.environ.get("PC_LM_LOW", "1") != "1" else min(lo_, 0.5)
    MARKED = marks is not None
    if MARKED:
        # the eyes and chin marked by hand (the app's "Mark the face", where no reader finds one): trusted as they are.
        # The hair-and-jaw fit and the refinements on our render are skipped: on the faces no reader finds they score
        # a wrong place higher than the true one (47951 1.02 against 0.76). Clicked on each picture's own pupils and
        # chin (28 copies with a truth and landmarks, two draws; 2026-12-10), the marks alone were a median 12-13 px
        # off and 6-7 of 28 over 25 (eyes set high or low); after the hair-and-jaw fit 12-13 and 5-8; refined but
        # checked, 13 and 14-19 of 84 renders (work/place8/markbench2.py). On the console Tickles (54179), marked by
        # hand, stayed 10.7 px off with her hair a helmet, where unmarked the fit and refinements took her to 2-10
        place = place_by_marks(marks)
        say("placed by the marked eyes and chin, error", perr(place))
        lm_start = True
        if place[0] * 500 / h_ < lo_:
            sb_lo = 0.9 * place[0] * 500 / h_
    elif place is not None and lo_lm <= place[0] * 500 / h_ <= 1.8:  # Miku 0.80 (24 px off, better than the start)
        say("placed by landmarks, error", perr(place))
        lm_start = True
        if place[0] * 500 / h_ < lo_:
            sb_lo = 0.9 * place[0] * 500 / h_
    else:
        s_ = 1.154 * h_ / 500
        place = (s_, 0.496 * w_ - 214 * s_, 0.572 * h_ - 400 * s_)
        why = "no landmarks" if lm is None else f"landmarks out of range ({place_by_landmarks(lm)[0] * 500 / h_:.2f})"
        say(f"{why}: started where a face usually sits, {tuple(round(v, 2) for v in place)}, error", perr(place))
        WIDE = True
    # the scales a placement may refine to (2026-11-26): the landmark check's range. Refining on our own render with
    # no landmarks zoomed 78188 in twice over (several refinements, each up to 30%), to a scale half of any true
    # placement's (0.92-1.62 on the 16 truths, all inside this)
    SB = (sb_lo * h_ / 500, 1.8 * h_ / 500) if os.environ.get("PC_SCALE_BOUNDS", "1") == "1" else None
    if lm_start and os.environ.get("PC_LM_BOUNDS", "1") == "1":
        # and a landmark start keeps 0.85-1.2 times its scale through every refinement too (2026-12-01): on the 25
        # truths with landmarks the true scale was 0.86-1.16 times theirs, but two refinements on a bald render took
        # 103418's close-up 1.6 times bigger and its second eye off the canvas
        lb_ = (0.85 * place[0], 1.2 * place[0])
        SB = lb_ if SB is None else (max(SB[0], lb_[0]), min(SB[1], lb_[1]))
    # and its eyes and chin stay within 55 px of where the landmarks put them (2026-12-01): on those truths the
    # landmarks were 3-39 px off (68813 52), but refinements took the close-up 106268 60 px aside and down, one eye
    # off the canvas
    AN = (place, 55.0) if lm_start and os.environ.get("PC_LM_ANCHOR", "1") == "1" else None
    bg = H.background(pic)
    if os.environ.get("PC_HAIRPLACE", "1") == "1" and not MARKED:
        # the placement against how well any hairstyle and face shape fit there (portplace2, 2026-11-23): the detector
        # read Miku's face a third too small and everything after was read from a picture 1.5 times too big. On 35
        # uploads placed exactly by their Features picture: the start's error fell on the big misses (68 -> 18, 52 ->
        # 15, 27 -> 7, 27 -> 11, 39 -> 16 px); gains under 0.08 are as often worse, so the start is kept then
        usual = (1.154 * h_ / 500, 0.496 * w_ - 214 * 1.154 * h_ / 500, 0.572 * h_ - 400 * 1.154 * h_ / 500)
        v_, p_ = P2.search(pic, [place] + ([usual] if usual != place else []), bg, say)
        was_ = P2.search(pic, [], bg, ev_only=place)
        # a landmark start is moved by at most 0.85-1.2 times its scale (2026-11-27, 0.8-1.25 until 2026-12-01): on the
        # kept copies the hair-fit moves that helped a landmark start were 0.87-1.14 times; the pony 77496 (landmarks 20
        # px off) went 1.37 times bigger to 38 px off and copied at half again the size, its eyes on its cheeks, and
        # 99398 (0.82: 31 -> 52 px off) and the close-up 106268 (0.81) zoomed in until an eye left the canvas
        lm_ok = not (lm_start and os.environ.get("PC_LM_KEEP", "1") == "1") or (0.85 <= p_[0] / place[0] <= 1.2 and (AN is None or drift(p_, place) <= AN[1]))
        if v_ >= was_ + 0.08 and not lm_ok:
            say(f"  hair and jaw would move the landmark placement {p_[0] / place[0]:.2f} times, {drift(p_, place):.0f} px: kept, error {perr(place)}")
        if v_ >= was_ + 0.08 and lm_ok:
            say(f"  placed by the hair and jaw: {was_:.2f} -> {v_:.2f}, scale {place[0]:.3f} -> {p_[0]:.3f}, error {perr(place)} -> {perr(p_)}")
            place = p_
    GATE = lm_start and os.environ.get("PC_REFINE_GATE", "1") == "1"

    def refined(ren, place, **kw):
        """refine_place on our render; a landmark start keeps its placement where the refinement fits the hair and jaw
        more than 0.05 worse (portplace2's overlap, 2026-12-09). Replayed on the first three hair renders of 37 saved
        copies with a Features truth, from where the landmarks and the hair-and-jaw fit started them: for the 27 with
        landmarks (5 found only by detectMiiFace's second look) the refinement was worse about as often as better
        (median 8.3 -> 10.0 px, 11 of 81 renders more than 25 px out); with this check 1 of 81 is (45779 40 -> 15 px,
        61024 28 -> 7, 62493 50 -> 24; it gives up 47200's 8 -> 3, 45939's 12 -> 2-8 and 55446's 15 -> 6). 0.02 and
        0.08 were about as good. With no landmarks the refinement helps (median 52 -> 40 px) and isn't checked
        (work/place8/refbench.py, gate.py)"""
        if MARKED:
            return place
        q = refine_place(pic, ren, place, bg=bg, bounds=SB, anchor=AN, **kw)
        if GATE and tuple(q) != tuple(place):
            a_, b_ = P2.search(pic, [], bg, ev_only=place), P2.search(pic, [], bg, ev_only=q)
            if b_ < a_ - 0.05:
                say(f"  the refinement fits the hair and jaw worse ({a_:.2f} -> {b_:.2f}): placement kept")
                return place
        return q

    frame, valid = framed(pic, place)
    score = Scorer(frame, valid, bg)

    # offline guesses
    col = H.colours(frame, valid, bg, H.hair_colour_mask(frame, valid, bg))
    # varied candidates (hairpick.py): the re-ranking's top six were mostly one fringe with different backs; the right
    # fringe among the six tried 55 -> 64 of 158 benchmark uploads
    hairs = hair_candidates(frame, valid, bg, k=K)
    # bald has no silhouette, so the overlap always ranks it last (all 18 bald uploads in the benchmark): the
    # console tries it as well (17 of the 18 are painted heads, where paint draws the hair)
    hairs += second_hairs(frame, valid, bg, hairs, say)
    lined = lines_hairs(frame, valid, bg)[0] if LINES else []
    hairs += [c for c in lined if c not in hairs]
    if ("set", 0) not in hairs:
        hairs.append(("set", 0))
    shift = H.BEST_SHIFT.get(hairs[0])
    faces = face_shortlist([s for _, s in H.face_ranked(frame, valid, head_shift=shift)], 5 if "--fitted" in FLAGS else 3)
    parts = {p: [o for _, o in Q.ranked(frame, p, valid)][:KP.get(p, K)] for p in PARTS}
    guess = {"face_shape": {"option": faces[0]}, "skin": {"colour": colour(100 if col["skin"] is None else col["skin"])}}
    # palette 0 is white: "or 90" turned white hair black, so every hair trial lost to bald (71914, 2026-11-27)
    hc = colour(90 if col["hair"] is None else col["hair"])
    for p in PARTS:
        guess[p] = {"option": parts[p][0]}
    guess.update(hair_spec(hairs[0]))
    guess.setdefault("hair", {})["colour"] = hc  # one colour for all hair; the fringe and back take no colour

    con.start()
    t0 = time.time()
    say("building the first guess:", build(guess))
    ren0 = con.front(); cur = score(ren0)
    say(f"first guess: {cur:.1f}")
    # hair that hides an eye the picture shows (2026-11-21): Isabelle's hair and skin are one colour, so a fringe over
    # her left eye cost almost nothing and won. Our first guess's eyes sit at the default place: a hair candidate that
    # leaves an eye box without dark ink while the picture's has some is rejected (of 12 saved copies' hair trials only
    # her two fringes left under 0.39 of an eye's ink; they left none). Judged after all the hair trials, against each
    # eye box's most ink among them (her first guess was one of the two)
    EYEB = ((110, 330, 180, 390), (250, 330, 320, 390))

    def eye_ink(im):
        return [int((im[y0:y1, x0:x1].max(-1) < 90).sum()) for x0, y0, x1, y1 in EYEB]
    pic_ink = eye_ink(np.where(valid[..., None], frame, 255))

    tdir = os.path.join(out_dir, "trials") if out_dir else None
    if tdir:
        os.makedirs(tdir, exist_ok=True)
        for f in glob.glob(os.path.join(tdir, "*.png")):
            os.remove(f)
    nt = [0]

    def keep(ren, name):
        """Every trial's render, to try other scores offline on real console renders."""
        nt[0] += 1
        tdir and Image.fromarray(ren).save(os.path.join(tdir, "%03d %s.png" % (nt[0], name.replace("/", "_")[:80])))

    LAST = [None]  # the last trial's render

    def trial(name, feats, part=None):
        res = build(feats)
        if not any("completed" in x for x in res):
            say("   ", name, "didn't land:", res); return None
        ren = con.front()
        keep(ren, name)
        LAST[0] = ren
        return score(ren, part)

    def eyes_hidden(ren):
        """Our eyes drawn under the hair (2026-11-21): the clown's chosen eyes (66) changed not one pixel against no
        eyes, after a longer face shape and the eye sliders took them up under her fringe, and that scored best in
        the eye box. The smallest visible eyes on 14 saved copies change 150+ px; hidden ones 0."""
        if NONE.get("eyes") is None or max(pic_ink) < 100:
            return False
        fp = PCOL.footprint(NONE["eyes"], ren)
        fp[:150] = False; fp[480:] = False; fp[:, :60] = False; fp[:, 390:] = False  # the head, not the moving background
        return int(fp.sum()) < 60

    # hair first (the biggest area), then face shape, then the face parts
    res_h = [(cur, hairs[0], eye_ink(ren0))]
    rens = {hairs[0]: ren0}  # each hair trial's render, scored again after the placement is tightened
    last_ok = False
    for c in hairs[1:]:
        s = trial(f"hair {c}", hair_spec(c))
        say(f"  hair {c}: {s}")
        last_ok = s is not None
        if last_ok:
            res_h.append((s, c, eye_ink(LAST[0])))
            rens[c] = LAST[0]
    top = [max(r[2][i] for r in res_h) for i in range(2)]  # each eye box's ink where no hair covers it

    def hides(ink):
        return any(pi >= 100 and t >= 30 and i < 0.1 * t for pi, t, i in zip(pic_ink, top, ink))
    pick = None
    for r in res_h:  # in order, a later one taken only if 0.3 better (as before)
        if hides(r[2]):
            say(f"  hair {r[1]} hides an eye the picture shows: not taken")
        elif pick is None or r[0] < pick[0] - 0.3:
            pick = r
    pick = pick or res_h[0]
    cur, best_h = pick[0], pick[1]
    if not (last_ok and best_h == res_h[-1][1]):
        build(hair_spec(best_h))
    ren = con.front()
    # the wide search (scale +-30%, 80 px) for a start with no landmarks is off by default (2026-11-28): on 50291, a small
    # full-length Mii, it zoomed to 1.64 and the error went 69 -> 142 (narrow: 52); replayed on five no-landmark kept
    # copies' first two hair renders, narrow was as good or better on all ten (52703's second 53 -> 7, 78188 31 -> 25-30)
    # and a wide shift at the narrow scales still blew up on 50291 (224)
    wide_ = WIDE and os.environ.get("PC_REFINE_WIDE", "0") == "1"
    place = refined(ren, place, **({"span": 0.3, "shift": 80} if wide_ else {}))
    say("placement refined on our render, error", perr(place))
    frame, valid = framed(pic, place)
    tdir and np.savez_compressed(os.path.join(tdir, "picture.npz"), frame=frame, valid=valid, bg=bg)
    score = Scorer(frame, valid, bg)
    cur = score(ren)
    say(f"score on the tightened placement: {cur:.1f}")
    place_hair = [best_h]  # the hair that fits the picture best, for lining it up (best_h may be one for painting)
    if "--no-hair2" not in FLAGS:
        # the hair again on the tightened placement (2026-11-22): the shortlist is read from the picture where the
        # first placement put it, often 10-50 px out. Read again where the refinement put it, the shortlist's best
        # look-alike of the file's hair went 0.76 -> 0.82 on 14 saved copies (52600 0.63 -> 1.00, 48332 0.37 -> 0.82).
        # The hair already tried is scored again on its saved render; only new candidates go to the console, and a
        # change must win by the usual 0.3
        hairs2 = hair_candidates(frame, valid, bg, k=K)
        hairs2 += second_hairs(frame, valid, bg, hairs2, say)
        # and the best two at scales a little either side (2026-11-24): a wrong hair drags the placement to its own
        # size (James 74068 ended 5% too big, where his hair wasn't in the six; 3% smaller it's first). On 18 saved
        # copies the shortlist's best look-alike rose on 11 and fell on none
        for f in (0.97, 1.03, 0.94, 1.06):
            fr_, va_ = framed(pic, P2._at(place, f))
            hairs2 += [c for c in hair_candidates(fr_, va_, bg, k=K)[:2] if c not in hairs2]
        if "--paint" in FLAGS:
            hairs2 += [c for c in paintable_hairs(frame, valid, bg) if c not in hairs2]
        lined, sure, worth = lines_hairs(frame, valid, bg) if LINES else ([], False, {})
        hairs2 += [c for c in lined if c not in hairs2]
        if lined:
            say(f"  hair by its lines: {lined}" + (" (sure)" if sure else ""))
        if ("set", 0) not in hairs2:
            hairs2.append(("set", 0))
        new = [c for c in hairs2 if c not in rens and not (no_ties(FLAGS) and tied(c))]
        say(f"  hair shortlist on the tightened placement: {hairs2} ({len(new)} new)")
        pic_ink = eye_ink(np.where(valid[..., None], frame, 255))
        res2 = [(score(r_), c, eye_ink(r_)) for c, r_ in rens.items()]
        for c in new:
            s = trial(f"hair2 {c}", hair_spec(c))
            say(f"  hair {c}: {s}")
            if s is not None:
                res2.append((s, c, eye_ink(LAST[0]))); rens[c] = LAST[0]
        top = [max(r[2][i] for r in res2) for i in range(2)]
        now = next(r for r in res2 if r[1] == best_h)
        ok = [r for r in res2 if not hides(r[2])]
        if no_ties(FLAGS) and ok:
            # an untied hair only when one comes near, and never bald: 75898 (Miku) had only bald left untied and was
            # changed to it, 166.8 against her tails' 86.7 (2026-11-30). The changes that helped cost up to 1.22x
            cap_ = 1.25 * min(r[0] for r in ok)
            ok = [r for r in ok if not tied(r[1]) and r[1] != ("set", 0) and r[0] <= cap_] or ok
        b2 = min(ok, key=lambda r: r[0]) if ok else now
        change = b2[1] != best_h and (b2[0] < now[0] - 0.3 or (no_ties(FLAGS) and tied(best_h) and not tied(b2[1])))
        lead = b2 if change else now  # by the plain score
        fitted_hair = lead
        place_hair[0] = lead[1]
        if "--paint" in FLAGS and lead[1] != ("set", 0) and os.environ.get("PC_HAIRPAINT", "1") == "1":
            painted = {r[1]: hair_score(score, rens[r[1]]) - worth.get(hair_front(r[1]), 0) for r in ok if r[1] != ("set", 0)}
            if painted:
                first = min(painted, key=painted.get)
                if first != lead[1] and painted[first] < painted.get(lead[1], 1e9) - 0.3:
                    say(f"  hair for painting: {lead[1]} ({painted.get(lead[1], 0):.1f}) -> {first} ({painted[first]:.1f})")
                    lead = next(r for r in ok if r[1] == first)
            # the hair whose own lines the picture shows, when that's sure (88 of 89 misplaced benchmark pictures): what
            # it lacks of the picture's hair is painted, and the file paints it too
            mine = [r for r in ok if sure and "--paint" in FLAGS and hair_front(r[1]) == hair_front(lined[0])]
            if mine and hair_front(lead[1]) != hair_front(lined[0]):
                was = lead[1]
                lead = min(mine, key=lambda r: hair_score(score, rens[r[1]]))
                say(f"  hair by its lines: {was} ({hair_score(score, rens[was]):.1f}) -> {lead[1]} "
                    f"({hair_score(score, rens[lead[1]]):.1f})")
        bald_ = next((r for r in ok if r[1] == ("set", 0)), None)
        if (bald_ is not None and lead[1][0] == "set" and lead[1][1] in (222, 223, 224)
                and os.environ.get("PC_NOVELTY_BALD", "1") == "1"):
            # bald with a single strand, sprout or curl: they cover the least, so a painted head picks them (3 of 3
            # copies, all wrong: 47951 and 61971 are bald, 58052 has hair; files: 2 of 370 against 38 plain bald). The
            # strand is all they add, and it sits on the background, so bald instead (2026-11-28)
            say(f"  hair {lead[1]} is bald with a strand: bald instead")
            lead = bald_
        b2, change = lead, lead[1] != best_h
        if change:
            say(f"  hair changed on the tightened placement: {best_h} ({now[0]:.1f}) -> {b2[1]} ({b2[0]:.1f})")
            if fitted_hair[1] != best_h:
                # a hair chosen for painting lacks some of the picture's, so the fitted one places it
                build(hair_spec(fitted_hair[1]))
                ren = con.front()
                place = refined(ren, place)
            best_h = b2[1]
            if best_h != fitted_hair[1]:
                build(hair_spec(best_h))
                ren = con.front()
            say("placement refined again, error", perr(place))
            frame, valid = framed(pic, place)
            tdir and np.savez_compressed(os.path.join(tdir, "picture.npz"), frame=frame, valid=valid, bg=bg)
            score = Scorer(frame, valid, bg)
        else:
            say(f"  hair kept: {best_h} ({now[0]:.1f})")
            if new:  # a new candidate was the last thing built: back to the kept hair
                build(hair_spec(best_h))
            ren = con.front()
        cur = score(ren)
        say(f"score after the second hair round: {cur:.1f}")
        if best_h[0] == "pair" and os.environ.get("PC_BACKS", "1") == "1":
            # the chosen fringe with other backs (2026-11-25): read with the fringe known and the whole head's outline
            judge = (lambda r_: hair_score(score, r_)) if "--paint" in FLAGS and os.environ.get("PC_HAIRPAINT", "1") == "1" else score
            tried, on = [(judge(ren), best_h, ren)], best_h
            for c in back_candidates(frame, valid, bg, best_h):
                if c == best_h or (no_ties(FLAGS) and tied(c)):
                    continue
                s = trial(f"hair back {c}", hair_spec(c))
                on = c if s is not None else None  # what the creator shows now
                if s is not None:
                    tried.append((judge(LAST[0]), c, LAST[0]))
                    say(f"  hair back {c}: {tried[-1][0]:.1f}  whole {s:.1f}  (kept {tried[0][0]:.1f}, whole {cur:.1f})")
            was, b = best_h, min(tried, key=lambda t: t[0])
            take = b[1] != was and b[0] < tried[0][0] - 0.3
            if on != (b[1] if take else was):
                build(hair_spec(b[1] if take else was))
            ren = con.front()
            if take:
                say(f"  hair back: {was} -> {b[1]}")
                best_h = b[1]
                if place_hair[0] == was and score(ren) <= cur + 0.3:
                    place_hair[0] = best_h
                    place = refined(ren, place)
                    say("placement refined again, error", perr(place))
                    frame, valid = framed(pic, place)
                    tdir and np.savez_compressed(os.path.join(tdir, "picture.npz"), frame=frame, valid=valid, bg=bg)
                    score = Scorer(frame, valid, bg)
                cur = score(ren)
    if os.environ.get("PC_HAIRCOL", "1") == "1" and best_h != ("set", 0) and col.get("hair_alt") is not None:
        # the hair's colour from its runner-up in the vote when that came close (2026-11-27): the vote read a red clown
        # wig (55446) as its own shade, 79 on 18969 pixels against the file's 49 on 18783, and the colour was never tried
        # on the console. On the 179 Features truths the runner-up came within 0.3 of the winner 15 times: the file's 6,
        # the winner right 6. The whole head judges, as for the second colour
        alt = col["hair_alt"]
        s = trial(f"hair colour {alt}", {"hair": {"colour": colour(alt)}})
        say(f"  hair colour {alt} (vote's runner-up to {col['hair']}): {s}  (was {cur:.1f})")
        if s is not None and s < cur - 0.3:
            cur = s
            hc = colour(alt)
        else:
            build({"hair": {"colour": hc}})
        ren = con.front()
    if os.environ.get("PC_SUBCOL", "1") == "1" and best_h != ("set", 0):
        # the hair's second colour (105 of 370 known uploads have one; never set before 2026-11-23): its colour read
        # where the picture's hair is neither the hair's colour nor its shade, kept if the whole head gets closer.
        # The tick can't be taken off again, so if not it takes the hair's own colour
        m2 = H.second_colour(frame, valid, bg, H.hair_colour_mask(frame, valid, bg))
        if m2.sum() > 1500:
            px_ = frame[m2].astype(float); lum = px_.sum(axis=1)
            ci = nearest_grid(np.median(px_[lum >= np.quantile(lum, 0.85)], axis=0))  # its lit part: most is in shade
            tabs = [2] if best_h[0] == "pair" else [0]
            if ci != col["hair"]:
                s = trial(f"hair second colour {ci}", {"hair_sub_colour": {"colour": colour(ci), "tabs": tabs}})
                say(f"  hair second colour {ci}: {s}  (was {cur:.1f})")
                if s is not None and s < cur - 0.3:
                    cur = s
                else:
                    build({"hair_sub_colour": {"colour": hc, "tabs": tabs}})
                    BUILT.pop("hair_sub_colour", None)
                ren = con.front()
    skull0 = H.HEAD_SHIFT.get(faces[0], 0)  # the skull height the placement was tightened with
    if "--no-face2" not in FLAGS:
        # face shapes again on the tightened placement (2026-11-22): read at the first placement, the file's shape was
        # in the five tried for 6 of 14 saved copies and first for 2; read here, 9 and 4 (without the hair's head
        # shift: with it 9 and 1)
        faces2 = face_shortlist([s_ for _, s_ in H.face_ranked(frame, valid)], len(faces))
        say(f"  face shapes on the tightened placement: {faces2} (were {faces})")
        if faces2[0] != faces[0]:
            build({"face_shape": {"option": faces2[0]}})
            cur = score(con.front())
        faces = faces2
    # the face parts again on the tightened placement; their console renders add nothing over the catalogue's, so
    # the offline pick is entered as it is (trials on the console only with --parts)
    parts = {p: [o for _, o in Q.ranked(frame, p, valid)][:KP.get(p, K)] for p in PARTS}
    FIT_FIRST = {}  # each part's first choice by colour (mouths), or the slider fit's
    MN_ON, MNFIT = os.environ.get("PC_MN", "1") == "1", {}  # mouths and noses by their colours: option -> its fit
    if "--fitted" in FLAGS:
        # noses and mouths: the ranker's first 6 and the slider fit's own best 4. Nose 24 (an outlined circle) was
        # 14th and 31st of 31 by the ranker for Mario and 50934, whose noses it is; by the fit's score noses were in
        # the first 6 for 88% of 16 benchmark uploads against 81% (2026-11-20)
        for p in ("nose", "mouth", "eyes"):
            q = [o for _, o in Q.ranked(frame, p, valid)]
            fs_ = []
            for o in sorted(PS.options(p)):
                _, v = PS.fit(frame, valid, p, o, faces[0], rots=[0])
                if v is not None:
                    fs_.append((v, o))
            f = [o for _, o in sorted(fs_, reverse=True)]
            FIT_FIRST[p] = f[0] if f else None
            merged = list(dict.fromkeys(q[:6] + f[:4] + q[6:]))[:KP.get(p, K)]
            if p in ("nose", "mouth") and MN_ON:
                # by colour (mouthnose.py, 2026-11-25): its first 5, the ranker's 2 and the slider fit's 3: the file's
                # mouth among these 10 for 166 of 187 uploads against 135 for the ranker's 6 and the fit's 4, its nose
                # for 105 of 108 against 92
                mn = MN.rank(frame, valid, p, faces[0])
                for sc_, o_, sl_, var_, *_ in mn:
                    MNFIT[(p, o_)] = {"sliders": {**sl_, **({"rotation": -16} if var_["up"] else {})}, "lip": var_["lip"]}
                n_ = [t_[1] for t_ in mn]
                if n_:
                    FIT_FIRST[p] = n_[0]
                say(f"  {p} by colour: {[(t_[1], round(t_[0]), t_[2], *[k_ for k_, v_ in t_[3].items() if v_]) for t_ in mn[:5]]}")
                merged = list(dict.fromkeys(n_[:5] + q[:2] + f[:3] + n_[5:] + q))[:KP.get(p, K)]
            if p == "eyes":
                # eyes by the fit's own score first: on 29 benchmark uploads the right eye was in its first 8 for 59%
                # against 24% for the ranker (first 16: 76% against 34%), 2026-11-20
                merged = list(dict.fromkeys(f[:8] + q[:2] + f[8:]))[:KP.get(p, K)]
            if p == "eyes" and os.environ.get("PC_EYEWHITE", "1") == "1":
                # eye whites (2026-11-22): where the picture shows eye whites, eyes that draw none (dots, dashes,
                # closed: 1-12, 59-72) aren't tried. On saved runs the good copies' eyes matched the picture's
                # white (83398 1042 -> 1008, Mario 1518 -> 1539, Gandalf 445 -> 415) and the bad picks had none
                # (83741 1210 -> 6, Freddie 244 -> 0, Jessie 482 -> 8): their files have dots under big painted eyes,
                # so a white-eyed part looks closer. Only for an eye-like amount of white (150-2500 px; white face
                # paint or a white background fill the boxes) on skin that isn't white
                pw = eye_white(frame, valid)
                sk = np.median(frame[365:420, 135:295].reshape(-1, 3), axis=0)
                if 150 <= pw <= 2500 and sk.min() <= 200:
                    keep_ = [o for o in merged if CAT_WHITE.get(o, 0) >= 0.2 * pw]
                    more = [o for o in f + q if CAT_WHITE.get(o, 0) >= 0.2 * pw and o not in keep_]
                    merged = (keep_ + more)[:KP.get(p, K)]
                    say(f"  the picture shows eye whites ({pw} px): only eyes that draw white")
            say(f"  {p} shortlist: ranker {q[:6]} + fit {f[:4]} -> {merged}")
            parts[p] = merged
        # no brows at all is an option too (Peter Griffin, 52600), never tried before
        if 0 not in parts["eyebrows"]:
            parts["eyebrows"] = parts["eyebrows"] + [0]
        if os.environ.get("PC_BROW", "9"):
            # brows as one plain brow (2026-11-23): no score picks brows (the file's brow came first in none of 11
            # saved runs, even moved to the file's own height, and 12% of 165 benchmark uploads by the ranker). By
            # outline overlap with the file's brow (0.5 or more), always brow 9 does 111 of 165 against the ranker's
            # 31, and on 21 console copies with files 0.51 on average against the copier's 0.26. Its height is still
            # stepped and no brows still tried. PC_BROW= (empty) searches as before
            parts["eyebrows"] = [int(os.environ.get("PC_BROW", "9")), 0]
        if 0 not in parts["nose"]:  # and no nose (Miku, 75898)
            parts["nose"] = parts["nose"] + [0]
    changed = {p: {"option": parts[p][0]} for p in PARTS if parts[p][0] != guess[p]["option"]}
    if changed:
        say("parts re-read on the tightened placement:", {p: v["option"] for p, v in changed.items()}, build(changed))
        cur = score(con.front())
    def facial_hair():
        # facial hair before the mouth and nose are tried: in the picture a moustache covers the mouth, and
        # without it Mario's mouth trials chose a dark open mouth (45) matching the moustache over his own (4)
        best["beard_done"] = True
        # facial hair: the offline read suggests pieces too often, so the console decides (kept only if closer)
        hm = H.hair_colour_mask(frame, valid, bg)
        # read with each candidate face shape and the clearest kept: the picture's beard area depends on the shape's
        # chin, and a small change in placement took Gandalf's from 0.61 to 0.20 overlap with shape 8 (beard lost)
        # while shapes 14 and 1 still read 0.45 (2026-11-20)
        reads = []
        # every face shape, not just the candidates: on the next run Gandalf's candidates (8, 7, 5) read 0.20 at best
        # and shapes 14 and 1 (0.45) weren't among them
        for fs_ in dict.fromkeys([best["face_shape"]] + list(faces) + sorted(H.HEAD_SHIFT)):
            r_ = PB.read(frame, valid, np.median(frame[hm], axis=0) if hm.sum() > 50 else None, fs_)
            reads.append((PB.LAST.get("iou", 0.0), fs_, r_, dict(PB.LAST.get("picked") or {})))
        _, bfs, beard, _ = max(reads, key=lambda t: t[0])
        say(f"  facial hair read: {[(round(i, 2), f_) for i, f_, _, _ in reads]} -> shape {bfs}: {beard}")
        # below the overlap bar, the read on the face shape we built (2026-11-27): 48371's straight moustache read
        # right on her shape 2 at 0.32 while shape 14 read a wrong piece at 0.34, and neither reached 0.35. On 24 kept
        # copies a bar of 0.30 on the built shape adds this one and one false read (99398, 0.33), which the console
        # turns down like the others; the console keeps a beard only if the copy gets 4% closer
        low = float(os.environ.get("PC_BEARD_LOW", "0.30"))
        if not any(beard.values()):
            own_ = [t for t in reads if t[1] == best["face_shape"]]
            if own_ and own_[0][0] >= low and any(own_[0][3].values()):
                beard = own_[0][3]
                say(f"  facial hair read on our face shape {best['face_shape']} at {own_[0][0]:.2f}: {beard}")
        best["beard"] = None
        if any(beard.values()):
            # facial hair has its own colour (default dark): Gandalf's grey beard drawn dark lost to none. The console
            # chooses between the hair's colour and the beard's own vote
            cur = plain = score(con.front())  # the whole score (after --parts, cur was a part's)
            cols = [c for c in dict.fromkeys([col["hair"] if col["hair"] is not None else 90, PB.colour_vote()]) if c is not None]
            # and each piece alone when the read has more than one (2026-11-22): Mario's moustache (11) won on the
            # 20th; on the 22nd the read added a beard (6), the pair lost to none and he got neither
            pieces = {p: o for p, o in beard.items() if o}
            variants = [pieces] + ([{p: o} for p, o in pieces.items()] if len(pieces) > 1 else [])
            for v in variants:
                for ci in cols:
                    spec_b = {p: ({"option": v[p], "colour": colour(ci)} if p in v else {"option": 0}) for p in pieces}
                    s = trial(f"facial hair {v} colour {ci}", spec_b)
                    say(f"  facial hair {v} in colour {ci}: {s}  (none {cur:.1f})")
                    if s is not None and s < cur - 0.3:
                        cur, best["beard"] = s, {**{p: None for p in beard}, **v, "colour": ci}
            if best["beard"] and cur > 0.96 * plain:
                # a false beard wins by little (2026-11-24): on saved runs real ones took 4.3-13% off the score with
                # none, false ones 3.7% at most (45779's sideburns 1.2%)
                say(f"  facial hair: only {100 * (1 - cur / plain):.1f}% better than none, so none")
                cur, best["beard"] = plain, None
            build({p: ({"option": best["beard"][p], "colour": colour(best["beard"]["colour"])} if best["beard"] and best["beard"].get(p)
                          else {"option": 0}) for p in pieces})
    best = {"face_shape": faces[0], **{p: parts[p][0] for p in PARTS}}
    # --fitted (2026-11-19): every candidate at the sliders read for it from the picture (portsliders.py). Of 8 test
    # Miis' eyes, brows, mouths and noses, 29 of 32 have moved sliders, and at the default ones the right option lost
    # to wrong ones that filled the same area (50934's eyes are 2 sizes up; 74064's mouth 3 down). Each part is also
    # pictured once with none, so a score can be tuned offline on what the part itself draws.
    FITTED = "--fitted" in FLAGS
    best["sliders"] = {}
    _fits = {}
    NONE = {}  # part -> our build's render with that part off
    ON = {}  # part -> our build's render once that part is settled (the other parts as in NONE), for the paint
    BEFORE_X = [None]  # our build before the extras (ears, blush), for the paint

    def psl(p, c):
        if not FITTED or p == "face_shape" or not c:
            return {}  # none (0) has no sliders to set
        if (p, c) not in _fits:
            # brows stay at their defaults: on 120 uploads the fit was worse than the default for every brow slider
            # but stretch (always the smallest size; often the hairline taken for the brow)
            if (p, c) in MNFIT:
                # again where the picture is now and with the face shape settled on
                r_ = MN.rank(frame, valid, p, best["face_shape"], opts=[c])
                sl = MNFIT[(p, c)]["sliders"]
                if r_:
                    sl = {**r_[0][2], **({"rotation": -16} if r_[0][3]["up"] else {})}
                    MNFIT[(p, c)] = {"sliders": sl, "lip": r_[0][3]["lip"]}
            else:
                sl, _ = PS.fit(frame, valid, p, c, best["face_shape"]) if p != "eyebrows" else ({}, None)
            sl = dict(sl or {}); sl.setdefault("size", 0)  # one slider always given, so Reset is pressed
            _fits[(p, c)] = sl
        return {"sliders": _fits[(p, c)], "relative": True, **lip(p, c)}

    def lip(p, c):
        """The mouth's lip button as the picture has it."""
        return {"lip": MNFIT.get((p, c), {}).get("lip", False)} if p == "mouth" and MN_ON else {}

    STACK = FITTED and "--parts" in FLAGS and os.environ.get("PC_STACK", "1") == "1" and ES.ready()
    stack_done, stack_won = [False], [None]

    def eye_stack():
        """The eyes and brows as a whole stack found offline (eyefit.py): eye shape, lashes, eyelid crease, eye bag,
        highlight and brow with their sliders and colours; the console only picks between the best few."""
        stack_done[0] = True
        skin = H.skin_of(frame.astype(np.int16))
        trial("eyes 0 none", {"eyes": {"option": 0}, "eyebrows": {"option": 0}})
        NONE["eyes"] = NONE["eyebrows"] = LAST[0]
        hair_rgb = GRID[col["hair"]] if col["hair"] is not None else (64, 32, 16)
        own = EF.hair_pixels(LAST[0], np.ones(valid.shape, bool), hair_rgb, skin=H.skin_of(LAST[0].astype(np.int16)))
        hair = EF.hair_pixels(frame, valid, hair_rgb, own, skin=skin)
        if max(hair_rgb) >= 70 and os.environ.get("PC_EYE_STRANDS", "1") == "1":
            # thin strands of the hair joined to it are painted, so brows in the hair's colour mustn't be fitted to
            # them: 66316's red strands between her eyes took a red brow 33 at height -8, spacing -3, both brows one
            # U on her nose (2026-11-26). Not for dark hair, whose strands can't be told from lashes and brows
            # with their soft edges (2 px): 66316's pink edges alone took a pink brow 33 (129k closer, 2026-11-26)
            hair = hair | (cv2.dilate(E.strands(frame, valid, H.hair_colour_mask(frame, valid, bg)).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        irises = [(20, 20, 20)] + EF.iris_colours(frame, valid, skin, hair)
        brows = [(0, 0, 0)] + ([tuple(float(v) for v in GRID[col["hair"]])] if col["hair"] is not None else []) + [(84, 50, 24)]
        brows += [c for c in EF.iris_colours(frame, valid, skin, hair, n=1, rows=(270, 340))
                  if min(np.abs(np.subtract(c, b)).sum() for b in brows) > 75]
        dy = ES.SHAPE_DY.get(best["face_shape"], 0.0)
        first = EF.Fit(frame, valid, skin, dy, hair, irises, brows)
        fit, res = first.solve(keep=8, log=lambda *a: say("   eyes:", *a))
        if stack_won[0]:
            # the last round's eyes, looked for again from where they were: the second search took 73942's right eyes
            # (34, its own sliders) to others from a worse start (548k; from where they were 509k, 2026-11-25)
            again_ = fit.tidy(*fit.again(*fit.refine(*stack_won[0], 2)), log=lambda *a: say("   eyes:", *a))
            say(f"  eyes: the last round's {again_[1]['eyes']['option']} from where they were: {again_[0]:.0f} (the search {res[0][0]:.0f})")
            res = sorted([again_] + res, key=lambda r: r[0])
        uneven = first.uneven()
        say(f"  eyes: best fit {res[0][0]:.0f}, the two sides apart by {uneven:.0f}")
        if "--paint" in FLAGS and res[0][0] > 1400000 and uneven > float(os.environ.get("PC_PAINTED", "600000")):
            # no eyes of the game's come near and the picture's two don't mirror each other: they're painted. The face
            # is left bare and painted: 54009's wink got two round eyes (2.36m, 885k). The fit alone isn't enough: big
            # noses and moustaches take Mario to 1.51m and Gandalf to 2.30m with eyes of the game's (2026-11-25)
            say("  the eyes are painted: the face is left bare for the paint")
            best["stack"] = {p_: {"option": 0} for p_ in ("eyes", "eyebrows") + ES.DETAILS}
            build(best["stack"])
            ON["eyes"] = con.front()
            best["painted"], best["eyes"], best["eyebrows"], best["eye_colour_fp"] = True, 0, 0, 90
            best["sliders"]["eyes"] = best["sliders"]["eyebrows"] = {}
            return True

        def spec(st, iris):
            out = {}
            for p_ in ("eyes", "eyebrows") + ES.DETAILS:
                d = st.get(p_) or {}
                if not d.get("option"):
                    out[p_] = {"option": 0}
                    continue
                out[p_] = {"option": d["option"], "sliders": {"size": 0, **d.get("sliders", {})}, "relative": True}
            out["eyes"]["colour"] = colour(nearest_grid(iris) if max(iris) > 45 else 90)
            if out["eyebrows"].get("option"):
                # the colour the picture has along the brow; dark ones are black unless brown fitted and it's brown
                rgb = fit.brow_colour(st) or st["eyebrows"].get("rgb", (0, 0, 0))
                fitted_ = st["eyebrows"].get("rgb")
                if (col["hair"] is not None and fitted_ is not None and os.environ.get("PC_BROW_HAIRCOL", "1") == "1"
                        and np.abs(np.subtract(fitted_, GRID[col["hair"]])).sum() < 3):
                    # fitted in the hair's own colour: brows that colour are masked out as hair strands, so the re-read
                    # only sees what's round them. 73961's grey brows (file 50, hair 40) were read as the brown wrinkles
                    # under them (92), Miku's (file 35, hair 15) as black in her first run (2026-11-30)
                    rgb = tuple(float(v) for v in fitted_)
                near_ = min(brows, key=lambda b: np.abs(np.subtract(b, rgb)).sum())
                out["eyebrows"]["colour"] = colour(nearest_grid(near_ if np.abs(np.subtract(near_, rgb)).sum() < 75 else rgb))
                bi_, si_ = out["eyebrows"]["colour"]["palette_index"], col["skin"]
                if (si_ is not None and os.environ.get("PC_BROW_SKIN", "1") == "1"
                        and np.abs(np.subtract(GRID[bi_], (SKIN if si_ >= 100 else GRID)[si_])).sum() < 40):
                    # brows in the skin's own colour draw nothing but hide paint: 99369's (9 on skin 102, read where its
                    # black fringe covers them) left a pink band across the black painted over its forehead. Of 58 kept
                    # copies the other was 71474's white on white, whose file has none (2026-11-30)
                    out["eyebrows"] = {"option": 0}
            return out
        y_, x_ = slice(ES.Y0, ES.Y0 + ES.RH), slice(ES.X0, ES.X0 + ES.RW)
        tried = []
        for l, st, iris in [r for r in res[:3] if r[0] <= 1.25 * res[0][0]]:  # each takes 3 minutes to enter
            sp_ = spec(st, iris)
            if trial(f"eye stack {st['eyes']['option']}", sp_) is None:
                continue
            real = fit.loss_of(LAST[0][y_, x_].astype(np.float32)) + fit.price(st, iris)
            say(f"  eye stack {st['eyes']['option']}: drawn offline {l:.0f}, on the console {real:.0f}"
                + (" (under the hair)" if eyes_hidden(LAST[0]) else ""))
            tried.append((real if not eyes_hidden(LAST[0]) else 1e12, len(tried), st, iris, sp_))
        prev = stack_won[0]
        if prev and os.environ.get("PC_EYE_LASTSTACK", "1") == "1":
            # the last round's stack as it was entered: on the finer placement 73942's own eyes (34, 524k on the console)
            # were looked for again and came back with lashes at spacing -14, 609k on the console against 533k offline,
            # and lost to 24 (588k); the console now also judges the stack that won before (2026-11-26)
            sp_ = spec(*prev)
            if all(sp_ != t[4] for t in tried) and trial(f"eye stack {prev[0]['eyes']['option']} as before", sp_) is not None:
                real = fit.loss_of(LAST[0][y_, x_].astype(np.float32)) + fit.price(*prev)
                say(f"  eye stack {prev[0]['eyes']['option']} as before: on the console {real:.0f}"
                    + (" (under the hair)" if eyes_hidden(LAST[0]) else ""))
                tried.append((real if not eyes_hidden(LAST[0]) else 1e12, len(tried), prev[0], prev[1], sp_))
        if not tried:
            return False
        _, i_, st, iris, sp_ = min(tried)
        stack_won[0] = (st, iris)
        b_, e_ = sp_.get("eyebrows") or {}, sp_.get("eyes") or {}
        if (os.environ.get("PC_BROW_LOW", "1") == "1" and b_.get("option")
                and (b_.get("sliders") or {}).get("vertical", 0) - (e_.get("sliders") or {}).get("vertical", 0) < -3):
            # brows 4 or more steps lower than the eyes are copying something else (2026-12-02): 60816's brown brows
            # 15 sat on her dark-green lips as a moustache (brows -5, eyes +6). Of 370 files 1 has its brows that low
            # against its eyes; the copier did it in 10 copies, never with the file's brows. The paint takes the brows
            say(f"  eye stack: brows {b_['option']} left out, lower than the eyes")
            sp_ = {**sp_, "eyebrows": {"option": 0}}
            i_ = -1
        if i_ != len(tried) - 1:
            build(sp_)
        ON["eyes"] = con.front()
        best["eyes"], best["eyebrows"] = st["eyes"]["option"], sp_["eyebrows"].get("option", 0)
        best["stack"] = {p_: d for p_, d in sp_.items()}
        best["eye_colour_fp"] = sp_["eyes"]["colour"]["palette_index"]
        for p_ in ("eyes", "eyebrows"):
            best["sliders"][p_] = sp_[p_].get("sliders", {})
        say(f"  eye stack: {({p_: (d['option'], d.get('sliders')) for p_, d in sp_.items() if d['option']})}")
        return True

    def late_hair(moved=False):
        """The hairs for painting read once more where the picture now sits (2026-11-25): 83129's fringe (24) was read
        only here, after the face shape moved the head. Of five saved copies four gain one to three more trials, one of
        them the file's fringe. Where the picture has moved, the two best of the hairs tried before are tried again."""
        nonlocal best_h, ren
        if "--paint" not in FLAGS or best_h == ("set", 0) or "hair_sub_colour" in BUILT or os.environ.get("PC_HAIRLATE", "1") != "1":
            return
        lined, sure, worth = lines_hairs(frame, valid, bg) if LINES else ([], False, {})
        if lined:
            say(f"  hair late by its lines: {lined}" + (" (sure)" if sure else ""))
        seen, more = {c[:2] for c in rens}, []
        if moved:
            for c in sorted(rens, key=lambda c: hair_score(score, rens[c]) - worth.get(hair_front(c), 0)):
                if c != ("set", 0) and c[:2] != best_h[:2] and c[:2] not in {m[:2] for m in more} and len(more) < 2:
                    more.append(c)
        late = more + [(back_candidates(frame, valid, bg, c, k=1) or [c])[0] for c in paintable_hairs(frame, valid, bg)
                       if c[:2] not in seen][:3]
        late += [c for c in lined[:1] if hair_front(c) != hair_front(best_h) and c[:2] not in {m[:2] for m in late}
                 and (sure or c[:2] not in seen)]
        if no_ties(FLAGS):
            late = [c for c in late if not tied(c)]
        ren = con.front()
        tried, on = [(hair_score(score, ren) - worth.get(hair_front(best_h), 0), best_h)], best_h
        for c in late:
            s = trial(f"hair late {c}", hair_spec(c))
            on = c if s is not None else None
            if s is None:
                continue
            rens.setdefault(c, LAST[0])
            hid = hides(eye_ink(LAST[0]))
            v = hair_score(score, LAST[0]) - worth.get(hair_front(c), 0)
            say(f"  hair late {c}: {v:.1f}  whole {s:.1f}  (kept {tried[0][0]:.1f})" + (" hides an eye" if hid else ""))
            if not hid:
                tried.append((v, c))
        mine = [t for t in tried if sure and hair_front(t[1]) == hair_front(lined[0])]
        v, c = min(mine or tried, key=lambda t: t[0])
        if not mine and v >= tried[0][0] - 0.3:
            c = best_h
        if late and on != c:
            build(hair_spec(c))
            ren = con.front()
        if c != best_h:
            say(f"  hair late: {best_h} -> {c}")
            best_h = c
        if (LINES and os.environ.get("PC_BARE", "1") == "1" and (best_h[0] == "pair" and best_h[1] not in BARE
                or best_h[0] == "set" and best_h[1] != 0 and os.environ.get("PC_BARE_SET", "1") == "1")):
            # painted hair over a bare hairline (hairpick.painted): the paint draws the strands, which a fringe's own
            # would hide. The back is kept; a whole hairstyle (a set) gets the best untied back (2026-12-03)
            flag, top = hair_painted(frame, valid, bg)
            c = (bare_hair(best_h) if best_h[0] == "pair" else bare_for_set(frame, valid, bg)) if flag else None
            if c:
                if trial(f"hair painted {c}", hair_spec(c)) is not None:
                    ren = con.front()
                    say(f"  hair painted (lines {top:.2f}): {best_h} -> {c}")
                    best_h = c
                else:
                    build(hair_spec(best_h))
                    ren = con.front()

    replaced, face_rens = [False], {}
    for p, cands in (("face_shape", faces), *(((p, parts[p]) for p in PARTS) if "--parts" in FLAGS else ())):
        part = None if p == "face_shape" else p
        if p != "face_shape" and not replaced[0] and os.environ.get("PC_REPLACE", "1") == "1":
            replaced[0] = True
            if lm_start and H.HEAD_SHIFT.get(best["face_shape"], 0) != skull0 and os.environ.get("PC_LM_RETIGHTEN", "0") != "1":
                # but not a landmark start (2026-12-01): on the 16 kept copies with a truth it went further off on 10
                # (median +2 px; 71914 30 -> 61, 75898 4 -> 29, 70440 2 -> 18), and it took the close-up 106268 55 px
                # aside, an eye off the canvas
                say(f"  face shape {best['face_shape']} moved the skull: the landmark placement is kept")
            elif H.HEAD_SHIFT.get(best["face_shape"], 0) != skull0:
                # the face shape moved the skull (2026-11-22): its hair and features moved up to 22 px against a
                # placement tuned on the first shape; Freddie's moustache then lost to none (271 against 259; with
                # the first shape it won 143 against 159). Tightened again on the new render before the parts
                ren = con.front()
                if place_hair[0] != best_h:  # 45779 went 3 px out to 34 lined up by the hair for painting (2026-11-24)
                    build(hair_spec(place_hair[0]))
                    ren = con.front()
                was_ = score(ren)
                place = refine_place(pic, ren, place, bg=bg, bounds=SB, anchor=AN)
                if place_hair[0] != best_h:
                    build(hair_spec(best_h))
                    ren = con.front()
                frame, valid = framed(pic, place)
                tdir and np.savez_compressed(os.path.join(tdir, "picture.npz"), frame=frame, valid=valid, bg=bg)
                score = Scorer(frame, valid, bg)
                pic_ink = eye_ink(np.where(valid[..., None], frame, 255))
                say(f"  face shape {best['face_shape']} moved the skull: placement tightened again, error {perr(place)}, whole {was_:.1f} -> {score(ren):.1f}")
            late_hair()
        if p == "mouth":
            facial_hair()
        if STACK and p == "eyes" and not stack_done[0] and eye_stack() and not best.get("painted") and os.environ.get("PC_FINER", "1") == "1":
            # with the head, hair and eyes on, the picture lined up to half a pixel (2026-11-24). Where the file's eyes
            # say the picture is, on 11 saved copies: at least 9 in 100 better, it was clearly nearer on two and
            # as near on two (102748 was 3 px and 1.75% out, James 1.5 px and 3%); under that, as often further. Before the eyes
            # are settled it's no better than chance
            place_, gain_ = finer_place(pic, con.front(), place, bg)
            say(f"  finer placement: {gain_:.1%} better, scale {place_[0] / place[0]:.4f}, error {perr(place_)}")
            # (with a hair chosen for painting on, only where its fringe is the one that fits: James was 3.5% too big,
            # his two hairs apart only at the back)
            if gain_ >= 0.09 and place_hair[0][:2] == best_h[:2]:
                # (picture px = frame px * scale + offset) how far the eyes move, and whether they're worth looking for again
                off_ = max(abs(214 * (place_[0] - place[0]) + place_[1] - place[1]), abs(347 * (place_[0] - place[0]) + place_[2] - place[2])) / place[0]
                big_ = off_ >= 1 or abs(place_[0] / place[0] - 1) >= 0.005
                resize_ = abs(place_[0] / place[0] - 1) >= 0.015
                place = place_
                frame, valid = framed(pic, place)
                tdir and np.savez_compressed(os.path.join(tdir, "picture.npz"), frame=frame, valid=valid, bg=bg)
                score = Scorer(frame, valid, bg)
                pic_ink = eye_ink(np.where(valid[..., None], frame, 255))
                # the face shapes judged again where the picture now sits (2026-11-25): 102748's own (4) lost to 0 by
                # 10.3 to 11.9 with the picture 2% too big; by 12.1 to 13.5 it wins on the finer placement
                again_ = {o: face_outline(frame, valid, r) + face_prior(o, 0.9) for o, r in face_rens.items()}
                if len(again_) > 1 and min(again_.values()) < 35:
                    o2, o1 = min(again_, key=again_.get), best["face_shape"]
                    say(f"  face shapes on the finer placement: { {o: round(v, 1) for o, v in again_.items()} }")
                    if o2 != o1 and again_[o2] < again_[o1] - 0.5:
                        build({"face_shape": {"option": o2}})
                        best["face_shape"] = o2
                        if H.HEAD_SHIFT.get(o2, 0) != H.HEAD_SHIFT.get(o1, 0):
                            place_, gain_ = finer_place(pic, con.front(), place, bg)
                            say(f"  face shape {o1} -> {o2}; placed again: {gain_:.1%} better, scale {place_[0] / place[0]:.4f}, error {perr(place_)}")
                            place = place_ if gain_ > 0 else place
                            frame, valid = framed(pic, place)
                            tdir and np.savez_compressed(os.path.join(tdir, "picture.npz"), frame=frame, valid=valid, bg=bg)
                            score = Scorer(frame, valid, bg)
                            pic_ink = eye_ink(np.where(valid[..., None], frame, 255))
                        big_ = True
                if resize_:
                    late_hair(moved=True)
                if big_:
                    eye_stack()
        if p in ("eyes", "eyebrows") and best.get("stack"):
            continue
        if p in ("mouth", "nose") and best.get("painted"):  # painted with the rest of the face
            best[p], best["sliders"][p] = 0, {}
            build({p: {"option": 0}})
            continue
        if part and FITTED:
            trial(f"{p} 0 none", {p: {"option": 0}})
            NONE[p] = LAST[0]
            build({p: {"option": best[p]}})
        if part:
            ren = con.front()
            keep(ren, f"{p} {best[p]} first guess"); cur = score(ren, part)
            say(f"  {p} {best[p]} (first guess): {cur:.1f}")
        if p == "eyes":
            # each eye candidate in the iris colour read for it: in black, Gandalf's own eyes (48, blue in the
            # picture) lost to closed eyes (64) by 3 (2026-11-17)
            ecol = lambda c: {"colour": colour(next(v_ for v_ in (EC.read(frame, valid, c), 90) if v_ is not None))}
        elif p == "eyebrows" and os.environ.get("PC_BROWCOL", "1") == "1" and col["hair"] is not None and max(GRID[col["hair"]]) < 120:
            # brows in a dark hair's colour, else their own default brown (2026-11-23): against the 275 files with
            # brows, a colour within 40 of the file's brow colour 113 times against 64 for the default alone (mean
            # distance 95 -> 82); the hair's colour whatever it is 119 but further off on average, black 95
            ecol = lambda c: {"colour": colour(col["hair"])} if c else {}
        else:
            ecol = lambda c: {}
        if part and (p == "eyes" or FITTED):
            dflt = cur
            build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
            ren = con.front()
            keep(ren, f"{p} {best[p]} fitted {psl(p, best[p]).get('sliders', {})} colour {ecol(best[p]).get('colour', {}).get('palette_index')}")
            cur = score(ren, part)
            say(f"  {p} {best[p]} {psl(p, best[p])} {ecol(best[p])}: {cur:.1f}")
            if FITTED and dflt < cur - 0.3 and _fits.get((p, best[p])) != {"size": 0}:
                # the fit made it worse (2026-11-22): on 52600 (face shape 12) mouth 5, the file's, scored 75.2 at
                # its default sliders and 91.8 fitted, and lost to 44. Of 84 saved part stages only that run's mouth
                # and eyes did this. Back to the default sliders for this option, kept only if it scores better
                was, fitted_sl = cur, _fits.get((p, best[p]))
                _fits[(p, best[p])] = {"size": 0}
                build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
                ren = con.front()
                keep(ren, f"{p} {best[p]} default sliders colour {ecol(best[p]).get('colour', {}).get('palette_index')}")
                cur = score(ren, part)
                say(f"  {p} {best[p]} at its default sliders: {cur:.1f} (fitted {was:.1f})")
                if cur >= was:  # not repeated (the colour differs from the first guess's): the fit stays
                    _fits[(p, best[p])] = fitted_sl
                    build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
                    ren = con.front()
                    cur = was
            if p == "eyes" and FITTED and NONE.get("eyes") is not None:
                # the colour read where this first eye draws, for every candidate: the iris vote drew them all black
                # for Jessie, whose own eyes (61) then lost by 1.4; read this way it gave her blue (46) even on a
                # wrong eye (2026-11-20). A very dark iris reads None, and the iris vote stays
                fp = PCOL.read(frame, valid, NONE["eyes"], ren, dark_none=True)
                say(f"  eye colour read on the first eye: {fp}")
                if fp is not None and fp != ecol(best[p])["colour"]["palette_index"]:
                    ecol = lambda c, fp=fp: {"colour": colour(fp)}
                    build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
                    ren = con.front()
                    keep(ren, f"{p} {best[p]} fitted {psl(p, best[p]).get('sliders', {})} colour {fp}")
                    cur = score(ren, part)
                    say(f"  {p} {best[p]} in colour {fp}: {cur:.1f}")
            if p == "eyes" and FITTED and eyes_hidden(ren):
                say("  the first eyes are under the hair: any other wins")
                cur = 1e9
        scores = {best[p]: cur} if part else {}
        spart = part
        gains = {}  # a mouth's or nose's own pixels against none
        if p in ("mouth", "nose") and FITTED and NONE.get(p) is not None and best[p]:
            gains[best[p]] = own_gain(frame, valid, NONE[p], ren)
        if FITTED and p == "face_shape":
            # face shape judged on the chin alone: on the whole head (where the hair dominates) the file's shape lost
            # every time it was tried (4 of 8 copies); on the chin it won all 9 saved pairs (2026-11-21)
            Q.SEARCH["chin"] = (140, 440, 290, 520)
            spart = os.environ.get("PC_FACE", "jaw")  # jaw | chin
            ren = con.front()
            keep(ren, f"face_shape {best[p]} first guess")
            cur = score(ren, spart)
            say(f"  face_shape {best[p]} (first guess, {spart}): {cur:.1f}")
            cur += face_prior(best[p])  # and every candidate's below
            outline = {best[p]: face_outline(frame, valid, ren)}
            face_rens[best[p]] = ren
            scores = {best[p]: cur}
        # the kept option back on between candidates (each candidate sets the part's option, colour and sliders, so
        # skipping it would save about 25 builds a copy). Not proven lossless: on the console A, C and A, B, C gave front
        # views 350 (eyes) and 322 (mouth) px apart, maybe noise (2026-11-23). PC_RESTORE_SKIP=1 skips it
        restore = False
        for c in cands[1:]:
            if restore and os.environ.get("PC_RESTORE_SKIP") != "1":
                build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
            s = trial(f"{p} {c} fitted {psl(p, c).get('sliders', {})}", {p: {"option": c, **ecol(c), **psl(p, c)}}, spart)
            say(f"  {p} {c}{' ' + str(ecol(c)['colour']['palette_index']) if ecol(c) else ''} {psl(p, c)}: {s}")
            if s is not None and p == "eyes" and FITTED and eyes_hidden(LAST[0]):
                say("    under the hair: not taken")
                s = None
            if s is not None and p == "face_shape" and FITTED:
                s += face_prior(c)
                outline[c] = face_outline(frame, valid, LAST[0])
                face_rens[c] = LAST[0]
            if s is not None:
                scores[c] = s
                if p in ("mouth", "nose") and FITTED and NONE.get(p) is not None and c:
                    gains[c] = own_gain(frame, valid, NONE[p], LAST[0])
            if s is not None and s < cur - 0.3:
                cur, best[p], restore = s, c, False
            else:
                restore = True
        if restore:
            build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
        if FITTED and p == "face_shape" and outline and min(outline.values()) < 35:
            say(f"  face shapes by their filled outline: { {o: round(v, 1) for o, v in outline.items()} }")
            scores = {o: v + face_prior(o, 0.9) for o, v in outline.items()}
            best[p] = min(scores, key=scores.get)
            cur = scores[best[p]]
            build({p: {"option": best[p]}})
        if FITTED and spart and p != "eyes" and len(scores) > 1 and min(scores, key=scores.get) != best[p]:
            # every candidate was tried at its own sliders, so the lowest score wins outright: keeping the first
            # unless another beat it by 0.3 kept 50934's nose 15 (85.99) over her own 24 (85.96)
            best[p] = min(scores, key=scores.get)
            cur = scores[best[p]]
            say(f"  {p}: the lowest score is {best[p]} ({cur:.2f})")
            build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
        ff = FIT_FIRST.get(p)
        if gains:
            # mouths: the slider fit's own first (the file's in 12 of 25 saved copies), unless another is far closer on
            # its own pixels (48332's own mouth by 1,331; the wrong ones by up to 383), or the first draws more than it
            # explains (its own pixels worse than no mouth: 45779's first 4 at +346, her own 16 closest; 2026-11-26). Noses: the closest on its own
            # pixels, or none when that gains under 230 (files with a nose: 266 to 2,487 in 7 of 13; files with none, the
            # nose drawn by paint aside, up to 212); a nose left out is painted (2026-11-24)
            say(f"  {p}: own pixels against none { {o: round(v) for o, v in sorted(gains.items(), key=lambda t: t[1])} }")
            w_ = min(gains, key=gains.get)
            if p == "mouth":
                w_ = ff if ff in gains and gains[w_] > gains[ff] - 500 and gains[ff] <= 0 else w_
            elif gains[w_] > -230:
                w_ = 0
            if w_ != best[p]:
                say(f"  {p}: {w_} rather than {best[p]}")
                best[p], cur = w_, scores.get(w_, cur)
                build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}} if best[p] else {p: {"option": 0}})
        if p == "eyebrows" and FITTED and len(scores) > 1 and os.environ.get("PC_BROWSTEP", "1") == "1":
            # brow heights on the console (2026-11-22): brows are entered at their default sliders, and on James
            # (74068) every brow sat well above his eyes where his are right on them (his file: 3 steps down), so
            # none won by 3.8. The best two brows are moved up and down in steps of 2 while the score improves
            for c in [c for c in sorted(scores, key=scores.get) if c][:2]:
                sl, cs = dict(psl(p, c).get("sliders", {"size": 0})), scores[c]
                for d in (-2, 2):
                    moved = False
                    for _ in range(3):
                        t_sl = {**sl, "vertical": sl.get("vertical", 0) + d}
                        s = trial(f"eyebrows {c} fitted {t_sl}", {p: {"option": c, **ecol(c), "sliders": t_sl, "relative": True}}, part)
                        say(f"  eyebrows {c} vertical {t_sl['vertical']:+d}: {s}  (was {cs:.1f})")
                        if s is None or s >= cs - 0.3:
                            break
                        sl, cs, moved = t_sl, s, True
                    if moved:
                        break
                for d in (-1, 1):  # then a single step either way (James: 4 down by twos, his file 3)
                    t_sl = {**sl, "vertical": sl.get("vertical", 0) + d}
                    s = trial(f"eyebrows {c} fitted {t_sl}", {p: {"option": c, **ecol(c), "sliders": t_sl, "relative": True}}, part)
                    say(f"  eyebrows {c} vertical {t_sl['vertical']:+d}: {s}  (was {cs:.1f})")
                    if s is not None and s < cs - 0.3:
                        sl, cs = t_sl, s
                        break
                _fits[(p, c)], scores[c] = sl, cs
            b_ = min(scores, key=scores.get)
            if b_ != best[p] or (b_ and _fits.get((p, b_), {}).get("vertical")):
                best[p], cur = b_, scores[b_]
            say(f"  eyebrows after the height steps: {best[p]} {psl(p, best[p]).get('sliders', {})} ({cur:.1f})")
            build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}} if best[p] else {p: {"option": 0}})
        if p == "eyebrows" and FITTED and best[p] == 0 and len(scores) > 1:
            # no brows only when clearly better (2026-11-21): our brows stay at default sliders, so one in the wrong
            # place costs more than none, and none won 4 of 9 runs on pictures with plain brows, by 0.07 to 2.5
            # (the one no-brow file among them, Peter Griffin, never had none first). A brow of about the right shape
            # in roughly the right place looks closer than no brows
            b2 = min((c for c in scores if c), key=scores.get, default=None)
            if b2 is not None and scores[0] > scores[b2] - 3.0:
                say(f"  eyebrows: none only {scores[b2] - scores[0]:.2f} better than {b2}, so {b2}")
                best[p], cur = b2, scores[b2]
                build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
        if p == "eyes" and FITTED and len(scores) > 1:
            # the best two eyes' sizes, stretch and height a step either way on the console: similar eyes were within
            # 2 of each other and the slider read decided (70440's own 23 lost to 50 by 1.6, its stretch read 0
            # where the file has -2), 2026-11-20
            for c in sorted(scores, key=scores.get)[:2]:
                sl, cs = dict(psl(p, c).get("sliders", {"size": 0})), scores[c]
                for sid in ("size", "stretch", "vertical"):
                    for d in (1, -1):
                        t_sl = {**sl, sid: sl.get(sid, 0) + d}
                        s = trial(f"eyes {c} fitted {t_sl}", {p: {"option": c, **ecol(c), "sliders": t_sl, "relative": True}}, part)
                        say(f"  eyes {c} {sid} {d:+d}: {s}  (was {cs:.1f})")
                        if s is not None and eyes_hidden(LAST[0]):
                            say("    under the hair: not taken")
                            s = None
                        if s is not None and s < cs - 0.3:
                            sl, cs = t_sl, s
                            break
                _fits[(p, c)], scores[c] = sl, cs
            best[p] = min(scores, key=scores.get)
            cur = scores[best[p]]
            say(f"  eyes after the slider steps: {best[p]} {psl(p, best[p])['sliders']} ({cur:.1f})")
            build({p: {"option": best[p], **ecol(best[p]), **psl(p, best[p])}})
        if part and FITTED:
            best["sliders"][p] = psl(p, best[p]).get("sliders", {})  # none (0) has none
        if p == "eyes" and FITTED and NONE.get("eyes") is not None:
            # the eye colour read where our chosen eye draws (right after the eye trials, so nothing else has moved):
            # with fitted sliders our eye sits on the picture's, and on four copies this read the file's colour every
            # time the right eye was chosen (50934 81, Mario 36, Gandalf 66 where the iris vote said grey 50), and
            # Jessie's blue 46 even with a wrong eye (the vote: black), 2026-11-20
            ren = con.front()
            best["eye_colour_fp"] = PCOL.read(frame, valid, NONE["eyes"], ren, dark_none=True)
            say(f"  eye colour read where our eyes draw: {best['eye_colour_fp']}")
        if p == "mouth" and FITTED and NONE.get("mouth") is not None:
            # the mouth's own colour (lipstick; never set before): read where our mouth draws, kept only if closer.
            # Exact on the first two fitted copies (50934 peach 72, 74064 red 39), 2026-11-20
            ren = con.front()
            mc = PCOL.read(frame, valid, NONE["mouth"], ren)
            say(f"  mouth colour read: {mc}")
            if mc is not None and mc != 59:
                s = trial(f"mouth {best['mouth']} colour {mc}", {"mouth": {"option": best["mouth"], "colour": colour(mc), **psl("mouth", best["mouth"])}}, "mouth")
                say(f"  mouth {best['mouth']} in colour {mc}: {s}  (default colour {cur:.1f})")
                if s is not None and s < cur - 0.3:
                    cur, best["mouth_colour"] = s, mc
                else:
                    build({"mouth": {"option": best["mouth"], "colour": colour(59), **psl("mouth", best["mouth"])}})
        if p in ("mouth", "nose") and FITTED and best[p] and os.environ.get("PC_STEP", "1") == "1":
            # the chosen mouth's and nose's sliders a step at a time on the console, in their own colour (2026-11-23):
            # read from the picture, Jessie's lips came 3 taller than hers. Every step is kept only if closer
            def entry(sl):
                c_ = {"colour": colour(best["mouth_colour"])} if p == "mouth" and best.get("mouth_colour") is not None else {}
                return {p: {"option": best[p], **c_, "sliders": sl, "relative": True, **lip(p, best[p])}}
            sl, rng = dict(psl(p, best[p]).get("sliders", {"size": 0})), PS.geometry()[1][p]["sliders"]
            ren = con.front(); tries = 0
            own_ = NONE.get(p) is not None
            cur = own_gain(frame, valid, NONE[p], ren) if own_ else score(ren, part)
            step_ = 15.0 if own_ else 0.2
            if p == "mouth" and MN_ON and own_ and MN.variants(p, best[p])[-1][0]:
                # its lips the other way, in the colour settled on
                f_ = MNFIT.setdefault((p, best[p]), {"sliders": sl, "lip": False})
                f_["lip"] = not f_["lip"]
                s = trial(f"mouth {best[p]} lips {f_['lip']}", entry(sl), part)
                s = own_gain(frame, valid, NONE[p], LAST[0]) if s is not None else None
                say(f"  mouth {best[p]} lip button {'pressed' if f_['lip'] else 'not pressed'}: {s}  (was {cur:.1f})")
                if s is not None and s < cur - step_:
                    cur = s
                else:
                    f_["lip"] = not f_["lip"]
                    build(entry(sl))
            moved, last = True, True
            while moved and tries < 16:
                moved = False
                for sid in ("stretch", "size", "vertical"):
                    if sid not in rng or rng[sid].get("max") is None:
                        continue
                    for d in (-1, 1):
                        while tries < 16:
                            v_ = sl.get(sid, 0) + d
                            if not -rng[sid]["default"] <= v_ <= rng[sid]["max"] - rng[sid]["default"] or (MN_ON and sid == "vertical" and v_ > MN.TOP[p]):
                                break
                            # no bigger on the console than the colour fit may go (2026-11-28): the steps took 51457's mouth,
                            # where the file has none and the lower face is painted, to 4 up, and 55446's to 3 (file 1);
                            # offline, size-4 mouths were wrong 32 times in 34 and size 3-4 noses right 2 in 15
                            if sid == "size" and v_ > int(os.environ.get("MN_MOUTH_SMAX" if p == "mouth" else "MN_NOSE_SMAX", "2")):
                                break
                            t_sl = {**sl, sid: v_}
                            s = trial(f"{p} {best[p]} step {t_sl}", entry(t_sl), part); tries += 1
                            if s is not None and own_:
                                s = own_gain(frame, valid, NONE[p], LAST[0])
                            say(f"  {p} {best[p]} {sid} {v_:+d}: {s}  (was {cur:.1f})")
                            last = s is not None and s < cur - step_
                            if not last:
                                break
                            sl, cur, moved = t_sl, s, True
            _fits[(p, best[p])] = sl
            best["sliders"][p] = sl
            build(entry(sl))
            say(f"  {p} after the slider steps: {best[p]} {sl} ({cur:.1f})")
        if p in ("mouth", "nose") and NONE.get(p) is not None:
            ON[p] = con.front()
    # eye colour (252 of 370 known uploads set one; never set before 2026-11-17): the iris votes from the picture.
    # On 214 benchmark uploads with the file's eye option, the vote is within 100 of the file's colour for 78 against
    # 69 for leaving the default; a console check on the eye box chose wrongly (Mario's own blue lost to grey by 0.8:
    # the box also holds brows, nose and moustache), and a median of the picture's iris was worse (55), so the vote
    # is used as it is. With --parts the eye trials already wore it.
    best["eye_colour"] = best.get("eye_colour_fp") or EC.read(frame, valid, best["eyes"])
    if not best.get("stack"):
        build({"eyes": {"option": best["eyes"], "colour": colour(90 if best["eye_colour"] is None else best["eye_colour"])}})
    if not best.get("beard_done"):
        facial_hair()
    # glasses: whether a Mii wears them doesn't separate offline (16 of 214 benchmark uploads; bridge and template
    # cues fire on noses, eyes and face paint). On the console they're judged on the eye area only (on the whole
    # picture other parts' errors drown thin frames).
    # Tried 2026-11-12 on Peter Griffin (wears option 1) and Mario (none): the search finds Peter's option and height
    # (1, +3; size -2 where his file has -1), but it beats "no glasses" by 1.7 on him and gives Mario a false pair by
    # 3.5, so the score can't say whether there are glasses at all. Only with --glasses (the user says they're there).
    best["glasses"] = None
    gl = [o for _, o in Q.ranked(frame, "glasses", valid)][:3] if "--glasses" in FLAGS else []
    if gl:
        gcur = score(con.front(), "glasses")
        say(f"  no glasses (eye area): {gcur:.1f}")
    # thin frames that miss the picture's by a few px cost more than they gain (Peter's real option 1 at the default
    # size and height: 177 against 156 with none), so each candidate is tried at two sizes and three heights
    gspec = lambda c, dv=0, ds=0: {"glasses": {"option": c, "sliders": {"vertical": dv, "size": ds}, "relative": True}}
    for c in gl:
        for ds in (0, -2):
            for dv in (0, 3, -3):
                s = trial(f"glasses {c} size {ds:+d} vertical {dv:+d}", gspec(c, dv, ds), "glasses")
                say(f"  glasses {c} size {ds:+d} vertical {dv:+d}: {s}")
                if s is not None and (best["glasses"] is None or s < gcur - 0.3):
                    gcur, best["glasses"] = s, (c, dv, ds)
    build(gspec(*best["glasses"]) if best["glasses"] else {"glasses": {"option": 0}})
    best["extras"] = {}
    if "--extras" in FLAGS or "--ears" in FLAGS:
        # eyelashes, eyelid creases, eye bags, eye make-up, cheeks and wrinkles: common in uploads (eye bags 54%,
        # cheeks 52%, lashes 50%) and never tried before. Offline the residual can't tell them from our other parts'
        # errors (Mario, with none, shortlisted them all), so every option is tried, each scored on its own area
        MM = tfbcfg.load_yaml(tfbcfg.MENU_MAP)
        # 2026-11-17, Gandalf without --parts: on his wrong (closed) eyes every part found some option a little
        # closer on its own area (lashes, blush, freckles he hasn't got), and the copy looked worse. So an option
        # must gain 3% on its area and not lose on the whole head
        def both(feats, part):
            res = build(feats)
            if not any("completed" in x for x in res):
                return None, None
            ren = con.front()
            keep(ren, f"{part} {feats[part]}")
            return score(ren, part), score(ren)
        # ears (2026-11-20): 231 of 370 uploads show them (option 1 in 167) and a new Mii has none; never tried before
        extra_parts = (("ears",) if "--ears" in FLAGS else ()) + (E.EXTRAS if "--extras" in FLAGS else ())
        if best.get("stack"):  # the eye details are in the stack already
            extra_parts = tuple(p for p in extra_parts if p not in ES.DETAILS)
        if best.get("painted"):
            extra_parts = tuple(p for p in extra_parts if p == "ears")
        # extras that never won (2026-11-22): over 17 runs the lower lines were tried 238 times, upper lashes 85, eyelid
        # creases 34 and lower lashes 17, and none was ever kept; about 5.5 of a copy's ~60 minutes. Skipped unless
        # named in PC_EXTRAS_SKIP (set it empty to try them all). Face lines too (2026-11-26): over 10 console copies
        # they were kept 5 times (7 twice, 6 three times) and every one of those files had none; the 2 files with lines
        # (1) were missed anyway. 7 is in 4 of 370 shared files; the forehead lines stood in for 45939's painted fringe
        skip_x = set(filter(None, os.environ.get(
            "PC_EXTRAS_SKIP", "face_features_lower,eyelashes_upper,eyelashes_lower,eyelids,face_features").split(",")))
        extra_parts = tuple(p for p in extra_parts if p not in skip_x)
        BEFORE_X[0] = con.front()

        def blush():
            """Blush by its colours (portcheeks.py): the three best with their sliders and colours, each against none on
            the pixels it changes. Tried at its default place every option lost to none but twice in about 40 copies
            whose files have one (2026-11-25)."""
            none_ = con.front()
            ks_ = sorted(GRID)
            rk = CK.rank(frame, valid, best["face_shape"], mask=CK.drawn(none_), palette=np.array([GRID[k_] for k_ in ks_], float))
            say(f"  cheeks by colour: {[(r_[1], round(r_[4]), {a_: b_ for a_, b_ in r_[2].items() if b_}, None if r_[5] is None else ks_[r_[5]]) for r_ in rk[:4]]}")
            if os.environ.get("PC_CHEEKS_LOW", "1") == "1":
                # no blush pushed together under the nose (2026-12-02): 60816's dark-green lips, which no mouth drew, were
                # copied by cheeks 4 at spacing -6, vertical 6 and came out brown. Of 191 files with cheeks 1 sits that close
                # and low (spacing -5 or less, vertical 4 or more); the copier chose it in 5 of 33 copies, never the file's
                low_ = lambda r_: r_[2].get("spacing", 0) <= -5 and r_[2].get("vertical", 0) >= 4
                if any(low_(r_) for r_ in rk):
                    say(f"  cheeks: {sum(low_(r_) for r_ in rk)} left out, together under the nose")
                rk = [r_ for r_ in rk if not low_(r_)]
                if not rk:
                    return
            rk = [r_ for r_ in rk if r_[4] < -700 and r_[4] < 0.6 * rk[0][4]][:3]
            tried, spec_ = [], lambda r_: {"option": r_[1], "sliders": r_[2], "relative": True,
                                           **({"colour": colour(ks_[r_[5]])} if r_[5] is not None else {})}
            for r_ in rk:
                if trial(f"cheeks {r_[1]}", {"cheeks": spec_(r_)}) is None:
                    continue
                g_, part_ = CK.closer(frame, valid, none_, LAST[0])
                say(f"  cheeks {r_[1]}: {-g_:.0f} closer on its own pixels, {part_:.0%} of what differs there")
                tried.append((g_, part_, r_))
            # the closest of those that pass (2026-11-30): 47910's 1 was 99 closer but only 5% of what differs there, so it
            # failed and took her own 2 (97 closer, 60%) down with it. Over 37 logged copies this changed only her
            ok_ = [t_ for t_ in tried if t_[0] <= -60 and t_[1] >= 0.12] if os.environ.get("PC_CHEEKS_PASS", "1") == "1" else []
            won = min(ok_ or tried, key=lambda t_: t_[0], default=None)
            if won is None or won[0] > -60 or won[1] < 0.12:
                if tried:
                    build({"cheeks": {"option": 0}})
                return
            if won is not tried[-1]:
                build({"cheeks": spec_(won[2])})
            best["extras"]["cheeks"] = (won[2][1], ks_[won[2][5]]) if won[2][5] is not None else won[2][1]
            say(f"  cheeks: {won[2][1]} {won[2][2]}")

        for p in extra_parts:
            if p == "cheeks" and FITTED and CK.ready() and os.environ.get("PC_CHEEKS", "1") == "1":
                blush()
                continue
            Q.SEARCH[p] = E.box(p)
            if p == "ears":
                # scored on the ears alone, both sides (over the whole face's width Mario's ears moved it 0.3%)
                Q.SEARCH[p] = (63, 338, 143, 446)
                Q.LEFT_ONLY.add("ears")
            n = MM["features"][p]["options"]["count"]
            ren = con.front()
            pcur, wcur = score(ren, p), score(ren)
            p_none = pcur
            got = 0
            hidden = 0
            # off (2026-11-21): with the extras' steps measured (geomx.py), reading their sliders from the picture was
            # worse than leaving the defaults (wrinkle height off by 9-14 steps; the files mostly leave them at 0)
            xfit = os.environ.get("PC_XFIT") == "1" and FITTED and p in PS.extras_geometry() and p != "ears"

            def xsl(o):
                """An extra's sliders read from the picture (once its steps are measured: geomx.py), else none."""
                if not xfit:
                    return {}
                sl, _ = PS.fit(frame, valid, p, o, best["face_shape"])
                return {"sliders": {**(sl or {}), "size": (sl or {}).get("size", 0)}, "relative": True}
            ren_none = con.front() if p in E.COLOURED else None
            read_col = {}
            strand = (E.strands(frame, valid, H.hair_colour_mask(frame, valid, bg))
                      if p == "makeup" and os.environ.get("PC_MAKEUP_HAIR", "1") == "1" else None)
            for o in range(1, n):
                if strand is not None and o in E.library(p):
                    sh_ = E.hair_share(frame, valid, ren_none, p, o, strand)
                    if sh_ >= 0.5:
                        say(f"  {p} {o}: not tried, {sh_:.0%} of where it reads is the picture's hair")
                        continue
                # blush and make-up in the colour the picture shows there: in the default colour the right one lost
                # (Miku's blush) and its own colour was only tried once an option had won
                ci_ = E.colour_of(frame, valid, ren_none, p, o, GRID) if ren_none is not None and o in E.library(p) else None
                if (p == "makeup" and ci_ is not None and ci_ in (col["hair"], col["skin"])
                        and os.environ.get("PC_MAKEUP_OWN", "1") == "1"):
                    # make-up read in the Mii's own hair or skin colour is the hair or the face (2026-11-26): every false
                    # make-up on the console was (50934's 2 in 90, 66316's in 39, 99398's in skin 5) and none was ever
                    # right; of the 145 shared files with make-up, 8 use the hair colour and none the skin's
                    say(f"  {p} {o}: not tried, it reads in the {'hair' if ci_ == col['hair'] else 'skin'} colour ({ci_})")
                    continue
                if ci_ is not None:
                    read_col[o] = ci_
                s, w = both({p: {"option": o, **({"colour": colour(ci_)} if ci_ is not None else {}), **xsl(o)}}, p)
                say(f"  {p} {o}{f' in colour {ci_}' if ci_ is not None else ''}: {s}  whole {w}  (kept {pcur:.1f}, whole {wcur:.1f})")
                if s is not None and abs(s - p_none) < 0.05:
                    hidden += 1
                # ears hardly move the whole head: 70440's own (3) gained 8.6% on the ears and lost 0.18 on the whole
                if s is not None and s < pcur * 0.97 and w <= wcur + (0.5 if p == "ears" else 0):
                    pcur, wcur, got = s, w, o
            ear_sl = None
            if p == "ears":
                # the commonest ears (1) bigger and higher: uploads' ears are often moved (Peter Griffin's 1 at size +2,
                # height +1; Vanellope's 1 at +2, +4), and at the default size the pointed ones (4) filled their area
                for sl in ({"size": 2, "vertical": 1}, {"size": 2, "vertical": 3}, {"size": 1, "vertical": 1}):
                    s, w = both({p: {"option": 1, "sliders": sl, "relative": True}}, p)
                    say(f"  ears 1 {sl}: {s}  whole {w}  (kept {pcur:.1f}, whole {wcur:.1f})")
                    if s is not None and s < pcur * 0.97 and w <= wcur + 0.5:
                        pcur, wcur, got, ear_sl = s, w, 1, sl
            if p == "ears" and got == 4 and hidden:
                # options 1-3 scored exactly as none: our hair covers the ears, and only the pointed ones (4) poke
                # out, so they won whenever the picture showed any ear (Vanellope's and Peter Griffin's are 1)
                say("  ears: the others are under our hair, so no pointed ears")
                got = 0
            if got in read_col:
                got = (got, read_col[got])
            elif got and p in E.COLOURED:
                ren = con.front()
                build({p: {"option": got, **xsl(got)}})
                ren = con.front()
                ci = E.colour_of(frame, valid, ren, p, got, GRID) if got in E.library(p) else None
                if ci is not None:
                    s, w = both({p: {"option": got, "colour": colour(ci), **xsl(got)}}, p)
                    say(f"  {p} {got} in colour {ci}: {s}  whole {w}")
                    if s is not None and s < pcur - 0.3 and w <= wcur:
                        pcur, wcur, got = s, w, (got, ci)
            sp = ({p: {"option": got[0], "colour": colour(got[1])}} if isinstance(got, tuple) else {p: {"option": got}})
            if ear_sl and got == 1:
                sp[p].update({"sliders": ear_sl, "relative": True})
            elif p == "ears" and got and not isinstance(got, tuple):
                sp[p].update({"sliders": {"size": 0, "vertical": 0}, "relative": True})  # back to the default size
            if xfit and got:
                sp[p].update(xsl(got[0] if isinstance(got, tuple) else got))
            build(sp)
            if got:
                best["extras"][p] = (got, ear_sl) if ear_sl and got == 1 else got
        cur = score(con.front())
        say(f"  extras {best['extras']}: whole score {cur:.1f}")
    out = out_dir or tempfile.mkdtemp(prefix="tfb-copy-")
    os.makedirs(out, exist_ok=True)
    if "--paint" in FLAGS:
        # paint the picture wherever it still differs from our build (the parts draw over the paint), only over the
        # picture's own Mii, not its background; the canvas map is portpaint's linear one (checked on the console)
        # against our build with no face parts, so the paint holds the picture's whole eyes, brows, nose and mouth
        # under ours (against the full build, taking a wrong part off left holes where ours overlapped the picture's)
        stack = best.get("stack")
        if stack:  # the parts are right, so only what they can't draw is painted: hair strands, earrings, marks
            ren = con.front()
        else:
            build({p: {"option": 0} for p in PARTS})
            ren = con.front()
            build({p: {"option": best[p]} for p in PARTS})
        # kept so the paint rules can be tried offline (paintdry.py)
        Image.fromarray(ren).save(os.path.join(out, "blank_render.png"))
        Image.fromarray(frame).save(os.path.join(out, "frame.png"))
        np.save(os.path.join(out, "paint_inputs.npy"), {"valid": valid, "bg": bg, "face_shape": best["face_shape"]}, allow_pickle=True)
        # never clothes: the rules (and why) are in paintregion.py
        region = paint_region(frame, valid, bg, ren)
        if stack:
            # not over or round our own parts: small misplacements there would be painted as double lines
            all_ = region.copy()
            for p in ("eyes", "mouth", "nose"):
                if NONE.get(p) is not None:
                    # against our build with that part settled and nothing else changed since: ears put on later
                    # aren't the eyes (Jessie's earrings lost the half beside her ears), nor is a nose or mouth changed
                    # since (71761's missing nose couldn't be painted where the first guess's nose had been, 2026-11-24)
                    whole_ = ON.get(p, ren if BEFORE_X[0] is None else BEFORE_X[0])
                    d_ = np.abs(whole_.astype(np.int16) - NONE[p].astype(np.int16)).sum(axis=2) > 60
                    d_[:200] = False; d_[500:] = False
                    region &= ~cv2.dilate(d_.astype(np.uint8), np.ones((13, 13), np.uint8)).astype(bool)
            if NONE.get("eyes") is not None and col["hair"] is not None and best_h != ("set", 0):
                # the picture's strands of hair still are, up to the eyes: 45779's lost their middle between the brows
                # and James's curl its tip (2026-11-24). Our parts draw over them
                own_ = EF.hair_pixels(NONE["eyes"], np.ones(valid.shape, bool), GRID[col["hair"]], skin=H.skin_of(NONE["eyes"].astype(np.int16)))
                strand = EF.hair_pixels(frame, valid, GRID[col["hair"]], own_, skin=H.skin_of(frame.astype(np.int16))).astype(np.uint8)
                region |= all_ & cv2.erode(strand, np.ones((5, 5), np.uint8)).astype(bool)  # (it's given grown by 5)
            region = solid_only(frame, ren, region)
        if best_h != ("set", 0) and os.environ.get("PC_PAINT_OFFHAIR", "1") == "1":
            # not under our own hair (2026-11-27): on 36 kept copies' inputs 0-54% of the pixels to paint were (median 10%)
            oh = under_our_hair(ren, hc["palette_index"]) & region
            region &= ~oh
            say(f"  paint: {int(oh.sum())} pixels under our own hair left out")
        # threshold 40 (summed RGB) rather than 70: soft blush sits ~40 from the skin and was missed (Vanellope); on
        # Jessie's saved inputs 70 -> 30 only filled real differences (hair, chin), no specks (2026-11-13)
        canvas = paint_from(frame, valid, ren, threshold=float(os.environ.get("PAINT_THRESHOLD", "40")), region=region,
                            face_shape=best["face_shape"])
        canvas, dropped = drop_cut_shapes(canvas)
        say(f"  left out {dropped} canvas pixels of shapes cut by the canvas edge")
        pp = os.path.join(out, "paint.png"); Image.fromarray(canvas, "RGBA").save(pp)
        n = int((canvas[..., 3] > 0).sum())
        say(f"  paint: {n} canvas pixels")
        if n:
            con.open_paint()
            res = con.paint(pp, colours=int(os.environ.get("PAINT_COLOURS", "12")))
            say("  ", res)
            if not any("Painted" in x for x in res):
                raise SystemExit("paint stopped: the Mii is left open")
            cur = score(con.front())
            say(f"  painted: {cur:.1f}")
            # the paint now holds the picture's own version of any part we got wrong, under our part: try without it
            for p in () if stack else PARTS:
                s = trial(f"no {p}", {p: {"option": 0}})
                say(f"  without our {p}: {s}")
                if s is not None and s < cur - 0.3:
                    cur, best[p] = s, 0
                else:
                    build({p: {"option": best[p]}})
    # the hair as a new Mii's spec: its trials pressed the mirror button only to change it, so the last builds' flips
    # were toggles, and a set tried last overwrote the hair's colour
    for hp in ("hair", "hair_fringe", "hair_back"):
        BUILT.pop(hp, None)
    if best_h[0] == "set":
        BUILT["hair"] = {"option": best_h[1], "colour": hc, **({"flip": True} if len(best_h) > 2 else {})}
    else:
        fl = best_h[3][1:] if len(best_h) > 3 else (False, False)
        BUILT["hair"] = {"colour": hc}
        BUILT["hair_fringe"] = {"option": best_h[1], **({"flip": True} if fl[0] else {})}
        BUILT["hair_back"] = {"option": best_h[2], **({"flip": True} if fl[1] else {}),
                              **({"tying": best_h[4][1]} if len(best_h) > 4 else {})}
    return {"best": best, "hair": best_h, "colours": col, "minutes": (time.time() - t0) / 60, "frame": frame,
            "valid": valid, "guess": guess, "hair_colour": hc, "built": BUILT, "out": out, "stack": best.get("stack")}
