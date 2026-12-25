import numpy as np

from tfb.flat import Flat
from tfb.paint import make_layer


def test_flat_art_stays_in_its_colours_and_survives_the_layer():
    f = Flat()
    f.blob([(90, 200, 30, 30), (166, 200, 30, 30)], "#d1b271", outline="#000000")
    f.ellipse(90, 120, 20, 20, "#ffffff").arc(90, 120, 20, 20, 180, 360, "#000000")
    assert set(f.colours()) == {(209, 178, 113), (0, 0, 0), (255, 255, 255)}
    layer = make_layer(f.img, max_colours=9, smooth=0)
    assert set(layer.colours) == {(209, 178, 113), (0, 0, 0), (255, 255, 255)}
    assert layer.colours[layer.grid[200][90]] == (209, 178, 113)


def test_blob_outlines_only_the_outside():
    f = Flat().blob([(100, 100, 20, 20), (120, 100, 20, 20)], "#ff0000", outline="#000000", width=2)
    a = np.array(f.img)
    assert tuple(a[100, 110][:3]) == (255, 0, 0)  # where the two overlap: no line through the middle
    assert tuple(a[100, 81][:3]) == (0, 0, 0)


def test_mirror_copies_left_to_right():
    f = Flat().rect(40, 40, 50, 50, "#00ff00").mirror()
    a = np.array(f.img)
    assert a[45, 256 - 45][3] == 255 and a[45, 128][3] == 0
