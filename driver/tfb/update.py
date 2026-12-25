"""Is there a newer Face Builder? Asks GitHub which release is the latest; nothing about this computer or what's been
made is sent, and nothing is downloaded: the app only shows a link to the release page."""

from __future__ import annotations

import re

from . import __version__

LATEST = "https://github.com/sbd1017/tomodachi-face-builder/releases/latest"  # redirects to .../releases/tag/v1.2.3


def numbers(version: str) -> tuple[int, ...] | None:
    """"v1.10.0" -> (1, 10, 0), so 1.10 counts as newer than 1.9. None for anything else."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version.strip())
    return tuple(int(n) for n in m.groups()) if m else None


def latest(timeout: float = 8.0) -> str | None:
    """The latest release's version, or None if GitHub can't be reached or says something unexpected."""
    import urllib.request

    req = urllib.request.Request(LATEST, method="HEAD", headers={"User-Agent": "face-builder"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            tag = r.geturl().rstrip("/").rsplit("/", 1)[-1]
    except (OSError, ValueError):
        return None
    return tag.removeprefix("v") if numbers(tag) else None


def check(current: str = __version__) -> dict:
    """{"version": this one, "latest": GitHub's or None, "newer": whether to say so, "url": where to get it}."""
    new = latest()
    return {"version": current, "latest": new, "url": LATEST,
            "newer": bool(new and numbers(current) and numbers(new) > numbers(current))}
