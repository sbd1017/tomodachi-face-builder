"""The console as the picture copier uses it, in the app: parts entered with the same planner and runner as
`tfb run --only`, the front view pictured with the right stick.

Answers every runner question as the research runs did (an empty line), never presses + or Add Mii, and paints
through the planner's face-paint step.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .. import config as cfg
from ..planner import plan
from ..runner import Runner
from ..spec import validate

PREVIEW = (72, 60, 520, 620)  # the creator's preview on the 1280 x 720 screen: the copier's frame


class CopyError(RuntimeError):
    pass


def facing(frame) -> bool:
    """The Mii faces forwards in this frame of the preview: its body's bottom row is 164 to 276 pixels wide in 714
    front pictures, 84 turned away (3 December)."""
    row = np.asarray(frame)[-1].astype(int)
    body = np.where(~((row[:, 0] > 235) & (row[:, 1] > 215) & (row[:, 2] > 160)))[0]
    return len(body) > 0 and body[-1] - body[0] >= 150


def face_forwards(bot, wait: float = 1.4, tries: int = 4, strict: bool = True):
    """Press Face forwards (the right stick) and return the whole screen once the Mii faces forwards. On the back
    hair tab the Mii turns away, and a press while it's turning is lost: it stayed turned for five backs in a row
    (3 December). Another press brings it round. Not strict: the last screen even if it doesn't look it."""
    for n in range(tries):
        bot.click("RSTICK")
        bot.pause(wait)
        img = bot.screenshot().convert("RGB")
        if facing(img.crop(PREVIEW)):
            return img
        if n < tries - 1:
            bot.pause(1.0)
    if strict:
        raise CopyError("the Mii stays turned away: Face forwards (the right stick) didn't bring it round")
    return img


class AppConsole:
    def __init__(self, bot, run_dir: Path, menu_map: dict | None = None, palettes: dict | None = None):
        self.bot = bot
        self.run_dir = Path(run_dir)
        self.menu_map = menu_map or cfg.load_yaml(cfg.MENU_MAP)
        self.palettes = palettes if palettes is not None else (cfg.load_yaml(cfg.PALETTE) if cfg.PALETTE.exists() else None)
        self.n = 0
        self.check_facing = True

    def start(self) -> None:
        from ..fit import creator
        if not creator(self.bot.screenshot().convert("RGB")):
            raise CopyError("the creator isn't showing: open Add a Mii > From scratch first")

    def _spec(self, features: dict, **extra) -> dict:
        feats = {k: {**v, "source": "manual"} for k, v in features.items()}
        return {"schema_version": 1, "name": "picture copy", "subject_type": "person", "mode": "caricature",
                "features": feats, **extra}

    def _run(self, spec: dict, only: list[str], ask=lambda prompt: "") -> str:
        errors = validate(spec)
        if errors:
            return "invalid: " + "; ".join(errors)
        self.n += 1
        steps = plan(spec, self.menu_map, only=only, palettes=self.palettes)
        runner = Runner(self.bot, steps, self.menu_map, run_dir=self.run_dir / f"{self.n:03d}",
                        ask=ask, out=lambda line: None, done_shots=False)
        return runner.run().status

    def steps(self, steps: list) -> str:
        """Run these planner steps as they are (with the runner's checks of where the cursor is)."""
        self.n += 1
        runner = Runner(self.bot, steps, self.menu_map, run_dir=self.run_dir / f"{self.n:03d}",
                        ask=lambda prompt: "", out=lambda line: None, done_shots=False)
        return runner.run().status

    def build(self, features: dict) -> list[str]:
        """Enter these parts on the open creator; ["Result: completed"] when they landed."""
        return [f"Result: {self._run(self._spec(features), list(features))}"]

    def front(self) -> np.ndarray:
        """The Mii facing forwards (the right stick), in the copier's frame. Pressed again if it looks turned away;
        if it still does, the check can't tell on this Mii (long pale hair over the shirt, say): no more checks."""
        img = face_forwards(self.bot, tries=2 if self.check_facing else 1, strict=False)
        if self.check_facing and not facing(img.crop(PREVIEW)):
            self.check_facing = False
        return np.asarray(img.crop(PREVIEW))

    def open_paint(self) -> None:
        """The planner's face-paint step opens the editor itself."""

    def paint(self, path: str, colours: int = 12) -> list[str]:
        """Paint, then apply it (the paint editor's I'm done!: back on the creator, nothing saved), as the research
        runs did (`tfb paint` answered yes). Left unapplied, the copy stopped in the paint editor and its checks after
        painting pictured the editor instead of the Mii (4 December)."""
        fp = {"enabled": True, "image": str(path), "colours": int(colours), "smooth": 0, "cover_head": False}
        applied = []

        def ask(prompt: str) -> str:
            if prompt.strip().startswith("Apply the paint"):
                applied.append(True)
                return "yes"
            return ""

        status = self._run(self._spec({}, face_paint=fp), ["face_paint"], ask=ask)
        if status != "completed":
            return [f"Stopped: {status}"]
        if not applied:
            return ["Stopped: the paint wasn't applied"]
        return [f"Painted ({status})"]
