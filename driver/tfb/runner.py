"""Execute a plan on the Switch: screen-reading navigation, manual pauses and a guarded finish."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path
from typing import Callable

from .inputs import Step, parse_path
from .planner import format_plan
from .screen import ScreenChecker
from .sysbot import SysBot, SysBotError
from .vision import Vision

Ask = Callable[[str], str]


class Abort(Exception):
    pass


class Retry(Exception):
    pass


class Skip(Exception):
    pass


@dataclass
class RunResult:
    status: str  # finished | not_finished | aborted | completed
    run_dir: Path
    skipped: list[str] = field(default_factory=list)
    failed_checks: list[str] = field(default_factory=list)


def hex_distance(a: str, b: str) -> float:
    ra, ga, ba = (int(a[i:i + 2], 16) for i in (1, 3, 5))
    rb, gb, bb = (int(b[i:i + 2], 16) for i in (1, 3, 5))
    return ((ra - rb) ** 2 + (ga - gb) ** 2 + (ba - bb) ** 2) ** 0.5


class Runner:
    def __init__(
        self,
        bot: SysBot,
        steps: list[Step],
        menu_map: dict,
        *,
        run_dir: Path,
        checker: ScreenChecker | None = None,
        vision: Vision | None = None,
        step_mode: bool = False,
        ask: Ask = input,
        out: Callable[[str], None] = print,
        from_category: str | None = None,
        done_shots: bool = True,
    ) -> None:
        self.bot = bot
        self.done_shots = done_shots  # a screenshot saved after each part (the copier's builds take their own)
        self.steps = steps
        self.menu_map = menu_map
        self.run_dir = run_dir
        self.checker = checker
        self.vision = vision or (Vision(menu_map["screen"]) if menu_map.get("screen") else None)
        self.step_mode = step_mode
        self.ask = ask
        self.out = out
        self.from_category = from_category
        self.settle = float((menu_map.get("meta") or {}).get("settle", 0.5) or 0)
        self.seen = None  # a screenshot taken since the last press, if any: the next seek starts from it
        self._shot_n = 0
        self.screens_ok = True
        self._log_fh = None
        self.result = RunResult("completed", run_dir)

    # -- logging and screenshots ----------------------------------------------

    def _log(self, event: str, **data) -> None:
        if self._log_fh:
            self._log_fh.write(json.dumps({"t": round(time.time(), 3), "event": event, **data}) + "\n")
            self._log_fh.flush()

    def _screenshot(self, label: str, save: bool = True):
        """(image, path), or (None, None) once screenshots have failed (some games block capture)."""
        if not self.screens_ok or self.bot.dry_run:
            return None, None
        try:
            img = self.bot.screenshot()
        except SysBotError as exc:
            self.screens_ok = False
            self._log("screenshots_unavailable", error=str(exc))
            self.out(f"  Screenshots aren't working ({exc}).")
            self.out("  Carrying on without them: you'll be asked to do the screen-reading steps by hand.")
            return None, None
        if not save:
            return img, None
        self._shot_n += 1
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in label)[:40]
        path = self.run_dir / f"{self._shot_n:03d}-{safe}.png"
        img.save(path)
        return img, path

    def _look(self, label: str):
        self.bot.sync()
        self.bot.pause(self.settle)
        img, _ = self._screenshot(label, save=False)
        return img

    def _press(self, button: str, count: int = 1) -> None:
        if count > 0:
            self.bot.click(button, count)

    # -- groups -------------------------------------------------------------

    def groups(self) -> list[tuple[str, list[Step]]]:
        return [(cat or "-", list(steps)) for cat, steps in groupby(self.steps, key=lambda s: s.category)]

    def run(self) -> RunResult:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "plan.txt").write_text(format_plan(self.steps), encoding="utf-8")
        self._log_fh = open(self.run_dir / "log.jsonl", "a", encoding="utf-8")
        try:
            groups = self.groups()
            names = [g[0] for g in groups]
            start = 0
            if self.from_category:
                if self.from_category not in names:
                    raise Abort(f"--from {self.from_category}: not in this plan ({', '.join(names)})")
                start = names.index(self.from_category)
                self.out(f"Resuming from {self.from_category}.")
            for cat, steps in groups[start:]:
                self._run_group(cat, steps)
        except (Abort, KeyboardInterrupt) as exc:
            why = str(exc) or ("Ctrl+C" if isinstance(exc, KeyboardInterrupt) else "stopped")
            self.out(f"\nStopped: {why}. Releasing all buttons and centring sticks.")
            self._log("abort", reason=str(exc) or "ctrl-c")
            try:
                self.bot.release_all()
            except Exception:  # noqa: BLE001
                pass
            self.result.status = "aborted"
        finally:
            self._log("end", status=self.result.status)
            self._log_fh.close()
            self._log_fh = None
        return self.result

    def _run_group(self, cat: str, steps: list[Step]) -> None:
        self._log("category", category=cat)
        while True:
            try:
                self._run_steps(steps)
                if self.done_shots:
                    img, path = self._screenshot(f"{cat}-done")
                    if path:
                        self._log("screenshot", category=cat, file=path.name)
                return
            except Skip:
                self.result.skipped.append(cat)
                self._log("skip", category=cat)
                return
            except Retry:
                self._log("retry", category=cat)
                reply = self.ask("  Close any open palette (B) so the creator shows its normal screen, then press Enter (a=abort): ")
                if reply.strip().lower() == "a":
                    raise Abort(f"aborted while retrying {cat}")

    def _run_steps(self, steps: list[Step]) -> None:
        for step in steps:
            if step.kind == "wait" and step.seconds == 0 and step.comment.startswith("==="):
                self.out(f"\n{step.comment}")
                continue
            if self.step_mode and step.kind not in ("wait", "checkpoint", "manual", "confirm"):
                reply = self.ask(f"  next: {step.describe()}  [Enter=do it, c=stop stepping, a=abort] ").strip().lower()
                if reply == "a":
                    raise Abort("aborted in step mode")
                if reply == "c":
                    self.step_mode = False
            if self.bot.dry_run and step.kind in ("bar", "tab", "seek", "colour_check", "ensure_bar", "ensure_right", "ensure_palette", "paint", "tick"):
                self.out(f"  [dry-run] {step.describe()}")
                self._log("dry_run", category=step.category, step=step.describe())
                continue
            handler = {
                "bar": self._bar,
                "tab": self._tab,
                "seek": self._seek,
                "colour_check": self._colour_check,
                "tick": self._tick,
                "ensure_bar": self._ensure_bar,
                "ensure_right": self._ensure_right,
                "ensure_palette": self._ensure_palette,
                "paint": self._paint,
                "checkpoint": self._checkpoint,
                "manual": self._manual,
                "confirm": self._confirm_finish,
                "after_face": self._after_face,
            }.get(step.kind)
            if handler:
                handler(step)
            else:
                self._log("input", category=step.category, step=step.describe())
                self.bot.execute(step)

    def _problem(self, step: Step, text: str) -> None:
        """Something didn't match: retry the feature, skip it, carry on, or abort."""
        self.result.failed_checks.append(f"{step.category}: {text}")
        self._log("problem", category=step.category, text=text)
        self.out(f"  [!] {text}")
        while True:
            reply = self.ask("  [r]etry this feature / [s]kip it / [c]ontinue anyway / [a]bort: ").strip().lower()
            if reply in ("r", "retry"):
                raise Retry()
            if reply in ("s", "skip"):
                raise Skip()
            if reply in ("c", "continue"):
                return
            if reply in ("a", "abort"):
                raise Abort(f"stopped at {step.category}: {text}")

    def _by_hand(self, step: Step, text: str) -> None:
        self._log("by_hand", category=step.category, text=text)
        reply = self.ask(f"  {text} Press Enter when done (s=skip this feature, a=abort): ").strip().lower()
        if reply == "a":
            raise Abort(f"aborted at {step.category}")
        if reply == "s":
            raise Skip()

    # -- screen-reading steps -------------------------------------------------

    def _bar(self, step: Step) -> None:
        t = step.target
        n, want = int(t["count"]), int(t["index"])
        v = self.vision
        self._press("Y")
        img = self._look(f"{step.category}-bar")
        if img is not None and v:
            for _ in range(2):  # a Y pressed during an animation can be dropped
                if v.bar_cursor(img) is not None:
                    break
                self._press("Y")
                img = self._look(f"{step.category}-bar-again")
            if v.bar_cursor(img) is None:
                self._problem(step, "the cursor isn't on the left bar after pressing Y (is a palette or dialog open?)")
                return
        active = v.active_category(img) if (img is not None and v) else None
        for k in range(2):  # read mid-animation (seen once in 70 runs on the first category): look again
            if active is not None or img is None or not v:
                break
            self.bot.pause(0.4)
            img = self._look(f"{step.category}-bar-reread{k + 1}")
            active = v.active_category(img)
        if active is None:
            active = t.get("assume")
        if active is None:
            self._by_hand(step, f"Open {t['name']} from the left bar (Y, up/down, A).")
            return
        pos = active
        # the cursor already on the category (it's open, or was the last one opened): nothing to move or check again
        there = img is not None and v and v.bar_cursor(img) == want
        for _ in range(0 if there else 3):
            d = (want - pos) % n
            if d <= n // 2:
                self._press("DDOWN", d)
            else:
                self._press("DUP", n - d)
            if img is None or not v:
                break
            img = self._look(f"{step.category}-bar-moved")
            pos = v.bar_cursor(img)
            if pos is None:
                self._problem(step, "lost the cursor in the left bar")
                return
            if pos == want:
                break
        if img is not None and v and not there and pos != want:
            self._problem(step, f"the cursor stopped on bar slot {pos + 1}, not {t['name']}")
            return
        self._press("A")
        img = self._look(f"{step.category}-opened")
        if img is not None and v:
            now = v.active_category(img)
            self._log("bar", category=step.category, want=want, was=active, now=now)
            if now != want:
                self._problem(step, f"expected the {t['name']} category to be open, but the bar shows slot {None if now is None else now + 1}")
        self.out(f"  open {t['name']}")

    def _ensure_bar(self, step: Step) -> None:
        img = self._look(f"{step.category}-ensure-bar")
        if img is None or not self.vision:
            return
        for _ in range(3):
            if self.vision.bar_cursor(img) is not None:
                return
            self._press("Y")
            img = self._look(f"{step.category}-ensure-bar-again")
        if self.vision.bar_cursor(img) is None:
            self._problem(step, "the cursor isn't on the left bar (is a palette or dialog open?)")

    def _ensure_right(self, step: Step) -> None:
        img = self._look(f"{step.category}-ensure-right")
        if img is None or not self.vision:
            return
        if not self.vision.in_right_column(img, bool(step.target.get("palette"))):
            self._problem(step, "the cursor didn't reach the palette/adjustment buttons (a press was probably dropped)")

    def _ensure_palette(self, step: Step) -> None:
        img = self._look(f"{step.category}-palette")
        if img is None or not self.vision or self.vision.palette_open(img):
            return
        # Never "continue anyway" here: the colour moves would land on the creator itself.
        text = "the palette didn't open (its button is greyed out for this choice, e.g. lens colour on clear glasses)"
        self.result.failed_checks.append(f"{step.category}: {text}")
        self._log("problem", category=step.category, text=text)
        self.out(f"  [!] {text}")
        reply = self.ask("  [s]kip this colour (default) / [r]etry / [a]bort: ").strip().lower()
        if reply in ("r", "retry"):
            raise Retry()
        if reply in ("a", "abort"):
            raise Abort(f"stopped at {step.category}: {text}")
        raise Skip()

    def _tab(self, step: Step) -> None:
        t = step.target
        n, want, xs = int(t["count"]), int(t["index"]), t.get("xs") or []
        img = self._look(f"{step.category}-tab")
        cur = self.vision.active_tab(img, xs) if (img is not None and self.vision and xs) else None
        if cur is None:
            self._by_hand(step, f"Switch to tab {want + 1} of {n} with L/R, then press Y.")
            return
        d = (want - cur) % n
        if d <= n // 2:
            self._press("R", d)
        else:
            self._press("L", n - d)
        if d:
            img = self._look(f"{step.category}-tab-after")
            now = self.vision.active_tab(img, xs) if img is not None else None
            self._log("tab", category=step.category, want=want, was=cur, now=now)
            if now is not None and now != want:
                self._problem(step, f"expected tab {want + 1}, the screen shows tab {now + 1}")
        self.out(f"  tab {want + 1}")

    def _where(self, img, t) -> tuple[int, int] | None:
        off = self.vision.scroll_offset(img, int(t["rows"]), bool(t["tabbed"]))
        cur = self.vision.grid_cursor(img, bool(t["tabbed"]))
        if off is None or cur is None:
            return None
        return off + cur.row, cur.col

    def _seek(self, step: Step) -> None:
        t = step.target
        row, col = int(t["row"]), int(t["col"])
        human = f"option {int(t['index']) + 1} (row {row + 1}, column {col + 1})"
        if not self.vision:
            self._by_hand(step, f"Move the cursor to {human} (don't press A).")
            return
        img, self.seen = self.seen or self._look(f"{step.category}-seek"), None
        if img is None:
            self._by_hand(step, f"Move the cursor to {human} (don't press A).")
            return
        prev, reentered = None, False
        for attempt in range(5):
            pos = self._where(img, t)
            if pos is None:
                self._problem(step, f"couldn't find the cursor in the grid (looking for {human})")
                return
            r, c = pos
            self._log("seek", category=step.category, attempt=attempt, at=[r, c], want=[row, col])
            if (r, c) == (row, col):
                self.out(f"  at {human}")
                return
            if pos == prev and not reentered:
                # The presses didn't move it, so the cursor isn't in the grid and what was read is the
                # chosen option's highlight (seen 2026-11-09 after a lost Y). Back to the bar, then in again.
                self._log("seek_reenter", category=step.category, at=[r, c])
                reentered, prev = True, None
                self._press("Y")
                img = self._look(f"{step.category}-seek-bar")
                for _ in range(2):
                    if img is None or self.vision.bar_cursor(img) is not None:
                        break
                    self._press("Y")
                    img = self._look(f"{step.category}-seek-bar-again")
                self._press("DRIGHT")
                img = self._look(f"{step.category}-seek-in")
                if img is None:
                    return
                continue
            prev = pos
            if c > col:  # left first: a shorter row below may have nothing under this column
                self._press("DLEFT", c - col)
            elif r != row:
                self._press("DDOWN" if row > r else "DUP", abs(row - r))
            elif c != col:
                self._press("DRIGHT", col - c)
            img = self._look(f"{step.category}-seek-{attempt}")
            if img is None:
                return
        pos = self._where(img, t)
        if pos != (row, col):
            self._problem(step, f"cursor ended at {pos} instead of {human}")

    def _colour_check(self, step: Step) -> None:
        want = step.target.get("hex")
        img = self._look(f"{step.category}-colour")
        if img is None or not self.vision or not want:
            return
        got = self.vision.palette_button_colour(img, int(step.target.get("button", 0)))
        dist = hex_distance(got, want)
        self._log("colour_check", category=step.category, want=want, got=got, distance=round(dist, 1))
        if dist > 45:
            self._problem(step, f"the palette button shows {got}, expected about {want}")

    def _tick(self, step: Step) -> None:
        img = self._look(f"{step.category}-tick")
        if img is not None and self.vision and self.vision.tick_box_on(img):
            self._log("tick", category=step.category, already=True)
            return
        self.bot.click("A")
        time.sleep(0.7)

    # -- other steps -------------------------------------------------------------

    def _checkpoint(self, step: Step) -> None:
        self.bot.sync()
        img, path = self._screenshot(f"{step.category}-{step.comment}")
        if img is None or not self.checker or not step.expect:
            return
        matched, score = self.checker.check(img, step.expect)
        self._log("checkpoint", category=step.category, expect=step.expect, matched=matched, score=score)
        if matched is False:
            self._problem(step, f"screen doesn't match {step.expect} (score {score:.2f})")

    def _paint(self, step: Step) -> None:
        from . import config as cfg
        from .paint import PaintError, Painter, load_image, make_layer

        t = step.target
        try:
            image = load_image(t["image"], base=cfg.SPECS)
        except (OSError, ValueError) as exc:
            self._by_hand(step, f"Couldn't read the face paint image ({exc}): paint it by hand.")
            return
        painter = Painter(self.bot, self.menu_map["paint"], out=self.out, ask=self.ask, run_dir=self.run_dir)
        try:
            cover = None
            if t.get("cover_head", True):
                painter.check_editor()
                cover = painter.head_mask()  # before painting: where the bare head would show
            layer = make_layer(image, max_colours=t.get("colours", 9), smooth=t.get("smooth", 1), cover=cover, pen=t.get("pen", 1))
            result = painter.paint(layer)
            self._log("paint", category=step.category, painted=result.painted, missing=result.missing,
                      seconds=round(result.seconds), colours=["#%02x%02x%02x" % c for c in result.colours])
            if not painter.finish():
                self._by_hand(step, "Apply the paint yourself (I'm done! in the paint editor), or Quit it.")
        except PaintError as exc:
            self._problem(step, f"face paint: {exc}")

    def _manual(self, step: Step) -> None:
        self._log("manual", category=step.category, text=step.comment)
        self.out("\n  >>> DO THIS BY HAND:")
        for line in step.comment.splitlines():
            self.out(f"      {line}")
        reply = self.ask("  Press Enter when done (a=abort): ").strip().lower()
        if reply == "a":
            raise Abort("aborted at a manual step")

    def _confirm_finish(self, step: Step) -> None:
        self._screenshot("before-finish")
        self.out("\n  The face is entered. Check it on the TV first.")
        reply = self.ask("  Type 'done' to press + (I'm done!) now, or anything else to leave it open: ").strip().lower()
        if reply != "done":
            self.out("  Left open in the creator. Finish it yourself when you're happy.")
            self._log("finish", pressed=False)
            self.result.status = "not_finished"
            return
        for s in parse_path(step.path, "finish", "finish"):
            self.bot.execute(s)
        self._log("finish", pressed=True, path=step.path)
        self._screenshot("after-finish")
        self.result.status = "finished"

    def _after_face(self, step: Step) -> None:
        from .afterface import AfterFace, AfterFaceError

        if self.result.status != "finished":  # the face wasn't finished, so those screens aren't showing
            return
        try:
            added = AfterFace(self.bot, self.menu_map, out=self.out, ask=self.ask).run(step.target)
            self._log("after_face", added=added)
        except AfterFaceError as exc:
            self._by_hand(step, f"{exc}. Finish the remaining screens by hand.")
