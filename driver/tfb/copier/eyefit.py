# Generated from driver/calibration/scripts/eyefit.py by tools/sync_copier.py: change that, then sync.
"""The eye stack (eye shape, lashes, lid, bag, highlight, brow, with sliders) that best draws a picture's eyes,
found offline with eyestack's drawing (2026-11-23).

1. every eye shape at its sizes, stretches and turns, slid over both eyes at once (the right one mirrored): gain =
   how much nearer the picture gets than bare skin;
2. for the best few, the brow and details are added one at a time, whichever gains most, tried at many sizes and
   turns by the same correlation on what's still unexplained;
3. every slider stepped on the exact drawing until nothing improves, details that gain little dropped."""
from __future__ import annotations

import os

import cv2
import numpy as np

from . import eyestack as ES

CAP = 300.0  # per-pixel loss cap: a fringe or paint over an eye can't outweigh the rest
LAM = 1000.0  # a detail must gain this much (summed colour difference / 1)
# brows no lower than -5 (2026-11-26): 5 of 275 uploads with a brow go below it, and 66316's brow 32 at -6 sat on her
# eyes in place of her thick lashes (her own brow is under the fringe). Offline at -5 she has no brow and 102748, 45939,
# 50934 and 74064 keep the brows they had
BROW_LOW = int(os.environ.get("PC_BROW_LOW", "-5"))
LIM = {"eyes": {"vertical": (-7, 7), "spacing": (-2, 6), "rotation": (-3, 4), "size": (-4, 3), "stretch": (-3, 3)},
       "eyebrows": {"vertical": (BROW_LOW, 7), "spacing": (-4, 10), "rotation": (-5, 6), "size": (-4, 4), "stretch": (-3, 3)}}


def hair_pixels(frame, valid, hair_rgb, own=None, skin=None):
    """The hair as big connected pieces of its colour (and its shades), so a lash or a brow of the same colour isn't
    taken for hair. own: the hair on our own render (no eyes or brows), where known: well inside its face, and round
    the eyes without it, only thick pieces are hair (dark hair's strands touch the lashes)."""
    f = frame.astype(np.float32); h = np.asarray(hair_rgb, np.float32)
    if h.max() < 70:
        m = f.max(-1) < 75
    else:
        grey = h.max() - h.min() < 40  # grey or white hair: every grey is a shade of it, black lashes too
        s = np.clip((f @ h) / float(h @ h), .8 if grey else .35, 1.1 if grey else 1.35)
        dh = np.abs(f - s[..., None] * h).sum(-1)
        m = dh < (36 if grey else 60)
        if skin is not None and np.abs(np.asarray(skin, np.float32) - h).sum() > 40:
            # nearer the skin than the hair isn't hair: sandy hair a shade of which is the skin made all of a face hair,
            # and its eyes were looked for nowhere (83129, 46860; 2026-11-24)
            sk = np.asarray(skin, np.float32)
            t = np.clip((f @ sk) / float(sk @ sk), .6, 1.1)
            m &= np.abs(f - t[..., None] * sk).sum(-1) >= dh
    # hair the skin's colour (or a shade of it) made the whole face hair, and the eyes were looked for nowhere: on 4 of
    # 53 kept copies 88-99% of the eye area was hair (others 0-66%) and all four got eye 61 with a black iris
    # (2026-11-28). Where the hair covers half the face (grown from the cheeks to the game's hairline), the face
    # isn't hair: 69971 then gets her file's eye 60, its sliders and blue 26 exactly, 52703 and 64921 their files'
    # blue 56 and pink 28 (64921's eye 24 second). No other kept copy changes
    lim = float(os.environ.get("EF_FACEHAIR", "0.5"))
    if lim <= 1:
        from . import hair as H_
        ff = H_.face_fill(frame, valid)
        if ff.sum() > 5000 and (m & ff).sum() > lim * ff.sum():
            m &= ~ff
    m = (m & valid).astype(np.uint8)
    m[:90] = 0; m[520:] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lb, st, _ = cv2.connectedComponentsWithStats(m)
    big = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 1800]
    out = np.isin(lb, big).astype(np.uint8)
    if own is None:
        z = np.zeros(out.shape, bool); z[318:392, 122:306] = True
    else:
        z = ~cv2.dilate(own.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))).astype(bool)
        z[:, :100] = False; z[:, 328:] = False; z[400:] = False
    thick = cv2.morphologyEx(out, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23) if own is not None else (17, 17)))
    if own is not None:
        # a thick piece round the eyes joined to no other hair, once thinned, is an eye, not hair (71761's solid black
        # eyes touch a strand and were left out of the fit, so his eyes went elsewhere; 2026-11-24)
        n, lb, st, cen = cv2.connectedComponentsWithStats(thick)
        for i in range(1, n):
            if z[lb == i].mean() >= .85 and 300 <= cen[i][1] <= 400 and st[i, cv2.CC_STAT_AREA] < 6000:
                thick[lb == i] = 0
    out = np.where(z, cv2.dilate(thick, np.ones((5, 5), np.uint8)) & out, out).astype(np.uint8)
    if own is not None:
        out |= cv2.erode(own.astype(np.uint8), np.ones((5, 5), np.uint8))  # own was grown already
    return cv2.dilate(out, np.ones((5, 5), np.uint8)).astype(bool)


