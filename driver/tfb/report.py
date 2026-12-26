"""What to paste into a GitHub issue when something goes wrong: the version, the kind of computer, the Switch's state
and the last job's whole log. Issues are public, so addresses, the user's name, their folders and the names of their
own characters and pictures are taken out. Nothing is sent from here: the window shows it and copies it."""

from __future__ import annotations

import getpass
import ipaddress
import platform
import re
import socket
import sys
import time
from pathlib import Path

from . import __version__

LIMIT = 50_000  # GitHub takes 65,536 characters in an issue, and the person has something to say too


def computer() -> str:
    build = "" if getattr(sys, "frozen", False) else ", run from source"
    if sys.platform == "darwin":
        chip = "Apple silicon" if platform.machine() == "arm64" else "Intel"
        return f"macOS {platform.mac_ver()[0]}, {chip} build{build}"
    if sys.platform == "win32":
        return f"Windows {platform.release()} ({platform.version()}){build}"
    return f"{platform.system()} {platform.release()} {platform.machine()}{build}"


def _me() -> list[str]:
    """This user's and this computer's names, as they'd turn up in a path or an error."""
    names = [Path.home().name]
    for ask in (getpass.getuser, socket.gethostname):
        try:
            names.append(ask())
        except (OSError, KeyError, ImportError):
            pass
    names += [n.split(".")[0] for n in names]
    return [n for n in names if len(n) > 2 and n.lower() not in ("root", "user", "admin", "localhost")]


def clean(text: str, names: list[str] = [], me: list[str] | None = None) -> str:
    """`text` without addresses, this user's folders and name, or `names` (their characters and pictures)."""
    def word(n: str) -> str:
        return rf"(?<!\w){re.escape(n)}(?!\w)"

    for n in sorted({n.strip() for n in names if n and len(n.strip()) > 1}, key=len, reverse=True):
        text = re.sub(word(n), "(name)", text)
        slug = re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-")
        if len(slug) > 1:
            text = re.sub(rf"(?<![a-z0-9]){re.escape(slug)}(?=[-.]|$)", "(name)", text, flags=re.M)
    home = str(Path.home())
    for h in {home, home.replace("\\", "\\\\"), home.replace("\\", "/")}:
        text = text.replace(h, "~")
    # any user's folder, whatever it's called there: Windows shortens names in some paths (C:\\Users\\ANNSMI~1)
    text = re.sub(r"(?i)((?:[a-z]:)?[\\/]+(?:Users|home)[\\/]+)[^\\/\s\"']+", r"\1(me)", text)
    for n in sorted(set(_me() if me is None else me), key=len, reverse=True):
        text = re.sub(word(n), "(me)", text, flags=re.I)
    text = re.sub(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.]*\d)", "(address)", text)
    return re.sub(r"(?<![\w:])[0-9a-fA-F:]*:[0-9a-fA-F:]*:[0-9a-fA-F:]*(?![\w:])", _hide_address, text)


def _hide_address(m: re.Match) -> str:
    """An IPv6 or a hardware (MAC) address, but not a time (20:29:36) or anything else with colons in it."""
    s = m.group()
    if re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", s):
        return "(address)"
    end = ":" if s.endswith(":") and not s.endswith("::") else ""  # the sentence's colon, not the address's
    try:
        ipaddress.IPv6Address(s.removesuffix(end))
    except ValueError:
        return s
    return "(address)" + end


def own_names(body: dict, spec: dict | None = None) -> list[str]:
    """Names the user gave: their character, item, picture or file. A Mii from TomodachiShare is public already, and
    which one it was matters."""
    if body.get("kind") == "shared" and not body.get("upload"):
        return []
    return [str(n) for n in (body.get("name"), (spec or {}).get("name"), (spec or {}).get("nickname")) if n]


def report(switch: dict | None, job: dict | None, names: list[str] = []) -> str:
    """`switch` is the last status the window was given, `job` the last job's state (Job.state())."""
    lines = [f"Face Builder {__version__}", computer()]
    if switch:
        said = "connected" if switch.get("ok") else "not found"
        bits = [f"sys-botbase {switch['version']}" if switch.get("version") else "",
                switch.get("warning") or ("" if switch.get("ok") else switch.get("message") or "")]
        when = " before the job" if job else ""
        lines.append(f"Switch{when}: {said}" + "".join(f". {b}" for b in bits if b))
    if job:
        took = (job.get("ended") or time.time()) - job["started"]
        lines += [f"Job: {job['title']} ({job['kind']}), {job['status']} after {int(took // 60)} min {int(took % 60)} s"]
        if job.get("problem"):
            lines.append(f"It said: {job['problem']}")
    head = clean("\n".join(lines), names)
    if not job:
        return head + "\n"
    log = clean("\n".join(job["lines"]), names).replace("```", "'''")
    if len(log) > LIMIT:
        log = "(the start is left out)\n" + log[-LIMIT:].split("\n", 1)[-1]
    return f"{head}\n\n```text\n{log}\n```\n"
