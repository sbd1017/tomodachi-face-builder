"""The measuring tools against the simulated creator, and their edits to the menu map."""

import copy

import pytest

from conftest import ROOT, scrambled_sim
from mock_sysbot import MockSysBot
from tfb import calibrate as cal
from tfb.sysbot import SysBot


@pytest.fixture
def measurer(menu_map, palettes, tmp_path):
    sim = scrambled_sim(menu_map, palettes)
    with MockSysBot(sim=sim) as m:
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3, speed=1000)
        bot.connect()
        lines = []
        yield cal.Measurer(bot, menu_map, out=lines.append, ask=lambda p: "a", run_dir=tmp_path / "cal"), sim, lines
        bot.close()


def test_status_lists_only_real_gaps(menu_map):
    assert cal.todo_status(menu_map) == []  # everything on the console has been measured
    mm = copy.deepcopy(menu_map)
    mm["features"]["ears"]["sliders"]["size"]["max"] = "TODO(calibrate)"
    mm["features"]["cheeks"]["colour"]["presets"] = "TODO(calibrate)"
    status = "\n".join(cal.todo_status(mm))
    assert "ears: sliders size  ->  tfb calibrate sliders ears" in status
    assert "cheeks: colour presets  ->  tfb calibrate palette cheeks" in status


def test_sliders_measured_and_reset(measurer):
    m, sim, lines = measurer
    nose = sim.selection_of("nose")
    nose.values = {"vertical": 3, "size": 7}  # left somewhere odd; the tool resets it at the end
    results = m.sliders("nose")
    assert results == {"vertical": (18, 9), "size": (8, 4)}
    m.bot.sync()
    assert nose.values == {"vertical": 9, "size": 4}
    assert sim.focus == "bar"


def test_sliders_discover_rows(measurer):
    m, sim, lines = measurer
    results = m.sliders("eyes", discover=True)
    assert results == {"vertical": (18, 6), "spacing": (12, 2), "rotation": (7, 3), "size": (7, 4), "stretch": (6, 3)}


def test_sliders_greyed_out_is_a_clear_error(measurer):
    m, sim, lines = measurer
    sim.selection_of("ears").sliders = {}  # as if the first option (no adjustments) were chosen
    with pytest.raises(cal.CalibrateError, match="greyed out"):
        m.sliders("ears")


def test_palette_reads_grid_and_presets(measurer, palettes):
    m, sim, lines = measurer
    grid, presets = m.palette("skin")
    m.bot.sync()
    want = [e["hex"] for e in palettes["palettes"]["grid"]["entries"]]
    from tfb.runner import hex_distance

    assert len(grid) == 100 and max(hex_distance(a, b) for a, b in zip(grid, want)) < 6  # JPEG rounding
    skin = [e["hex"] for e in palettes["palettes"]["skin"]["entries"]]
    assert len(presets) == 14 and max(hex_distance(a, b) for a, b in zip(presets, skin)) < 6
    assert sim.focus == "bar"


def test_text_edits_keep_comments(tmp_path):
    src = (ROOT / "config/menu_map.yaml").read_text(encoding="utf-8")
    text = cal.set_slider(src, "ears", "size", 9, 3)
    assert "      size: {row: 3, max: 9, default: 3}" in text
    assert "# greyed out while the first option is chosen" in text
    text = cal.set_presets(text, "cheeks", 7)
    assert "colour: {presets: 7, preset_cols: 1}" in text.split("  cheeks:")[1].split("\n  face_paint:")[0]
    text = cal.add_slider(text, "facial_hair", "vertical", 0, 12, 5)
    block = text.split("  facial_hair:\n")[1].split("\n  facial_hair_b:")[0]
    assert block.endswith("    sliders:\n      vertical: {row: 0, max: 12, default: 5}")
    # everything else untouched
    assert text.count("\n") == src.count("\n") + 2


def test_write_sliders_adds_missing_ones(tmp_path):
    path = tmp_path / "menu_map.yaml"
    path.write_text((ROOT / "config/menu_map.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    n = cal.write_sliders("facial_hair_c", {"vertical": (10, 4), "size": (6, 3), "spacing": None}, path)
    assert n == 2
    block = path.read_text(encoding="utf-8").split("  facial_hair_c:\n")[1].split("\n  mole:")[0]
    assert "vertical: {row: 0, max: 10, default: 4}" in block and "size: {row: 3, max: 6, default: 3}" in block


def test_sliders_without_a_limit_are_reported_as_wrapping(measurer, tmp_path):
    m, sim, lines = measurer
    results = m.sliders("eyelids", option=1, discover=True)
    assert results["rotation"] == "wraps"
    assert results["vertical"] == (36, 26)
    path = tmp_path / "menu_map.yaml"
    path.write_text((ROOT / "config/menu_map.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    path.write_text(cal.set_slider(path.read_text(encoding="utf-8"), "eyelids", "size", 3, 1), encoding="utf-8")
    cal.write_sliders("eyelids", {"rotation": "wraps", "size": (14, 8)}, path)
    block = path.read_text(encoding="utf-8").split("  eyelids:\n")[1].split("\n  eye_bags:")[0]
    assert "      rotation: {row: 2, wraps: true}" in block and "size: {row: 3, max: 14, default: 8}" in block
