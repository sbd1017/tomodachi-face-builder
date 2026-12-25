"""Photographing every option, against the simulated creator."""

from pathlib import Path

import pytest
from PIL import Image

from conftest import scrambled_sim
from mock_sysbot import MockSysBot
from tfb import catalogue as C
from tfb.sysbot import SysBot


@pytest.fixture
def rig(menu_map, palettes, tmp_path):
    sim = scrambled_sim(menu_map, palettes)
    with MockSysBot(sim=sim) as m:
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3, speed=1000)
        bot.connect()
        lines = []
        yield C.Cataloguer(bot, menu_map, root=tmp_path / "cat", out=lines.append, settle=0), sim, m, tmp_path / "cat"
        bot.close()


def test_photographs_every_option_and_puts_the_part_back(rig):
    cat, sim, mock, root = rig
    assert cat.run(["mouth"]) == 53
    assert sorted(int(p.stem) for p in (root / "mouth").glob("*.jpg")) == list(range(53))
    assert sim.selection_of("mouth").selection == 0
    for part in C.BLANK:
        assert sim.selection_of(part).selection == 0


def test_each_seek_starts_from_the_last_photograph(rig, monkeypatch):
    """The screen photographed for one option shows the grid cursor where the next seek starts: no new look."""
    from tfb.runner import Runner

    cat, sim, _, root = rig
    looks, shown = [], {}
    real_look, real_save = Runner._look, Image.Image.save
    monkeypatch.setattr(Runner, "_look", lambda self, label: looks.append(label) or real_look(self, label))

    def save(im, fp, *a, **kw):
        # by the folder's name (on Windows the path has backslashes); screenshots are saved to memory, not a path
        p = Path(fp) if isinstance(fp, (str, Path)) else None
        if p is not None and p.parent.name == "nose":
            shown[int(p.stem)] = sim.selection_of("nose").selection
        return real_save(im, fp, *a, **kw)

    monkeypatch.setattr(Image.Image, "save", save)
    assert cat.run(["nose"]) == 32
    assert shown == {i: i for i in range(32)}  # every picture shows its own option
    assert looks.count("nose-seek") == 2  # clearing the face, then the first option: none after a photograph


def test_never_finishes_or_gives_up(rig):
    cat, _, mock, _ = rig
    cat.run(["nose"])
    assert not [c for c in mock.inputs() if "PLUS" in c or "MINUS" in c]


def test_carries_on_from_the_pictures_it_has(rig):
    cat, _, _, root = rig
    (root / "ears").mkdir(parents=True)
    for i in range(3):
        (root / "ears" / f"{i:03d}.jpg").write_bytes(b"x")
    assert cat.run(["ears"]) == 2


def test_a_grid_shorter_than_the_map_is_reported(rig, menu_map):
    cat, sim, _, root = rig
    menu_map["features"]["ears"]["options"]["count"] = 7  # the screen really has 5, in a 2-row grid
    assert cat.run(["ears"]) == 5
    assert cat.short == {"ears": 5}
    assert sim.selection_of("ears").selection == 0


def test_a_short_row_in_the_middle_of_the_grid(rig):
    cat, sim, _, root = rig
    assert cat.run(["glasses"]) == 58
    assert len(list((root / "glasses").glob("*.jpg"))) == 58


def test_eye_tabs_get_eyes_to_show_on(rig):
    cat, sim, _, _ = rig
    seen = []
    photograph = cat.photograph
    cat.photograph = lambda f, i: (seen.append(sim.selection_of("eyes").selection), photograph(f, i))
    cat.run(["eyelids"])
    assert seen and set(seen) == {C.PLAIN_EYES}
    assert sim.selection_of("eyes").selection == 0


def test_refuses_without_the_creator(rig):
    cat, sim, _, _ = rig
    cat.check_creator()  # fine on the creator
    cat.bot.screenshot = lambda: Image.new("RGB", (1280, 720), (10, 10, 10))
    with pytest.raises(C.CatalogueError, match="creator"):
        cat.check_creator()


def test_contact_sheets_number_the_options(rig, tmp_path):
    cat, _, _, root = rig
    cat.run(["ears"])
    pages = C.contact_sheets(root, ["ears", "mole"], per_page=3, cols=3)
    assert [p.name for p in pages] == ["ears-01.png", "ears-02.png"]
    assert all(p.exists() for p in pages)


def test_every_part_with_options_is_covered(menu_map):
    parts = C.catalogue_features(menu_map)
    assert "hair" in parts and "cheeks" in parts and "skin" not in parts and "face_paint" not in parts
    assert sum(menu_map["features"][p]["options"]["count"] for p in parts) == 831


def test_labels_cover_every_option_and_can_be_searched(menu_map):
    from tfb import config as cfg

    labels = cfg.load_yaml(cfg.CONFIG / "part_labels.yaml")
    for part in C.catalogue_features(menu_map):
        assert sorted(labels[part]) == list(range(menu_map["features"][part]["options"]["count"])), part
    hits = C.search_labels({1: {"label": "wide round eye", "tags": ["big"]}, 2: {"label": "narrow eye", "tags": ["big"]}}, ["ROUND", "big"])
    assert [i for i, _ in hits] == [1]
