"""The `tfb` commands end to end against the mock sys-botbase."""

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from conftest import ROOT, fast_menu_map
from tfb import config as cfg
from tfb.cli import app

SPEC = str(ROOT / "specs/examples/alex-example-person.json")


def run(mock, *args, input=""):
    return CliRunner().invoke(app, ["--host", mock.host, "--port", str(mock.port), *args], input=input, catch_exceptions=False)


def test_ping(mock):
    res = run(mock, "ping")
    assert res.exit_code == 0, res.output
    assert "mock-2.4" in res.output and "Screenshot OK: 1280x720" in res.output
    assert mock.commands[:5] == ["configure echoCommands 0", "configure buttonClickSleepTime 90", "setStick LEFT 0 0", "setStick RIGHT 0 0", "click UNUSED"]


def test_reattach_starts_a_fresh_controller(mock):
    res = CliRunner().invoke(app, ["--host", mock.host, "--port", str(mock.port), "--reattach", "ping"], catch_exceptions=False)
    assert res.exit_code == 0, res.output
    setup = mock.commands[2:mock.commands.index("click UNUSED") + 1]
    assert setup[-4:] == ["detachController", "setStick LEFT 0 0", "setStick RIGHT 0 0", "click UNUSED"]
    assert "release A" in setup and "setStick LEFT 0 0" in setup


def test_ping_reports_blocked_screenshots(mock):
    mock.blank_screens = True
    res = run(mock, "ping")
    assert res.exit_code == 1
    assert "mock-2.4" in res.output and "Screenshot failed" in res.output and "Button input still works" in res.output


def test_plan_prints_without_sending(mock):
    res = run(mock, "plan", SPEC)
    assert res.exit_code == 0, res.output
    assert "SEEK option 38 (row 8, col 3)" in res.output
    assert "OPEN hair (bar 2)" in res.output and "TAB 1 of 3" in res.output
    assert "CONFIRM PLUS" in res.output
    assert "screen-reading steps" in res.output
    assert mock.commands == []


def test_run_against_the_simulated_creator(sim, sim_mock, monkeypatch, tmp_path):
    fast = tmp_path / "menu_map.yaml"
    fast.write_text(yaml.safe_dump(fast_menu_map()), encoding="utf-8")
    monkeypatch.setattr(cfg, "MENU_MAP", fast)
    monkeypatch.setattr(cfg, "RUNS", tmp_path / "runs")
    res = run(sim_mock, "run", SPEC, "--only", "nose", "--only", "mouth", input="\n" * 5)
    assert res.exit_code == 0, res.output
    assert "Result: completed" in res.output
    spec = json.loads(Path(SPEC).read_text(encoding="utf-8"))
    assert sim.selection_of("nose").selection == spec["features"]["nose"]["option"]
    assert sim.selection_of("nose").values["size"] == spec["features"]["nose"]["sliders"]["size"]
    assert sim.selection_of("mouth").colour_index == spec["features"]["mouth"]["colour"]["palette_index"]
    runs = list((tmp_path / "runs").iterdir())
    assert len(runs) == 1 and (runs[0] / "log.jsonl").exists()


def test_old_menu_map_format_is_refused(mock, monkeypatch, tmp_path):
    old = tmp_path / "menu_map.yaml"
    old.write_text("meta: {}\ncategories: {}\n", encoding="utf-8")
    monkeypatch.setattr(cfg, "MENU_MAP", old)
    res = run(mock, "plan", SPEC)
    assert res.exit_code == 2 and "old format" in res.output


def test_validate_and_todo(mock):
    res = run(mock, "validate", SPEC)
    assert res.exit_code == 0 and "valid" in res.output
    res = run(mock, "todo")
    assert "TODO" in res.output or "placeholder" in res.output


def test_dry_run_needs_no_switch():
    res = CliRunner().invoke(app, ["--dry-run", "ping"])
    assert res.exit_code == 0, res.output
    assert "dry-run" in res.output


def test_ping_reports_the_game(mock):
    res = run(mock, "ping")
    assert "same build and language" in res.output


def test_another_game_is_refused_before_any_press(mock):
    import pytest
    import typer
    from tfb import cli
    mock.game["getTitleID"] = "0100000000010000"
    cli.state.host, cli.state.port, cli.state.dry_run, cli.state.reattach = mock.host, mock.port, False, False
    with pytest.raises(typer.Exit):
        cli.make_bot()
    assert not [c for c in mock.commands if c.startswith(("click", "press", "touch", "setStick"))]


