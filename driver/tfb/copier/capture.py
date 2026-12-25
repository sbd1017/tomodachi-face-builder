"""Picture the parts the picture copier compares against, on the user's own console (no game pictures ship).

Seven sets, each carried on from what's already there if a run is stopped:

1. the catalogue: every option of every part on a bald Mii (as `tfb catalogue`);
2. the fringes and backs again facing forwards (Face forwards, the right stick), as front/;
3. the long backs (54-110) tied both sides, one side, and one side mirrored, facing forwards, as front/hair_back_tie/
   (and back 60 untied, which the hair reader measures the tie against);
4. every eye at each rotation step from -3 to 3, as catalogue_var/eyes_r<step>/;
5. what the eye builder (stack.py) draws with, as catalogue_var/eye_stack/: every eye with no lash of its own, every
   eye in red (which pixels take the eye colour), and each lash, eyelid, eye bag and highlight drawn big. Where each
   eye shape puts them is measured numbers and ships in config/copier/;
6. every mouth with its lip button pressed (lips drawn on, or taken off the mouths that come with them), as
   catalogue_var/mouth_lip/;
7. every blush and set of freckles in black with the pair together, which shows how strongly each covers the skin, as
   catalogue_var/cheeks_black/.

On a throwaway Mii (Add a Mii > From scratch). It never presses + or Add Mii; give the Mii up afterwards.
These are the research sweeps (tiesweep.py, rotsweep.py and the front catalogue) as one job.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np

from .. import config as cfg
from ..catalogue import PREVIEW, Cataloguer, catalogue_features, option_path
from ..planner import flip_steps, tying_steps
from .console import AppConsole, face_forwards

TIE_BACKS = range(54, 111)
TIES = ((1, False), (2, False), (2, True))  # tying 0 is the plain back; 1 (both sides) is symmetric
ROTATIONS = (0, -3, -2, -1, 1, 2, 3)
# The state each set was measured in (the research took each on a new Mii; this job takes them all on one, so it sets
# what carries over): the backs on fringe 0, which draws only a small cap; the tied backs on fringe 15, a new Mii's
# own, which the hair reader takes back out (copier/hair.py); the eye builder's eyes at their default sliders.
BACKS_FRINGE, TIES_FRINGE = 0, 15
EYES_RESET = {"sliders": {"size": 0}, "relative": True}  # relative sliders press Reset first: all back to default
BLANK = {k: {"option": 0} for k in ("hair", "eyebrows", "eyes", "nose", "mouth")}


DETAILS = {"eyelashes_upper": (6, 6), "eyelashes_lower": (2, -8), "eyelids": (3, 4), "eye_bags": (3, -8)}
HIGHLIGHTS = 10
RED = {"palette_index": 49, "hex": "#f10d0c"}
BLACK = {"palette_index": 90, "hex": "#000000"}
FRECKLES = 6  # takes no colour


def catalogue_dir() -> Path:
    return cfg.CALIBRATION / "catalogue"


class FrontCataloguer(Cataloguer):
    """The catalogue's pictures, facing forwards."""

    def photograph(self, feature: str, index: int) -> None:
        self.seen = face_forwards(self.bot, wait=1.4 + self.settle)
        path = option_path(self.root, feature, index)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.seen.crop(PREVIEW).save(path, quality=92)


def _front(bot) -> object:
    return face_forwards(bot).crop(PREVIEW)


def _red(img) -> bool:
    """Some of the eye drawn in RED."""
    a = np.asarray(img)
    return bool(((a[..., 0] > 200) & (a[..., 1] < 60) & (a[..., 2] < 60)).sum() >= 20)


def _build(con: AppConsole, feats: dict) -> None:
    res = con.build(feats)
    if res != ["Result: completed"]:
        raise RuntimeError(f"{feats} didn't go in ({res[0]})")


def _rotation_in_memory(bot) -> list[int | None]:
    """The eye rotation in each place the creator may keep the Mii it's editing (None where it can't be read)."""
    from ..shared import RECORD_AT, NotAMiiFile, parse_charinfo

    got: list[int | None] = []
    for addr in RECORD_AT:
        try:
            reply = bot.send(f"peek 0x{addr:X} 152", expect_reply=True, reply_timeout=20)
            got.append(int(parse_charinfo(bytes.fromhex((reply or "").strip()))["eyeRotate"]))
        except (ValueError, OSError, KeyError, TypeError, NotAMiiFile):
            got.append(None)
    return got


