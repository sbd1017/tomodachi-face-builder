"""Run tfb commands for the app window: the same commands as in a terminal, in a child process, with
their questions turned into buttons. Nothing here presses a button on the Switch itself."""

from __future__ import annotations

import codecs
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

QUIET = 0.25  # seconds without output after an unfinished line: it's a question waiting for an answer


def options(prompt: str) -> list[dict]:
    """The answers a terminal prompt offers, as buttons: [{"key": what to type, "label": text}]."""
    p = " ".join(prompt.split())
    out: list[dict] = []

    def add(key: str, label: str) -> None:
        label = label.strip(" .,:;")
        if label and all(o["key"] != key for o in out):
            out.append({"key": key, "label": label[0].upper() + label[1:]})

    m = re.search(r"[Tt]ype '([^']+)'(?: to ([^,?:]+?))?(?:,|\?|:| or |$)", p)
    if m:
        add(m.group(1), m.group(2) or m.group(1))
        other = re.search(r"anything else to ([^,?:)]+)", p)
        add("", other.group(1) if other else "No")
    m = re.search(r"[Pp]ress Enter(?: here)?(?: (?:to ([^(,:]+?)|when ([^(,:]+?)))?\s*(?:\(|:|,|$)", p)
    if m:
        if m.group(1):
            add("", m.group(1))
        elif m.group(2):
            add("", "Done" if m.group(2).strip() == "done" else m.group(2).replace("it's", "It's"))
        else:
            add("", "Continue")
    for key, rest in re.findall(r"\[(\w)\]([\w' ]*)", p):
        add(key, key + rest)
    for key, label in re.findall(r"\b(\w+)=([\w' ]+)", p):
        add("" if key.lower() == "enter" else key, label)
    m = re.search(r"type (\w) to ([^)]+)\)", p, re.I)
    if m:
        add(m.group(1), m.group(2))
    return out


def keep_awake(pid: int) -> subprocess.Popen | None:
    """Keep the Mac from going to sleep on its own while the job `pid` runs (picturing the parts takes hours);
    it ends by itself with the job. The display may still sleep. Windows jobs ask for the same themselves (tfb.cli)."""
    if sys.platform != "darwin":
        return None
    try:
        return subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(pid)], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


