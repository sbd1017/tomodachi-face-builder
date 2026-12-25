"""Shared Mii files: every field of the record turned into choices and back."""
import copy
import json
import struct

import pytest

from tfb import shared as S


@pytest.fixture(scope="module")
def tables():
    return S.load_tables()


def char_from(tables, **over):
    c = dict(tables["base"])
    c.update(over)
    return c


def roundtrip(tables, char):
    conv = S.to_spec(char, tables)
    assert conv.gaps == []
    return conv.spec, S.compare(char, S.simulate(conv.spec, tables), tables)


def test_record_layout_is_152_bytes():
    assert 38 + len(S.FIELDS) + 1 == 152


def test_parse_charinfo_reads_the_fields(tables):
    d = bytearray(152)
    d[16:20] = "Ab".encode("utf-16le")
    d[38 + S.FIELDS.index("gender")] = 1
    struct.pack_into("<H", d, 38 + S.FIELDS.index("hairType"), 300)
    c = S.parse_charinfo(bytes(d))
    assert c["name"] == "Ab" and c["gender"] == 1 and c["hairType"] == 300


def test_not_a_mii_file():
    with pytest.raises(S.NotAMiiFile):
        S.parse_ltd(b"hello")


def test_fresh_mii_needs_nothing(tables):
    spec, diffs = roundtrip(tables, char_from(tables))
    assert diffs == []
    assert "eyes" not in spec["features"] and "nose" not in spec["features"]


def test_every_grid_colour_round_trips(tables):
    for i, raw in enumerate(tables["colours"]["grid"]):
        assert S.colour_choice(tables, raw)["palette_index"] == i


def test_skin_preset(tables):
    raw = tables["colours"]["skin_presets"][3]
    spec, diffs = roundtrip(tables, char_from(tables, facelineColor=raw))
    assert spec["features"]["skin"]["colour"]["palette_index"] == 103 and not diffs


def test_every_option_of_every_part_round_trips(tables):
    for feature in S.SIMPLE:
        opt = tables["options"][feature]
        for i, row in enumerate(opt["table"]):
            c = char_from(tables)
            for k, v in zip(opt["key"], row):
                if k.startswith("flag"):
                    c["faceFlags"] = (c["faceFlags"] | int(k[4:])) if v else c["faceFlags"] & ~int(k[4:])
                else:
                    c[k] = v
            S.apply_option(tables, feature, i, c)
            _, diffs = roundtrip(tables, c)
            assert not diffs, (feature, i, diffs)


def test_slider_presses_count_from_the_part_default(tables):
    base = tables["base"]
    spec, diffs = roundtrip(tables, char_from(tables, noseY=base["noseY"] - 2, noseScale=base["noseScale"] + 1))
    assert spec["features"]["nose"]["sliders"] == {"vertical": 2, "size": 1}
    assert spec["features"]["nose"]["relative"] is True and not diffs


def test_eye_detail_sliders_are_offsets_on_a_ring(tables):
    # Stored 31 means one below the default.
    spec, diffs = roundtrip(tables, char_from(tables, eyelashUpperType=1, eyelashUpperY=31))
    assert spec["features"]["eyelashes_upper"]["sliders"] == {"vertical": 1} and not diffs


def test_mouth_rotation_takes_the_short_way_round(tables):
    spec, diffs = roundtrip(tables, char_from(tables, mouthRotate=27))
    assert spec["features"]["mouth"]["sliders"] == {"rotation": 5} and not diffs


def test_back_hair_tying_and_mirror(tables):
    row = tables["options"]["hair_back"]["table"][60]
    for style, tying, flip in ((3, 1, False), (1, 2, False), (2, 2, True)):
        c = char_from(tables, hairType=row[0], hairTypeBack=row[1], hairStyle=row[2] | style, hairTypeFront=20)
        spec, diffs = roundtrip(tables, c)
        hb = spec["features"]["hair_back"]
        assert hb["option"] == 60 and hb["tying"] == tying and bool(hb.get("flip")) == flip and not diffs