def _eye_rotations(bot, con: AppConsole, menu_map: dict, k: int, want: dict[int, Path]) -> int:
    """Picture eye k at the rotation steps in `want` (steps from its default: path). One build at the default,
    then one button press per step, each read back from the creator's memory: a step whose rotation isn't what
    the build would have given (a dropped press, or no readable memory) is built the slow way instead.
    Returns how many pictures were taken."""
    from ..planner import slider_steps

    rot = menu_map["features"]["eyes"]["sliders"]["rotation"]
    top = int(rot["max"])
    taken: set[int] = set()

    def build_at(r: int) -> None:
        res = con.build({"eyes": {"option": k, "sliders": {"rotation": r}, "relative": True}})
        if res != ["Result: completed"]:
            raise RuntimeError(f"eyes {k} at rotation {r} didn't go in ({res[0]})")

    def picture(r: int, wait: float = 0.9) -> None:
        bot.pause(wait)
        p = want[r]
        p.parent.mkdir(parents=True, exist_ok=True)
        bot.screenshot().convert("RGB").crop(PREVIEW).save(p, quality=92)
        taken.add(r)

    build_at(0)
    if 0 in want:
        picture(0)
    low, high = min(want), max(want)
    if low < 0 or high > 0:
        before = _rotation_in_memory(bot)
        # to the rotation buttons, cursor on the left one, as the planner goes there (with its checks)
        nav, _ = slider_steps(menu_map["features"]["eyes"], {"rotation": -1}, "Eyes", "eyes", relative=True, no_reset=True)
        nav = nav[:next(i for i, s in enumerate(nav) if s.kind == "click" and s.button == "A")]
        if con.steps(nav) == "completed":
            at: int | None = None  # which place in memory holds the record
            d = r = 0  # its rotation at the default; the step it's on now
            side = "left"

            def press(way: int) -> bool:
                """One press (-1 left, +1 right); True if the rotation in memory is what a build of the new
                step would give."""
                nonlocal at, d, r, side
                if way > 0 and side == "left":
                    bot.click("DRIGHT")
                    bot.pause(0.2)
                    side = "right"
                bot.click("A", 1, gap=0.3)
                r += way
                bot.pause(0.9)
                now = _rotation_in_memory(bot)
                if at is None:  # the place that moved by one, the way pressed
                    at = next((i for i, (b, a) in enumerate(zip(before, now)) if b is not None and a == b + way), None)
                    if at is None:
                        return False
                    d = before[at]
                return now[at] == min(max(d + r, 0), top)

            ok = True
            while ok and r > low:
                ok = press(-1)
                if ok and r in want:
                    picture(r, 0)  # press() waited already
            while ok and r < high:
                ok = press(1)
                if ok and r > 0 and r in want:
                    picture(r, 0)
            if side == "right":
                bot.click("DLEFT")
            bot.click("Y")
    for r in sorted(set(want) - taken):
        build_at(r)
        picture(r)
    return len(taken)


def jobs(menu_map: dict) -> dict[str, list[Path]]:
    """Every picture the job takes, by set (whether or not it's there already)."""
    cat = catalogue_dir()
    var = cfg.CALIBRATION / "catalogue_var"
    out: dict[str, list[Path]] = {"catalogue": [], "front": [cat / "front" / "bald.jpg"], "ties": [], "eyes": []}
    for f in catalogue_features(menu_map):
        n = int(menu_map["features"][f]["options"]["count"])
        out["catalogue"] += [cat / f / f"{i:03d}.jpg" for i in range(n)]
    for f in ("hair_fringe", "hair_back"):
        n = int(menu_map["features"][f]["options"]["count"])
        out["front"] += [cat / "front" / f / f"{i:03d}.jpg" for i in range(n)]
    tie = cat / "front" / "hair_back_tie"
    out["ties"] = [tie / "060_t0.jpg"] + [tie / f"{c:03d}_t{t}{'_f' if fl else ''}.jpg" for c in TIE_BACKS for t, fl in TIES]
    n = int(menu_map["features"]["eyes"]["options"]["count"])
    out["eyes"] = [var / f"eyes_r{r}" / f"{k:03d}.jpg" for k in range(n) for r in ROTATIONS]
    st = var / "eye_stack"
    out["stack"] = ([st / "none.png"] + [st / f"{p}_{o}.png" for p, (k, _) in DETAILS.items() for o in range(1, k)]
                    + [st / "none60.png"] + [st / f"eye_highlights_{o}.png" for o in range(1, HIGHLIGHTS)]
                    + [st / f"{kind}_{e:02d}.png" for kind in ("plain", "red") for e in range(1, n)])
    out["lips"] = [var / "mouth_lip" / f"{o:02d}.png" for o in range(1, int(menu_map["features"]["mouth"]["options"]["count"]))]
    out["cheeks"] = [var / "cheeks_black" / f"{o}.png" for o in range(int(menu_map["features"]["cheeks"]["options"]["count"]))]
    return out


