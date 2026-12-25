"""A landmark placement is refined only so far from where the landmarks put the face (2026-12-01)."""
import cv2
import numpy as np

from tfb.copier.face import drift, refine_place


def scene():
    ren = np.zeros((560, 448, 3), np.uint8)
    ren[:] = (255, 241, 202)  # the render's cream background
    cv2.circle(ren, (214, 380), 120, (90, 60, 40), -1)
    pic = np.zeros((700, 600, 3), np.uint8)
    pic[:] = (255, 241, 202)
    cv2.circle(pic, (214 + 40, 380 + 40), 120, (90, 60, 40), -1)  # the head is 40 px right and down of the start
    return pic, ren


def test_drift_is_the_largest_gap_at_the_eyes_and_chin():
    assert drift((1.0, 0, 0), (1.0, 0, 0)) == 0
    assert drift((1.0, 30, -10), (1.0, 0, 0)) == 30
    assert abs(drift((1.0, 0, 0), (2.0, 0, 0)) - 490 / 2) < 1e-6  # the chin, in the anchor's catalogue px


def test_refinement_stays_near_the_anchor():
    pic, ren = scene()
    start = (1.0, 0.0, 0.0)
    free = refine_place(pic, ren, start)
    held = refine_place(pic, ren, start, anchor=(start, 20.0))
    assert drift(free, start) > 30
    assert drift(held, start) <= 20


def test_marked_eyes_and_chin_place_the_picture():
    """Three clicks (the eyes' middles, the chin) give the placement that puts the catalogue's own there (2026-12-09)."""
    from tfb.copier.face import MARK_REF, place_by_marks
    s, dx, dy = place_by_marks(MARK_REF)
    assert abs(s - 1) < 1e-9 and abs(dx) < 1e-6 and abs(dy) < 1e-6
    marks = [(x * 1.3 + 25, y * 1.3 - 140) for x, y in MARK_REF]
    s, dx, dy = place_by_marks(marks)
    assert abs(s - 1.3) < 1e-9 and abs(dx - 25) < 1e-6 and abs(dy + 140) < 1e-6
