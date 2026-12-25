"""The screens after the face: body, name, gender, pronouns, dating, outfits, birthday, voice, family
and personality, up to the summary. It reads the screen before acting on each one, and it never
presses Add Mii without a typed yes: that's what puts a Mii on the island.

Layout: docs/creator-layout.md, "After the face".
"""

from __future__ import annotations

import time
from typing import Callable

from .sysbot import SysBot


class AfterFaceError(Exception):
    pass


GENDERS = ("male", "female", "non-binary")
PRONOUNS = ("he", "she", "they")
OUTFITS = ("men", "either", "women")
PERSONALITY = ("movement", "speech", "energy", "thinking", "overall")


PAGE_ORDER = ("abc", "symbols", "accents", "accents2")


def _keys(kb: dict) -> dict[str, list[tuple[str, int, int]]]:
    """Each character's keys: (page, column, row). A character can sit on two pages (- on ABC and #+=)."""
    out: dict[str, list[tuple[str, int, int]]] = {}
    for page in PAGE_ORDER:
        for r, row in enumerate(kb["pages"][page]["rows"]):
            for c, key in enumerate(row):
                if len(key) == 1:
                    out.setdefault(key, []).append((page, c, r))
    return out


def missing_key(name: str, kb: dict) -> str | None:
    """The first character of a name the keyboard map can't type, or None."""
    keys = _keys(kb)
    for ch in name:
        if ch != " " and ch.lower() not in keys and ch not in keys:
            return ch
    return None


def key_taps(text: str, kb: dict) -> list[tuple[int, int]]:
    """Touches that type text on the system keyboard, which opens on its ABC page. Shift lasts one
    key; a page stays until another tab is tapped. Raises KeyError for a character it lacks."""
    keys = _keys(kb)
    page = "abc"
    taps: list[tuple[int, int]] = []
    for ch in text:
        if ch == " ":
            taps.append(tuple(kb["space"]))
            continue
        upper = ch not in keys and ch.isupper()
        found = keys.get(ch.lower() if upper else ch)
        if not found:
            raise KeyError(ch)
        on, c, r = next((k for k in found if k[0] == page), found[0])
        if on != page:
            taps.append(tuple(kb["pages"][on]["tab"]))
            page = on
        if upper:
            taps.append(tuple(kb["shift"]))
        taps.append((kb["x0"] + kb["pitch"] * c, kb["row_y"][r]))
    return taps


