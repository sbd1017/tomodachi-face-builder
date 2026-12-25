"""The runner against the simulated creator: real navigation, screen reading and recovery."""

from conftest import scrambled_sim
from mock_sysbot import MockSysBot
from tfb.inputs import Step
from tfb.planner import plan
from tfb.runner import Runner
from tfb.sysbot import SysBot


def answers(**rules):
    """ask(): reply by prompt keyword; everything else gets Enter. Records every prompt."""
    asked = []

    def ask(prompt):
        asked.append(prompt)
        for key, reply in rules.items():
            key = key.replace("_", " ")
            if key in prompt:
                return reply() if callable(reply) else reply
        return ""

    ask.asked = asked
    return ask


def run(bot, steps, menu_map, tmp_path, ask, **kw):
    out = []
    r = Runner(bot, steps, menu_map, run_dir=tmp_path / "run", ask=ask, out=out.append, **kw)
    return r.run(), out


def check_face(sim, spec):
    for feat, want in spec["features"].items():
        if want.get("skip") or feat not in sim.feature_tab:
            continue
        tab = sim.selection_of(feat)
        if want.get("option") is not None:
            assert tab.selection == want["option"], feat
        if (want.get("colour") or {}).get("palette_index") is not None:
            assert tab.colour_index == want["colour"]["palette_index"], feat
        for sid, v in (want.get("sliders") or {}).items():
            assert tab.values[sid] == v, (feat, sid)


def test_whole_face_from_a_scrambled_creator(sim, sim_bot, menu_map, palettes, person_spec, tmp_path):
    steps = plan(person_spec, menu_map, palettes=palettes)
    result, out = run(sim_bot, steps, menu_map, tmp_path, answers(**{"press +": "no"}))
    assert result.status == "not_finished", out
    assert result.failed_checks == []
    check_face(sim, person_spec)
    assert not sim.finished and not sim.gave_up
    assert (tmp_path / "run/log.jsonl").exists() and list((tmp_path / "run").glob("*.png"))


def test_fox_and_typed_finish(sim, sim_bot, menu_map, palettes, fox_spec, tmp_path):
    steps = plan(fox_spec, menu_map, palettes=palettes)
    result, out = run(sim_bot, steps, menu_map, tmp_path, answers(**{"press +": "done"}))
    assert result.status == "finished"
    assert result.failed_checks == []
    check_face(sim, fox_spec)
    assert sim.finished and not sim.gave_up


def test_seek_reaches_the_last_row_and_short_rows(sim, sim_bot, menu_map, tmp_path):
    spec = {"name": "x", "subject_type": "person", "features": {
        "eyebrows": {"option": 42}, "hair": {"option": 244}, "hair_back": {"option": 110}, "eyes": {"option": 0}}}
    result, out = run(sim_bot, plan(spec, menu_map, only=list(spec["features"])), menu_map, tmp_path, answers())
    assert result.failed_checks == []
    check_face(sim, spec)


def test_wrong_category_offers_retry(menu_map, palettes, tmp_path):
    sim = scrambled_sim(menu_map, palettes)
    broken = {"n": 0}
    real_bar_click = sim._bar_click

    def sticky_bar(b):  # the first A on the bar does nothing (a dropped press)
        if b == "A" and broken["n"] == 0:
            broken["n"] += 1
            return
        real_bar_click(b)

    sim._bar_click = sticky_bar
    spec = {"name": "x", "subject_type": "person", "features": {"nose": {"option": 5}}}
    with MockSysBot(sim=sim) as m:
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3)
        bot.connect()
        ask = answers(**{"[r]etry": "r"})
        result, out = run(bot, plan(spec, menu_map, only=["nose"]), menu_map, tmp_path, ask)
        bot.close()
    assert any("expected the nose category" in p for p in result.failed_checks)
    assert sim.selection_of("nose").selection == 5  # the retry got it


def test_skip_a_feature(menu_map, palettes, tmp_path):
    sim = scrambled_sim(menu_map, palettes)
    sim._bar_click = lambda b: None  # the bar is stuck
    spec = {"name": "x", "subject_type": "person", "features": {"nose": {"option": 5}, "mouth": {"option": 1}}}
    with MockSysBot(sim=sim) as m:
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3)
        bot.connect()
        result, out = run(bot, plan(spec, menu_map, only=["nose", "mouth"]), menu_map, tmp_path, answers(**{"[r]etry": "s"}))
        bot.close()
    assert result.skipped == ["nose", "mouth"]


