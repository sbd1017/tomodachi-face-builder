"""The fit is skipped for copies whose face paint covers the middle of the face."""
from PIL import Image

from tfb.fit import PAINT_LIMIT, paint_cover


def _png(tmp_path, box):
    im = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    if box:
        im.paste((200, 40, 40, 255), box)
    path = tmp_path / "paint.png"
    im.save(path)
    return {"image": str(path)}


def test_no_paint_is_fittable(tmp_path):
    assert paint_cover(None) == 0.0
    assert paint_cover({"image": str(tmp_path / "missing.png")}) == 0.0
    assert paint_cover(_png(tmp_path, None)) == 0.0


def test_a_drawn_face_is_over_the_limit(tmp_path):
    # eyes and a mouth drawn across the middle of the canvas
    assert paint_cover(_png(tmp_path, (60, 90, 200, 180))) > PAINT_LIMIT


def test_blush_and_paint_off_the_face_stay_under(tmp_path):
    assert paint_cover(_png(tmp_path, (60, 150, 80, 160))) < PAINT_LIMIT   # a small cheek mark
    assert paint_cover(_png(tmp_path, (0, 0, 256, 40))) < PAINT_LIMIT      # a band across the top of the head
