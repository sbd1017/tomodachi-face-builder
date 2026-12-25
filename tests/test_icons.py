"""Reading a Features screen, with drawn shapes standing in for the game's icons."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from tfb import icons as I

CREAM = (255, 243, 208)


def tile(draw_fn) -> Image.Image:
    im = Image.new("RGB", (96, 96), CREAM)
    draw_fn(ImageDraw.Draw(im))
    return im


SHAPES = {
    0: lambda d: d.ellipse((20, 20, 76, 76), outline=(0, 0, 0), width=6),
    1: lambda d: d.rectangle((20, 30, 76, 60), fill=(0, 0, 0)),
    2: lambda d: d.polygon([(48, 15), (80, 80), (16, 80)], fill=(0, 0, 0)),
    3: lambda d: (d.line((15, 20, 80, 75), fill=(0, 0, 0), width=8), d.line((15, 75, 80, 20), fill=(0, 0, 0), width=8)),
}


def make_refs(root: Path) -> None:
    for feature in ("face_shape", "mouth"):
        (root / feature).mkdir(parents=True)
        for opt, fn in SHAPES.items():
            tile(fn).save(root / feature / f"{opt:03d}.png")


def screen(face: int, mouth: int, pad: int = 0) -> Image.Image:
    """A 1280x720 screen: saturated yellow around the pale panel, icons at their slots."""
    im = Image.new("RGB", (1280, 720), (255, 194, 0))
    ImageDraw.Draw(im).rectangle((452, 76, 1257, 693), fill=CREAM)
    for name, opt in (("face", face), ("mouth", mouth)):
        u, v = I.SLOTS[name]
        x, y = 452 + int(u * I.PW), 76 + int(v * I.PH)
        im.paste(tile(SHAPES[opt]).resize((96, 96)), (x - 48, y - 48))
    return im


def test_reads_the_right_option(tmp_path):
    make_refs(tmp_path)
    r = I.Reader(tmp_path).read(screen(2, 3))
    assert r["face_shape"][0] == 2 and r["face_shape"][1] > 0.9
    assert r["mouth"][0] == 3


def test_a_crop_to_the_panel_reads_the_same(tmp_path):
    make_refs(tmp_path)
    r = I.Reader(tmp_path).read(screen(1, 0).crop((440, 60, 1270, 705)))
    assert r["face_shape"][0] == 1 and r["mouth"][0] == 0


def test_not_a_features_screen(tmp_path):
    make_refs(tmp_path)
    assert I.Reader(tmp_path).read(Image.fromarray(np.zeros((720, 1280, 3), dtype=np.uint8))) is None


def test_icon_crop_drops_the_cursor_at_the_edge():
    a = np.full((88, 88, 3), CREAM, dtype=np.uint8)
    a[30:60, 30:60] = 0
    a[80:88, 0:6] = 20  # a bit of the hand cursor in the corner
    t = I._crop_ink(a)
    assert t.shape[0] < 40 and t.shape[1] < 40


def _dashed(h=800, w=1400, scale=1.1, left=480, top=70):
    a = np.full((h, w, 3), (255, 243, 208), dtype=np.uint8)
    for y in I.LINE_Y:
        row = int(top + y * scale)
        for x in range(int(left + I.LINE_X[0] * scale), int(left + I.LINE_X[1] * scale), 22):
            a[row:row + 3, x:x + 12] = (245, 200, 120)
    return a


def test_panel_found_from_its_dashed_lines_beside_a_picture():
    m = I._align(_dashed())
    assert m is not None
    y = m[1, 1] * (70 + 218 * 1.1) + m[1, 2]
    x = m[0, 0] * (480 + 400 * 1.1) + m[0, 2]
    assert abs(y - 218) < 4 and abs(x - 400) < 6


def test_a_panel_cut_off_by_a_crop_is_placed_by_its_column_gap():
    # Two columns of dashes, as on the panel, then a crop that cuts off its left part: the lines' left ends are
    # the picture's edge, not the panel's.
    scale, left, top = 0.9, 300, 60
    a = np.full((700, 1400, 3), (255, 243, 208), dtype=np.uint8)
    for y in I.LINE_Y:
        row = int(top + y * scale)
        for x0, x1 in ((I.LINE_X[0], I.GAP_X - 25), (I.GAP_X + 25, I.LINE_X[1])):
            for x in range(int(left + x0 * scale), int(left + x1 * scale) - 10, 20):
                a[row:row + 3, x:x + 10] = (245, 200, 120)
    cut = 450
    m = I._align(a[:, cut:])
    assert m is not None
    x = m[0, 0] * (left + 600 * scale - cut) + m[0, 2]
    assert abs(x - 600) < 8


def test_no_lines_no_alignment():
    assert I._align(np.full((720, 1280, 3), (255, 243, 208), dtype=np.uint8)) is None


def test_none_word_is_told_from_black_parts_by_colour(tmp_path):
    make_refs(tmp_path)
    r = I.Reader(tmp_path)
    slot = np.full((120, 180, 3), (255, 243, 208), dtype=np.uint8)
    word = slot.copy()
    word[50:70, 40:120] = (22, 38, 70)  # navy, in any language
    part = slot.copy()
    part[50:70, 40:120] = (5, 5, 5)
    assert r.says_none(word) and not r.says_none(part) and not r.says_none(slot)


def test_panel_icons_are_averaged_with_the_grid_icons(tmp_path):
    # Grid icons alone can't tell 0 from 1 here (both the same shape); the panel's own picture of 1 can.
    for opt in (0, 1):
        (tmp_path / "face_shape").mkdir(parents=True, exist_ok=True)
        tile(SHAPES[0]).save(tmp_path / "face_shape" / f"{opt:03d}.png")
    (tmp_path / "panel" / "face_shape").mkdir(parents=True)
    tile(SHAPES[2]).save(tmp_path / "panel" / "face_shape" / "000.png")
    tile(SHAPES[0]).save(tmp_path / "panel" / "face_shape" / "001.png")
    r = I.Reader(tmp_path)
    assert "panel" not in r.refs and set(r.panel) == {"face_shape"}
    region = np.asarray(tile(SHAPES[0]))
    best = r.best(region, "face_shape")
    assert best[0][1] == 1 and best[0][0] > best[1][0]


def test_panel_icon_crops_one_part(tmp_path):
    a = np.asarray(screen(2, 3))
    p = I.normalised_panel(a)
    icon = I.panel_icon(p, "face")
    assert icon.shape == (96, 96, 3)
    assert (np.abs(icon.astype(int) - CREAM).sum(axis=2) > 70).sum() > 500  # the triangle is in it


def test_a_coloured_iris_is_read_as_ink():
    """The panel draws the iris in the eye colour; the reference icons have black ones."""
    import numpy as np

    from tfb import icons as I

    region = np.full((10, 10, 3), I.CREAM, np.uint8)
    region[3:7, 3:7] = (80, 170, 240)  # a blue iris
    region[4:6, 4:6] = 0  # its pupil
    out = I.iris_to_ink(region, np.array([80.0, 170, 240]))
    assert (out[3:7, 3:7] == 0).all() and (out[0, 0] == I.CREAM).all()
    assert (I.iris_to_ink(region, np.array([0.0, 0, 0])) == region).all()  # black eyes: left alone


def test_a_bald_head_drawn_in_grey_beats_one_with_a_strand():
    # Bald (hair option 0) is a grey outline with no dark ink at all. The slot has nothing for an icon to explain,
    # so the plain outline must not lose to the same outline with one black strand.
    import cv2

    def head(strand: bool) -> np.ndarray:
        t = np.full((96, 96, 3), I.CREAM, dtype=np.uint8)
        cv2.ellipse(t, (48, 52), (24, 30), 0, 0, 360, (200, 200, 200), 3)
        if strand:
            t[18:21, 47:50] = (20, 20, 20)
        return t

    slot = np.full((124, 180, 3), I.CREAM, dtype=np.uint8)
    slot[14:110, 42:138] = head(False)
    r = I.Reader.__new__(I.Reader)
    r.refs, r.panel = {"hair": {0: head(False), 222: head(True)}}, {}
    assert r.best(slot, "hair")[0][1] == 0


def test_a_summary_screen_is_not_a_features_panel():
    # Dashed lines in the right places, but white cards over most of it: some uploaders post the summary.
    a = _dashed()
    a[100:700, 520:1300] = (255, 255, 255)
    for y in I.LINE_Y:
        row = int(70 + y * 1.1)
        for x in range(int(480 + I.LINE_X[0] * 1.1), int(480 + I.LINE_X[1] * 1.1), 22):
            a[row:row + 3, x:x + 12] = (245, 200, 120)
    assert I.normalised_panel(a) is not None
    r = I.Reader.__new__(I.Reader)
    r.refs, r.panel = {}, {}
    assert r.read(Image.fromarray(a)) is None


def test_picturing_carries_on_from_the_parts_it_finished(menu_map, palettes, tmp_path, monkeypatch):
    """Picture the parts takes about 45 minutes: run again after a stop, it skips the parts already pictured in full."""
    import copy

    from conftest import scrambled_sim
    from mock_sysbot import MockSysBot
    from tfb import icons as I
    from tfb.sysbot import SysBot

    mm = copy.deepcopy(menu_map)
    mm["features"] = {k: v for k, v in mm["features"].items() if k in ("eyes", "nose", "ears")}
    monkeypatch.setattr(I.time, "sleep", lambda s: None)
    with MockSysBot(sim=scrambled_sim(menu_map, palettes)) as m:
        bot = SysBot(m.host, m.port, input_delay=0, timeout=3, speed=1000)
        bot.connect()
        lines: list[str] = []
        first = I.capture(bot, mm, root=tmp_path, out=lines.append)
        n = {f: int(mm["features"][f]["options"]["count"]) for f in ("eyes", "nose", "ears")}
        assert first == sum(n.values()) and all((tmp_path / f / I.DONE).exists() for f in n)
        (tmp_path / "nose" / I.DONE).unlink()  # as if it stopped during the nose
        (tmp_path / "nose" / "031.png").unlink()
        lines.clear()
        assert I.capture(bot, mm, root=tmp_path, out=lines.append) == n["nose"]
        assert "eyes: done already" in lines and "ears: done already" in lines
        assert not list((tmp_path / "run").rglob("*.png"))  # logs only, no screenshots
        bot.close()


def test_the_panel_step_is_skipped_when_it_was_pictured_before(menu_map, tmp_path):
    from tfb import icons as I

    class Untouched:
        def __getattr__(self, name):
            raise AssertionError(f"pressed or looked: {name}")

    n = int(menu_map["features"]["face_shape"]["options"]["count"])
    d = tmp_path / I.PANEL_DIR / "face_shape"
    d.mkdir(parents=True)
    for k in range(n):
        (d / f"{k:03d}.png").write_bytes(b"x")
    lines: list[str] = []
    assert I.capture_panel(Untouched(), menu_map, root=tmp_path, out=lines.append) == 0
    assert lines == ["The Features panel: done already"]


def test_ready_only_when_every_part_is_pictured(menu_map, tmp_path):
    """A run that stopped part-way isn't 'pictured': the window offers Picture the parts again, which carries on."""
    from tfb import icons as I

    parts = I.grid_parts(menu_map)
    for f, n in parts.items():
        (tmp_path / f).mkdir(parents=True)
        for o in range(n):
            (tmp_path / f / f"{o:03d}.png").write_bytes(b"x")
    assert not I.ready(menu_map, tmp_path)  # the Features panel's face shapes still to do
    d = tmp_path / I.PANEL_DIR / "face_shape"
    d.mkdir(parents=True)
    for k in range(parts["face_shape"]):
        (d / f"{k:03d}.png").write_bytes(b"x")
    assert I.ready(menu_map, tmp_path)
    (tmp_path / "eyes" / "075.png").unlink()  # stopped in the eyes
    assert not I.ready(menu_map, tmp_path)
    (tmp_path / "eyes" / I.DONE).touch()  # unless the run marked the part finished
    assert I.ready(menu_map, tmp_path)


def test_paint_ink_tells_a_painted_slot_from_the_word_none():
    panel = np.full((I.PH, I.PW, 3), I.CREAM, np.uint8)
    x, y = int(I.PAINT_SLOT[0] * I.PW), int(I.PAINT_SLOT[1] * I.PH)
    assert I.paint_ink(panel) < 0.01
    word = panel.copy()
    word[y - 7:y + 7, x - 40:x + 40] = (40, 50, 90)  # about the size of None in navy
    assert I.paint_ink(word) < 0.09
    painted = panel.copy()
    painted[y - 40:y + 40, x - 35:x + 35] = (120, 70, 40)  # a painted fringe's thumbnail
    assert I.paint_ink(painted) > 0.09


def test_shows_paint_says_nothing_about_a_picture_that_isnt_a_features_panel():
    assert I.shows_paint(Image.new("RGB", (1280, 720), (255, 255, 255))) is None