def weights(frame, valid, skin, hair, irises, brows):
    """What a pixel counts: skin, black, white, iris and brow colours fully, hair not at all, anything else a little."""
    f = frame.astype(np.float32); sk = np.asarray(skin, np.float32)
    s = np.clip((f @ sk) / float(sk @ sk), .6, 1.1)
    w = np.full(f.shape[:2], .15, np.float32)
    w[np.abs(f - s[..., None] * sk).sum(-1) < 50] = 1
    w[f.max(-1) < 80] = 1
    w[(f.min(-1) > 222) & (f.max(-1) - f.min(-1) < 22)] = 1
    for c in list(irises) + list(brows):
        w[np.abs(f - np.asarray(c, np.float32)).sum(-1) < 75] = 1
    w[~valid] = 0
    if hair is not None:
        w[hair] = 0
    return w


# the middle 80% of each slider (the eyes: 90%) over the uploads known by their files (370)
USUAL = {(p, sid): r for p, d in {
    "eyes": {"vertical": (-5, 2), "spacing": (0, 3), "rotation": (-1, 2), "size": (-2, 3), "stretch": (-3, 3)},
    "eyebrows": {"vertical": (-4, 2), "spacing": (0, 2), "rotation": (-2, 1), "size": (-2, 0), "stretch": (-3, 1)},
    "eyelashes_upper": {"vertical": (-3, 4), "spacing": (-2, 11), "rotation": (-11, 7), "size": (-5, 2), "stretch": (-2, 3)},
    "eyelashes_lower": {"vertical": (0, 5), "spacing": (0, 8), "rotation": (0, 6), "size": (-5, 0), "stretch": (-3, 0)},
    "eyelids": {"vertical": (-9, -1), "spacing": (-3, 3), "rotation": (-1, 2), "size": (-6, 6), "stretch": (-3, 3)},
    "eye_bags": {"vertical": (1, 9), "spacing": (-2, 8), "rotation": (-1, 8), "size": (-2, 5), "stretch": (-3, 3)},
    "eye_highlights": {"vertical": (-1, 3), "spacing": (-3, 2), "rotation": (-3, 0), "size": (-3, 1), "stretch": (-3, 0)},
}.items() for sid, r in d.items()}


# the furthest any of the 370 uploads puts each detail's slider; beyond it a fit has used the part as something else
# (78187's upper lash at spacing -21 drew a black diamond between the brows, 2026-11-24)
FURTHEST = {(p, sid): r for p, d in {
    "eyebrows": {"vertical": (BROW_LOW, 7), "spacing": (-3, 10), "rotation": (-4, 5)},  # -8 in the uploads
    "eyelashes_upper": {"vertical": (-10, 9), "spacing": (-15, 16)},
    "eyelashes_lower": {"vertical": (-16, 12), "spacing": (-15, 11)},
    "eyelids": {"vertical": (-17, 18), "spacing": (-10, 13)},
    # eye bags: 98 in 100 of them, and a step more (45779's at size 14 and vertical -14 were black arcs at the ears)
    "eye_bags": {"vertical": (0, 16), "spacing": (-9, 14), "size": (-8, 8)},
    "eye_highlights": {"vertical": (-6, 9), "spacing": (-5, 5)},
}.items() for sid, r in d.items()}


# where 98 in 100 of the 370 uploads draw each detail from its eye's centre (px right and down on the left eye), and 3
# px more. Of 16 saved fits it passes every detail that looked right and catches the ones that didn't: 78187's lashes at
# his ears and between his brows, 45779's black arcs, 71761's mark by his brow (2026-11-24). Only the finished fit is
# checked: as a price in the search it blocked good steps (Miku's loss 486k -> 584k). Not highlights: 71761's own is 3
# px outside
DRAWN = {"eyelashes_upper": ((-44, 55), (-79, 19)), "eyelashes_lower": ((-38, 33), (-41, 43)), "eyelids": ((-24, 40), (-72, 12)),
         "eye_bags": ((-32, 55), (-55, 33))}


