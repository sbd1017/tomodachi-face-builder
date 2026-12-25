"""Input tokens and plan steps.

Menu-map paths are lists of short tokens so they stay readable in YAML:

    A            click A once
    DRIGHT*3     click DRIGHT three times
    hold:DLEFT:2.5      hold DLEFT for 2.5 s
    wait:0.4            pause 0.4 s
    stick:LEFT:0:-32767:0.3   push the left stick down for 0.3 s, then centre it
    press:ZL / release:ZL     raw press/release
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

BUTTONS = (
    "A", "B", "X", "Y", "L", "R", "ZL", "ZR", "PLUS", "MINUS", "HOME", "CAPTURE",
    "LSTICK", "RSTICK", "DUP", "DDOWN", "DLEFT", "DRIGHT",
)
STICK_MIN, STICK_MAX = -0x8000, 0x7FFF

TODO = "TODO(calibrate)"


def is_todo(value: Any) -> bool:
    """True if a config value is missing or still a calibration placeholder."""
    return value is None or (isinstance(value, str) and TODO in value)


@dataclass
class Step:
    """One planned action. `kind` is one of:
    click, hold, wait, stick, press, release  -> sent to the Switch
    checkpoint  -> screenshot (+ template check when `expect` is set)
    manual      -> pause and ask the user to do something by hand
    confirm     -> ask before running `path` (the final Save)
    bar         -> open a category from the left bar (reads the screen to see which is open)
    tab         -> switch to a tab with L/R (reads the selected tab)
    seek        -> move the grid cursor to an option (reads the scrollbar and cursor), then A
    colour_check -> compare the palette button's colour with the one asked for
    ensure_bar  -> make sure the cursor is on the left bar (presses Y again if it isn't)
    ensure_right -> make sure the cursor reached the right-hand column (palette / adjustment buttons)
    paint       -> draw `target["image"]` in the open paint editor by touch (tfb.paint), ask, then I'm done!
    For a click, `seconds` is the gap between repeats (0 = the run's input delay).
    `target` holds the parameters of the screen-reading kinds.
    """

    kind: str
    button: str | None = None
    seconds: float = 0.0
    count: int = 1
    stick: tuple[str, int, int] | None = None
    comment: str = ""
    category: str | None = None
    expect: str | None = None
    path: list[str] = field(default_factory=list)
    target: dict = field(default_factory=dict)

    def describe(self) -> str:
        if self.kind == "click":
            what = f"{self.button}" + (f" x{self.count}" if self.count > 1 else "")
        elif self.kind == "hold":
            what = f"hold {self.button} {self.seconds:g}s"
        elif self.kind in ("press", "release"):
            what = f"{self.kind} {self.button}"
        elif self.kind == "wait":
            what = f"wait {self.seconds:g}s"
        elif self.kind == "stick":
            side, x, y = self.stick or ("LEFT", 0, 0)
            what = f"stick {side} ({x},{y}) {self.seconds:g}s"
        elif self.kind == "checkpoint":
            what = "CHECKPOINT" + (f" expect {self.expect}" if self.expect else "")
        elif self.kind == "manual":
            what = "MANUAL"
        elif self.kind == "confirm":
            what = "CONFIRM " + " ".join(self.path)
        elif self.kind == "bar":
            what = f"OPEN {self.target.get('name')} (bar {self.target.get('index', 0) + 1})"
        elif self.kind == "tab":
            what = f"TAB {self.target.get('index', 0) + 1} of {self.target.get('count')}"
        elif self.kind == "seek":
            t = self.target
            what = f"SEEK option {t.get('index', 0) + 1} (row {t.get('row', 0) + 1}, col {t.get('col', 0) + 1})"
        elif self.kind == "ensure_bar":
            what = "ENSURE on the bar"
        elif self.kind == "ensure_right":
            what = "ENSURE in the right column"
        elif self.kind == "ensure_palette":
            what = "ENSURE the palette is open"
        elif self.kind == "paint":
            what = "PAINT the face paint by touch"
        elif self.kind == "colour_check":
            what = f"CHECK colour {self.target.get('hex')}"
        else:
            what = self.kind
        return f"{what:<28} # {self.comment}" if self.comment else what


class TokenError(ValueError):
    pass


def parse_token(token: str, comment: str = "", category: str | None = None) -> Step:
    tok = str(token).strip()
    if not tok:
        raise TokenError("empty input token")
    if is_todo(tok):
        raise TokenError(f"uncalibrated input token: {tok}")
    parts = tok.split(":")
    head = parts[0].upper()
    try:
        if head == "WAIT":
            return Step("wait", seconds=float(parts[1]), comment=comment, category=category)
        if head == "HOLD":
            btn = _button(parts[1])
            return Step("hold", button=btn, seconds=float(parts[2]), comment=comment, category=category)
        if head in ("PRESS", "RELEASE"):
            return Step(head.lower(), button=_button(parts[1]), comment=comment, category=category)
        if head == "STICK":
            side = parts[1].upper()
            if side not in ("LEFT", "RIGHT"):
                raise TokenError(f"stick side must be LEFT or RIGHT: {tok}")
            x, y = _axis(parts[2]), _axis(parts[3])
            secs = float(parts[4]) if len(parts) > 4 else 0.2
            return Step("stick", stick=(side, x, y), seconds=secs, comment=comment, category=category)
    except (IndexError, ValueError) as exc:
        if isinstance(exc, TokenError):
            raise
        raise TokenError(f"bad input token: {tok}") from exc
    count = 1
    if "*" in tok:
        name, _, n = tok.partition("*")
        try:
            count = int(n)
        except ValueError as exc:
            raise TokenError(f"bad repeat count: {tok}") from exc
        tok = name
    if count < 0:
        raise TokenError(f"negative repeat count: {token}")
    return Step("click", button=_button(tok), count=count, comment=comment, category=category)


def parse_path(path: list[str] | None, comment: str = "", category: str | None = None) -> list[Step]:
    steps = []
    for tok in path or []:
        step = parse_token(tok, comment, category)
        if step.kind == "click" and step.count == 0:
            continue
        steps.append(step)
    return steps


def path_is_todo(path: Any) -> bool:
    if is_todo(path):
        return True
    if not isinstance(path, list):
        return True
    return any(is_todo(t) for t in path)


def clicks(button: str, count: int, comment: str = "", category: str | None = None) -> list[Step]:
    if count <= 0:
        return []
    return [Step("click", button=_button(button), count=count, comment=comment, category=category)]


def _button(name: str) -> str:
    btn = name.strip().upper()
    aliases = {"UP": "DUP", "DOWN": "DDOWN", "LEFT": "DLEFT", "RIGHT": "DRIGHT", "+": "PLUS", "-": "MINUS"}
    btn = aliases.get(btn, btn)
    if btn not in BUTTONS:
        raise TokenError(f"unknown button: {name}")
    return btn


def _axis(text: str) -> int:
    value = int(text, 0)
    if not STICK_MIN <= value <= STICK_MAX:
        raise TokenError(f"stick value out of range: {text}")
    return value