def test_another_language_asks_and_leaves_names_to_you(mock, monkeypatch):
    from tfb import cli
    mock.game["getSystemLanguage"] = "3"
    cli.state.host, cli.state.port, cli.state.dry_run, cli.state.reattach = mock.host, mock.port, False, False
    monkeypatch.setattr("builtins.input", lambda p="": "go")
    bot = cli.make_bot()
    try:
        assert bot.keyboard_known is False
    finally:
        bot.close()
    monkeypatch.setattr("builtins.input", lambda p="": "")
    import typer, pytest
    with pytest.raises(typer.Exit):
        cli.make_bot()


def test_another_build_asks(mock, monkeypatch):
    from tfb import cli
    mock.game["getBuildID"] = "0123456789abcdef"
    cli.state.host, cli.state.port, cli.state.dry_run, cli.state.reattach = mock.host, mock.port, False, False
    monkeypatch.setattr("builtins.input", lambda p="": "go")
    bot = cli.make_bot()
    assert bot.keyboard_known is True
    bot.close()


def test_a_painting_fills_the_wooden_frame_and_leaves_the_wood(tmp_path):
    from PIL import Image
    pic = tmp_path / "painting.png"
    Image.new("RGB", (300, 400), (40, 90, 160)).save(pic)
    res = CliRunner().invoke(app, ["item", str(pic), "--frame", "--name", "Sky", "--colours", "4", "--smooth", "0",
                                   "--preview", str(tmp_path / "p.png")], catch_exceptions=False)
    assert res.exit_code == 0, res.output
    assert f"{214 * 214} pixels" in res.output  # canvas 21-234 each way; the frame is the base's own


def test_copy_setup_names_what_it_still_has_to_take(mock, monkeypatch):
    """The window showed "To take: 40 stack." (the set's code name) before 2 December."""
    from tfb.copier import capture

    monkeypatch.setattr(capture, "to_do", lambda menu_map: {"catalogue": 0, "stack": 40, "lips": 2})
    res = run(mock, "copy-setup", input="q\n")
    assert res.exit_code == 0, res.output
    assert "To take: the eye builder's pictures (40), mouths with the lip button pressed (2)." in res.output
    assert "stack" not in res.output


def test_shared_picture_needs_a_link_not_a_file(mock, tmp_path):
    f = tmp_path / "some.ltd"
    f.write_bytes(b"not read")
    res = run(mock, "shared", str(f), "--picture", "--plan")
    assert res.exit_code == 2
    assert "--picture needs a TomodachiShare link" in res.output
    assert mock.commands == []


def test_a_painted_mii_without_a_file_says_the_paint_is_left_off(mock, monkeypatch, tmp_path):
    # TomodachiShare only has a Mii's paint when it has the file, and most shared Miis are painted: the copy said
    # nothing, so a painted-on fringe just went missing (11 December)
    import io

    from PIL import Image

    from tfb import icons as I
    from tfb import shared as S
    from tfb import sitemii as M

    (tmp_path / "icons").mkdir()
    (tmp_path / "icons" / "x.png").write_bytes(b"x")
    monkeypatch.setattr(I, "ICONS", tmp_path / "icons")
    monkeypatch.setattr(cfg, "SPECS", tmp_path / "specs")
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (250, 240, 210)).save(buf, "PNG")
    monkeypatch.setattr(S, "fetch_shared", lambda i: (None, {"name": "Someone"}))
    monkeypatch.setattr(S, "fetch_image", lambda i, kind: buf.getvalue() if kind == "features" else None)
    monkeypatch.setattr(I.Reader, "read", lambda self, im: {})
    monkeypatch.setattr(M, "build_spec", lambda info, read, colours: ({"schema_version": 1, "name": "Someone",
                                                                       "subject_type": "person", "features": {}}, []))
    for painted, said in ((True, True), (False, False)):
        monkeypatch.setattr(I, "shows_paint", lambda im, p=painted: p)
        res = run(mock, "shared", "12345", "--plan")
        assert res.exit_code == 0, res.output
        assert ("Its face is painted" in res.output) is said
    assert mock.commands == []
