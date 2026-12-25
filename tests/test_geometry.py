"""Placing parts from the numbers measured on the console."""

import pytest

from tfb.geometry import Geometry


@pytest.fixture(scope="module")
def geo():
    return Geometry()


def test_measured_combinations_land_where_they_did_on_the_console(geo):
    # Centres seen on the console, in screen px, converted at 1.372 and 1.387 screen px per canvas px.
    default = geo.box("eyes", 60)
    moved = geo.box("eyes", 60, {"size": 1, "spacing": 10, "vertical": 2})
    assert moved.cx - default.cx == pytest.approx((208.9 - 253.2) / 1.372, abs=1.5)
    assert moved.cy - default.cy == pytest.approx((440.1 - 407.9) / 1.387, abs=1.5)
    nose = geo.box("nose", 26)
    assert geo.box("nose", 26, {"size": 8, "vertical": 16}).cy - nose.cy == pytest.approx((412.3 - 457.6) / 1.387, abs=1.5)


def test_fit_puts_a_part_where_asked(geo):
    s = geo.fit("eyes", 16, 90, 110, w=30)
    b = geo.box("eyes", 16, s)
    assert abs(b.cx - 90) <= 3 and abs(b.cy - 110) <= 3 and abs(b.w - 30) <= 6


def test_fit_stays_within_the_sliders(geo):
    s = geo.fit("nose", 26, 128, -500)
    assert s["vertical"] == 18


def test_a_pair_mirrors(geo):
    b = geo.box("eyes", 16)
    m = geo.mirrored(b)
    assert m.cx - 128 == pytest.approx(128 - b.cx)
