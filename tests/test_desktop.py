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
    pipe = io.TextIOWrapper(io.BufferedWriter(raw, buffer_size=8192), encoding="cp1252", newline="\n")  # as on Windows
    monkeypatch.setattr(sys, "stdout", pipe)
    monkeypatch.setattr(sys, "stderr", None)  # a windowed build may have none: left alone
    pipe.write("=== Eyes ===\n")
    assert raw.getvalue() == b""  # held back, as it was
    load().line_by_line()
    pipe.write("=== Nose ===\n")
    assert raw.getvalue() == b"=== Eyes ===\n=== Nose ===\n"
    pipe.write("Running \u3055\u304f\u3089\n")  # a Japanese name, on a PC whose own letters don't have it
    assert raw.getvalue().decode("utf-8").endswith("Running \u3055\u304f\u3089\n")


def test_the_window_fits_the_screen():
    fitted = load().fitted
    assert fitted(1320, 900, (0, 0, 1920, 1032)) == (300, 66, 1320, 900)
    assert fitted(1320, 900, (0, 0, 1366, 720)) == (23, 0, 1320, 720)  # a small laptop, above its taskbar
    assert fitted(1980, 1350, (0, 0, 1920, 1008)) == (0, 0, 1920, 1008)  # 1920x1080 at 150%
    assert fitted(1320, 900, (-1440, 25, 1440, 875)) == (-1380, 25, 1320, 875)  # on a second screen, to the left


def test_a_second_start_shows_the_first_window(tmp_path):
    import threading

    from tfb.app import make_server

    fb = load()
    httpd, app = make_server(0, tmp_path)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        url = fb.running(port)
        assert url == f"http://127.0.0.1:{port}/" and not fb.shown(url)
        seen = []
        app.show = lambda: seen.append(1)
        assert fb.shown(url) and seen == [1]
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert fb.running(port) is None
