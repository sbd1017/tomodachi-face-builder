"""The picture copier's app side: its console enters parts through the planner and runner (on the simulated
creator), and the copy refuses to start without the parts pictured on the console."""
from __future__ import annotations

import pathlib

import pytest
from PIL import Image

from tfb import config as cfg
from tfb.copier import data as D
from tfb.copier.console import AppConsole


def test_everything_missing_without_pictures(monkeypatch, tmp_path):
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    mm = cfg.load_yaml(cfg.MENU_MAP)
    todo = C.to_do(mm)
    assert todo["front"] == 1 + sum(int(mm["features"][f]["options"]["count"]) for f in ("hair_fringe", "hair_back"))
    assert todo["ties"] == 1 + 57 * 3 and todo["eyes"] == 7 * int(mm["features"]["eyes"]["options"]["count"])
    assert todo["stack"] == 1 + 5 + 1 + 2 + 2 + 1 + 9 + 2 * 75
    assert todo["lips"] == int(mm["features"]["mouth"]["options"]["count"]) - 1
    assert todo["cheeks"] == int(mm["features"]["cheeks"]["options"]["count"])
    assert len(D.missing()) == 7 and not D.ready()
    for p in C.jobs(mm)["ties"]:  # one set done: no longer missing
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    assert C.to_do(mm)["ties"] == 0 and len(D.missing()) == 6


def test_console_enters_parts_with_relative_sliders(sim, sim_bot, menu_map, palettes, tmp_path):
    con = AppConsole(sim_bot, tmp_path / "runs", menu_map, palettes)
    res = con.build({"eyebrows": {"option": 9, "sliders": {"size": 0, "vertical": -2}, "relative": True}})
    assert res == ["Result: completed"]
    sim_bot.sync()  # clicks get no reply: wait until the simulator has run the last ones before reading it
    tab = sim.selection_of("eyebrows")
    assert tab.selection == 9
    assert tab.values["vertical"] == tab.sliders["vertical"]["default"] - 2  # relative: steps from the default
    assert tab.values["size"] == tab.sliders["size"]["default"]


def test_opening_the_open_category_again_takes_no_second_look(sim, sim_bot, menu_map, palettes, monkeypatch, tmp_path):
    from tfb.runner import Runner

    looks, real = [], Runner._look
    monkeypatch.setattr(Runner, "_look", lambda self, label: looks.append(label) or real(self, label))
    con = AppConsole(sim_bot, tmp_path / "runs", menu_map, palettes)
    assert con.build({"nose": {"option": 3}}) == ["Result: completed"]
    first = list(looks)
    looks.clear()
    assert con.build({"nose": {"option": 5}}) == ["Result: completed"]
    assert "nose-bar-moved" in first and "nose-bar-moved" not in looks  # the cursor was already on Nose
    sim_bot.sync()  # the last A and Y get no reply: read the simulator once it has run them (1 in 6 runs didn't)
    assert sim.selection_of("nose").selection == 5


def test_console_keeps_logs_not_screenshots(sim_bot, menu_map, palettes, tmp_path):
    """A copy makes about 120 builds: their per-part screenshots (half a megabyte each) aren't kept."""
    con = AppConsole(sim_bot, tmp_path / "runs", menu_map, palettes)
    assert con.build({"nose": {"option": 3}, "mouth": {"option": 2}}) == ["Result: completed"]
    files = sorted(p.name for p in (tmp_path / "runs").rglob("*") if p.is_file())
    assert files == ["log.jsonl", "plan.txt"]


def test_console_reports_a_bad_spec(sim_bot, menu_map, palettes, tmp_path):
    con = AppConsole(sim_bot, tmp_path / "runs", menu_map, palettes)
    assert con.build({"eyebrows": {"option": 9999}})[0].startswith("Result: invalid")


