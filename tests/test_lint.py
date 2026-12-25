"""Undefined names and the like only show when that line runs: pyflakes finds them without running anything.
(A copy-and-replace once left a picture-only copy using a name only the file copy had.)"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_pyflakes_finds_nothing():
    pytest.importorskip("pyflakes")
    r = subprocess.run([sys.executable, "-m", "pyflakes", str(ROOT / "driver" / "tfb"), str(ROOT / "driver" / "desktop")],
                       capture_output=True, text=True)
    assert r.stdout.strip() == "" and r.returncode == 0, r.stdout
