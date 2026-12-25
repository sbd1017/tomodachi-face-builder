"""The desktop app's own entry point (driver/desktop/face_builder.py)."""

import importlib.util
import io
import sys

from conftest import ROOT


def load():
    spec = importlib.util.spec_from_file_location("face_builder", ROOT / "driver" / "desktop" / "face_builder.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_job_output_goes_on_line_by_line(monkeypatch):
    # a pipe, as the job runner gives it: block-buffered unless something says otherwise (the built app ignores
    # PYTHONUNBUFFERED), so a copy's progress used to reach the window minutes late
    raw = io.BytesIO()
    pipe = io.TextIOWrapper(io.BufferedWriter(raw, buffer_size=8192), encoding="utf-8", newline="\n")  # as on any OS
    monkeypatch.setattr(sys, "stdout", pipe)
    monkeypatch.setattr(sys, "stderr", None)  # a windowed build may have none: left alone
    pipe.write("=== Eyes ===\n")
    assert raw.getvalue() == b""  # held back, as it was
    load().line_by_line()
    pipe.write("=== Nose ===\n")
    assert raw.getvalue() == b"=== Eyes ===\n=== Nose ===\n"