def test_console_paint_applies_the_paint_and_answers_nothing_else(sim_bot, menu_map, palettes, monkeypatch, tmp_path):
    """The paint editor's I'm done! applies the paint (nothing is saved), as the research runs answered; left
    unapplied, the copy stopped in the editor and pictured it as the Mii (4 December). Any other question: no."""
    from types import SimpleNamespace

    from tfb import runner as R

    replies = {}

    def run(self):
        for q in ("  Apply the paint (the paint editor's I'm done!; the Mii itself isn't saved)? Type 'yes': ",
                  "  Type 'done' to press + (I'm done!) now, or anything else to leave it open: ",
                  "  [r]etry this feature / [s]kip it / [c]ontinue anyway / [a]bort: "):
            replies[q.split()[0]] = self.ask(q)
        return SimpleNamespace(status="completed")

    monkeypatch.setattr(R.Runner, "run", run)
    con = AppConsole(sim_bot, tmp_path / "runs", menu_map, palettes)
    pic = tmp_path / "paint.png"
    Image.new("RGBA", (8, 8), (255, 0, 0, 255)).save(pic)
    assert con.paint(str(pic)) == ["Painted (completed)"]
    assert replies == {"Apply": "yes", "Type": "", "[r]etry": ""}
    assert con.build({"nose": {"option": 3}}) == ["Result: completed"] and replies["Type"] == ""


def test_console_paint_says_when_the_paint_wasnt_applied(sim_bot, menu_map, palettes, monkeypatch, tmp_path):
    from types import SimpleNamespace

    from tfb import runner as R

    monkeypatch.setattr(R.Runner, "run", lambda self: SimpleNamespace(status="completed"))  # never asked to apply
    con = AppConsole(sim_bot, tmp_path / "runs", menu_map, palettes)
    pic = tmp_path / "paint.png"
    Image.new("RGBA", (8, 8), (255, 0, 0, 255)).save(pic)
    assert con.paint(str(pic)) == ["Stopped: the paint wasn't applied"]


def test_front_is_the_creator_preview(sim, sim_bot, menu_map, palettes, tmp_path):
    con = AppConsole(sim_bot, tmp_path / "runs", menu_map, palettes)
    assert con.front().shape == (560, 448, 3)


@pytest.mark.skipif(bool(D.missing()), reason="needs the parts pictured on a console (gitignored)")
def test_package_imports_with_pictures():
    from tfb.copier import copy as C
    assert len(C.CAT_WHITE) > 50


def test_capture_takes_what_is_missing(sim, sim_bot, menu_map, palettes, monkeypatch, tmp_path):
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)  # the simulator doesn't draw the creator's frame
    taken = C.capture(sim_bot, menu_map, out=lambda s: None, sets=("ties", "eyes"), limit=3)
    assert taken == 6
    tie = tmp_path / "catalogue" / "front" / "hair_back_tie"
    assert sorted(p.name for p in tie.iterdir()) == ["054_t1.jpg", "054_t2.jpg", "060_t0.jpg"]
    assert sorted(p.parent.name + "/" + p.name for p in (tmp_path / "catalogue_var").glob("eyes_r*/*.jpg")) == [
        "eyes_r-2/000.jpg", "eyes_r-3/000.jpg", "eyes_r0/000.jpg"]
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("ties",), limit=1) == 1  # carries on from there


def _eye_rotation_run(sim, sim_bot, menu_map, monkeypatch, tmp_path, memory):
    """Every rotation of eye 5, with the creator's memory read through `memory`; returns (the rotation the
    simulated creator showed for each picture saved, how many builds it took)."""
    from PIL import Image

    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)
    monkeypatch.setattr(C, "_rotation_in_memory", memory)
    eyes = C.jobs(menu_map)["eyes"]
    for p in eyes:  # only eye 5 to take
        if p.stem != "005":
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
    shown, builds = {}, []
    real_save, real_build = Image.Image.save, C.AppConsole.build

    def save(im, fp, *a, **kw):
        if "eyes_r" in str(fp):
            shown[pathlib.Path(fp).parent.name] = sim.selection_of("eyes").values["rotation"]
        return real_save(im, fp, *a, **kw)

    def build(self, feats):
        builds.append(feats)
        return real_build(self, feats)

    monkeypatch.setattr(Image.Image, "save", save)
    monkeypatch.setattr(C.AppConsole, "build", build)
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("eyes",)) == 7
    return shown, len(builds)