def test_a_tying_style_that_did_not_take_is_set_on_a_long_back_first(tables, menu_map):
    # A short back (option 8) with a tying style: the uploader tied a long back, then chose the short one.
    row = tables["options"]["hair_back"]["table"][8]
    want = char_from(tables, hairType=row[0], hairTypeBack=row[1], hairStyle=row[2] | 1, hairTypeFront=20)
    spec, _ = roundtrip(tables, want)
    got = {**want, "hairStyle": row[2]}  # the direct press did nothing
    fix = S.correction(spec, want, got, tables, set())
    hb = fix["features"]["hair_back"]
    assert hb["tying_via"] == {"option": S.TYING_VIA, "tying": 2, "flip": False} and hb["option"] == 8
    assert S.simulate({"features": {**spec["features"], "hair_back": hb}}, tables)["hairStyle"] == want["hairStyle"]
    from tfb.planner import plan
    words = [st.comment for st in plan(fix, menu_map, only=["hair_back"])]
    tie = next(i for i, w in enumerate(words) if "pick tying style 3" in w)
    assert any(f"option {S.TYING_VIA + 1}" in w for w in words[:tie])
    assert any("choose option 9" in w for w in words[tie:])
    steps = plan(fix, menu_map, only=["hair_back"])
    nine = next(i for i, st in enumerate(steps) if "into the grid" in st.comment and i > tie)
    assert steps[nine - 1].kind == "ensure_bar"


def test_toggles(tables):
    spec, diffs = roundtrip(tables, char_from(tables, faceFlags=S.LIP))
    assert spec["features"]["mouth"]["lip_toggle"] and not diffs
    row = tables["options"]["facial_hair_b"]["table"][5]
    spec, diffs = roundtrip(tables, char_from(tables, mustacheType=row[0], faceFlags=S.MOUSTACHE_FLIP))
    assert spec["features"]["facial_hair_b"]["upside_down"] and not diffs


def test_sub_colour_on_fringe_and_back(tables):
    row = tables["options"]["hair_back"]["table"][10]
    c = char_from(tables, hairType=row[0], hairTypeBack=row[1], hairStyle=row[2], hairTypeFront=20, hairColor1=40,
                  faceFlags=S.BACK_SUB_COLOUR | S.BANGS_SUB_COLOUR)
    spec, diffs = roundtrip(tables, c)
    assert spec["features"]["hair_sub_colour"]["tabs"] == [1, 2] and not diffs


def test_unused_leftovers_do_not_count(tables):
    c = char_from(tables, stubbleType=0, stubbleColor=50)
    d = copy.deepcopy(c)
    d["stubbleColor"] = 8
    assert S.compare(c, d, tables) == []


def test_profile_counts_body_from_the_default(tables):
    mii = S.SharedMii(char=char_from(tables, height=70, build=60, gender=1), name="T",
                      extra={"personality": [1, 2, 3, 4, 5], "dating": ["male"]})
    p = S.profile_of(mii)
    assert p["body"] == {"height": 6, "build": -4}
    assert p["profile"] == {"gender": "female", "dating": ["male"]}
    assert p["personality"]["sliders"]["thinking"] == 1 and p["personality"]["sliders"]["movement"] == 5


def test_canvas_is_unscrambled_and_brightened():
    import numpy as np
    raw = bytearray(262144)
    # The first byte of a block is the top-left pixel; row 1 starts 16 bytes on.
    raw[0:4] = bytes([74, 13, 7, 255])
    raw[16:20] = bytes([255, 255, 255, 255])
    a = S.canvas_rgba(bytes(raw))
    assert a[0, 0].tolist() == [145, 66, 50, 255]
    assert a[1, 0].tolist() == [255, 255, 255, 255]
    assert a[..., 3].sum() == 255 * 2
    assert np.all(a[5, 5] == 0)


def test_correction_counts_from_where_it_is_now(tables):
    want = char_from(tables, eyeStrokeLowerType=1, eyeStrokeLowerScale=2, mouthType=tables["base"]["mouthType"])
    got = dict(want, eyeStrokeLowerScale=1)
    fix = S.correction({"features": {}}, want, got, tables)
    assert fix["features"] == {"eye_bags": {"relative": True, "no_reset": True, "sliders": {"size": 1}}}