# how often the 370 known uploads use each option: rare shapes must fit clearly better (eyes 61, a dot under lashes and
# lids, is on 85 of 337; half the shapes are on none)
COUNTS = {
    "eyes": ({61: 85, 60: 32, 24: 31, 53: 16, 23: 14, 59: 13, 42: 10, 52: 10, 9: 9, 22: 7, 36: 7, 34: 7, 13: 6, 55: 6, 54: 5,
              14: 5, 63: 5, 21: 5, 51: 4, 70: 4, 62: 4, 16: 4, 25: 3, 19: 3, 75: 3, 1: 3, 66: 3, 20: 2, 26: 2, 35: 2, 11: 2,
              49: 2, 67: 2, 33: 2, 40: 2, 68: 2, 17: 1, 30: 1, 48: 1, 27: 1, 12: 1, 37: 1, 15: 1, 32: 1, 8: 1, 2: 1, 7: 1,
              38: 1, 39: 1, 43: 1, 4: 1}, 12000.0),
    "eyebrows": ({0: 95, 1: 69, 9: 49, 14: 23, 4: 17, 26: 13, 13: 12, 11: 8, 8: 7, 15: 7, 25: 6, 21: 6, 39: 5, 7: 5, 19: 4,
                  31: 4, 28: 4, 3: 3, 33: 3, 6: 3, 5: 3, 20: 3, 16: 3, 38: 3, 36: 2, 18: 2, 42: 2, 2: 2, 10: 2, 24: 1,
                  27: 1, 37: 1, 17: 1, 32: 1}, 2500.0),
    "eyelashes_upper": ({0: 164, 5: 112, 4: 30, 3: 22, 1: 20, 2: 13}, 2500.0),
    "eyelashes_lower": ({0: 232, 1: 138}, 2500.0),
    "eyelids": ({0: 176, 1: 125, 2: 69}, 2500.0),
    "eye_bags": ({0: 170, 2: 129, 1: 71}, 2500.0),
    "eye_highlights": ({0: 133, 1: 132, 7: 37, 6: 23, 2: 11, 8: 11, 9: 8, 5: 7, 4: 5, 3: 3}, 2500.0),
}
RARE = {p: {o: k * float(np.log(max(c.values()) / (c.get(o, 0) + .5))) for o in range(0, 80)} for p, (c, k) in COUNTS.items()}


def part(b):
    """add()'s answer as a stack entry."""
    return {"option": b[1], "sliders": b[2], **({"rgb": b[3]} if len(b) > 3 else {})}