def test_eye_rotations_step_the_button_and_check_memory(sim, sim_bot, menu_map, monkeypatch, tmp_path):
    shown, builds = _eye_rotation_run(sim, sim_bot, menu_map, monkeypatch, tmp_path,
                                      lambda bot: [None, sim.selection_of("eyes").values["rotation"], None, None])
    default = menu_map["features"]["eyes"]["sliders"]["rotation"]["default"]
    assert shown == {f"eyes_r{r}": default + r for r in range(-3, 4)}
    assert builds == 2  # eye 5 at its default, then the face back to eye 0


def test_eye_rotations_build_a_step_whose_press_was_dropped(sim, sim_bot, menu_map, monkeypatch, tmp_path):
    reads = []

    def memory(bot):  # the third read shows a press that didn't land
        reads.append(1)
        v = sim.selection_of("eyes").values["rotation"]
        return [v + (1 if len(reads) == 3 else 0), None, None, None]

    shown, builds = _eye_rotation_run(sim, sim_bot, menu_map, monkeypatch, tmp_path, memory)
    default = menu_map["features"]["eyes"]["sliders"]["rotation"]["default"]
    assert shown == {f"eyes_r{r}": default + r for r in range(-3, 4)}
    assert builds > 3


def test_capture_takes_the_eye_builders_pictures(sim, sim_bot, menu_map, palettes, monkeypatch, tmp_path):
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)
    d = tmp_path / "catalogue_var" / "eye_stack"
    d.mkdir(parents=True)
    # everything there but one of each kind: a big detail, a highlight, an eye without its lash, an eye in red
    want = {"eyelids_2", "eye_highlights_3", "plain_61", "red_13"}
    for p in C.jobs(menu_map)["stack"]:
        if p.stem not in want:
            p.write_bytes(b"x")
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("stack",)) == 4
    assert all((d / f"{w}.png").stat().st_size > 1 for w in want) and C.to_do(menu_map)["stack"] == 0


@pytest.mark.parametrize("red_seen", [True, False])
def test_red_eyes_keep_the_colour_from_the_last_one(sim, sim_bot, menu_map, monkeypatch, tmp_path, red_seen):
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)
    monkeypatch.setattr(C, "_red", lambda img: red_seen)
    builds, real = [], C.AppConsole.build
    monkeypatch.setattr(C.AppConsole, "build", lambda self, f: builds.append(f) or real(self, f))
    d = tmp_path / "catalogue_var" / "eye_stack"
    d.mkdir(parents=True)
    for p in C.jobs(menu_map)["stack"]:
        if p.stem not in ("red_13", "red_14"):
            p.write_bytes(b"x")
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("stack",)) == 2
    eyes = [b["eyes"] for b in builds[:-1]]  # the last puts eye 0 back
    if red_seen:  # the second red eye is only a change of shape (each shape Reset as it's chosen)
        assert eyes == [{"option": 13, "colour": C.RED, **C.EYES_RESET}, {"option": 14, **C.EYES_RESET}]
    else:  # no red to be seen: the colour is set after all
        assert eyes == [{"option": 13, "colour": C.RED, **C.EYES_RESET}, {"option": 14, **C.EYES_RESET},
                        {"option": 14, "colour": C.RED}]
    assert all((d / f"red_{e}.png").stat().st_size > 1 for e in (13, 14))


def _saved_with(monkeypatch, what):
    """Record what(path) for every picture saved: the simulated creator's state at that moment."""
    from PIL import Image

    seen, real = {}, Image.Image.save

    def save(im, fp, *a, **kw):
        if isinstance(fp, (str, pathlib.Path)):  # not the simulator's own screens
            f = pathlib.Path(fp)
            seen[f"{f.parent.name}/{f.name}"] = what(f)
        return real(im, fp, *a, **kw)

    monkeypatch.setattr(Image.Image, "save", save)
    return seen


def test_backs_and_tied_backs_are_pictured_on_the_fringe_they_were_measured_on(sim, sim_bot, menu_map, monkeypatch,
                                                                               tmp_path):
    """A back is drawn with the last fringe chosen. Taken straight after the fringes, every back had the last fringe's
    hair in it (3 December), and the copier reads a back as its picture less the bald head."""
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)
    jobs = C.jobs(menu_map)
    left = {"082.jpg", "000.jpg", "001.jpg", "060_t0.jpg", "054_t1.jpg"}
    for p in jobs["front"] + jobs["ties"]:
        if not (p.name in left and p.parent.name in ("hair_fringe", "hair_back", "hair_back_tie")):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
    seen = _saved_with(monkeypatch, lambda p: (p.parent.name, sim.selection_of("hair_fringe").selection))
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("front", "ties")) == 8  # fringes 0, 1, 82; backs 0, 1, 82; two ties
    assert sorted(set(seen.values())) == [("hair_back", C.BACKS_FRINGE), ("hair_back_tie", C.TIES_FRINGE),
                                          ("hair_fringe", 0), ("hair_fringe", 1), ("hair_fringe", 82)]