def to_do(menu_map: dict) -> dict[str, int]:
    return {k: sum(not p.exists() for p in v) for k, v in jobs(menu_map).items()}


def capture(bot, menu_map: dict, out: Callable[[str], None] = print, sets=("catalogue", "front", "ties", "eyes", "stack", "lips", "cheeks"),
            limit: int | None = None) -> int:
    """Take the missing pictures; returns how many were taken. limit: at most this many from each set after the
    catalogue (a quick check of the job)."""
    cat = catalogue_dir()
    run_dir = cfg.CALIBRATION / "catalogue_var" / "run"
    con = AppConsole(bot, run_dir, menu_map)
    con.start()
    taken = 0
    if "catalogue" in sets:
        features = catalogue_features(menu_map)
        missing = [f for f in features if any(not p.exists() for p in jobs(menu_map)["catalogue"] if p.parent.name == f)]
        if missing:
            out(f"The catalogue: {', '.join(missing)}")
            taken += Cataloguer(bot, menu_map, root=cat, out=out).run(missing)
    if "front" in sets:
        todo = [p for p in jobs(menu_map)["front"] if not p.exists()][:limit]
        if todo:
            out(f"Fringes and backs facing forwards: {len(todo)} to go")
            c = FrontCataloguer(bot, menu_map, root=cat / "front", out=out)
            c.check_creator()
            c.blank_face()
            backs = False
            for n, p in enumerate(todo, 1):
                if p.parent.name == "hair_back" and not backs:
                    # a back is drawn with the last fringe chosen: the fringes' last one would be in every picture
                    c.choose("hair_fringe", BACKS_FRINGE)
                    backs = True
                if p.name == "bald.jpg":
                    _front(bot).save(p, quality=92)
                else:
                    c.choose(p.parent.name, int(p.stem))
                    c.photograph(p.parent.name, int(p.stem))
                taken += 1
                if n % 25 == 0:
                    out(f"  facing forwards: {n}/{len(todo)}")
            c.choose("hair", 0)
    if "ties" in sets:
        todo = [p for p in jobs(menu_map)["ties"] if not p.exists()][:limit]
        if todo:
            out(f"Tied backs: {len(todo)} to go")
            con.build(BLANK)
            _build(con, {"hair_fringe": {"option": TIES_FRINGE}})
            mirrored = False  # the mirror button toggles and carries over to the next back: pressed only to change it
            on = None  # (back, tying) the creator shows now
            fmap = menu_map["features"]["hair_back"]
            for n, p in enumerate(todo, 1):
                c, rest = int(p.stem[:3]), p.stem[3:]
                t, fl = int(rest[2]), rest.endswith("_f")
                if on is not None and on[0] == c:
                    # the same back: only its tying style or mirror button changes, as a build would press them
                    steps = (tying_steps(fmap, t, "Back hair", "hair_back") if t != on[1] else []) + \
                        (flip_steps(fmap, "Back hair", "hair_back") if fl != mirrored else [])
                    status = con.steps(steps) if steps else "completed"
                    if status != "completed":
                        raise RuntimeError(f"back {c} tied {t} didn't go in ({status})")
                else:
                    res = con.build({"hair_back": {"option": c, "tying": t, **({"flip": True} if fl != mirrored else {})}})
                    if res != ["Result: completed"]:
                        raise RuntimeError(f"back {c} tied {t} didn't go in ({res[0]})")
                mirrored, on = fl, (c, t)
                p.parent.mkdir(parents=True, exist_ok=True)
                _front(bot).save(p, quality=92)
                taken += 1
                if n % 25 == 0:
                    out(f"  tied backs: {n}/{len(todo)}")
            con.build({"hair": {"option": 0}})
    if "eyes" in sets:
        todo = [p for p in jobs(menu_map)["eyes"] if not p.exists()][:limit]
        if todo:
            out(f"Eyes at each rotation: {len(todo)} to go")
            Cataloguer(bot, menu_map, root=cat, out=out).blank_face()
            by_eye: dict[int, dict[int, Path]] = {}
            for p in todo:
                by_eye.setdefault(int(p.stem), {})[int(p.parent.name.split("_r")[1])] = p
            n = 0
            for k, want in by_eye.items():
                got = _eye_rotations(bot, con, menu_map, k, want)
                taken += got
                if (n + got) // 50 > n // 50:
                    out(f"  eyes: {(n + got) // 50 * 50}/{len(todo)}")
                n += got
            con.build({"eyes": {"option": 0}})
    if "stack" in sets:
        todo = [p for p in jobs(menu_map)["stack"] if not p.exists()][:limit]
        if todo:
            out(f"The eye builder's pictures: {len(todo)} to go")
            Cataloguer(bot, menu_map, root=cat, out=out).blank_face()
            none = {p: {"option": 0} for p in (*DETAILS, "eye_highlights")}
            now = None  # what the creator is set up for

            def ready_for(kind: str, feats: dict) -> None:
                nonlocal now
                if now != kind:
                    _build(con, feats)
                    now = kind

            for n, p in enumerate(todo, 1):
                name = p.stem
                if name == "none" or name.rsplit("_", 1)[0] in DETAILS:
                    ready_for("tiny", {"eyes": {"option": 59, **EYES_RESET}, **none})
                    if name != "none":
                        part, o = name.rsplit("_", 1)
                        _build(con, {**{q: {"option": 0} for q in DETAILS if q != part},
                                     part: {"option": int(o), "sliders": {"size": 14, "vertical": DETAILS[part][1]}, "relative": True}})
                elif name == "none60" or name.startswith("eye_highlights_"):
                    ready_for("big", {"eyes": {"option": 60, "sliders": {"size": 3}, "relative": True}, **none})
                    if name != "none60":
                        _build(con, {"eye_highlights": {"option": int(name.rsplit("_", 1)[1])}})
                else:
                    kind, e = name.split("_")

                    def eye(colour: bool, reset: bool = True) -> dict:
                        # each eye shape keeps its own details: the two used above may still have some on. Its
                        # sliders too, partly: eye 21, turned before, stayed turned after a Reset on eye 5, and the
                        # rotation set leaves every shape turned (3 December). So each shape is Reset as it's chosen
                        return {"eyes": {"option": int(e), **({"colour": RED} if colour else {}),
                                         **(EYES_RESET if reset else {})},
                                **(none if e in ("59", "60") else {}),
                                **({"eyelashes_upper": {"option": 0}} if kind == "plain" else {})}

                    # the eye colour stays when the shape changes: after the first red eye, only the shape
                    kept = kind == "red" and now == "red"
                    _build(con, eye(kind == "red" and not kept))
                    now = kind
                    if kept:
                        img = _front(bot)
                        if not _red(img):  # no red to be seen: set the colour after all (the shape's just Reset)
                            _build(con, eye(True, reset=False))
                        else:
                            p.parent.mkdir(parents=True, exist_ok=True)
                            img.save(p)
                p.parent.mkdir(parents=True, exist_ok=True)
                if not p.exists():
                    _front(bot).save(p)
                taken += 1
                if n % 25 == 0:
                    out(f"  eye builder: {n}/{len(todo)}")
            con.build({"eyes": {"option": 0}})
    if "lips" in sets:
        todo = [p for p in jobs(menu_map)["lips"] if not p.exists()][:limit]
        if todo:
            out(f"Mouths with their lip button pressed: {len(todo)} to go")
            Cataloguer(bot, menu_map, root=cat, out=out).blank_face()
            for n, p in enumerate(todo, 1):
                # the game remembers the button for each mouth: each is pressed once, on this throwaway Mii
                _build(con, {"mouth": {"option": int(p.stem), "lip_toggle": True}})
                p.parent.mkdir(parents=True, exist_ok=True)
                _front(bot).save(p)
                taken += 1
                if n % 25 == 0:
                    out(f"  lips: {n}/{len(todo)}")
            con.build({"mouth": {"option": 0}})
    if "cheeks" in sets:
        todo = [p for p in jobs(menu_map)["cheeks"] if not p.exists()][:limit]
        if todo:
            out(f"Blush in black: {len(todo)} to go")
            Cataloguer(bot, menu_map, root=cat, out=out).blank_face()
            for p in todo:
                o = int(p.stem)
                _build(con, {"cheeks": {"option": 0} if not o else {
                    "option": o, **({} if o == FRECKLES else {"colour": BLACK}), "relative": True,
                    "sliders": {"size": 0, "stretch": 0, "vertical": 0, "spacing": -6}}})
                p.parent.mkdir(parents=True, exist_ok=True)
                _front(bot).save(p)
                taken += 1
            con.build({"cheeks": {"option": 0}})
    return taken