def test_correction_of_a_lost_toggle(tables):
    want = char_from(tables, faceFlags=S.LIP)
    fix = S.correction({"features": {}}, want, char_from(tables), tables)
    assert fix["features"] == {"mouth": {"lip_toggle": True}}


def test_no_reset_skips_reset(menu_map):
    from tfb.planner import plan
    steps = plan({"name": "t", "features": {"nose": {"sliders": {"size": 1}, "relative": True, "no_reset": True}}}, menu_map, only=["nose"])
    assert not any("Reset" in s.comment for s in steps)


def test_site_numbers_become_relative_sliders():
    from tfb import sitemii as M
    info = {"name": "X", "gender": "FEMALE", "description": "",
            "instructions": {"eyebrows": {"height": -4, "color": 5}, "head": {"skinColor": 108},
                             "hair": {"color": 20, "back": 3, "bangs": 4, "isFlipped": True},
                             "lips": {"hasLipstick": True, "color": 129}, "other": {"moustache": {"type": 2, "isFlipped": True}},
                             "height": 70, "weight": 60, "personality": {"energy": 3}, "datingPreferences": ["MALE", "NONBINARY"]}}
    spec, notes = M.build_spec(info, {"nose": (5, 0.9), "mouth": (7, 0.5)})
    f = spec["features"]
    assert f["eyebrows"]["sliders"] == {"vertical": -4} and f["eyebrows"]["relative"] is True
    assert f["eyebrows"]["colour"] == {"palette_index": 89}  # eyebrow preset 6 is grid 89
    assert f["skin"]["colour"] == {"palette_index": 100}
    assert f["hair"]["colour"] == {"palette_index": 12}
    assert f["hair_fringe"] == {"option": 4, "flip": True, "source": "manual"}
    assert f["mouth"]["colour"] == {"palette_index": 49} and f["mouth"]["lip_toggle"] and f["mouth"]["option"] == 7
    assert f["facial_hair_b"]["upside_down"]
    assert spec["body"] == {"height": 6, "build": -4}
    assert spec["profile"] == {"gender": "female", "dating": ["male", "non-binary"]}
    assert spec["personality"]["sliders"] == {"energy": 4}
    assert len(notes) == 1 and "mouth" in notes[0]


def test_uploader_counting_from_the_lowest_is_not_relative():
    from tfb import sitemii as M
    info = {"description": "set the value as low as possible, then raise it", "instructions": {"nose": {"size": 2}}}
    assert M.to_features(info)["nose"]["relative"] is False


def test_mii_links():
    assert S.mii_id_from("https://tomodachishare.com/mii/46867") == "46867"
    assert S.mii_id_from("https://api.tomodachishare.com/api/mii/46867/info") == "46867"
    assert S.mii_id_from("46867") == "46867"
    assert S.mii_id_from("hello") is None


def test_ring_goes_the_other_way_when_blocked(tables):
    sl = tables["sliders"]["eyelids"]["size"]
    assert S.ring_presses(sl, 7, 0) == 7
    assert S.ring_presses(sl, 8, 0) == -7
    assert S.ring_presses(sl, 8, 0, other_way=True) == 8
    want = char_from(tables, eyeStrokeUpperType=1, eyeStrokeUpperScale=8)
    got = dict(want, eyeStrokeUpperScale=12)
    fix = S.correction({"features": {}}, want, got, tables, {"eyeStrokeUpperScale"})
    assert fix["features"]["eyelids"]["sliders"]["size"] == 11


def _ltd(tail: bytes) -> bytes:
    return bytes(4) + b"\x98\0\0\0" + bytes(152) + bytes(72) + bytes(64) + bytes(128) + bytes(4) + tail


def test_file_without_paint_has_empty_sections():
    m = S.parse_ltd(_ltd(b"\xa3" * 4 + b"\xa4" * 4))
    assert m.canvas is None and not m.has_paint