def tfb_command(args: list[str]) -> list[str]:
    """How to run tfb from here: the Mac app runs itself with --tfb, a checkout runs the package."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--tfb", *args]
    return [sys.executable, "-m", "tfb", *args]


FRIENDLY = (  # the terminal's wording -> the window's, for the questions people see most
    (r"^Press Enter to start$", "Ready? It starts pressing buttons on the Switch."),
    (r"^Press Enter to go on$", "The face is done. Go on to the body, name, birthday, voice and personality?"),
    (r"^Type 'add' to press Add Mii.*", "It's on the summary. Add this Mii to your island?"),
    (r"^Type 'done' to press \+ \(I'm done!\) now.*", "The face is entered. Check it on the TV, then press I'm done!?"),
)


def friendly(prompt: str) -> str:
    """A terminal prompt without its typing instructions: '(or type q to quit)', '[r]etry / [a]bort', 'a=abort'."""
    p = " ".join(prompt.split()).rstrip(": ")
    p = re.sub(r"\s*\((?:or )?type \w to [^)]*\)", "", p, flags=re.I)
    p = re.sub(r"\s*\((?:[^()]*=[^()]*)\)", "", p)
    p = re.sub(r"\s*\[[^\]]*=[^\]]*\]", "", p)
    if re.search(r"\[\w\]", p):  # nothing but the choices themselves
        p = ""
    p = re.sub(r"\s*Type '\w+'\.?$", "", p).rstrip(": ")
    for pat, text in FRIENDLY:
        if re.match(pat, p):
            return text
    p = re.sub(r"[Pp]ress Enter( here)?", "click below", p)
    return p[:1].upper() + p[1:]


PROBLEMS = (  # what the driver says -> what to tell people
    (r"Can't reach sys-botbase|Lost connection|Connection closed by the Switch|Timed out waiting|Connection refused|"
     r"timed out|No route to host|Broken pipe|Connection reset",
     "The Switch stopped answering. Check it's on, awake, on the same Wi-Fi, with sys-botbase running and the game open, then try again."),
    (r"isn't running on the Switch|WrongGame", "The game isn't open on the Switch. Open Tomodachi Life: Living the Dream and try again."),
    (r"not on Add a Mii", "The game isn't on Add a Mii. Go back there on the Switch and try again."),
    (r"Couldn't read it|HTTP Error|URLError|Name or service not known|nodename nor servname",
     "TomodachiShare couldn't be reached, or doesn't have that Mii. Check the link or number, and the internet connection."),
    (r"NotAMiiFile|isn't a Mii file|not a Mii", "That file isn't a Mii from this game."),
    (r"paint editor isn't on screen|pen menu|still in the paint editor",
     "The paint screen didn't do what was expected, so it stopped pressing buttons. Close any menu that's open "
     "on the Switch, go back to the paint screen, and try again."),
    (r"expected the item's .* screen|didn't take|Plural didn't take",
     "The Switch wasn't on the screen expected, so it stopped pressing buttons. Check the TV, finish that "
     "screen yourself, or go back and try again."),
    (r"keyboard map has no key|keyboard has no",
     "The name uses a letter this Switch's keyboard can't type. Change the name and try again."),
    (r"pixelPeek|capture failed|aren't an image",
     "The Switch wouldn't send a picture of its screen. Try again; if it keeps happening, restart the game."),
    (r"No Switch IP set|No Switch address yet",
     "The app doesn't know your Switch's address yet. Use On the Switch › Find it for me, then try again."),
    (r"creator isn't (showing|on screen)|Mii creator isn't",
     "The Mii creator isn't open. On the Switch, go to Add a Mii › From scratch, then try again."),
    (r"summary is already showing",
     "The Switch is already on the summary, so it stopped rather than press Add Mii. Go back to the creator "
     "and try again."),
    (r"colour (slot|picker|editor)|square pen|pen option is ticked|covered the paint editor|left the colour picker",
     "The paint screen didn't do what was expected, so it stopped pressing buttons. Close any menu that's open "
     "on the Switch, untick any pen options (Straight, Smooth, Outline, Alpha lock), and try again."),
    (r"expected the .* screen|summary didn't come back|Parts list (didn't open|doesn't)|couldn't get to Edit face|"
     r"creator didn't open|wasn't pressed",
     "The Switch wasn't on the screen expected, so it stopped pressing buttons. Check the TV, go back to where "
     "it started, and try again."),
    (r"the Mii stays turned away",
     "The Mii on the Switch stayed turned away, so it stopped rather than picture it side-on. Close any menu "
     "over the creator, then use Picture the parts for it again: it carries on from where it stopped."),
    (r"couldn't read the creator's memory",
     "The Switch wouldn't share what the creator holds. Check sys-botbase is running, restart the game, and try "
     "again."),
    (r"couldn't set the voice",
     "A voice setting didn't take on the Switch. Set the voice yourself on the TV, or try again."),
    (r"anything to cut out",
     "Nothing to cut out was found in the photo. Tap the thing you want, or use the whole photo."),
    (r"No space left on device",
     "The computer's disk is full. Free some space and try again."),
    (r"MemoryError",
     "The computer ran out of memory. Close other apps and try again."),
    (r"ModuleNotFoundError|ImportError|No module named",
     "Part of the app is missing. Download it again from the releases page and replace this copy."),
    (r"isn't a file or a TomodachiShare link",
     "That isn't a Mii's page on TomodachiShare. Open the Mii there and paste its address, or type its number."),
    (r"isn't to be copied", "Its creator has asked for this Mii not to be copied, so it wasn't."),
    (r"Stopped: .*cursor isn't on the left bar",
     "The Mii creator wasn't showing, or a menu was open over it. On the Switch, open Add a Mii › From scratch, close "
     "any menu with B, then try again."),
    (r"Stopped: aborted (at|in|while)", "You ended it there. What's on the Switch is as it was left."),
    (r"Stopped before pressing anything", "Stopped before pressing anything."),
)


def problem(lines: list[str], status: str) -> str | None:
    """A plain explanation of why a job ended badly, or None if it didn't."""
    if status == "stopped":
        return "Stopped. Every button was let go; what's on the Switch is as it was left."
    if status != "failed":
        return None
    tail = "\n".join(lines[-12:])
    for pat, text in PROBLEMS:
        if re.search(pat, tail):
            return text
    last = next((s for ln in reversed(lines) if (s := ln.strip(" │╭╮╰╯─"))), "")  # not the frame drawn round an error
    trace = next((i for i in range(len(lines) - 1, -1, -1) if "Traceback (most recent call last)" in lines[i]), None)
    if trace is not None:
        # the terminal draws a frame round it, and folds the error itself over several lines after the frame
        end = next((i for i in range(len(lines) - 1, trace, -1) if lines[i].startswith("╰")), None)
        if end is not None:
            last = " ".join(ln.strip() for ln in lines[end + 1:] if ln.strip()) or last
        # a fault in the app itself, not something the user did: say so, and keep the cause for a report
        return ("Something went wrong inside the app, so it stopped. The Switch is left where it was and nothing was "
                f"saved. Try again; if it happens again, click Copy report below and report it ({last}).")
    # a run ends with where its log is: the reason is on the line that says it stopped
    why = next((ln.strip() for ln in reversed(lines[-12:]) if ln.strip().startswith("Stopped: ")), "")
    if why:
        why = why.removeprefix("Stopped: ").removesuffix(" Releasing all buttons and centring sticks.")
        m = re.match(r"stopped at (\w+): (.*)", why)
        return f"It stopped at {m.group(1).replace('_', ' ')}: {m.group(2)}" if m else f"It stopped with a problem: {why}"
    return f"It stopped with a problem: {last}" if last else "It stopped with a problem."


