"""Paint shapes cut by the canvas edge are left out, but not the features inside them (2026-12-01)."""
import numpy as np

from tfb.copier.paintregion import drop_cut_shapes


def canvas():
    c = np.zeros((256, 256, 4), np.uint8)
    # a hair lock in shades of yellow running off the left side, cut square there
    for x in range(0, 90):
        c[40:200, x] = (230 - x // 3, 210 - x // 3, 90, 255)
    # a thick black outline joining it to a red cheek well inside the canvas
    c[118:126, 90:156] = (0, 0, 0, 255)
    yy, xx = np.mgrid[0:256, 0:256]
    disc = (yy - 122) ** 2 + (xx - 170) ** 2 < 20 ** 2
    c[disc] = (230, 60, 60, 255)
    return c, disc


def test_the_cut_shape_goes_and_the_feature_inside_stays(monkeypatch):
    c, disc = canvas()
    monkeypatch.setenv("PC_CUT_INTERIOR", "1")
    out, dropped = drop_cut_shapes(c)
    assert out[100:150, 0:80, 3].max() == 0  # the lock cut by the edge
    assert (out[disc, 3] > 0).mean() > 0.9  # the cheek
    assert dropped > 0


def test_without_the_rule_the_whole_joined_shape_goes(monkeypatch):
    c, disc = canvas()
    monkeypatch.setenv("PC_CUT_INTERIOR", "0")
    out, _ = drop_cut_shapes(c)
    assert (out[disc, 3] > 0).mean() < 0.1


def joined(piece):
    """The cut lock joined by a black outline to `piece` (a mask) drawn in red."""
    c, _ = canvas()
    c[118:126, 90:200] = (0, 0, 0, 255)
    c[piece] = (230, 60, 60, 255)
    return c


def test_a_feature_whose_tip_enters_the_side_band_comes_back(monkeypatch):
    # an eye near the right side whose liner tip runs within 20 px of the edge (106268's right eye, 2026-12-01)
    monkeypatch.setenv("PC_CUT_INTERIOR", "1")
    yy, xx = np.mgrid[0:256, 0:256]
    eye = ((yy - 122) ** 2 + (xx - 205) ** 2 < 16 ** 2) | ((abs(yy - 122) < 3) & (xx >= 205) & (xx <= 242))
    out, _ = drop_cut_shapes(joined(eye))
    assert (out[eye, 3] > 0).mean() > 0.9


def test_a_tall_strip_in_the_side_band_stays_out(monkeypatch):
    # a strip of hair along the side, 10 px from the edge, would be cut square there (103559, 97266)
    monkeypatch.setenv("PC_CUT_INTERIOR", "1")
    strip = np.zeros((256, 256), bool)
    strip[60:180, 200:246] = True
    out, _ = drop_cut_shapes(joined(strip))
    assert (out[strip, 3] > 0).mean() < 0.1