class AfterFace:
    def __init__(self, bot: SysBot, menu_map: dict, *, out: Callable[[str], None] = print,
                 ask: Callable[[str], str] = input, timeout: float = 12.0) -> None:
        self.bot = bot
        self.c = menu_map["after_face"]
        self.out = out
        self.ask = ask
        self.timeout = timeout

    # -- the screen

    def score(self, img, screen: str) -> float:
        pts = self.c["screens"][screen]
        ok = 0
        for x, y, r, g, b in pts:
            p = img.getpixel((x, y))[:3]
            ok += abs(p[0] - r) + abs(p[1] - g) + abs(p[2] - b) < self.c["tolerance"]
        return ok / len(pts)

    def current(self, img) -> str | None:
        best = max(self.c["screens"], key=lambda s: self.score(img, s))
        need = self.c.get("loose", {}).get(best, self.c["match"])
        return best if self.score(img, best) >= need else None

    def on_summary(self, img) -> bool:
        """The summary, wherever its cursor is: a lit button covers some of its points."""
        return self.score(img, "summary") >= self.c.get("loose", {}).get("summary", self.c["match"])

    def wait_for(self, screen: str) -> None:
        end = time.monotonic() + self.timeout / max(self.bot.speed, 1)
        now = None
        while True:
            self.bot.sync()
            now = self.current(self.bot.screenshot())
            if now == screen:
                return
            if time.monotonic() > end:
                raise AfterFaceError(f"expected the {screen} screen, but it shows {now or 'something else'}")
            self.bot.pause(0.4)

    def press(self, button: str, count: int = 1) -> None:
        for _ in range(count):
            # + on the summary is Add Mii. Only run() may press it, after a typed yes.
            if button == "PLUS" and not self.bot.dry_run and self.on_summary(self.bot.screenshot()):
                raise AfterFaceError("the summary is already showing, so I won't press + (Add Mii)")
            self.bot.click(button)
            self.bot.pause(self.c["gap"])

    # -- the screens, in order

    def body(self, height: int = 0, build: int = 0) -> None:
        """Presses from the default: + is taller / heavier."""
        self.wait_for("body")
        self.press("DRIGHT" if height > 0 else "DLEFT", abs(height))
        self.press("DDOWN")
        self.press("DRIGHT" if build > 0 else "DLEFT", abs(build))
        self.press("PLUS")

    def tap(self, x: int, y: int) -> None:
        self.bot.touch(x, y)
        self.bot.pause(0.5)

    def type_name(self, name: str) -> None:
        kb = self.c["keyboard"]
        bad = missing_key(name, kb)
        if bad:
            raise AfterFaceError(f"the keyboard map has no key for {bad!r}")
        self.wait_for("keyboard")
        for x, y in key_taps(name, kb):
            self.tap(x, y)

    def name(self, name: str) -> None:
        bad = missing_key(name, self.c["keyboard"])
        if bad or not getattr(self.bot, "keyboard_known", True):
            self.wait_for("keyboard")
            why = f"the keyboard map has no {bad!r}" if bad else "your Switch's keyboard may be laid out differently"
            self.out(f"  Type the name {name!r} on the Switch yourself ({why}), then OK until the name screen shows Okay.")
            while True:
                self.ask("  Press Enter here when it's on that screen: ")
                if self.bot.dry_run:
                    break
                self.bot.sync()
                if self.current(self.bot.screenshot()) == "name":
                    break
                self.out("  That isn't the name screen yet.")
        else:
            self.type_name(name)
            self.press("PLUS")  # takes the suggestion, and turns Done into OK
            self.bot.pause(0.6)
            self.press("PLUS")
            self.wait_for("name")
        self.leave("name")

    def leave(self, screen: str, tries: int = 3) -> None:
        """Okay (+) until the screen changes: a press made while it is still settling can be lost
        (seen once, on the name screen after a long name)."""
        for _ in range(tries):
            self.press("PLUS")
            if self.bot.dry_run:
                return
            end = time.monotonic() + 2.5
            while time.monotonic() < end:
                self.bot.sync()
                if self.current(self.bot.screenshot()) != screen:
                    return
                self.bot.pause(0.3)
        raise AfterFaceError(f"the {screen} screen didn't take Okay")

    def gender(self, gender: str, dating: list[str] | None = None) -> None:
        """Non-binary goes on to pronouns, dating and outfit screens. Male and female go straight to
        the birthday, with dating preferences behind X on this screen (and a default already ticked)."""
        self.wait_for("gender")
        self.press("DDOWN", GENDERS.index(gender))
        self.press("A")
        if gender != "non-binary" and dating is not None:
            self.press("X")
            self.dating(dating)
            self.wait_for("gender")
        self.press("PLUS")

    def pronouns(self, pronouns: str) -> None:
        self.wait_for("pronouns")
        self.press("DDOWN", PRONOUNS.index(pronouns))
        self.press("A")

    def dating_ticks(self, img) -> list[bool]:
        """Which of Male, Female, Non-binary are ticked: a ticked row has an orange circle at its left."""
        ticked = []
        for y in self.c["dating_rows_y"]:
            orange = 0
            for x in range(690, 736, 5):
                for dy in range(-16, 17, 8):
                    r, g, b = img.getpixel((x, y + dy))[:3]
                    orange += r > 220 and g < 130 and b < 70
            ticked.append(orange >= 6)
        return ticked

    def dating(self, ticks: list[str] | None = None) -> None:
        self.wait_for("dating")
        want = [g in (ticks or []) for g in GENDERS]
        self.bot.sync()
        have = self.dating_ticks(self.bot.screenshot())
        row = 0
        for i in range(len(GENDERS)):
            if want[i] != have[i]:
                self.press("DDOWN" if i > row else "DUP", abs(i - row))
                row = i
                self.press("A")
        self.press("PLUS")

    def outfit(self, outfit: str = "either") -> None:
        self.wait_for("outfit")
        self.press("DRIGHT", OUTFITS.index(outfit))
        self.press("A")

    def birthday(self, day: int | None, month: int | None, age: int | None = 18, dont_age: bool = False,
                 adult: bool = True) -> None:
        """Fields start empty and on Month. The first press up on Day sets it to 01 and fills the month
        with 01 too, so the month then needs one press fewer. The age's first press sets 18; down from
        there goes to 0 (Child below 18). Any field can stay empty: with no age, Okay leads to a
        "child or an adult?" screen instead."""
        self.wait_for("birthday")
        if day and month:
            self.press("DLEFT")
            self.press("DUP", day)
            self.press("DRIGHT")
            self.press("DUP", month - 1)
        self.press("DRIGHT")
        if age is not None:
            if not 0 <= age <= 200:
                raise AfterFaceError(f"age {age} is out of range")
            self.press("DUP")
            if age >= 18:
                self.taps("DUP", age - 18)
            else:
                self.taps("DDOWN", 18 - age)
            if dont_age:
                self.press("DRIGHT")
                self.press("A")
        self.press("PLUS")
        if age is None:
            self.wait_for("child_adult")
            if adult:
                self.press("DDOWN")
            self.press("A")

    def taps(self, button: str, count: int) -> None:
        """Quick repeated presses (measured reliable at 0.04 s on the voice sliders; 0.08 s used)."""
        for _ in range(count):
            self.bot.click(button)
            self.bot.pause(self.c.get("quick_gap", 0.08))
        self.bot.pause(self.c["gap"])

    def voice(self, row: int = 0, col: int = 0, custom: dict | None = None) -> None:
        """The Simple tab's 5x2 grid, or with `custom` the Custom tab's sliders (0-50) and melody (1-6)."""
        self.wait_for("voice")
        if custom:
            # Values a Simple voice gives are that voice: picking it shows its icon, as the original did.
            values = [int(custom[k]) for k in ("speed", "pitch", "depth", "rise")] + [int(custom.get("melody", 1))]
            for r, c, *v in self.c["voice_custom"].get("presets", []):
                if v == values:
                    row, col, custom = r, c, None
                    break
        if custom:
            self.voice_custom(custom)
        else:
            self.press("DDOWN", row)
            self.press("DRIGHT", col)
            self.press("A")
            self.bot.pause(1.5)  # it says a line
        self.press("PLUS")

    def slider_position(self, img, y: int) -> float | None:
        """Where a Custom voice slider's thumb is (0-50), from its top half, above the hand cursor."""
        vc = self.c["voice_custom"]
        xs = [x for x in range(640, 1220)
              if sum(min(img.getpixel((x, yy))[:3]) > 240 for yy in range(y - 24, y - 4, 2)) >= 3]
        if not xs:
            return None
        return ((min(xs) + max(xs)) / 2 - vc["x0"]) / vc["step"]

    def voice_custom(self, custom: dict) -> None:
        """R opens Custom with the cursor on Speed. Each slider: hold left to 0, press right, read it back."""
        vc = self.c["voice_custom"]
        self.press("R")
        self.bot.pause(0.8)
        for i, key in enumerate(("speed", "pitch", "depth", "rise")):
            want = int(custom[key])
            if not 0 <= want <= 50:
                raise AfterFaceError(f"voice {key} is {want}: it runs from 0 to 50")
            if i:
                self.press("DDOWN")
            for _ in range(3):
                self.bot.press("DLEFT")
                self.bot.pause(2.5)
                self.bot.release("DLEFT")
                self.bot.pause(0.2)
                self.taps("DRIGHT", want)
                if self.bot.dry_run:
                    break
                self.bot.sync()
                got = self.slider_position(self.bot.screenshot(), vc["rows"][key])
                if got is not None and abs(got - want) < 0.4:
                    break
                self.out(f"  voice {key}: wanted {want}, the slider shows {got}; again")
            else:
                raise AfterFaceError(f"couldn't set the voice's {key} to {want}")
        melody = int(custom.get("melody", 1))
        if not 1 <= melody <= 6:
            raise AfterFaceError(f"melody {melody}: it runs from 1 to 6")
        self.press("DDOWN")
        self.press("DLEFT", 6)
        self.press("DRIGHT", melody - 1)
        self.press("A")
        self.bot.pause(1.5)  # it says a line

    def family(self) -> None:
        self.wait_for("family")
        self.press("DDOWN")
        self.press("A")

    def personality(self, sliders: dict[str, int]) -> None:
        """Five rows of eight squares, 1-8 from the left; the column carries between rows."""
        self.wait_for("personality")
        col = 1
        for i, key in enumerate(PERSONALITY):
            want = int(sliders.get(key, 4))
            if not 1 <= want <= 8:
                raise AfterFaceError(f"personality {key} is {want}: it runs from 1 to 8")
            if i:
                self.press("DDOWN")
            self.press("DRIGHT" if want > col else "DLEFT", abs(want - col))
            col = want
            self.press("A")
        self.press("PLUS")

    # -- all of it

    def run(self, spec: dict, at_summary: Callable[[], None] | None = None) -> bool:
        """From the body screen up to the summary; returns True if the Mii was added. `at_summary` runs once the
        summary shows, before the question about Add Mii (fitting sizes and positions to a picture uses it)."""
        profile = spec.get("profile") or {}
        body = spec.get("body") or {}
        when = spec.get("birthday", {})  # None: leave the birthday empty
        self.body(int(body.get("height", 0)), int(body.get("build", 0)))
        self.name(spec.get("nickname") or spec["name"])
        gender = profile.get("gender", "non-binary")
        self.gender(gender, profile.get("dating"))
        if gender == "non-binary":
            self.pronouns(profile.get("pronouns", "they"))
            self.dating(profile.get("dating"))
            self.outfit(profile.get("outfit", "either"))
        age = profile.get("age", 18)
        self.birthday(when.get("day", 1) if when is not None else None, when.get("month", 1) if when is not None else None,
                      None if age is None else int(age), bool(profile.get("dont_age", False)),
                      adult=profile.get("adult", True))
        row, col = profile.get("voice_preset", [0, 0])
        self.voice(int(row), int(col), custom=profile.get("voice_custom"))
        self.family()
        self.personality((spec.get("personality") or {}).get("sliders") or {})
        self.wait_for("summary")
        if at_summary:
            at_summary()
        self.out("  The summary is showing. Check it on the TV.")
        reply = self.ask("  Type 'add' to press Add Mii, which puts this Mii on the island, or anything else to leave it: ")
        if reply.strip().lower() != "add":
            self.out("  Left on the summary: nothing added.")
            return False
        self.bot.click("PLUS")
        self.out("  Added. Carry on by hand: the personality result, then placing the home.")
        return True
