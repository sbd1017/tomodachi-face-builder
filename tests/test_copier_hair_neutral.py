"""Silver or white hair on tinted skin counts as hair (2026-12-01)."""
import numpy as np

from tfb import portrait as P
from tfb.copier import hair as H

BG, SKIN, SILVER, BAND = (255, 193, 0), (255, 224, 198), (227, 222, 210), (20, 20, 20)


def picture():
    """99744's colours: silver hair round a pale face, a thin black headband on top, on yellow."""
    f = np.zeros((560, 448, 3), np.uint8)
    f[:] = BG
    f[110:420, 70:380] = SILVER
    f[110:125, 70:380] = BAND
    f[250:480, 130:300] = SKIN
    return f, np.ones(f.shape[:2], bool)


def test_silver_hair_on_pale_skin_is_hair(monkeypatch):
    monkeypatch.setenv("HAIR_NEUTRAL", "1")
    f, valid = picture()
    m = H.hair_colour_mask(f, valid, np.array(BG, float))
    hair = np.zeros(valid.shape, bool)
    hair[130:240, 90:360] = True
    assert m[hair].mean() > 0.9
    grid, _ = P._palette()
    assert min(P._render(grid[H.colours(f, valid, np.array(BG, float), m)["hair"]])) > 180  # light, not the band's black


def test_without_it_only_the_headband_was_hair(monkeypatch):
    monkeypatch.setenv("HAIR_NEUTRAL", "0")
    monkeypatch.setenv("HAIR_HUE", "0")
    f, valid = picture()
    m = H.hair_colour_mask(f, valid, np.array(BG, float))
    hair = np.zeros(valid.shape, bool)
    hair[130:240, 90:360] = True
    assert m[hair].mean() < 0.1


PINK = (255, 198, 190)


def pink_picture():
    """64805's colours: pink hair round a pale face, a brown headband on top, on yellow (2026-12-02)."""
    f, valid = picture()
    f[110:420, 70:380] = PINK
    f[110:125, 70:380] = (66, 33, 17)
    f[250:480, 130:300] = SKIN
    return f, valid


def test_pink_hair_on_pale_skin_is_hair(monkeypatch):
    monkeypatch.setenv("HAIR_HUE", "10")
    f, valid = pink_picture()
    m = H.hair_colour_mask(f, valid, np.array(BG, float))
    hair = np.zeros(valid.shape, bool)
    hair[130:240, 90:360] = True
    assert m[hair].mean() > 0.9
    face = np.zeros(valid.shape, bool)
    face[300:400, 160:270] = True
    assert m[face].mean() < 0.05
    grid, _ = P._palette()
    r, g, b = P._render(grid[H.colours(f, valid, np.array(BG, float), m)["hair"]])
    assert r > 180 and g > 120  # pink, not the headband's brown


def test_without_the_hue_test_pink_hair_was_lost(monkeypatch):
    monkeypatch.setenv("HAIR_HUE", "0")
    f, valid = pink_picture()
    m = H.hair_colour_mask(f, valid, np.array(BG, float))
    hair = np.zeros(valid.shape, bool)
    hair[130:240, 90:360] = True
    assert m[hair].mean() < 0.1