def test_the_eye_builders_pictures_have_the_eyes_at_their_default_sliders(sim, sim_bot, menu_map, monkeypatch,
                                                                            tmp_path):
    """The sliders carry over from one eye shape to the next, and a shape keeps some of its own: the rotation steps
    before this set left the eyes turned (3 December), so each shape is put back to default as it's chosen."""
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)
    eyes = sim.selection_of("eyes")
    default = dict(eyes.values)
    eyes.values["rotation"] += 2
    eyes.values["size"] += 3
    d = tmp_path / "catalogue_var" / "eye_stack"
    d.mkdir(parents=True)
    want = {"none", "plain_61", "red_13"}
    for p in C.jobs(menu_map)["stack"]:
        if p.stem not in want:
            p.write_bytes(b"x")
    builds, real = [], C.AppConsole.build
    monkeypatch.setattr(C.AppConsole, "build", lambda self, f: builds.append(f) or real(self, f))
    seen = _saved_with(monkeypatch, lambda p: dict(eyes.values))
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("stack",)) == 3
    assert seen == {f"eye_stack/{w}.png": default for w in want}
    shapes = [b["eyes"] for b in builds[:-1] if "eyes" in b]  # the last puts eye 0 back
    assert [e["option"] for e in shapes] == [59, 61, 13] and all(C.EYES_RESET.items() <= e.items() for e in shapes)


def test_face_forwards_presses_again_while_the_mii_is_turned_away(sim, sim_bot):
    """On the back hair tab the Mii turns away, and a press of Face forwards while it's turning is lost: five backs
    in a row were pictured from the side (3 December)."""
    from tfb.copier.console import PREVIEW, CopyError, face_forwards, facing

    sim.facing, sim.lost_presses = False, 1
    assert not facing(sim_bot.screenshot().convert("RGB").crop(PREVIEW))
    assert facing(face_forwards(sim_bot, wait=0).crop(PREVIEW)) and sim.log.count("RSTICK") == 2
    sim.facing, sim.lost_presses = False, 99
    with pytest.raises(CopyError):
        face_forwards(sim_bot, wait=0)
    assert sim.log.count("RSTICK") == 2 + 4


def test_the_copiers_front_view_is_pressed_again_but_never_stops_a_copy(sim, sim_bot, menu_map, palettes, tmp_path):
    from tfb.copier.console import facing

    con = AppConsole(sim_bot, tmp_path / "runs", menu_map, palettes)
    sim.facing, sim.lost_presses = False, 1
    assert facing(con.front()) and sim.log.count("RSTICK") == 2 and con.check_facing
    # a Mii the check can't read (pale hair hiding the shirt, say): one more press, then no more checks
    sim.facing, sim.lost_presses = False, 99
    assert not facing(con.front()) and sim.log.count("RSTICK") == 4 and not con.check_facing
    con.front()
    assert sim.log.count("RSTICK") == 5


def test_the_backs_are_pictured_facing_forwards(sim, sim_bot, menu_map, monkeypatch, tmp_path):
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)
    for p in C.jobs(menu_map)["front"]:
        if not (p.parent.name == "hair_back" and p.name in ("000.jpg", "001.jpg")):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
    real = C.FrontCataloguer.choose

    def choose(self, feature, index):  # the Mii turns away on the back hair tab
        real(self, feature, index)
        if feature == "hair_back":
            sim.facing, sim.lost_presses = False, 1

    monkeypatch.setattr(C.FrontCataloguer, "choose", choose)
    seen = _saved_with(monkeypatch, lambda p: sim.facing)
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("front",)) == 2
    assert seen == {"hair_back/000.jpg": True, "hair_back/001.jpg": True}