def test_without_screenshots_the_runner_asks(menu_map, palettes, tmp_path):
    sim = scrambled_sim(menu_map, palettes)
    spec = {"name": "x", "subject_type": "person", "features": {"nose": {"option": 5}, "mouth": {"sliders": {"size": 2}}}}
    with MockSysBot(sim=sim) as m:
        m.blank_screens = True
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3)
        bot.connect()
        ask = answers()
        result, out = run(bot, plan(spec, menu_map, only=["nose", "mouth"]), menu_map, tmp_path, ask)
        bot.close()
    prompts = "\n".join(ask.asked)
    assert "Open nose from the left bar" in prompts  # nothing known yet: by hand
    assert "Move the cursor to option 6" in prompts
    assert "Open mouth" not in prompts  # the planner's assumption (bar 5 after nose) is used instead
    assert sum("Screenshots aren't working" in line for line in out) == 1


def test_step_mode_abort_releases(sim_mock, sim_bot, menu_map, person_spec, tmp_path):
    ask = answers(next="a")
    result, out = run(sim_bot, plan(person_spec, menu_map, only=["nose"]), menu_map, tmp_path, ask, step_mode=True)
    assert result.status == "aborted"
    sim_bot.sync()
    assert "release A" in sim_mock.inputs()


def test_resume_from_category(sim, sim_bot, menu_map, person_spec, tmp_path):
    steps = plan(person_spec, menu_map, only=["face_shape", "nose", "mouth"])
    result, out = run(sim_bot, steps, menu_map, tmp_path, answers(), from_category="mouth")
    assert result.status == "completed"
    assert sim.selection_of("mouth").selection == person_spec["features"]["mouth"]["option"]
    import json

    events = [json.loads(line) for line in (tmp_path / "run/log.jsonl").read_text(encoding="utf-8").splitlines()]
    cats = [e["category"] for e in events if e["event"] == "category"]
    assert cats[0] == "mouth" and "nose" not in cats and "face_shape" not in cats


def test_dry_run_sends_nothing(sim_mock, menu_map, person_spec, tmp_path):
    bot = SysBot("127.0.0.1", 1, dry_run=True)
    result, out = run(bot, plan(person_spec, menu_map, only=["eyes"]), menu_map, tmp_path, answers())
    assert result.status == "completed"
    assert any(line.startswith("  [dry-run] SEEK") for line in out)
    assert sim_mock.commands == []


def test_eye_sub_tabs_with_undo_item_and_wrapping_rotation(sim, sim_bot, menu_map, palettes, tmp_path):
    # Eye sub-tabs have an Undo item after their options; rotation there turns all the way round.
    spec = {"name": "x", "subject_type": "person", "features": {
        "eyelids": {"option": 2, "sliders": {"rotation": -3, "size": 10}},
        "eye_area": {"option": 1, "colour": {"palette_index": 106}},
        "eye_highlights": {"option": 9, "sliders": {"rotation": 5}}}}
    sim.selection_of("eyelids").values["rotation"] = 17  # left turned well away from the default
    steps = plan(spec, menu_map, only=list(spec["features"]), palettes=palettes)
    result, out = run(sim_bot, steps, menu_map, tmp_path, answers())
    assert result.failed_checks == [], out
    check_face(sim, spec)


def test_mole_from_its_lowest_position(sim, sim_bot, menu_map, palettes, tmp_path):
    # Starting with the mole at vertical 0 (top-left button greyed out) used to stop the run.
    sim.selection_of("mole").selection = 1
    sim.selection_of("mole").values["vertical"] = 0
    spec = {"name": "x", "subject_type": "person", "features": {"mole": {"option": 1, "sliders": {"vertical": 20, "horizontal": 12}}}}
    result, out = run(sim_bot, plan(spec, menu_map, only=["mole"], palettes=palettes), menu_map, tmp_path, answers())
    assert result.failed_checks == [], out
    check_face(sim, spec)


def test_glasses_lens_colour(sim, sim_bot, menu_map, palettes, tmp_path):
    spec = {"name": "x", "subject_type": "person", "features": {
        "glasses": {"option": 20, "colour": {"palette_index": 41}}, "glasses_lens": {"colour": {"palette_index": 101}}}}
    result, out = run(sim_bot, plan(spec, menu_map, only=list(spec["features"]), palettes=palettes), menu_map, tmp_path, answers())
    assert result.failed_checks == [], out
    t = sim.selection_of("glasses")
    assert (t.selection, t.colour_index, t.lens_index) == (20, 41, 101)