class Fit:
    def __init__(self, frame, valid, skin, dy, hair=None, irises=((20, 20, 20),), brows=((0, 0, 0),)):
        y, x = slice(ES.Y0, ES.Y0 + ES.RH), slice(ES.X0, ES.X0 + ES.RW)
        self.F = frame[y, x].astype(np.float32)
        w = weights(frame, valid, skin, hair, irises, brows)[y, x].copy()
        w[:int(258 - ES.Y0)] = 0; w[int(432 - ES.Y0):] = 0
        w[int(382 - ES.Y0):, int(188 - ES.X0):int(240 - ES.X0)] = 0  # the nose
        w[:, :int(96 - ES.X0)] = 0; w[:, ES.RW - int(96 - ES.X0):] = 0
        self.w = w
        self.skin = np.asarray(skin, np.float32)
        self.dy = dy
        self.irises = [tuple(c) for c in irises]
        self.brows = [tuple(c) for c in brows]
        self.Ds = self.dist(self.skin)
        self.n = 0
        self.at = (0, 0)
        self.prepare()

    def shifted(self, ox, oy, sc=1.0):
        """The same fit with the picture moved by (ox, oy) and scaled about between the eyes: a placement a little out
        moves and scales everything alike."""
        g = Fit.__new__(Fit); g.__dict__.update(self.__dict__)
        cx, cy = ES.MIDX - ES.X0, 347 + self.dy - ES.Y0
        M = np.float32([[sc, 0, ox + cx * (1 - sc)], [0, sc, oy + cy * (1 - sc)]])
        g.F = cv2.warpAffine(self.F, M, (ES.RW, ES.RH), borderMode=cv2.BORDER_REPLICATE)
        g.w = cv2.warpAffine(self.w, M, (ES.RW, ES.RH), flags=cv2.INTER_NEAREST)
        g.Ds = g.dist(g.skin); g.at = (ox, oy, sc); g.prepare()
        return g

    def dist(self, c):
        return np.minimum(np.abs(self.F - np.asarray(c, np.float32)).sum(-1), CAP) * self.w

    def colours(self, st, iris):
        return {"white": (255, 255, 255), "black": (0, 0, 0), "colour": iris, "brow": (st.get("eyebrows") or {}).get("rgb", self.brows[0])}

    def draw(self, st, iris):
        return ES.render(st, self.skin, iris, self.dy, (st.get("eyebrows") or {}).get("rgb", self.brows[0]))

    def uneven(self):
        """How far the picture's two eyes are from mirroring each other (0 to about 1m). The game's eyes always mirror,
        so no pair of them can fit a picture that doesn't: 54009's painted wink 885k, the next of 28 uploads 418k."""
        y0, y1, best = 300 - ES.Y0, 420 - ES.Y0, None
        for ox in range(-8, 9):
            m = int(round(ES.MIDX - ES.X0)) + ox
            n = min(m, ES.RW - m)
            L, R = self.F[y0:y1, m - n:m][:, ::-1], self.F[y0:y1, m:m + n]
            w = np.minimum(self.w[y0:y1, m - n:m][:, ::-1], self.w[y0:y1, m:m + n])
            d = np.abs(cv2.GaussianBlur(L, (9, 9), 0) - cv2.GaussianBlur(R, (9, 9), 0)).sum(-1)
            s = float((np.minimum(d, CAP) * w).sum())
            best = s if best is None else min(best, s)
        return best

    def loss_of(self, R):
        y0, y1, x0, x1 = self.box
        d = np.abs(self.F[y0:y1, x0:x1] - R[y0:y1, x0:x1]).sum(-1)
        return float((np.minimum(d, CAP) * self.w[y0:y1, x0:x1]).sum())

    def prepare(self):
        """What the loss needs, worked out once: where anything counts at all, the bare skin, the unseen pixels."""
        ys, xs = np.nonzero(self.w > 0)
        self.box = (ys.min(), ys.max() + 1, xs.min(), xs.max() + 1) if len(ys) else (0, ES.RH, 0, ES.RW)
        self.blank = np.broadcast_to(self.skin, (ES.RH, ES.RW, 3)).copy()
        self.unseen = (self.w < .1).astype(np.float32)

    @staticmethod
    def is_hl(ls, i):
        """Whether layer i is the highlight: the last white one."""
        return all(k != "white" for k, _ in ls[i + 1:])

    def loss(self, st, iris):
        """Colour difference, plus a price per part, per step from where uploads usually have it, and for ink drawn
        where the picture can't say (hair, outside the face)."""
        self.n += 1
        extra = 0.0
        for p, d in st.items():
            if not d.get("option"):
                continue
            own = p == "eyelashes_upper" and d["option"] == ES.own_lash(st["eyes"]["option"])  # comes with the eye
            extra += 0.0 if own else RARE[p][d["option"]]
            if p != "eyes":
                extra += LAM
            if "rgb" in d and 0 < max(d["rgb"]) < 110:
                extra += 8000.0  # a thin black brow's soft edges look brown: brown must fit clearly better
            for sid, v in (d.get("sliders") or {}).items():
                lo, hi = USUAL.get((p, sid), (-3, 3))
                extra += (8000.0 if p == "eyes" else 700.0) * max(0, v - hi, lo - v)
                lo, hi = FURTHEST.get((p, sid), (-99, 99))
                extra += 1e6 * max(0, v - hi, lo - v)
        R = self.blank.copy()
        cols = self.colours(st, iris)
        unseen = self.unseen
        hl = (st.get("eye_highlights") or {}).get("option")
        ink = np.zeros((ES.RH, ES.RW), np.float32) if hl else None
        ls = ES.layers(st, self.dy)
        for i, (k, (a, y0, y1, x0, x1)) in enumerate(ls):
            if k != "white":
                extra += 60.0 * float((a * unseen[y0:y1, x0:x1]).sum())
            if hl:
                if k == "white" and i and np.any(a[ink[y0:y1, x0:x1] < .2] > .2):
                    extra += 120.0 * float((a * (1 - ink[y0:y1, x0:x1])).sum()) if self.is_hl(ls, i) else 0.0
                ink[y0:y1, x0:x1] = np.maximum(ink[y0:y1, x0:x1], a)
            box = R[y0:y1, x0:x1]
            R[y0:y1, x0:x1] = box + a[..., None] * (np.asarray(cols[k], np.float32) - box)
        return self.loss_of(R) + extra

    def price(self, st, iris):
        """What the loss adds to the colour difference: the parts, their unusual sliders, ink where nothing shows."""
        return self.loss(st, iris) - self.loss_of(self.draw(st, iris))

    # gain maps, folded onto the left eye's coordinates at half size
    @staticmethod
    def half(a):
        return cv2.resize(a, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA) * 4

    def fold(self, G, shift=None):
        """Both eyes' gains in the left eye's place: the right one mirrored, or moved by shift (highlights)."""
        if shift is None:
            return G + G[:, ::-1]
        M = np.float32([[1, 0, -shift], [0, 1, 0]])
        return G + cv2.warpAffine(G, M, (ES.RW, ES.RH))

    @staticmethod
    def corr(G, a):
        """Correlation of a half-size gain map with a drawing's own half-size box; returns (map, box origin)."""
        ys, xs = np.nonzero(a > .05)
        if len(xs) < 3:
            return None
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        t = a[y0:y1, x0:x1].astype(np.float32)
        if t.shape[0] >= G.shape[0] or t.shape[1] >= G.shape[1]:
            return None
        return cv2.matchTemplate(G, t, cv2.TM_CCORR), (x0, y0)

    @staticmethod
    def warp_half(a, M):
        H = np.diag([.5, .5, 1.0])
        return cv2.warpAffine(a, (H @ ES.OFF @ M)[:2], (ES.RW // 2, ES.RH // 2), flags=cv2.INTER_AREA)

    def eyes(self, keep=8, options=None):
        out = []
        gains = {}
        for c in self.irises:
            gains[c] = self.half(self.fold(self.Ds - self.dist(c)))
        gb = self.half(self.fold(self.Ds - self.dist((0, 0, 0)))); gw = self.half(self.fold(self.Ds - self.dist((255, 255, 255))))
        base_dy = ES.aff((0, 0), dy=self.dy)
        for e in options or sorted(int(k) for k in ES.defaults()):
            bl, wh, co = ES.base(e)
            best = None
            for rot in (-2, -1, 0, 1, 2):
                for size in range(-4, 4):
                    for st in (-3, -1, 0, 1, 3):
                        sl = {"rotation": rot, "size": size, "stretch": st}
                        M = base_dy @ ES.eye_matrix(sl)
                        B, Wh, C = (self.warp_half(a, M) for a in (bl, wh, co))
                        tot = np.maximum(np.maximum(B, Wh), C)
                        ys, xs = np.nonzero(tot > .05)
                        if len(xs) < 3: continue
                        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
                        if y1 - y0 >= gb.shape[0] or x1 - x0 >= gb.shape[1] // 2: continue
                        sx = (slice(y0, y1), slice(x0, x1))
                        r = cv2.matchTemplate(gb[:, :gb.shape[1] // 2 + 12], B[sx], cv2.TM_CCORR)
                        if Wh[sx].max() > .2: r = r + cv2.matchTemplate(gw[:, :gw.shape[1] // 2 + 12], Wh[sx], cv2.TM_CCORR)
                        if C[sx].max() > .2:
                            rs = [(cv2.matchTemplate(g[:, :g.shape[1] // 2 + 12], C[sx], cv2.TM_CCORR), c) for c, g in gains.items()]
                        else:
                            rs = [(0, self.irises[0])]
                        for rc, c in rs:
                            tot_ = r + rc
                            # only the lattice of places the sliders reach
                            for v in range(-7, 8):
                                yy = y0 + ES.ESTEP["vertical"] * v / 2
                                iy = int(round(yy))
                                if not 0 <= iy < tot_.shape[0]: continue
                                xsx = [(s, int(round(x0 + ES.ESTEP["spacing"] * s / 2))) for s in range(-2, 7)]
                                for s, ix in xsx:
                                    if 0 <= ix < tot_.shape[1]:
                                        g = float(tot_[iy, ix])
                                        if best is None or g > best[0]:
                                            best = (g, {**sl, "vertical": v, "spacing": s}, c)
            if best:
                out.append((best[0] - RARE["eyes"][e], e, best[1], best[2]))
        out.sort(key=lambda t: -t[0])
        return out[:keep]

    def add(self, st, iris, p, n=None):
        """The best placing of part p on what st leaves unexplained: (gain, option, sliders); with n, the n best
        options' best placings, best first."""
        each = {}

        def took(b):
            if b[1] not in each or b[0] > each[b[1]][0]:
                each[b[1]] = b

        def answer():
            top = sorted(each.values(), key=lambda t: -t[0])
            return top[:n] if n else (top[0] if top else None)
        R = self.draw(st, iris)
        cur = np.minimum(np.abs(self.F - R).sum(-1), CAP) * self.w
        E = ES.aff((0, 0), dy=self.dy) @ ES.eye_matrix(st["eyes"].get("sliders") or {})
        if p == "eyebrows":
            Gs = [(c, self.half(self.fold(cur - self.dist(c)))) for c in self.brows]
            E0 = ES.aff((0, 0), dy=self.dy)
            V, SP = np.meshgrid(np.arange(-8, 8), np.arange(-4, 8), indexing="ij")

            def look(o, rots, sizes, scs):
                a = ES.brow_shape(o)
                for rot in rots:
                    for size in sizes:
                        for sc in scs:
                            sl = {"rotation": rot, "size": size, "stretch": sc}
                            h_ = self.warp_half(a, E0 @ ES.brow_matrix(sl))
                            for c, G in Gs:
                                r = self.corr(G, h_)
                                if r is None: continue
                                m, (x0, y0) = r
                                iy = np.round(y0 + ES.ESTEP["vertical"] * V / 2).astype(int); ix = np.round(x0 + ES.ESTEP["spacing"] * SP / 2).astype(int)
                                ok = (ix >= 0) & (iy >= 0) & (ix < m.shape[1]) & (iy < m.shape[0])
                                if not ok.any(): continue
                                g = np.where(ok, m[np.clip(iy, 0, m.shape[0] - 1), np.clip(ix, 0, m.shape[1] - 1)], -1e9)
                                i = int(g.argmax())
                                took((float(g.flat[i]) - RARE[p][o], o, {**sl, "vertical": int(V.flat[i]), "spacing": int(SP.flat[i])}, c))
            for o in range(1, 43):  # a quick look at every brow, then the best ten closely
                look(o, (-3, 0, 3), (-2, 1), (-3, 0, 3))
            for o in sorted(each, key=lambda o: -each[o][0])[:10]:
                look(o, (-4, -2, -1, 0, 1, 2, 4), (-3, -1, 0, 1, 3), (-3, 0, 3))
            return answer()
        white = p == "eye_highlights"
        e = st["eyes"]["option"]
        if white:
            esl_ = st["eyes"].get("sliders") or {}
            c0 = E @ ES.detail_place(e, p, {}) @ np.array([*ES.PIV[p], 1.0])
            G = self.half(self.fold(cur - self.dist((255, 255, 255)), shift=2 * (ES.MIDX - c0[0])))
        else:
            G = self.half(self.fold(cur - self.dist((0, 0, 0))))
        rots = (0,) if white else (-12, -8, -5, -3, -1, 0, 1, 3, 5, 8, 12) if p == "eyelashes_upper" else (-3, -1, 0, 1, 3)
        for o in range(1, ES.COUNT[p]):
            a, T_ = ES.shape(p, o)
            for rot in rots if not (white and o in (4, 5, 6)) else (-4, -2, 0, 2, 4, 8):
                lo, hi = ES.span(e, p, "size"); so, si = ES.span(e, p, "stretch")
                vo, vi = ES.span(e, p, "vertical"); po, pi = ES.span(e, p, "spacing")
                for size in range(lo, hi + 1, 2):
                    for sc in range(so, si + 1, 2):
                        sl = {"rotation": rot, "size": size, "stretch": sc}
                        M = ES.highlight_matrices(e, esl_, sl, self.dy)[0] if white else E @ ES.detail_place(e, p, sl)
                        r = self.corr(G, self.warp_half(a, M @ T_))
                        if r is None: continue
                        m, (x0, y0) = r
                        lin = np.diag([1 + ES.ESTEP["size"] * esl_.get("size", 0), (1 + ES.ESTEP["size"] * esl_.get("size", 0)) * (1 + ES.ESTEP["stretch"] * esl_.get("stretch", 0))]) if white else E[:2, :2]
                        sg = 1 if not white else -1
                        vv, ss = np.arange(vo, vi + 1), np.arange(po, pi + 1)
                        V, SP = np.meshgrid(vv, ss, indexing="ij")
                        dx = sg * ES.DSTEP["spacing"] * SP; dy_ = ES.DSTEP["vertical"] * V
                        ix = np.round(x0 + (lin[0, 0] * dx + lin[0, 1] * dy_) / 2).astype(int)
                        iy = np.round(y0 + (lin[1, 0] * dx + lin[1, 1] * dy_) / 2).astype(int)
                        ok = (ix >= 0) & (iy >= 0) & (ix < m.shape[1]) & (iy < m.shape[0])
                        if not ok.any(): continue
                        g = np.where(ok, m[np.clip(iy, 0, m.shape[0] - 1), np.clip(ix, 0, m.shape[1] - 1)], -1e9)
                        i = int(g.argmax())
                        took((float(g.flat[i]) - RARE[p][o], o, {**sl, "vertical": int(V.flat[i]), "spacing": int(SP.flat[i])}))
        return answer()

    def refine(self, st, iris, rounds=6):
        st = {p: {**d, "sliders": dict(d.get("sliders") or {})} for p, d in st.items()}
        cur = self.loss(st, iris)
        for _ in range(rounds):
            imp = False
            for p in list(st):
                for sid in ("vertical", "spacing", "size", "rotation", "stretch"):
                    if not st[p].get("option"): continue
                    for d in (1, -1, 2, -2):
                        while True:
                            sl = dict(st[p]["sliders"]); v = sl.get(sid, 0) + d
                            lo, hi = LIM[p][sid] if p in LIM else ES.span(st["eyes"]["option"], p, sid)
                            if not lo <= v <= hi: break
                            sl[sid] = v
                            t = {**st, p: {**st[p], "sliders": sl}}
                            l = self.loss(t, iris)
                            if l < cur - 1: st, cur, imp = t, l, True
                            else: break
                if p != "eyes" and st[p].get("option"):
                    t = {q: d for q, d in st.items() if q != p}
                    if p == "eyelashes_upper" and ES.own_lash(st["eyes"]["option"]):
                        t[p] = {"option": 0, "sliders": {}}
                    l = self.loss(t, iris)
                    if l < cur: st, cur, imp = t, l, True
            if st.get("eyebrows", {}).get("option"):
                for c in self.brows:
                    if c != st["eyebrows"].get("rgb"):
                        t = {**st, "eyebrows": {**st["eyebrows"], "rgb": c}}
                        l = self.loss(t, iris)
                        if l < cur - 1: st, cur, imp = t, l, True
            for c in self.irises:
                if c != iris:
                    l = self.loss(st, c)
                    if l < cur - 1: iris, cur, imp = c, l, True
            if not imp: break
        return cur, st, iris

    def brow_colour(self, st):
        """The colour the picture has along the brow as placed: its commonest colour there, carried on to the dense
        end of the line from the skin to it (a thin black brow is mostly soft brown edge)."""
        px = [self.F[y0:y1, x0:x1][(a > .85) & (self.w[y0:y1, x0:x1] > 0)] for k, (a, y0, y1, x0, x1) in ES.layers(st, self.dy) if k == "brow"]
        px = np.concatenate(px) if px else np.zeros((0, 3), np.float32)
        if len(px) < 15:
            return None
        s = px[::max(1, len(px) // 400)]
        d = np.abs(s[:, None] - px[None]).sum(-1)
        n = np.where(np.abs(s - self.skin).sum(-1) > 70, (d < 40).sum(1), -1)
        i = int(n.argmax())
        if n[i] < 8:
            return None
        u = np.median(px[d[i] < 40], axis=0) - self.skin
        t = ((px - self.skin) @ u) / float(u @ u)
        on = np.abs(px - self.skin - t[:, None] * u).sum(-1) < 40
        c = np.clip(self.skin + u * np.percentile(t[on], 90), 0, 255) if on.sum() > 10 else self.skin + u
        return tuple(float(v) for v in c)

    def run(self, keep=6, options=None, log=lambda *a: None):
        res = []
        for g, e, sl, c in self.eyes(keep, options):
            st = {"eyes": {"option": e, "sliders": sl}, "eyelashes_upper": {"option": 0, "sliders": {}}}
            if ES.own_lash(e):
                st["eyelashes_upper"] = {"option": ES.own_lash(e), "sliders": {}}
            iris = c
            cur, st, iris = self.refine({"eyes": st["eyes"], "eyelashes_upper": st["eyelashes_upper"]}, iris, 2)
            for _ in range(6):
                cand = []
                for p in ("eyebrows",) + ES.DETAILS:
                    if (st.get(p) or {}).get("option"): continue
                    b = self.add(st, iris, p)
                    if b: cand.append((b[0], p, part(b)))
                cand.sort(reverse=True, key=lambda t: t[0])
                done = False
                for g_, p, d_ in cand[:2]:
                    if g_ < LAM: break
                    l, t, ci = self.refine({**st, p: d_}, iris, 2)
                    if l < cur - 1:
                        cur, st, iris, done = l, t, ci, True
                        break
                if not done: break
            cur, st, iris = self.refine(st, iris, 4)
            res.append((cur, st, iris)); log(round(cur), e, {p: d for p, d in st.items() if d.get("option")})
        res.sort(key=lambda t: t[0])
        res[:2] = [self.again(*r) for r in res[:2]]
        res.sort(key=lambda t: t[0])
        log("looked again:", round(res[0][0]), {p: d for p, d in res[0][1].items() if d.get("option")})
        return res

    def again(self, cur, st, iris, rounds=2):
        """Each part, and each pair of the lash, lid and brow, taken off and looked for afresh: added one at a time,
        an early part can have taken another's ink."""
        sets = [(p,) for p in ("eyelashes_upper", "eyelids", "eyebrows", "eye_bags", "eyelashes_lower", "eye_highlights")]
        sets += [("eyelids", "eyelashes_upper"), ("eyelashes_upper", "eyelids"), ("eyebrows", "eyelids"), ("eyelids", "eyebrows"),
                 ("eyelashes_upper", "eyebrows"), ("eyebrows", "eyelashes_upper"),
                 ("eye_bags", "eyelashes_lower"), ("eyelashes_lower", "eye_bags")]
        for _ in range(rounds):
            was = cur
            for ps in sets:
                t = {q: d for q, d in st.items() if q not in ps}
                t.setdefault("eyelashes_upper", {"option": 0, "sliders": {}})
                if len(ps) == 1:
                    # the biggest gain isn't always the part that fits best once stepped into place
                    tries = [self.refine({**t, ps[0]: part(b)}, iris, 2) for b in self.add(t, iris, ps[0], 2) if b[0] > LAM]
                    l, t, ci = min(tries + [self.refine(t, iris, 2)], key=lambda r: r[0])
                else:
                    for p in ps:
                        b = self.add(t, iris, p)
                        if b and b[0] > LAM:
                            _, t, _ = self.refine({**t, p: part(b)}, iris, 1)
                    l, t, ci = self.refine(t, iris, 2)
                if l < cur - 1:
                    cur, st, iris = l, t, ci
            if cur > was - 500:
                break
        return cur, st, iris

    def solve(self, keep=6, options=None, log=lambda *a: None, shift=8):
        """run(), with the picture's small misplacement found on the way. Returns (fit, results)."""
        first = []
        # the sliders' steps are 8 px up and down, so a placement 4 px out puts every eye between two of them, and the
        # right one's lead is lost (102748's own eye was fifth, and first by far at the right offset, 2026-11-24)
        for oy in (0, -4, -2, 2):
            at = self.shifted(0, oy) if oy else self
            for g, e, sl, c in at.eyes(min(3, keep), options):
                st = {"eyes": {"option": e, "sliders": sl}, "eyelashes_upper": {"option": ES.own_lash(e), "sliders": {}}}
                for p in ("eyebrows", "eyelids"):
                    b = at.add(st, c, p)
                    if b and b[0] > LAM:
                        st[p] = part(b)
                l, st, c = at.refine(st, c, 2)
                first.append((l + 400 * abs(oy), st, c, oy))
        first = sorted({round(t[0]): t for t in first}.values(), key=lambda t: t[0])
        bare = {1.0: self.loss_of(self.blank)}
        best = (first[0][0], 0, first[0][3], 1.0)
        for l0, st0, i0, _ in first[:3]:
            for sc in (1.0, .92, .94, .96, .98, 1.02, 1.04, 1.06, 1.08):
                near = None
                g0 = self.shifted(0, 0, sc)
                bare[sc] = g0.loss_of(g0.blank)
                for ox in range(-shift, shift + 1, 2):
                    for oy in range(-shift, shift + 1, 2):
                        l = self.shifted(ox, oy, sc).loss(st0, i0)
                        if near is None or l < near[0]:
                            near = (l, ox, oy)
                for ox, oy in {(near[1], near[2]), (0, 0)}:
                    l = self.shifted(ox, oy, sc).refine(st0, i0, 1)[0] * bare[1.0] / max(bare[sc], 1.0) + 400 * (abs(ox) + abs(oy)) + 60000 * abs(sc - 1)
                    if l < best[0]:
                        best = (l, ox, oy, sc)
        fit = self.shifted(*best[1:]) if best[1:] != (0, 0, 1.0) else self
        log("picture moved", fit.at)
        res = fit.run(keep, options, log)
        fit, res = self.settle(fit, res, best[1:], bare, log)
        res = [fit.tidy(*r, log=log) for r in res]
        return fit, sorted(res, key=lambda r: r[0])

    def settle(self, fit, res, at, bare, log):
        """The winner looked for again from where the picture might really be: the move was found with only the eyes,
        a brow and a lid, and a step or two out the sliders take it up with the wrong parts. Jessie's picture was moved
        up 2 px and her own brow lost to a lash's line (523k; her own parts unmoved 472k, 2026-11-24)."""
        norm = lambda l, m: l * bare[1.0] / max(bare[m[2]], 1.0) + 400 * (abs(m[0]) + abs(m[1])) + 60000 * abs(m[2] - 1)
        best = (norm(res[0][0], at), fit, at, None)
        seen = {at}
        for d in (2, 1):  # two pixels, then one (the search's own moves are two apart)
            ax, ay, sc = best[2]
            won = best[3] or res[0]
            for m in ([(0, 0, 1.0)] if d == 2 else []) + [(ax, ay - d, sc), (ax, ay + d, sc), (ax - d, ay, sc), (ax + d, ay, sc)]:
                if m in seen:
                    continue
                seen.add(m)
                g = self.shifted(*m)
                r = g.refine(won[1], won[2], 2)
                if norm(r[0], m) > 1.25 * best[0]:
                    continue
                r = g.again(*r)
                log("looked from", m, round(norm(r[0], m)), "against", round(best[0]))
                if norm(r[0], m) < best[0] - 2000:
                    best = (norm(r[0], m), g, m, r)
        if best[3] is None:
            return fit, res
        g = best[1]
        log("picture moved to", best[2], "instead:", round(best[3][0]), {p: d for p, d in best[3][1].items() if d.get("option")})
        return g, sorted([best[3]] + [g.refine(st, i, 2) for _, st, i in res[1:3]], key=lambda r: r[0])

    @staticmethod
    def strays(st):
        """The details drawn further from the eye than uploads draw them."""
        e, k, out = st["eyes"]["option"], ES._key(st["eyes"].get("sliders")), []
        for p, box in DRAWN.items():
            d = st.get(p) or {}
            o = d.get("option") and ES.offset(e, k, p, d["option"], ES._key(d.get("sliders")))
            if o and any(not lo <= v <= hi for v, (lo, hi) in zip(o, box)):
                out.append(p)
        return out

    def tidy(self, l, st, iris, log=lambda *a: None):
        """The fit without its stray details (the rest tightened again); the eye's own lash comes back if that's closer."""
        if not self.strays(st):
            return l, st, iris
        for _ in range(3):
            gone = self.strays(st)
            if not gone:
                break
            log("stray", gone, "left out of", st["eyes"]["option"])
            tries = [{**st, **{p: {"option": 0} for p in gone}}]
            own = ES.own_lash(st["eyes"]["option"])
            if "eyelashes_upper" in gone and own:
                tries.append({**tries[0], "eyelashes_upper": {"option": own, "sliders": {}}})
            l, st, iris = min((self.refine(t, iris, 1) for t in tries), key=lambda r: r[0])
        gone = self.strays(st)
        if gone:
            st = {**st, **{p: {"option": 0} for p in gone}}
            l = self.loss(st, iris)
        return l, st, iris


def iris_colours(frame, valid, skin, hair=None, n=2, grid=None, rows=(330, 400)):
    """The commonest colours round the eyes that aren't skin, black, white or hair."""
    y, x = slice(*rows), slice(125, 303)
    px = frame[y, x].reshape(-1, 3).astype(np.float32); ok = valid[y, x].reshape(-1)
    if hair is not None: ok = ok & ~hair[y, x].reshape(-1)
    px = px[ok]
    far = lambda c, t: np.abs(px - np.asarray(c, np.float32)).sum(-1) > t
    s = np.clip((px @ np.asarray(skin, np.float32)) / float(np.dot(skin, skin)), .5, 1.1)
    shade = np.abs(px - s[:, None] * np.asarray(skin, np.float32)).sum(-1) < 45
    px = px[far((0, 0, 0), 90) & far((255, 255, 255), 70) & far(skin, 70) & ~shade]
    out = []
    while len(px) > 60 and len(out) < n:
        q = (px // 20).astype(int); k = q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2]
        u, c = np.unique(k, return_counts=True)
        if c.max() < 25: break
        m = np.median(px[k == u[c.argmax()]], axis=0)
        out.append(tuple(float(v) for v in m)); px = px[np.abs(px - m).sum(-1) > 110]
    return out
