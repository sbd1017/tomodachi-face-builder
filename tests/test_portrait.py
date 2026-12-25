"""Colours from a Features screenshot: the Mii beside the panel and the panel's eye icon."""
import numpy as np
from PIL import Image, ImageDraw

from tfb import icons as I
from tfb import portrait as P
from tfb import sitemii as M

YELLOW = (255, 196, 0)
LEFT, TOP = 500, 80  # where the normalised panel's (0, 0) lands in the picture, at scale 1


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def lit(index):
    """A palette colour as the game draws it lit."""
    grid, skin = P._palette()
    return tuple(int(v) for v in P._render({**grid, **skin}[index]))


def screen(skin=None, hair=None, beard=False, eye=None):
    """A Features screen: the panel's dashed lines and, if asked, a blocky Mii to their left."""
    a = np.full((800, 1400, 3), YELLOW, dtype=np.uint8)
    a[TOP:TOP + I.PH, LEFT:LEFT + I.PW] = I.CREAM
    for y in I.LINE_Y:
        for x in range(LEFT + I.LINE_X[0], LEFT + I.LINE_X[1], 22):
            a[TOP + y:TOP + y + 3, x:x + 12] = (245, 200, 120)
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)

    def strip_box(box):  # a box in strip coordinates, drawn on the picture
        x0, y0, x1, y1 = box
        return (LEFT + P.X0 + x0, TOP + P.Y0 + y0, LEFT + P.X0 + x1, TOP + P.Y0 + y1)

    if skin is not None:
        d.rectangle(strip_box((130, 300, 310, 540)), fill=lit(skin))
        if beard:
            d.rectangle(strip_box((175, 490, 265, 540)), fill=(5, 5, 5))
    if hair is not None:
        d.rectangle(strip_box((110, 200, 330, 300)), fill=lit(hair))
        d.rectangle(strip_box((110, 300, 130, 450)), fill=lit(hair))
        d.rectangle(strip_box((310, 300, 330, 450)), fill=lit(hair))
    if eye is not None:
        x0, y0, x1, y1 = P.EYE_ICON
        box = (LEFT + x0 + 10, TOP + y0 + 15, LEFT + x1 - 10, TOP + y1 - 15)
        d.ellipse(box, fill=(255, 255, 255), outline=(0, 0, 0), width=4)
        cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        d.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=eye)
        d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(0, 0, 0))
    return im


def test_skin_and_hair_read_from_the_mii_beside_the_panel():
    got = P.colours(screen(skin=101, hair=81))
    assert got["skin"] == 101 and got["hair"] == 81


def test_black_hair_is_black_not_its_near_black_neighbour():
    assert P.colours(screen(skin=103, hair=90))["hair"] == 90


def test_a_black_beard_does_not_make_the_skin_black():
    assert P.colours(screen(skin=107, hair=91, beard=True))["skin"] == 107


def test_a_picture_cropped_to_the_panel_gives_no_skin_or_hair():
    im = screen(skin=101, hair=81).crop((LEFT - 10, TOP - 10, LEFT + I.PW + 10, TOP + I.PH + 10))
    got = P.colours(im)
    assert "skin" not in got and "hair" not in got


def test_eye_colour_from_the_panel_icon():
    assert P.colours(screen(eye=hexrgb("#56b4f1")))["eyes"] == 36


def test_an_eye_icon_with_no_colour_is_black():
    assert P.colours(screen(eye=(0, 0, 0)))["eyes"] == 90


def test_none_in_the_eye_slot_gives_no_eye_colour():
    im = screen()
    x0, y0, x1, y1 = P.EYE_ICON
    ImageDraw.Draw(im).rectangle((LEFT + x0 + 10, TOP + y0 + 25, LEFT + x1 - 10, TOP + y1 - 25), fill=(22, 38, 70))
    assert "eyes" not in P.colours(im)


def test_picture_colours_fill_in_but_the_uploaders_numbers_win():
    info = {"name": "X", "instructions": {"head": {"skinColor": 110}}}
    spec, notes = M.build_spec(info, {"hair": (5, 0.9), "eyes": (3, 0.9)}, {"skin": 101, "hair": 81, "eyes": 36})
    f = spec["features"]
    assert f["skin"]["colour"] == {"palette_index": 102}  # the uploader's: site 110 is the third preset
    assert f["hair"]["colour"] == {"palette_index": 81}
    assert f["eyes"]["colour"] == {"palette_index": 36}
    assert any("hair colour read from the picture" in n for n in notes)


def test_bald_gets_no_hair_colour_and_eyes_set_to_none_none():
    spec, _ = M.build_spec({"name": "X", "instructions": {}}, {"hair": (0, 1.0), "eyes": (0, 1.0)}, {"hair": 81, "eyes": 36})
    assert "colour" not in spec["features"]["hair"]
    assert "colour" not in spec["features"]["eyes"]