def test_capture_takes_the_mouths_lips(sim, sim_bot, menu_map, palettes, monkeypatch, tmp_path):
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("lips",), limit=2) == 2
    assert sorted(p.name for p in (tmp_path / "catalogue_var" / "mouth_lip").iterdir()) == ["01.png", "02.png"]


def test_capture_takes_the_blush_in_black(sim, sim_bot, menu_map, palettes, monkeypatch, tmp_path):
    from tfb.copier import capture as C

    monkeypatch.setattr(cfg, "CALIBRATION", tmp_path)
    monkeypatch.setattr(C.AppConsole, "start", lambda self: None)
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("cheeks",)) == 8
    assert sorted(p.name for p in (tmp_path / "catalogue_var" / "cheeks_black").iterdir()) == [f"{o}.png" for o in range(8)]
    assert C.capture(sim_bot, menu_map, out=lambda s: None, sets=("cheeks",)) == 0


def test_a_copy_shows_its_steps_not_its_scores():
    from tfb.cli import _copy_step

    assert _copy_step("placed by landmarks, error None") == "Lining up the picture..."
    assert _copy_step("  eye_bags 1: 36.6  whole 128.9  (kept 33.5, whole 129.2)") == "Trying the extras (blush, lines, make-up)..."
    assert _copy_step("  eyes 31 {'sliders': {'size': 0}}: 81.3") == "Trying eyes..."
    assert _copy_step("  mouth shortlist: ranker [2, 25] + fit [3] -> [2, 25, 3]") == "Choosing which parts to try..."
    assert _copy_step("   eyes: 581456 13 {'eyes': {'option': 13}}").startswith("Working out the eyes")
    assert _copy_step("  eye stack 13: drawn offline 580967, on the console 796598") == "Trying eyes..."
    assert _copy_step("score on the tightened placement: 98.3") is None
    assert _copy_step("  the eyes are painted: the face is left bare for the paint").startswith("No eyes in the game")
    assert "crop the picture" in _copy_step("landmarks out of range (0.22): started where a face usually sits, (1.15, -90.72, -175.6), error None")


def test_hair_is_told_by_its_lines(monkeypatch):
    """Two fringes with the same outline: the picture's is the one whose lines it shows, in another colour, moved a
    little, with the forehead painted in the hair's colour."""
    import cv2
    import numpy as np
    from tfb.copier import hair as H, hairlines as L

    def head(lines, hair=(64, 32, 16), filled=False):
        a = np.full((560, 448, 3), (255, 241, 202), np.uint8)
        cv2.ellipse(a, (214, 320), (115, 140), 0, 0, 360, (255, 214, 180), -1)
        if lines is not None:
            cv2.ellipse(a, (214, 320), (115, 140), 0, 190, 350, hair, -1)
            if filled:
                cv2.rectangle(a, (120, 296), (308, 350), hair, -1)
            for p, q in lines:
                cv2.line(a, p, q, (0, 0, 0), 4)
        return a
    ones = [((150, 210), (180, 290)), ((250, 200), (290, 285))]
    others = [((214, 190), (214, 290)), ((140, 285), (200, 230))]
    ids = [(1, False), (2, False)]
    monkeypatch.setattr(H, "_bald", lambda: head(None).astype(np.int16))
    monkeypatch.setattr(H, "library", lambda: (([], None), (ids, None), ([], None)))
    monkeypatch.setattr(H, "_cat_img", lambda folder, n, fl: head(ones if n == 1 else others))
    L.library.cache_clear()
    try:
        for n, lines in ((1, ones), (2, others)):
            pic = head(lines, hair=(30, 120, 130), filled=True)
            pic = cv2.warpAffine(pic, np.array([[1.0, 0, 3], [0, 1.0, -4]]), (448, 560), borderMode=cv2.BORDER_REPLICATE)
            out, sure, every = L.ranked(pic, np.ones(pic.shape[:2], bool), np.array([255, 241, 202.0]), dxs=(-5, 0, 5))
            assert out[0][0] == ("pair", n, False) and sure
            assert every[("pair", n, False)] == out[0][1]
    finally:
        L.library.cache_clear()


