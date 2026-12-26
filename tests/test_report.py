"""The report people paste into a public issue: enough to find the fault, nothing about who they are."""
import json
import sys
import time
from pathlib import Path

import pytest

from tfb import __version__
from tfb import config as cfg
from tfb import report as R
from tfb.app import App

ME = ["annsmith", "Anns-MacBook-Pro.local", "Anns-MacBook-Pro"]


@pytest.mark.parametrize("text, want", [
    ("Can't reach sys-botbase at 192.168.1.20:6000", "Can't reach sys-botbase at (address):6000"),
    ("host 10.0.0.7.", "host (address)."),
    ("at fe80::1c2d:3e4f:5a6b and fd12:3456:789a::1", "at (address) and (address)"),
    ("fe80::1: gone; aa:bb:cc:dd:ee:0f", "(address): gone; (address)"),
    ("firmware 23.0.1, sys-botbase 2.41, 1.0.3", "firmware 23.0.1, sys-botbase 2.41, 1.0.3"),  # versions stay
    ("20:29:36 eyes: 1.25 of 3.0; ratio 16:9", "20:29:36 eyes: 1.25 of 3.0; ratio 16:9"),
    (r"C:\Users\annsmith\AppData on ANNS-MACBOOK-PRO", r"C:\Users\(me)\AppData on (me)"),
    (r"C:\Users\ANNSMI~1\AppData\Local\Temp\x", r"C:\Users\(me)\AppData\Local\Temp\x"),  # as Windows shortens it
    ("'C:\\\\Users\\\\ANNSMI~1\\\\x'", "'C:\\\\Users\\\\(me)\\\\x'"),
    ("in /Users/someone/x and /home/else", "in /Users/(me)/x and /home/(me)"),
    ("annsmithson", "annsmithson"),
])
def test_addresses_and_this_user_are_taken_out(text, want):
    assert R.clean(text, me=ME) == want


def test_home_folder_becomes_a_tilde():
    assert R.clean(f"in {Path.home()}/x/y", me=[]) == "in ~/x/y"


def test_names_are_taken_out_whole_and_from_file_names():
    log = "Running Zoë Smith: open\nZoë Smithson\n/runs/20261225-181121-zo-smith\nzo-smith.json\nName: Zoë"
    got = R.clean(log, ["Zoë Smith", "Zoë"], me=[])
    assert got == "Running (name): open\n(name) Smithson\n/runs/20261225-181121-(name)\n(name).json\nName: (name)"


def test_own_characters_are_private_and_shared_miis_are_not():
    assert R.own_names({"kind": "run", "name": "Ann"}, {"name": "Ann", "nickname": "Annie"}) == ["Ann", "Ann", "Annie"]
    assert R.own_names({"kind": "shared", "source": "54179", "name": "Tickles"}) == []
    assert R.own_names({"kind": "shared", "upload": "ab", "name": "Ann"}) == ["Ann"]


def test_a_very_long_log_keeps_its_end_and_fits_an_issue():
    job = {"title": "T", "kind": "run", "status": "failed", "started": 0, "ended": 75, "problem": None,
           "lines": [f"line {i} ```" for i in range(20_000)]}
    got = R.report(None, job)
    assert len(got) < 60_000 and "line 19999 '''" in got and "line 0 " not in got and got.count("```") == 2
    assert "failed after 1 min 15 s" in got


def test_the_window_gets_a_report(tmp_path, monkeypatch):
    from tfb import jobs as J

    monkeypatch.setattr(cfg, "SPECS", tmp_path / "specs")
    cfg.SPECS.mkdir()
    (cfg.SPECS / "ann.json").write_text(json.dumps({"name": "Ann", "nickname": "Annie"}), encoding="utf-8")
    say = "print('Running Ann'); print('typing Annie to 192.168.1.20'); raise SystemExit(1)"
    monkeypatch.setattr(J, "tfb_command", lambda args: [sys.executable, "-c", say])
    monkeypatch.setattr(cfg, "switch_host", lambda h: None)
    app = App(tmp_path / "web", tmp_path / "data")
    assert __version__ in app.report() and "```" not in app.report()  # nothing has run yet
    app.switch_status()
    job = app.start({"kind": "run", "file": "ann.json", "name": "Ann"})
    job.keeper.join(10)
    for _ in range(50):
        if job.status != "running":
            break
        time.sleep(0.1)
    got = app.report()
    assert "Switch before the job: not found" in got and "Job: Make (name) (run), failed" in got
    assert "Running (name)" in got and "typing (name) to (address)" in got and "Ann" not in got