def test_lens_colour_on_clear_glasses_is_skipped(sim, sim_bot, menu_map, palettes, tmp_path):
    # Clear lenses: the lens palette button is greyed out, so nothing may be pressed in its place.
    spec = {"name": "x", "subject_type": "person", "features": {
        "glasses": {"option": 4}, "glasses_lens": {"colour": {"palette_index": 101}}, "mole": {"option": 1}}}
    ask = answers()
    result, out = run(sim_bot, plan(spec, menu_map, only=list(spec["features"]), palettes=palettes), menu_map, tmp_path, ask)
    assert result.skipped == ["glasses_lens"]
    assert any("palette didn't open" in c for c in result.failed_checks)
    t = sim.selection_of("glasses")
    assert (t.selection, t.lens_index) == (4, 100)
    assert sim.selection_of("mole").selection == 1  # the run carried on normally


def test_seek_moves_left_before_going_down_to_a_short_row(menu_map, palettes, tmp_path):
    # On the console, going down from the end of a row into a shorter one leaves the grid.
    sim = scrambled_sim(menu_map, palettes)
    tab = sim.selection_of("eyelashes_upper")
    with MockSysBot(sim=sim) as m:
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3, speed=1000)
        bot.connect()
        r = Runner(bot, [], menu_map, run_dir=tmp_path / "run", ask=lambda p: "a", out=lambda s: None)
        sim.active = sim.bars.index("eyes")
        sim.tab_of["eyes"] = 1
        sim.focus, sim.row, sim.col = "grid", 0, 4
        n = len(m.inputs())
        r._seek(Step("seek", category="eyelashes_upper", target={
            "index": 5, "row": 1, "col": 0, "rows": 2, "count": tab.count, "tabbed": True}))
        bot.sync()
        pressed = [c.split()[1] for c in m.inputs()[n:]]
        bot.close()
    assert pressed.index("DLEFT") < pressed.index("DDOWN")
    assert (sim.row, sim.col) == (1, 0)


def test_a_seek_from_outside_the_grid_goes_back_in(menu_map, palettes, tmp_path):
    """2026-11-09: a lost Y left the cursor in the right-hand column; the seek read the chosen option's
    highlight as the cursor and pressed in vain. Presses that don't move it send it back in via the bar."""
    sim = scrambled_sim(menu_map, palettes)
    with MockSysBot(sim=sim) as m:
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3, speed=1000)
        bot.connect()
        r = Runner(bot, [], menu_map, run_dir=tmp_path / "run", ask=lambda p: "a", out=lambda s: None)
        sim.active = sim.bars.index("eyes")
        sim.tab_of["eyes"] = max(range(len(sim.tabs["eyes"])), key=lambda i: sim.tabs["eyes"][i].rows)
        t = sim.tab
        assert t.rows > 4
        t.selection = t.index_of(t.rows - 1, 0)
        sim.row, sim.col = t.rows - 1, 0
        sim._centre()
        sim.focus, sim.right = "right", ("palette", 0, 0)
        want = t.index_of(1, 2)
        r._seek(Step("seek", category="eyes", target={
            "index": want, "row": 1, "col": 2, "rows": t.rows, "count": t.count, "tabbed": len(sim.tabs["eyes"]) > 1}))
        bot.sync()
        bot.close()
    assert sim.focus == "grid" and (sim.row, sim.col) == (1, 2)


def test_a_bar_read_mid_animation_is_read_again_not_asked(monkeypatch, menu_map, palettes, tmp_path):
    """2026-11-08, 1 run in 70: the first category's bar was read mid-animation and the runner asked
    the user to open it by hand. It looks again first."""
    from tfb.vision import Vision
    real = Vision.active_category
    calls = {"n": 0}

    def blurred_once(self, img):
        calls["n"] += 1
        return None if calls["n"] == 1 else real(self, img)

    monkeypatch.setattr(Vision, "active_category", blurred_once)
    sim = scrambled_sim(menu_map, palettes)
    spec = {"name": "x", "subject_type": "person", "features": {"nose": {"option": 5}}}
    with MockSysBot(sim=sim) as m:
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3)
        bot.connect()
        ask = answers()
        result, out = run(bot, plan(spec, menu_map, only=["nose"]), menu_map, tmp_path, ask)
        bot.close()
    assert not any("from the left bar" in p for p in ask.asked)
    assert result.failed_checks == []
    assert sim.selection_of("nose").selection == 5