def test_hair_strands_over_the_eyes_are_not_make_up(monkeypatch):
    """Painted strands joined to the hair (45779) mustn't be read as make-up; a separate dark mark can be."""
    import numpy as np
    from tfb.copier import extras as E

    frame = np.full((120, 120, 3), 230, np.uint8)
    valid = np.ones((120, 120), bool)
    hair = np.zeros((120, 120), bool)
    hair[:30] = True
    frame[:30] = (10, 40, 50)
    frame[30:70, 20:26] = (10, 40, 50)        # a strand hanging from the hair over an eye
    frame[60:66, 80:100] = (12, 42, 52)       # a mark of the same colour, apart from the hair
    render = np.full((120, 120, 3), 230, np.uint8)
    render[:30] = (10, 40, 50)
    ink_strand = np.zeros((120, 120), bool); ink_strand[40:70, 10:40] = True
    ink_mark = np.zeros((120, 120), bool); ink_mark[55:72, 75:105] = True
    monkeypatch.setattr(E, "library", lambda part: {1: ink_strand, 2: ink_mark})
    st = E.strands(frame, valid, hair)
    assert E.hair_share(frame, valid, render, "makeup", 1, st) >= 0.5  # the cut-off
    assert E.hair_share(frame, valid, render, "makeup", 2, st) == 0.0


def test_painted_hair_keeps_the_back_with_a_bare_hairline():
    from tfb.copier import hairpick as HP
    assert HP.bare(("pair", 62, 8)) == ("pair", 1, 8)
    assert HP.bare(("pair", 63, 27, ("flip", True, True))) == ("pair", 1, 27, ("flip", False, True))
    assert HP.bare(("pair", 39, 93, ("flip", True, True), ("tie", 1))) == ("pair", 1, 93, ("flip", False, True), ("tie", 1))
    assert HP.bare(("set", 46)) is None


def test_painted_hair_picked_as_a_set_gets_a_bare_hairline_and_an_untied_back(monkeypatch):
    from tfb.copier import hairpick as HP
    monkeypatch.setattr(HP, "paintable", lambda *a: [("set", 222), ("pair", 39, 93, ("flip", True, False), ("tie", 1)),
                                                   ("pair", 24, 35, ("flip", True, True))])
    monkeypatch.setattr(HP, "backs", lambda *a, **k: 1 / 0)
    assert HP.bare_for_set(None, None, None) == ("pair", 1, 35, ("flip", False, True))  # the first untied pair's back
    monkeypatch.setattr(HP, "paintable", lambda *a: [("set", 222), ("set", 11, "flip")])
    monkeypatch.setattr(HP, "backs", lambda *a, **k: [("pair", 1, 105, ("flip", False, True), ("tie", 2)),
                                                      ("pair", 1, 31, ("flip", False, False)), ("pair", 1, 8)])
    assert HP.bare_for_set(None, None, None) == ("pair", 1, 31)  # no pair: the best untied back


def test_a_face_in_no_palette_colour_gets_the_nearest_skin():
    """99398's green alien face matched no skin colour, so its few edge pixels voted white."""
    import numpy as np
    from tfb.copier import hair as H

    frame = np.full((560, 448, 3), (250, 240, 210), np.uint8)
    frame[300:480, 120:310] = (161, 230, 168)   # light green, near no palette colour within the vote's reach
    frame[330:334, 150:280] = (255, 255, 255)   # a highlight
    valid = np.ones((560, 448), bool)
    got = H.colours(frame, valid, np.array([250, 240, 210], float))["skin"]
    assert got == 5  # the light green, not white 0


def test_placement_refinement_keeps_its_scale_bounds():
    """Lining the picture up against our build stays in the scales allowed (2026-11-26: with no landmarks, refinements
    zoomed 78188 in twice over), and the finer step still runs (a misplaced bounds check once crashed it)."""
    import numpy as np
    from tfb.copier import face as F

    rng = np.random.default_rng(0)
    pic = rng.integers(0, 255, (500, 449, 3), dtype=np.uint8)
    ren = rng.integers(0, 255, (560, 448, 3), dtype=np.uint8)
    s, _, _ = F.refine_place(pic, ren, (1.15, -30, -170), span=0.3, shift=16, bounds=(1.0, 1.3))
    assert 1.0 <= s <= 1.3
    (s2, _, _), _ = F.finer_place(pic, ren, (1.15, -30, -170), None)
    assert 1.1 < s2 < 1.2
