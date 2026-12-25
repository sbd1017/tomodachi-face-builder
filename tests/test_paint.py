import base64
import copy
import io

import numpy as np
import pytest
from PIL import Image

from conftest import _MENU_MAP
from mock_sysbot import MockSysBot
from paint_sim import PaintSim
from tfb import paint as P
from tfb.sysbot import SysBot


@pytest.fixture
def pcfg() -> dict:
    return copy.deepcopy(_MENU_MAP["paint"])


def blob_image(size=64) -> Image.Image:
    """A red disc with a white stripe on a transparent background, plus a lone black speck."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    for y in range(size):
        for x in range(size):
            if (x - size / 2) ** 2 + (y - size / 2) ** 2 < (size / 3) ** 2:
                img.putpixel((x, y), (255, 255, 255, 255) if abs(y - size / 2) < 3 else (200, 30, 30, 255))
    img.putpixel((2, 2), (0, 0, 0, 255))
    return img


def test_layer_keeps_transparency_and_orders_colours():
    layer = P.make_layer(blob_image(), max_colours=4, size=64, smooth=0)
    assert layer.size == 64
    assert layer.grid[0][0] == P.TRANSPARENT
    assert layer.grid[32][32] != P.TRANSPARENT
    counts = layer.counts()
    assert [counts[i] for i in range(len(layer.colours))] == sorted(counts.values(), reverse=True)
    red = layer.colours[0]
    assert red[0] > 150 and red[1] < 80  # the disc's red is the commonest colour, on slot 1


def test_smoothing_removes_lone_specks():
    rough = P.make_layer(blob_image(), max_colours=4, size=64, smooth=0)
    smooth = P.make_layer(blob_image(), max_colours=4, size=64, smooth=1)
    assert rough.grid[2][2] != P.TRANSPARENT
    assert smooth.grid[2][2] == P.TRANSPARENT


def test_layer_fits_odd_shapes_and_caps_colours():
    img = Image.new("RGB", (300, 150))
    for x in range(300):
        for y in range(150):
            img.putpixel((x, y), (x % 256, y, (x * y) % 256))
    layer = P.make_layer(img, max_colours=9, size=256, smooth=0)
    assert len(layer.colours) <= 9
    assert layer.grid[10][128] == P.TRANSPARENT  # letterboxed: the top band stays unpainted
    assert layer.grid[128][128] != P.TRANSPARENT


def painted_by(strokes, size, pen=1, dead=6):
    """What the strokes paint, the way the game does it: nothing until a touch is `dead` px from where it came down,
    then one straight line from there, then straight lines between touch points."""
    out = np.full((size, size), P.TRANSPARENT)

    def line(a, b, colour):
        steps = max(abs(b[0] - a[0]), abs(b[1] - a[1]), 1)
        for i in range(steps + 1):
            x, y = round(a[0] + (b[0] - a[0]) * i / steps), round(a[1] + (b[1] - a[1]) * i / steps)
            out[y:y + pen, x:x + pen] = colour

    for colour, sts in strokes.items():
        for st in sts:
            if len(st) == 1:
                line(st[0], st[0], colour)
                continue
            last = None
            for p in st:
                if last is not None:
                    line(last, p, colour)
                    last = p
                elif max(abs(p[0] - st[0][0]), abs(p[1] - st[0][1])) >= dead:
                    line(st[0], p, colour)
                    last = p
            if last is None:
                line(st[0], st[0], colour)
    return out


def test_strokes_and_counts():
    layer = P.Layer(16, [[P.TRANSPARENT] * 16 for _ in range(16)], [(0, 0, 0), (255, 255, 255)])
    layer.grid[1] = [0] * 16  # a long row: a drag
    layer.grid[4][3] = 1  # a lone pixel: a tap
    layer.grid[6][0:3] = [1, 1, 1]  # a short row with nowhere to run on to: 3 taps
    strokes = P.plan_strokes(layer, min_drag=7)
    assert strokes[0] == [[(0, 1), (6, 1), (15, 1)]]
    assert sorted(strokes[1]) == [[(0, 6)], [(1, 6)], [(2, 6)], [(3, 4)]]
    assert P.stroke_counts(strokes) == (1, 4)


def test_one_stroke_snakes_through_a_patch():
    layer = P.Layer(32, [[P.TRANSPARENT] * 32 for _ in range(32)], [(0, 0, 0)])
    for y in range(4, 24):
        layer.grid[y][4:24] = [0] * 20
    strokes = P.plan_strokes(layer, min_drag=7)[0]
    assert len(strokes) == 1
    assert (painted_by({0: strokes}, 32) == np.array(layer.grid)).all()


def test_strokes_paint_exactly_the_picture_however_mixed_up_it_is():
    rng = np.random.default_rng(3)
    grid = rng.integers(-1, 6, (64, 64))
    grid[10:40, 10:50] = rng.integers(0, 2, (30, 40))
    layer = P.Layer(64, grid.tolist(), [(i * 40, 0, 0) for i in range(6)])
    strokes = P.plan_strokes(layer, min_drag=7)
    assert (painted_by(strokes, 64) == grid).all()
    for sts in strokes.values():  # long strokes are split below the size limit, and each one can pass the dead zone
        for st in sts:
            assert len(st) <= P.MAX_STROKE + 4
            if len(st) > 1:  # the first move is straight and clears the dead zone at once
                assert st[1][1] == st[0][1] and abs(st[1][0] - st[0][0]) >= 6


def test_snaking_is_quicker_than_a_stroke_per_row():
    img = blob_image().resize((256, 256), Image.NEAREST)
    pcfg = {"stroke": {"min_drag": 7, "max_step": 96, "poll_ms": 17, "point_ms": 44, "stroke_gap": 0.06, "tap_gap": 0.05}}
    layer = P.make_layer(img, max_colours=4, smooth=0)
    strokes = P.plan_strokes(layer, 7)
    assert sum(len(s) for s in strokes.values()) < 30
    assert (painted_by(strokes, 256) == np.array(layer.grid)).all()
    assert P.estimate_seconds(strokes, pcfg) < 120


def test_flat_artwork_keeps_its_exact_colours():
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for y in range(40, 200):
        for x in range(40, 200):
            img.putpixel((x, y), (139, 69, 19, 255) if y < 150 else (250, 240, 200, 255))
    for x in range(100, 110):
        img.putpixel((x, 120), (17, 17, 17, 255))  # a thin line must survive with smooth=0
    layer = P.make_layer(img, max_colours=9, smooth=0)
    assert set(layer.colours) == {(139, 69, 19), (250, 240, 200), (17, 17, 17)}
    assert layer.colours[layer.grid[120][105]] == (17, 17, 17)


def test_load_image_from_data_url(tmp_path):
    buf = io.BytesIO()
    blob_image(16).save(buf, "PNG")
    url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    assert P.load_image(url).size == (16, 16)
    (tmp_path / "p.png").write_bytes(buf.getvalue())
    assert P.load_image("p.png", base=tmp_path).size == (16, 16)


def run_painter(pcfg, layer, sim):
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            painter = P.Painter(bot, pcfg, out=lambda s: None, ask=lambda p: "yes")
            result = painter.paint(layer)
            applied = painter.finish()
        finally:
            bot.close()
    return result, applied


def small_layer() -> P.Layer:
    """Long and short runs in three colours, in one corner of the canvas."""
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for y in range(20, 40):
        for x in range(20, 60):
            img.putpixel((x, y), (20, 20, 20, 255) if x < 45 else (240, 200, 180, 255))
    for x in range(20, 60, 3):
        img.putpixel((x, 45), (120, 60, 30, 255))  # dotted: all taps
    for y in range(150, 170):  # a second patch far away, so the pen icon can be moved off the first
        for x in range(150, 190):
            img.putpixel((x, y), (20, 20, 20, 255) if y < 160 else (240, 200, 180, 255))
    img.putpixel((170, 175), (120, 60, 30, 255))
    return P.make_layer(img, max_colours=3, smooth=0)


def test_more_colours_than_slots_resets_slots_and_keeps_what_is_painted(pcfg):
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    colours = [(20 + 18 * i, 200 - 14 * i, 40 + 15 * i, 255) for i in range(12)]
    for i, c in enumerate(colours):
        for y in range(10 + i * 18, 26 + i * 18):
            for x in range(20, 120):
                img.putpixel((x, y), c)
    layer = P.make_layer(img, max_colours=12, smooth=0)
    assert len(layer.colours) == 12
    sim = PaintSim(pcfg)
    result, _ = run_painter(pcfg, layer, sim)
    assert result.missing == 0
    assert result.painted == 12 * 16 * 100


def test_painter_draws_the_layer_on_the_simulator(pcfg):
    layer = small_layer()
    sim = PaintSim(pcfg)
    sim.selected = 2  # start on a slot the layer needs, so selecting it again would open its editor
    result, applied = run_painter(pcfg, layer, sim)
    assert result.missing == 0
    assert applied and sim.screen == "creator"
    assert sim.pen_size == 1
    for y, row in enumerate(layer.grid):
        for x, v in enumerate(row):
            if v != P.TRANSPARENT:
                assert sim.canvas[y][x] is not None and P._dist(sim.canvas[y][x], layer.colours[v]) < 30, (x, y)


def test_painter_refills_dropped_strokes(pcfg):
    layer = small_layer()
    sim = PaintSim(pcfg, drop_rate=0.15, seed=4)
    result, _ = run_painter(pcfg, layer, sim)
    assert result.missing == 0
    painted = sum(1 for y, row in enumerate(layer.grid) for x, v in enumerate(row)
                  if v != P.TRANSPARENT and sim.canvas[y][x] is not None)
    assert painted == layer.painted()


def test_pen_setup_skips_options_already_chosen(pcfg):
    # A fresh editor already has the hard pen; tapping it again would close the menu and the size
    # tap would land on the canvas.
    sim = PaintSim(pcfg)
    assert sim.hard_pen
    result, _ = run_painter(pcfg, small_layer(), sim)
    assert result.missing == 0 and sim.pen_size == 1
    sim = PaintSim(pcfg)
    sim.pen_size = 1  # both already chosen
    result, _ = run_painter(pcfg, small_layer(), sim)
    assert result.missing == 0 and sim.pen_size == 1


def test_drawing_waits_for_the_console_to_catch_up(pcfg):
    # sys-botbase runs touch commands more slowly than they're sent; without a barrier now and then
    # the queue grows until a screenshot times out behind it and the reconnect drops the rest.
    pcfg["stroke"]["sync_every"] = 0.3
    layer = small_layer()
    with MockSysBot(sim=PaintSim(pcfg)) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            P.Painter(bot, pcfg, out=lambda s: None, ask=lambda p: "").draw_strokes(P.plan_strokes(layer)[0])
        finally:
            bot.close()
        cmds = list(mock.commands)
    touches = [i for i, c in enumerate(cmds) if c.startswith(("touch ", "touchDraw"))]
    syncs = [i for i, c in enumerate(cmds) if c.startswith("getVersion")]
    assert len(syncs) >= 2 and syncs[-1] > touches[-1]
    assert any(touches[0] < i < touches[-1] for i in syncs)


def test_resume_draws_the_rest_with_the_slots_as_set(pcfg):
    layer = small_layer()
    sim = PaintSim(pcfg)
    blank = sim.render().convert("RGB")
    run_painter(pcfg, layer, sim)  # a full run sets the slots
    sim.screen = "paint"
    for y, row in enumerate(layer.grid):  # then "interrupted": colours 2 and 3 never got drawn
        for x, v in enumerate(row):
            if v >= 1:
                sim.canvas[y][x] = None
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            result = P.Painter(bot, pcfg, out=lambda s: None, ask=lambda p: "").paint(layer, start=1, before=blank)
        finally:
            bot.close()
    assert result.missing == 0
    for y, row in enumerate(layer.grid):
        for x, v in enumerate(row):
            if v != P.TRANSPARENT:
                assert sim.canvas[y][x] is not None and P._dist(sim.canvas[y][x], layer.colours[v]) < 30, (x, y)


def test_head_mask_finds_the_head_under_the_canvas(pcfg):
    sim = PaintSim(pcfg, face=(60, 40, 200, 230))
    mask = P.head_mask(sim.render(), pcfg)
    assert mask.shape == (256, 256)
    assert mask[135, 130] and mask[45, 130] and not mask[10, 10] and not mask[135, 30]
    assert not P.head_mask(PaintSim(pcfg).render(), pcfg).any()  # just the checkerboard


def test_head_mask_ignores_frame_bleed_and_specks(pcfg):
    # On the console the JPEG bleeds the cream frame into the lower half of the canvas's last row,
    # which once made tfb paint a line right across the bottom of the canvas.
    img = PaintSim(pcfg, face=(60, 40, 200, 230)).render()
    cv = pcfg["canvas"]
    bottom = cv["y0"] + cv["scale"] * cv["size"] - 1
    for x in range(cv["x0"], cv["x0"] + cv["scale"] * cv["size"]):
        img.putpixel((x, bottom), (236, 232, 220))
    for y in range(cv["y0"] + 20, cv["y0"] + 26):  # a warm speck away from the head
        for x in range(cv["x0"] + 20, cv["x0"] + 26):
            img.putpixel((x, y), (240, 200, 180))
    mask = P.head_mask(img, pcfg)
    assert not mask[255].any() and not mask[11, 11]
    assert mask[135, 130]


def test_cover_fills_gaps_over_the_head_only():
    # A "cat" cut-out that stops at the forehead (rows 100+), over a head reaching up to row 40.
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for y in range(100, 220):
        for x in range(40, 216):
            img.putpixel((x, y), (60, 60, 60, 255) if x % 20 < 4 else (170, 160, 150, 255))
    mask = np.zeros((256, 256), bool)
    mask[40:230, 70:186] = True
    plain = P.make_layer(img, max_colours=2, smooth=0)
    covered = P.make_layer(img, max_colours=2, smooth=0, cover=mask)
    assert plain.grid[60][128] == P.TRANSPARENT
    assert covered.grid[60][128] != P.TRANSPARENT  # the gap over the head is filled...
    assert covered.grid[60][20] == P.TRANSPARENT  # ...but not the gap beside it
    # stretched up from below, so the stripes carry on
    stripe = covered.grid[150][40]
    assert covered.grid[60][80] == stripe and covered.grid[60][90] != stripe


def test_head_mask_works_for_a_grey_or_black_skin(pcfg, monkeypatch):
    for skin in ((70, 70, 70), (166, 159, 149)):
        monkeypatch.setattr("paint_sim.FACE", skin)
        mask = P.head_mask(PaintSim(pcfg, face=(60, 40, 200, 230)).render(), pcfg)
        assert mask[135, 130] and mask[45, 130] and not mask[10, 10], skin


def test_cover_keeps_the_ears_and_face_where_they_are():
    # Ears at the top corners, a forehead that stops at row 100, a head reaching up to row 40.
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for y in range(100, 230):
        for x in range(40, 216):
            img.putpixel((x, y), (170, 160, 150, 255))
    for y in range(20, 100):  # ears
        for x in range(40, 60):
            img.putpixel((x, y), (90, 80, 70, 255))
            img.putpixel((255 - x, y), (90, 80, 70, 255))
    for y in range(170, 180):  # "eyes", below the part that moves
        for x in range(100, 156):
            img.putpixel((x, y), (20, 200, 40, 255))
    mask = np.zeros((256, 256), bool)
    mask[40:235, 80:176] = True
    out = np.array(P.cover_head(img, mask))
    assert out[30, 45, 3] == 255 and out[30, 45, 0] == 90  # the ear is still there
    assert out[175, 128, 1] == 200  # the eyes haven't moved
    assert out[42, 128, 3] == 255 and out[42, 128, 0] == 170  # the forehead's own colour reaches the crown
    assert out[60, 128, 0] == 170


def test_painter_reads_the_head_before_painting(pcfg):
    sim = PaintSim(pcfg, face=(60, 40, 200, 230))
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            mask = P.Painter(bot, pcfg, out=lambda s: None, ask=lambda p: "").head_mask()
        finally:
            bot.close()
    assert mask[135, 130] and not mask[10, 10]


def test_colours_across_the_hue_bar_and_the_ends_of_it(pcfg):
    sim = PaintSim(pcfg)
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            p = P.Painter(bot, pcfg, out=lambda s: None, ask=lambda q: "")
            for want in [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 200), (209, 178, 113), (0, 0, 0), (255, 255, 255), (128, 128, 128)]:
                got = p.set_colour(1, want)
                assert P._dist(got, want) < 25, (want, got)
        finally:
            bot.close()


def test_painter_refuses_without_the_editor(pcfg):
    sim = PaintSim(pcfg)
    sim.screen = "creator"
    with pytest.raises(P.PaintError, match="paint editor"):
        run_painter(pcfg, small_layer(), sim)


def test_finish_asks_first(pcfg):
    sim = PaintSim(pcfg)
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            assert not P.Painter(bot, pcfg, out=lambda s: None, ask=lambda p: "").finish()
        finally:
            bot.close()
    assert sim.screen == "paint" and "PLUS" not in sim.log


def test_planner_paints_an_image_spec(menu_map):
    from tfb.planner import plan
    spec = {"name": "cat", "subject_type": "animal", "features": {},
            "face_paint": {"image": "paint/cat.png", "colours": 6}}
    steps = plan(spec, menu_map, only=["face_paint"])
    kinds = [s.kind for s in steps]
    assert "paint" in kinds and kinds.index("bar") < kinds.index("paint")
    paint = next(s for s in steps if s.kind == "paint")
    assert paint.target == {"image": "paint/cat.png", "colours": 6, "smooth": 1, "cover_head": True, "pen": 1}
    # Quick paint's pen reaches the painter
    spec["face_paint"]["pen"] = 3
    assert next(s for s in plan(spec, menu_map, only=["face_paint"]) if s.kind == "paint").target["pen"] == 3
    # Without an image, face paint stays a hand step.
    spec["face_paint"] = {"enabled": True, "layers": [{"kind": "stripes"}]}
    assert [s.kind for s in plan(spec, menu_map, only=["face_paint"])] == ["manual"]


def test_cut_out_keeps_the_subject_and_drops_a_plain_background():
    from tfb.item import cut_out, has_transparency
    img = Image.new("RGB", (400, 300), (250, 250, 248))
    arr = np.asarray(img).copy()
    yy, xx = np.ogrid[:300, :400]
    arr[(xx - 200) ** 2 + (yy - 150) ** 2 < 100 ** 2] = (200, 60, 40)
    out = cut_out(Image.fromarray(arr))
    assert out.size == (256, 256)
    assert has_transparency(out)
    a = np.asarray(out)
    assert a[128, 128, 3] == 255 and tuple(a[128, 128, :3]) == (200, 60, 40)
    assert a[2, 2, 3] == 0
    assert not has_transparency(Image.new("RGB", (8, 8)))


def test_item_option_moves_read_across_then_down():
    from tfb.item import TYPES, grid_moves
    assert grid_moves(0, 0) == []
    assert grid_moves(0, TYPES.index("meat")) == ["DDOWN"]
    assert grid_moves(0, TYPES.index("fruit")) == ["DDOWN"] * 4 + ["DRIGHT"]
    assert grid_moves(2, 0, columns=4) == ["DLEFT", "DLEFT"]


class _ItemBot:
    """Screens that move on as the real ones do, painted with their pixel checks."""
    speed = 1000

    def __init__(self, mm, skip=None):
        self.mm, self.skip = mm, skip
        self.order = ["canvas", "keyboard", "keyboard2", "dialog", "name", "describe", "done"]
        self.at = 0
        self.presses = []
        self.touches = []

    def _now(self):
        return self.order[self.at]

    def screenshot(self):
        img = Image.new("RGB", (1280, 720), (1, 2, 3))
        now = self._now().replace("keyboard2", "keyboard")
        pts = self.mm["after_face"]["screens"]["keyboard"] if now == "keyboard" else self.mm["paint"]["item"]["screens"].get(now, [])
        for x, y, r, g, b in pts:
            img.putpixel((x, y), (r, g, b))
        if ("plural", 1) in self.touches or self.touches and tuple(self.touches[-1]) == tuple(self.mm["paint"]["item"]["plural"]):
            img.putpixel(tuple(self.mm["paint"]["item"]["plural_tick"]), (240, 90, 20))
        return img

    def click(self, button):
        self.presses.append(button)
        if button == "PLUS":
            self.at = min(self.at + 1, len(self.order) - 1)
            if self.skip == self._now():
                self.at += 1

    def touch(self, x, y):
        self.touches.append((x, y))

    def pause(self, s):
        pass

    def sync(self):
        pass


def test_finishing_a_food_walks_the_screens_and_sets_its_details():
    from conftest import _MENU_MAP
    from tfb.item import FoodFinisher
    bot = _ItemBot(_MENU_MAP)
    FoodFinisher(bot, _MENU_MAP, out=lambda s: None).finish("Pies", plural=True, taste="sweet", kind="fruit", temperature="hot", size="large")
    assert bot._now() == "done"
    assert tuple(_MENU_MAP["paint"]["item"]["plural"]) in bot.touches
    assert bot.presses.count("A") == 8  # open and choose, four rows
    assert bot.presses[-1] == "PLUS"


def test_finishing_a_food_stops_pressing_when_the_screen_is_unexpected():
    from conftest import _MENU_MAP
    from tfb.item import FoodFinisher
    bot = _ItemBot(_MENU_MAP, skip="name")  # jumps from the dialog straight past the name page
    with pytest.raises(P.PaintError):
        FoodFinisher(bot, _MENU_MAP, out=lambda s: None, timeout=0.01).finish("Pie")
    assert "A" not in bot.presses


def test_a_lost_press_closing_the_colour_editor_is_tried_again(pcfg):
    p = P.Painter.__new__(P.Painter)
    states = iter([True, True, False])
    class Bot:
        clicks = 0
        def click(self, b): Bot.clicks += 1
        def pause(self, s): pass
    p.bot, p.c = Bot(), pcfg
    p.look = lambda: "img"
    p.colour_editor_open = lambda img: next(states)
    p.editor_shown = lambda img: True
    assert p._close_colour_editor() == "img"
    assert Bot.clicks == 3


def test_many_colours_calm_a_photo_but_leave_flat_art_and_the_outline_alone():
    rng = np.random.default_rng(1)
    a = np.zeros((256, 256, 4), np.uint8)
    a[60:200, 60:200, :3] = np.clip(rng.normal(150, 12, (140, 140, 3)), 0, 255)
    a[60:200, 60:200, 3] = 255
    img = Image.fromarray(a)
    calm = np.array(P.make_layer(img, max_colours=12, smooth=0).grid)
    rough = np.array(P.make_layer(img, max_colours=9, smooth=0).grid)
    def changes(g):
        return int((g[60:200, 61:200] != g[60:200, 60:199]).sum())
    assert changes(calm) / 12 < changes(rough) / 9
    assert (calm[0:60] == P.TRANSPARENT).all() and calm[100, 100] != P.TRANSPARENT
    assert (calm != P.TRANSPARENT).sum() == 140 * 140
    colours = P.make_layer(img, max_colours=12, smooth=0).colours
    assert min(sum(c) for c in colours) > 250  # no dark rim from the see-through black around it
    flat = Image.new("RGBA", (256, 256), (10, 200, 30, 255))
    assert P.make_layer(flat, max_colours=24, smooth=0).colours == [(10, 200, 30)]


def test_dark_paint_under_the_marker_isnt_the_colour_editor(pcfg):
    """Dark hair painted at the marker's spot stopped a real run: the editor looked open when it wasn't."""
    p = P.Painter.__new__(P.Painter)
    p.c = pcfg
    img = Image.new("RGB", (1280, 720), (250, 190, 0))  # the bright toolbar: nothing's over the editor
    mx, my = pcfg["colour_editor"]["marker"]
    img.putpixel((mx, my), (20, 15, 15))
    px, py = pcfg["dim_probe"]
    img.putpixel((px, py), (255, 190, 0))
    assert not p.colour_editor_open(img)
    img.putpixel((px, py), (120, 90, 0))  # dimmed
    assert p.colour_editor_open(img)


def test_a_bigger_pen_plans_blocks_and_covers_every_pixel():
    img = blob_image().resize((256, 256), Image.NEAREST)
    layer = P.make_layer(img, max_colours=4, smooth=0, pen=3)
    assert layer.pen == 3 and layer.size == 256
    grid = np.array(layer.grid)
    assert grid.shape == (256, 256) and (grid[:255:3, :255:3] == grid[2::3, 2::3]).all()  # every 3x3 block is one colour
    assert (painted_by(P.plan_strokes(layer, 7), 256, pen=3) == grid).all()
    assert all(abs(st[1][0] - st[0][0]) >= 6 for sts in P.plan_strokes(layer, 7).values() for st in sts if len(st) > 1)


def test_a_bigger_pen_is_quicker():
    img = blob_image().resize((256, 256), Image.NEAREST)
    pcfg = {"stroke": {"min_drag": 7, "max_step": 96, "poll_ms": 17, "point_ms": 44, "stroke_gap": 0.06, "tap_gap": 0.05}}
    fine = P.estimate_seconds(P.plan_strokes(P.make_layer(img, max_colours=4, smooth=0), 7), pcfg)
    quick = P.estimate_seconds(P.plan_strokes(P.make_layer(img, max_colours=4, smooth=0, pen=3), 7), pcfg, 3)
    assert quick < fine


def test_a_bigger_pen_touches_the_middle_of_its_block_and_redraws_whole_blocks():
    bot = type("B", (), {"touches": [], "touch": lambda self, x, y: self.touches.append((x, y)), "pause": lambda self, s: None,
                         "configure": lambda self, key, value: setattr(self, key, value), "sync": lambda self: None})()
    pcfg = {"stroke": {"poll_ms": 17, "point_ms": 44, "max_step": 96, "min_drag": 7, "tap_gap": 0.05, "stroke_gap": 0.06},
            "canvas": {"x0": 384, "y0": 154, "scale": 2}}
    p = P.Painter(bot, pcfg, out=lambda s: None, ask=lambda q: "")
    p.pen = 3
    p.draw_strokes([[(60, 30)]])
    assert bot.touches == [p._canvas_xy(61, 31)]
    assert bot.pollRate == 34  # left long enough for the Switch keyboard, which loses keys at 17
    assert p._block_taps([(61, 31), (62, 32), (63, 32)]) == [[(60, 30)], [(63, 30)]]


class _PetBot(_ItemBot):
    def __init__(self, mm):
        super().__init__(mm)
        self.order = ["canvas", "keyboard", "keyboard2", "dialog", "name", "describe_pet", "sound_kb", "sound_kb2", "back_describe", "choice"]

    def _now(self):
        return {"sound_kb": "keyboard", "sound_kb2": "keyboard", "back_describe": "describe_pet"}.get(self.order[self.at], self.order[self.at])

    def click(self, button):
        self.presses.append(button)
        here = self.order[self.at]
        if button == "A" and here == "describe_pet" and self.presses.count("DDOWN") == 2:
            self.at += 1  # A on the Sound row opens the keyboard
        elif button == "PLUS":
            self.at = min(self.at + 1, len(self.order) - 1)
            if self.order[self.at] == "sound_kb":  # That's right with no sound typed
                self.at = len(self.order) - 1


def test_finishing_a_pet_sets_its_trait_movement_and_sound():
    from conftest import _MENU_MAP
    from tfb.item import FoodFinisher
    bot = _PetBot(_MENU_MAP)
    FoodFinisher(bot, _MENU_MAP, out=lambda s: None).finish_pet("Cat", trait="funny", movement="hopping", sound="meow")
    assert bot.order[bot.at] == "choice"
    assert bot.presses.count("DDOWN") == 2
    assert bot.presses.count("A") == 5  # open and choose, two rows, then the sound
    assert len(bot.touches) == len("Cat") + 1 + len("meow")  # shift for the capital


def test_a_silent_pet_skips_the_sound():
    from conftest import _MENU_MAP
    from tfb.item import FoodFinisher
    bot = _PetBot(_MENU_MAP)
    FoodFinisher(bot, _MENU_MAP, out=lambda s: None).finish_pet("Cat")
    assert bot.order[bot.at] == "choice"
    assert "A" not in bot.presses


def test_finishing_a_treasure_sets_its_trait_and_vibe():
    from conftest import _MENU_MAP
    from tfb.item import FoodFinisher
    bot = _ItemBot(_MENU_MAP)
    bot.order = ["canvas", "keyboard", "keyboard2", "dialog", "name", "describe_treasure", "choice"]
    FoodFinisher(bot, _MENU_MAP, out=lambda s: None).finish_treasure("Ball", trait="funny", vibe="shiny")
    assert bot._now() == "choice"
    assert bot.presses.count("A") == 4  # open and choose, two rows
    assert bot.presses.count("DDOWN") == 1


def test_a_picture_keeps_its_proportions_on_the_canvas():
    from tfb.item import fit_square
    tall = Image.new("RGBA", (100, 209), (200, 30, 30, 255))  # an iPhone: 71.5 x 149.6 mm
    fitted = fit_square(tall)
    box = fitted.getchannel("A").getbbox()
    assert abs((box[3] - box[1]) / (box[2] - box[0]) - 2.09) < 0.03
    layer = P.make_layer(tall, max_colours=2, smooth=0)
    grid = np.array(layer.grid)
    ys, xs = np.nonzero(grid != P.TRANSPARENT)
    assert abs((ys.max() - ys.min() + 1) / (xs.max() - xs.min() + 1) - 2.09) < 0.03


def test_finishing_a_record_sets_its_content_and_kind_of_music():
    from conftest import _MENU_MAP
    from tfb.item import FoodFinisher
    bot = _ItemBot(_MENU_MAP)
    bot.order = ["canvas", "keyboard", "keyboard2", "dialog", "name", "describe_treasure", "describe_treasure", "choice"]
    FoodFinisher(bot, _MENU_MAP, out=lambda s: None).finish_music("Album", content="upbeat", vibe="cool")
    assert bot._now() == "choice"
    assert bot.presses[-1] == "PLUS"
    assert bot.presses.count("A") == 4  # open and choose both rows; the vibe list needs + as well


def test_finishing_a_video_game_sets_content_and_vibe():
    from conftest import _MENU_MAP
    from tfb.item import FoodFinisher
    bot = _ItemBot(_MENU_MAP)
    bot.order = ["canvas", "keyboard", "keyboard2", "dialog", "name", "describe_treasure", "describe_treasure", "choice"]
    FoodFinisher(bot, _MENU_MAP, out=lambda s: None).finish_screen("game", "Kart", content="funny", vibe="racing")
    assert bot._now() == "choice"
    assert bot.presses.count("A") == 4  # content: open and choose; vibe: open and choose
    assert bot.presses[-1] == "PLUS"


def test_finishing_a_book_sets_its_blurb():
    from conftest import _MENU_MAP
    from tfb.item import FoodFinisher
    bot = _ItemBot(_MENU_MAP)
    bot.order = ["canvas", "keyboard", "keyboard2", "dialog", "name", "describe_treasure", "describe_treasure", "choice"]
    FoodFinisher(bot, _MENU_MAP, out=lambda s: None).finish_book("Diary", blurb="Thanks for everything, Nan.")
    assert bot._now() == "choice"
    assert bot.presses.count("A") == 2  # content left as it is; blurb: open and choose


def test_a_screen_picture_fills_only_the_part_that_shows():
    from tfb.item import AREAS, fit_area
    pic = Image.new("RGBA", (400, 400), (20, 200, 30, 255))
    for kind, (x0, y0, x1, y1) in AREAS.items():
        box = fit_area(pic, AREAS[kind]).getchannel("A").getbbox()
        assert box == (x0, y0, x1, y1), kind


def test_smoothing_keeps_the_corners_of_a_filled_area_but_drops_specks():
    from tfb.item import AREAS, fit_area
    pic = fit_area(Image.new("RGB", (300, 300), (40, 90, 160)), AREAS["frame"])
    assert P.make_layer(pic, max_colours=2, smooth=1).painted() == 214 * 214
    speck = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    speck.putpixel((100, 100), (200, 30, 30, 255))
    speck.paste((40, 90, 160, 255), (10, 10, 60, 60))
    layer = P.make_layer(speck, max_colours=2, smooth=1)
    assert layer.grid[100][100] == P.TRANSPARENT and layer.painted() == 50 * 50


def test_a_resumed_check_accepts_earlier_colours_that_came_out_a_little_off(pcfg):
    """Resuming, the earlier colours' real shades aren't known: 25 off isn't 'missing' (it was a
    37-minute loop of re-tapping the same pixels on the console)."""
    cv = pcfg["canvas"]
    grid = [[P.TRANSPARENT] * 256 for _ in range(256)]
    for y in range(20, 30):
        for x in range(20, 30):
            grid[y][x] = 0
    layer = P.Layer(256, grid, [(100, 100, 100)])
    img = Image.new("RGB", (1280, 720), (240, 240, 240))
    for y in range(20, 30):
        for x in range(20, 30):
            sx, sy = cv["x0"] + cv["scale"] * x, cv["y0"] + cv["scale"] * y
            img.paste((115, 112, 108), (sx, sy, sx + cv["scale"], sy + cv["scale"]))
    p = P.Painter(None, pcfg, out=lambda s: None, ask=lambda q: "")
    assert p.missing(layer, img, {0: (100, 100, 100)}, before=img)  # strict: counted missing
    assert not p.missing(layer, img, {0: (100, 100, 100)}, before=img, loose=frozenset({0}))


def test_pixels_that_read_the_same_after_a_retap_are_painted_if_near_enough(pcfg):
    """Pearl Earring, 2026-11-08: one off-white pixel beside a dark one read 16 off after every tap
    (JPEG overshoot), so a fully painted picture was reported 45795/45796. A pixel tapped again with
    the right colour that still reads the same counts as painted within the loose tolerance; one
    still well off stays missing."""
    grid = [[P.TRANSPARENT] * 256 for _ in range(256)]
    for x in range(20, 24):
        grid[20][x] = 0
    layer = P.Layer(256, grid, [(100, 100, 100)])
    log: list[str] = []
    p = P.Painter(None, pcfg, out=log.append, ask=lambda q: "")
    p.check_editor = p.setup_pen = lambda: None
    p.set_colour = lambda slot, colour: colour
    p.select = lambda i: None
    p.draw_strokes = lambda strokes: None
    p.look = lambda: Image.new("RGB", (1280, 720), (240, 240, 240))
    looks = []

    def check(layer, slot_colours, before, loose=frozenset()):
        looks.append(loose)
        return {0: [(20, 20)]} if loose else {0: [(20, 20), (21, 20)]}  # (21, 20) is near enough

    p.check = check
    result = p.paint(layer)
    assert looks == [frozenset(), frozenset(), frozenset({0})]
    assert result.missing == 1
    assert any("1 pixel(s) read slightly off" in line for line in log)