class Job:
    """One tfb command running in a child process. Lines it prints are kept; a line it leaves unfinished
    and then goes quiet on is a question (input()), answered with answer()."""

    def __init__(self, kind: str, args: list[str], title: str, cwd: Path, env: dict | None = None,
                 command: list[str] | None = None) -> None:
        self.id = uuid.uuid4().hex[:12]
        self.kind, self.args, self.title = kind, args, title
        self.lines: list[str] = []
        self.partial = ""
        self.last_data = time.monotonic()
        self.started = time.time()
        self.ended: float | None = None
        self.status = "running"  # running | finished | failed | stopped
        self.stopping = False
        self._lock = threading.Lock()
        self.stop_file = Path(tempfile.gettempdir()) / f"tfb-stop-{self.id}"
        full_env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "TFB_STOP": str(self.stop_file), **(env or {})}
        group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name == "nt"
                 else {"start_new_session": True})
        self.proc = subprocess.Popen(  # its own process group: Stop is Ctrl+C for it alone, not for the app
            command or tfb_command(args), cwd=cwd, env=full_env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0, **group,
        )
        self.awake = keep_awake(self.proc.pid)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        fd = self.proc.stdout.fileno()
        while True:
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            text = dec.decode(chunk)
            with self._lock:
                self.last_data = time.monotonic()
                parts = (self.partial + text).split("\n")
                self.partial = parts.pop()
                self.lines.extend(p.rstrip("\r") for p in parts)
        code = self.proc.wait()
        with self._lock:
            if self.partial.strip():
                self.lines.append(self.partial)
            self.partial = ""
            self.ended = time.time()
            self.status = "stopped" if self.stopping else ("finished" if code == 0 else "failed")
        try:
            self.stop_file.unlink()
        except OSError:
            pass

    def question(self) -> str | None:
        with self._lock:
            if self.status == "running" and self.partial.strip() and time.monotonic() - self.last_data > QUIET:
                return self.partial.strip()
        return None

    def answer(self, text: str) -> bool:
        q = self.question()
        if q is None:
            return False
        with self._lock:
            self.lines.append(f"{self.partial.rstrip()} {text}".rstrip() + "  [answered in the app]")
            self.partial = ""
            if text.strip().lower() == "q" and re.search(r"type q to (quit|stop)\b", q, re.I):
                # Quit before it starts (10 December): the command ends normally, so this was kept as "finished" in
                # Made on this computer though nothing was made; a copy left in the creator ("q to leave it") still is
                self.stopping = True
        try:
            self.proc.stdin.write((text + "\n").encode())
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            return False
        return True

    def stop(self) -> None:
        """Like Ctrl+C in the terminal: the runner lets go of every button and stops."""
        if self.status != "running":
            return
        self.stopping = True
        try:  # the driver checks for this before every command it sends, and stops as Ctrl+C would
            self.stop_file.touch()
        except OSError:
            pass
        if os.name == "nt":
            try:  # waiting on a question: no command is coming, so end the wait (no button is held then)
                if self.question() is not None:
                    self.proc.stdin.close()
            except OSError:
                pass
        else:
            try:
                os.killpg(self.proc.pid, signal.SIGINT)
            except (ProcessLookupError, PermissionError):
                self.proc.send_signal(signal.SIGINT)

        def hard() -> None:
            time.sleep(8)
            if self.proc.poll() is None:
                self.proc.terminate()
        threading.Thread(target=hard, daemon=True).start()

    def state(self, since: int = 0) -> dict:
        q = self.question()
        with self._lock:
            return {
                "id": self.id, "kind": self.kind, "title": self.title, "status": self.status,
                "started": self.started, "ended": self.ended,
                "lines": self.lines[since:], "next": len(self.lines),
                "problem": problem(self.lines, self.status),
                "question": {"text": friendly(q), "raw": q, "options": options(q),
                             "context": next((ln.strip() for ln in reversed(self.lines) if ln.strip()), "")} if q else None,
            }