def test_paint_frame_can_contain_bytes_like_the_next_marker():
    zstandard = pytest.importorskip("zstandard")
    raw = bytes(range(256)) * (S.CANVAS_BYTES // 256)
    frame = zstandard.ZstdCompressor().compress(raw)
    # Whatever follows the frame is the texture, and it doesn't begin where a search for its marker says.
    m = S.parse_ltd(_ltd(b"\xa3" * 4 + frame + b"\xa4" * 4 + b"texture"))
    assert m.canvas == raw and m.has_paint


def test_control_characters_are_dropped_from_names():
    d = bytearray(_ltd(b"\xa3" * 4 + b"\xa4" * 4))
    d[232:232 + 26] = "Rick Sanche\bz".encode("utf-16le")
    assert S.parse_ltd(bytes(d)).name == "Rick Sanchez"


def test_first_face_is_always_chosen(tables):
    # A new Mii doesn't begin on the first tile, so matching the first tile's number isn't enough.
    spec = S.to_spec(char_from(tables), tables).spec
    assert spec["features"]["face_shape"]["option"] == 0


def test_fringe_tick_left_on_a_set_does_not_count(tables):
    hair_set = tables["options"]["hair"]["table"][3][0]
    want = char_from(tables, hairType=hair_set, faceFlags=S.BANGS_SUB_COLOUR, hairColor1=8)
    got = dict(want, faceFlags=0, hairColor1=1)
    assert S.compare(want, got, tables) == []
    assert "hairColor1" not in S.relevant_fields(want, tables)


def test_value_beyond_the_measured_range_is_still_tried(tables):
    sl = tables["sliders"]["cheeks"]["spacing"]
    want = char_from(tables, makeup1=tables["options"]["cheeks"]["table"][5][0], makeup1X=sl["max"] + 1)
    conv = S.to_spec(want, tables)
    assert conv.gaps == []
    assert S.compare(want, S.simulate(conv.spec, tables), tables) == []


def test_soft_paint_edges_become_solid_or_empty(tmp_path):
    pytest.importorskip("zstandard")
    from PIL import Image

    m = S.SharedMii(char={}, name="x", has_paint=True, canvas=bytes(S.CANVAS_BYTES))
    a = __import__("numpy").zeros((256, 256, 4), dtype="uint8")
    a[0, 0] = (200, 10, 10, 40)
    a[0, 1] = (200, 10, 10, 200)
    orig = S.canvas_rgba
    S.canvas_rgba = lambda raw: a.copy()
    try:
        S.save_paint(m, tmp_path / "p.png")
    finally:
        S.canvas_rgba = orig
    out = Image.open(tmp_path / "p.png").convert("RGBA")
    assert out.getpixel((0, 0))[3] == 0 and out.getpixel((1, 0))[3] == 255


def test_greyed_out_mirror_goes_through_another_fringe(tables):
    off = tables["mirror_off"]["hair_fringe"]
    fringe = tables["options"]["hair_fringe"]["table"][off[0]][0]
    back = tables["options"]["hair_back"]["table"][5]
    want = char_from(tables, hairType=back[0], hairTypeBack=back[1], hairStyle=back[2],
                     hairTypeFront=fringe, faceFlags=S.BANGS_MIRRORED)
    f = S.to_spec(want, tables).spec["features"]["hair_fringe"]
    assert "flip" not in f and f["mirror_first"] not in off and f["option"] == off[0]
    got = dict(want, faceFlags=0)
    fix = S.correction({"features": {"hair_fringe": f}}, want, got, tables)["features"]["hair_fringe"]
    assert fix["mirror_first"] == f["mirror_first"] and fix["option"] == off[0]


def test_greyed_out_colour_is_set_on_another_option_first(tables):
    opt = S.NO_COLOUR_OPTIONS["cheeks"][0]
    want = char_from(tables, makeup1=tables["options"]["cheeks"]["table"][opt][0], makeup1Color=70)
    f = S.to_spec(want, tables).spec["features"]["cheeks"]
    assert "colour" not in f and f["colour_first"]["via"] not in S.NO_COLOUR_OPTIONS["cheeks"] and f["option"] == opt
    assert S.compare(want, S.simulate(S.to_spec(want, tables).spec, tables), tables) == []


def test_bald_hair_colour_goes_through_another_set(tables):
    bald = tables["options"]["hair"]["table"][0][0]
    want = char_from(tables, hairType=bald, hairColor0=52)
    f = S.to_spec(want, tables).spec["features"]["hair"]
    assert f["option"] == 0 and "colour" not in f and f["colour_first"]["via"] == 1
    assert S.compare(want, S.simulate(S.to_spec(want, tables).spec, tables), tables) == []


def test_typed_positions_count_from_the_left_limit(tables):
    # An uploader's numbers are positions on the screen (presses from the left limit), not presses from default.
    spec = {"features": {"eyes": {"option": 1, "relative": False, "sliders": {"vertical": 5, "size": 2}}}}
    got = S.simulate(spec, tables)
    for sid, v in spec["features"]["eyes"]["sliders"].items():
        sl = tables["sliders"]["eyes"][sid]
        assert S.slider_position(sl, got[sl["field"]]) == v


def test_parts_read_as_none_are_kept():
    # A new Mii has eyebrows and a nose: None from the picture has to be entered, not dropped.
    from tfb import sitemii as M
    spec, _ = M.build_spec({"name": "X", "instructions": {}}, {"eyebrows": (0, 1.0), "nose": (0, 1.0), "mouth": (3, 0.9)})
    assert spec["features"]["eyebrows"]["option"] == 0 and spec["features"]["nose"]["option"] == 0


def test_profile_reads_voice_birthday_and_age():
    import datetime
    import struct
    d = bytearray(_ltd(b"\xa3" * 4 + b"\xa4" * 4))
    rows = [7, 4, 8, 4, 8, 25, 12, 0, 14, 5, 0, 0, 0, 0, -1, 26, 82, 1]  # Rick Sanchez's numbers
    struct.pack_into("<18i", d, 160, *rows)
    p = S.profile_of(S.parse_ltd(bytes(d)), datetime.date(2026, 11, 7))
    assert p["profile"]["voice_custom"] == {"speed": 12, "pitch": 14, "depth": 25, "rise": 30, "melody": 1}
    assert p["birthday"] == {"day": 26, "month": 1}
    assert p["profile"]["age"] == 82 and p["profile"]["dont_age"]
    rows[14:18] = [1956, 30, -1, 12]  # ages; birthday still to come this year
    struct.pack_into("<18i", d, 160, *rows)
    p = S.profile_of(S.parse_ltd(bytes(d)), datetime.date(2026, 11, 7))
    assert p["profile"]["age"] == 69 and "dont_age" not in p["profile"]
    rows[14:18] = [-1, 0, -1, 0]  # nothing set
    struct.pack_into("<18i", d, 160, *rows)
    p = S.profile_of(S.parse_ltd(bytes(d)), datetime.date(2026, 11, 7))
    assert p["birthday"] is None and p["profile"]["age"] is None


def test_a_hair_or_eye_preset_is_checked_as_its_grid_colour(tables):
    """Only skin's presets are colours of their own (measured on the console, 2026-11-08)."""
    grid = tables["colours"]["grid"]
    base = {"name": "x", "subject_type": "person", "features": {"hair": {"option": 1, "colour": {"palette_index": 103}},
                                                                 "eyes": {"option": 1, "colour": {"palette_index": 105}}}}
    state = S.simulate(base, tables)
    assert state["hairColor0"] == grid[91] and state["eyeColor"] == grid[66]
    skin = S.simulate({**base, "features": {"skin": {"colour": {"palette_index": 103}}}}, tables)
    assert skin["facelineColor"] == tables["colours"]["skin_presets"][3]


def test_uploader_preset_numbers_become_grid_colours():
    from tfb import sitemii as M
    assert M.colour("hair", 3) == {"palette_index": 91}       # hair preset 4: dark brown
    assert M.colour("eyes", 127) == {"palette_index": 66}     # eye preset 6
    assert M.colour("mouth", 131) == {"palette_index": 72}
    assert M.colour("skin", 110) == {"palette_index": 102}    # skin keeps its own presets
    assert M.colour("hair", 20) == {"palette_index": 12}      # the grid


def test_hair_colour_corrections_go_to_the_tab_in_use(tables):
    """On a fringe-and-back Mii the Sets tab's palette is greyed out: a correction must use Back."""
    from tfb import config as cfg
    from tfb.planner import plan
    spec = {"name": "x", "subject_type": "person", "features": {
        "hair": {"colour": {"palette_index": 12}}, "hair_fringe": {"option": 40}, "hair_back": {"option": 3},
        "hair_sub_colour": {"colour": {"palette_index": 30}}}}
    want = S.simulate(spec, tables)
    got = dict(want, hairColor0=tables["colours"]["grid"][13], hairColor1=tables["colours"]["grid"][31])
    fix = S.correction(spec, want, got, tables)
    assert fix["features"]["hair"]["tabs"] == [2] and fix["features"]["hair_sub_colour"]["tabs"] == [2]
    steps = plan(fix, cfg.load_yaml(cfg.MENU_MAP), only=["hair", "hair_sub_colour"])
    assert [s.target["index"] for s in steps if s.kind == "tab"] == [2, 2]


def test_after_going_round_a_dropped_press_is_put_right_the_short_way(tables, monkeypatch):
    """Eye bags stretch wanted 3: right stops at 2, so it goes round to the left; one press of six was
    dropped and it landed on 4. The last step is one left, not round to the right limit again."""
    import tfb.planner as planner

    want = char_from(tables, eyeStrokeLowerType=2, eyeStrokeLowerAspect=3)
    reads = iter([dict(want, eyeStrokeLowerAspect=a) for a in (2, 2, 4, 3)])
    monkeypatch.setattr(S, "read_live", lambda bot, w, t: next(reads))
    fixes = []
    monkeypatch.setattr(planner, "plan", lambda spec, *a, **k: fixes.append(spec) or [])
    diffs, n = S.enter_and_check(None, {"features": {}}, want, tables, {"order": list(tables["sliders"])}, None, lambda steps: None)
    assert diffs == [] and n == 3
    assert [f["features"]["eye_bags"]["sliders"]["stretch"] for f in fixes[1:]] == [1, -6, -1]


def test_search_words_are_ones_the_site_takes():
    """TomodachiShare answers 400 to anything but plain letters, numbers and a few marks (25 December)."""
    from tfb.shared import search_words

    assert search_words("harley & joker") == "harley joker"
    assert search_words("  caf\u00e9, 50%") == "cafe 50"
    assert search_words("o\u2019brien-smith") == "o'brien-smith"
    assert len(search_words("a" * 200)) == 64
    with pytest.raises(ValueError, match="A to Z"):
        search_words("\u3055\u304f\u3089")


def test_a_copied_mii_opens_from_the_gallery(tables):
    """A copy's saved file is a valid character. The schema didn't know its voice, an empty birthday or age, or a colour
    set on another option first, so none could be made again from the gallery (25 December)."""
    from tfb.spec import validate

    none = S.NO_COLOUR_OPTIONS["hair"]
    bald = next(i for i in none)
    mii = S.SharedMii(char_from(tables, hairType=tables["options"]["hair"]["table"][bald][0], hairColor0=30), "Bea")
    for row in ([0, 0, 0, 0, 0, 30, 20, 2, 25, 0, 0, 0, 0, 0, -1, 0, -1, 0], [0, 0, 0, 0, 0, 30, 20, 2, 25, 0, 0, 0, 0, 0, 2016, 3, -1, 4]):
        mii.extra = {"rows": row, "personality": [4, 4, 4, 4, 4], "dating": ["male"]}
        spec = {"schema_version": 1, "subject_type": "person", **S.to_spec(mii.char, tables, name="Bea").spec, **S.profile_of(mii)}
        assert "colour_first" in spec["features"]["hair"] and "voice_custom" in spec["profile"]
        assert validate(json.loads(json.dumps(spec))) == []


def test_names_in_other_alphabets_keep_files_of_their_own():
    assert S.file_slug("Harley Quinn") == "harley-quinn"
    assert S.file_slug("\u3055\u304f\u3089") != S.file_slug("\u305f\u308d\u3046")
