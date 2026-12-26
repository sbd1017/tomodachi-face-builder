"""Undefined names and the like only show when that line runs: pyflakes finds them without running anything.
(A copy-and-replace once left a picture-only copy using a name only the file copy had.)"""
import ast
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


def test_text_files_name_their_encoding():
    """Windows reads text in the PC's own language's encoding unless told: fine here, a crash on a Japanese PC."""
    bad = []
    for f in [*(ROOT / "driver" / "tfb").rglob("*.py"), ROOT / "driver" / "desktop" / "face_builder.py"]:
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(n, ast.Call):
                continue
            name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else ""
            opened = isinstance(n.func, ast.Name) and name == "open"
            mode = next((a.value for a in n.args[1:2] if isinstance(a, ast.Constant)), "r")
            if (opened and "b" not in mode or name in ("read_text", "write_text")) and not any(k.arg == "encoding" for k in n.keywords):
                bad.append(f"{f.relative_to(ROOT)}:{n.lineno}")
    assert not bad, bad
