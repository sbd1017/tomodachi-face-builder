"""tfb.vision on simulated screens (the readers were tuned on console screenshots, kept out of git)."""

import pytest

from creator_sim import CreatorSim
from tfb.vision import Vision


@pytest.fixture
def sim(menu_map, palettes):
    return CreatorSim(menu_map, palettes)


@pytest.fixture
def vision(menu_map):
    return Vision(menu_map["screen"])


def test_bar_and_hand(sim, vision):
    sim.active = 3
    sim.focus, sim.bar_cursor = "bar", 7
    img = sim.render()
    assert vision.active_category(img) == 3
    assert vision.bar_cursor(img) == 7
    sim.focus = "grid"
    assert vision.bar_cursor(sim.render()) is None


@pytest.mark.parametrize("bar,feature,tabbed", [("eyebrows", "eyebrows", False), ("hair", "hair", True)])
def test_scroll_and_cursor_at_every_row(sim, vision, bar, feature, tabbed):
    sim.active = sim.bars.index(bar)
    tab = sim.selection_of(feature)
    sim.focus = "grid"
    for row in range(tab.rows):
        sim.row, sim.col = row, row % tab.row_len(row)
        sim._follow()
        img = sim.render()
        off = vision.scroll_offset(img, tab.rows, tabbed)
        cur = vision.grid_cursor(img, tabbed)
        assert (off + cur.row, cur.col) == (row, sim.col), row


def test_cursor_on_the_selected_item(sim, vision):
    sim.active = sim.bars.index("nose")
    tab = sim.selection_of("nose")
    tab.selection = 7
    sim.focus, sim.row, sim.col = "grid", 1, 2
    cur = vision.grid_cursor(sim.render(), False)
    assert (cur.row, cur.col, cur.on_selected) == (1, 2, True)


def test_tabs(sim, vision, menu_map):
    sim.active = sim.bars.index("extras")
    xs = menu_map["features"]["mole"]["tab"]["xs"]
    for i in range(8):
        sim.tab_of["extras"] = i
        assert vision.active_tab(sim.render(), xs) == i
    sim.active = sim.bars.index("nose")
    assert vision.active_tab(sim.render(), xs) is None


def test_right_column_and_buttons(sim, vision):
    sim.active = sim.bars.index("eyes")
    sim.focus, sim.right = "right", ("palette", 0, 0)
    img = sim.render()
    assert vision.in_right_column(img, True)
    sim.focus = "grid"
    assert not vision.in_right_column(sim.render(), True)
    eyes = sim.selection_of("eyes")
    eyes.values["size"] = 0
    img = sim.render()
    assert not vision.button_enabled(img, 3, 0, 1) and vision.button_enabled(img, 3, 1, 1)
    assert vision.button_enabled(img, 0, 0, 1) and vision.button_enabled(img, 0, 1, 1)


def test_palette_button_colour(sim, vision):
    sim.active = sim.bars.index("hair")
    sim.selection_of("hair").colour_index = 91
    assert vision.palette_button_colour(sim.render()) == "#40210c"


def test_right_column_on_a_greyed_out_button(sim, vision):
    # The mole at its lowest: the top-left button is greyed out and shows only the hand's glove.
    sim.active = sim.bars.index("extras")
    sim.tab_of["extras"] = 5
    mole = sim.selection_of("mole")
    mole.values["vertical"] = 0
    sim.focus, sim.right = "right", ("button", 0, 0)
    assert vision.in_right_column(sim.render(), False)
    sim.focus = "grid"
    assert not vision.in_right_column(sim.render(), False)


def test_right_column_on_a_greyed_out_palette_button(vision):
    # Facial hair's grey stubble options grey out the palette button: only the hand's glove shows,
    # its outline sticking out right of and below the swatch.
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1280, 720), (255, 240, 200))
    d = ImageDraw.Draw(img)
    d.rectangle([1172, 173, 1248, 205], fill=(0, 0, 0))  # a black swatch alone isn't the cursor
    assert not vision.in_right_column(img, True)
    d.rectangle([1224, 188, 1266, 228], fill=(255, 255, 255), outline=(20, 30, 60), width=4)
    d.line([1224, 214, 1266, 214], fill=(20, 30, 60), width=3)
    d.line([1252, 188, 1252, 228], fill=(20, 30, 60), width=3)
    assert vision.in_right_column(img, True)
