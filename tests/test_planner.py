from tfb.planner import format_plan, plan


def spec_with(features: dict, **extra) -> dict:
    return {"schema_version": 1, "name": "Test", "subject_type": "person", "features": features, **extra}


def kinds(steps):
    return [s.kind for s in steps]


def clicks_of(steps):
    out = []
    for s in steps:
        if s.kind == "wait" and (s.comment.startswith("===") or s.seconds < 1):
            continue
        if s.kind in ("ensure_bar", "ensure_right"):
            continue
        if s.kind == "click":
            out += [s.button] * s.count
        elif s.kind == "stick":
            out.append(f"stick{(s.stick[1], s.stick[2])}")
        else:
            out.append(s.kind.upper())
    return out


def test_option_in_a_tab(menu_map):
    steps = plan(spec_with({"hair_fringe": {"option": 37}}), menu_map, only=["hair_fringe"])
    bar = next(s for s in steps if s.kind == "bar")
    assert bar.target == {"index": 1, "name": "hair", "count": 10, "assume": None}
    tab = next(s for s in steps if s.kind == "tab")
    assert tab.target["index"] == 1 and tab.target["count"] == 3
    seek = next(s for s in steps if s.kind == "seek")
    assert seek.target == {"index": 37, "row": 7, "col": 2, "rows": 17, "count": 83, "tabbed": True}
    assert clicks_of(steps) == ["BAR", "TAB", "Y", "DRIGHT", "SEEK", "A", "Y"]


def test_untabbed_option_and_bar_chain(menu_map):
    steps = plan(spec_with({"face_shape": {"option": 3}, "nose": {"option": 31}}), menu_map, only=["face_shape", "nose"])
    bars = [s for s in steps if s.kind == "bar"]
    assert [b.target["index"] for b in bars] == [0, 4]
    assert bars[1].target["assume"] == 0  # the planner knows where the first block left the bar
    assert not any(s.kind == "tab" for s in steps)
    seek = [s for s in steps if s.kind == "seek"][1]
    assert seek.target["row"] == 6 and seek.target["col"] == 1 and seek.target["tabbed"] is False


def test_grid_colour_path(menu_map, palettes):
    steps = plan(spec_with({"hair": {"colour": {"palette_index": 91}}}), menu_map, only=["hair"], palettes=palettes)
    seq = clicks_of(steps)
    # bar, tab, Y, into grid + 5 right to the palette button, open, check it opened, park left/up,
    # cross 1 preset column, 9 down, 1 right, pick, close, check, back to the bar
    assert seq == (["BAR", "TAB", "Y", "DRIGHT"] + ["DRIGHT"] * 5 + ["A", "ENSURE_PALETTE", "stick(-32768, 0)", "stick(0, 32767)",
                   "stick(32767, 0)"] + ["DDOWN"] * 9 + ["DRIGHT", "A", "B", "COLOUR_CHECK", "Y"])
    check = next(s for s in steps if s.kind == "colour_check")
    assert check.target["hex"] == "#40210c"


def test_skin_preset_two_columns(menu_map, palettes):
    steps = plan(spec_with({"skin": {"colour": {"palette_index": 105}}}), menu_map, only=["skin"], palettes=palettes)
    seq = clicks_of(steps)
    # preset 6 (0-based 5) in 2 columns: row 2, column 2
    i = seq.index("stick(0, 32767)")
    assert seq[i + 1:i + 5] == ["DDOWN", "DDOWN", "stick(32767, 0)", "A"]
    assert next(s for s in steps if s.kind == "colour_check").target["hex"] == "#ffb669"
    # the face grid has 16 options, so 5 presses right from the first column reach the palette button
    assert seq[1:7] == ["DRIGHT"] * 6


def test_sliders_left_limit_then_count_up(menu_map):
    steps = plan(spec_with({"eyes": {"sliders": {"size": 6, "vertical": 0, "spacing": 30}}}), menu_map, only=["eyes"])
    seq = clicks_of(steps)
    start = seq.index("TAB") + 2  # after the tab step and its Y
    body = seq[start:]
    # into grid, 5 right, 1 down past the palette button to row 0 (vertical)
    assert body[:7] == ["DRIGHT"] * 6 + ["DDOWN"]
    rest = body[7:]
    expected = (["A"] * 20  # vertical: to the bottom (range 18, 2 spare), value 0 so no right presses
                + ["DDOWN"] + ["A"] * 14 + ["DRIGHT"] + ["A"] * 12 + ["DLEFT"]  # spacing 30 clamped to 12
                + ["DDOWN", "DDOWN"] + ["A"] * 9 + ["DRIGHT"] + ["A"] * 6 + ["DLEFT"]  # size 6 of 7
                + ["Y"])
    assert rest == expected
    assert "clamped from 30" in format_plan(steps)


def test_nose_has_no_palette_row(menu_map):
    steps = plan(spec_with({"nose": {"sliders": {"size": 2}}}), menu_map, only=["nose"])
    seq = clicks_of(steps)
    # 32 options: 5 right reach the buttons; no palette, so straight down 3 rows to size
    assert seq == ["BAR", "DRIGHT"] + ["DRIGHT"] * 5 + ["DDOWN"] * 3 + ["A"] * 10 + ["DRIGHT", "A", "A", "DLEFT", "Y"]


def test_uncalibrated_bits_become_manual(menu_map):
    menu_map["features"]["mouth"]["sliders"]["size"]["max"] = "TODO(calibrate)"
    menu_map["features"]["glasses"]["colour"]["presets"] = "TODO(calibrate)"
    steps = plan(spec_with({"mouth": {"option": 60, "sliders": {"size": 3, "stretch": 2}},
                            "glasses": {"colour": {"palette_index": 104}}}), menu_map, only=["mouth", "glasses"])
    manual = [s.comment for s in steps if s.kind == "manual"]
    assert any("option 61" in m and "beyond the 53" in m for m in manual)
    assert any("size to 3" in m and "sliders.size.max" in m for m in manual)
    assert any("glasses.colour.presets" in m for m in manual)
    # stretch still gets automated
    assert any(s.comment.startswith("Mouth stretch") for s in steps if s.kind == "click")


def test_slider_gap_comes_from_meta(menu_map):
    menu_map["meta"]["slider_gap"] = 0.3
    steps = plan(spec_with({"nose": {"sliders": {"size": 2}}}), menu_map, only=["nose"])
    a_steps = [s for s in steps if s.kind == "click" and s.button == "A"]
    assert a_steps and all(s.seconds == 0.3 for s in a_steps)


def test_finish_and_after_face(menu_map):
    spec = spec_with({"face_shape": {"option": 1}}, nickname="T", body={"height": 50},
                     personality={"sliders": {"movement": 3}, "type": "x"}, notes="check ears")
    steps = plan(spec, menu_map)
    confirm = [s for s in steps if s.kind == "confirm"]
    assert len(confirm) == 1 and confirm[0].path == ["PLUS"]
    texts = "\n".join(s.comment for s in steps if s.kind == "manual")
    assert "Name: Test, nickname: T" in texts and "Body: height 50" in texts and "movement 3" in texts
    assert "check ears" in texts
    assert not any(s.kind == "confirm" for s in plan(spec, menu_map, only=["face_shape"]))


def test_manual_features_and_unknowns(menu_map):
    spec = spec_with({"tail": {"option": 1}},
                     face_paint={"enabled": True, "layers": [{"kind": "fill", "colour": {"hex": "#ffffff", "palette_index": 0}}]})
    steps = plan(spec, menu_map)
    texts = [s.comment for s in steps if s.kind == "manual"]
    assert any(t.startswith("tail: option 2") for t in texts)
    assert any("Face paint" in t and "grid row 1, col 1" in t for t in texts)


def test_examples_plan_without_manual_face_steps(menu_map, palettes, person_spec, fox_spec):
    for spec in (person_spec, fox_spec):
        steps = plan(spec, menu_map, palettes=palettes)
        face = [s for s in steps if s.kind == "manual" and s.category not in ("after", "notes", "finish", "face_paint")]
        assert face == [], [s.comment for s in face]


def test_wrapping_slider_resets_first(menu_map):
    steps = plan(spec_with({"mouth": {"sliders": {"rotation": -2, "size": 3}}}), menu_map, only=["mouth"])
    seq = clicks_of(steps)
    # right column, palette -> row 0, down 5 to Reset, A, back to the bar, in again
    assert seq[:16] == ["BAR", "DRIGHT"] + ["DRIGHT"] * 5 + ["DDOWN"] + ["DDOWN"] * 5 + ["A", "Y", "DRIGHT"]
    tail = seq[seq.index("Y") + 1:]
    assert tail[:7] == ["DRIGHT"] * 6 + ["DDOWN"]
    rest = tail[7:]
    assert rest[:4] == ["DDOWN", "DDOWN", "A", "A"]  # rotation: 2 presses on the left button, from the default
    assert rest[4:] == ["DDOWN"] + ["A"] * 10 + ["DRIGHT", "A", "A", "A", "DLEFT", "Y"]


def test_none_option_leaves_colour_and_sliders_alone(menu_map, palettes):
    spec = spec_with({"glasses": {"option": 0, "colour": {"palette_index": 46}, "sliders": {"vertical": 12}},
                      "ears": {"option": 0, "sliders": {"size": 3}}})
    steps = plan(spec, menu_map, only=["glasses", "ears"], palettes=palettes)
    glasses = [s for s in steps if s.category == "glasses"]
    assert not any(s.kind in ("colour_check", "ensure_right") for s in glasses)
    assert any("None, so its colour and adjustments" in s.comment for s in glasses)
    # Ears' first option is a real choice (plain ears), so its sliders are still planned.
    assert any(s.kind == "ensure_right" for s in steps if s.category == "ears")


def test_options_without_colour_skip_the_palette(menu_map, palettes):
    # Facial hair A's grey stubble (option 3) has a greyed-out palette button.
    spec = spec_with({"facial_hair": {"option": 2, "colour": {"palette_index": 80}}})
    steps = plan(spec, menu_map, only=["facial_hair"], palettes=palettes)
    assert not any(s.kind in ("colour_check", "ensure_palette") for s in steps)
    assert any("has no colour" in s.comment for s in steps)
    spec = spec_with({"facial_hair": {"option": 4, "colour": {"palette_index": 80}}})
    assert any(s.kind == "colour_check" for s in plan(spec, menu_map, only=["facial_hair"], palettes=palettes))


def test_options_after_a_short_row_are_placed_by_the_rows_above():
    from tfb.planner import grid_pos, grid_rows

    opts = {"count": 58, "short_rows": {7: 4}}
    assert grid_pos(34, opts) == (6, 4)
    assert grid_pos(38, opts) == (7, 3)
    assert grid_pos(39, opts) == (8, 0)
    assert grid_pos(57, opts) == (11, 3)
    assert grid_rows(58, opts) == 12
    assert grid_pos(7, {"count": 10}) == (1, 2)


def test_no_eye_tabs_when_the_eyes_are_none(menu_map):
    spec = spec_with({"eyes": {"option": 0}, "eyelashes_upper": {"option": 2}})
    steps = plan(spec, menu_map, only=["eyes", "eyelashes_upper"])
    assert [s.target["index"] for s in steps if s.kind == "tab"] == [0]
    assert any("isn't there" in s.comment for s in steps)


def test_hair_sub_colour_ticks_the_box_on_the_live_tab(menu_map, palettes):
    feats = {"hair_back": {"option": 60}, "hair_sub_colour": {"colour": {"hex": "#00ff00", "palette_index": 44}}}
    steps = plan(spec_with(feats), menu_map, palettes=palettes, only=["hair_sub_colour"])
    assert [s.target["index"] for s in steps if s.kind == "tab"] == [2]
    kinds_ = [s.kind for s in steps]
    assert "tick" in kinds_ and kinds_.index("tick") < kinds_.index("ensure_palette")
    assert not any(s.kind == "manual" for s in steps)
    steps = plan(spec_with({"hair": {"option": 60}, **{"hair_sub_colour": feats["hair_sub_colour"]}}), menu_map, palettes=palettes, only=["hair_sub_colour"])
    assert [s.target["index"] for s in steps if s.kind == "tab"] == [0]


def test_tying_style_and_mirror(menu_map):
    steps = plan(spec_with({"hair_back": {"option": 60, "tying": 2, "flip": True}}), menu_map, only=["hair_back"])
    words = [s.comment for s in steps]
    assert any("tying style 3" in w for w in words) and any("mirror it" in w for w in words)
    downs = [s.count for s in steps if s.kind == "click" and s.button == "DDOWN" and "mirror" in s.comment]
    assert downs == [4]


def test_relative_sliders_reset_then_count_from_the_default(menu_map):
    steps = plan(spec_with({"nose": {"sliders": {"vertical": 2, "size": -1}, "relative": True}}), menu_map, only=["nose"])
    comments = [s.comment for s in steps]
    assert any("Reset" in c for c in comments)
    assert not any("to the limit" in c for c in comments)
    assert sum(s.count for s in steps if s.kind == "click" and "2 right from the default" in s.comment) == 2
    assert sum(s.count for s in steps if s.kind == "click" and "1 left from the default" in s.comment) == 1


def test_lip_toggle_is_under_reset(menu_map):
    steps = plan(spec_with({"mouth": {"lip_toggle": True}}), menu_map, only=["mouth"])
    assert any("lip toggle" in s.comment and s.button == "A" for s in steps if s.kind == "click")
    downs = [s for s in steps if s.kind == "click" and s.button == "DDOWN"]
    assert sum(s.count for s in downs) == 7


def test_moustache_upside_down_uses_the_right_button(menu_map):
    steps = plan(spec_with({"facial_hair_b": {"upside_down": True}}), menu_map, only=["facial_hair_b"])
    i = next(n for n, s in enumerate(steps) if "upside-down" in s.comment and s.button == "A")
    assert steps[i - 1].button == "DRIGHT"
    assert sum(s.count for s in steps[:i] if s.kind == "click" and s.button == "DDOWN") == 3


def test_sub_colour_ticks_each_tab(menu_map):
    colour = {"palette_index": 23}
    steps = plan(spec_with({"hair_sub_colour": {"colour": colour, "tabs": [1, 2]}}), menu_map, only=["hair_sub_colour"])
    assert [s.target["index"] for s in steps if s.kind == "tab"] == [1, 2]
    assert sum(1 for s in steps if s.kind == "tick") == 2


def test_mirror_first_mirrors_another_option_then_moves(menu_map):
    from tfb.planner import plan

    steps = plan({"features": {"hair_fringe": {"option": 0, "mirror_first": 5}}}, menu_map, only=["hair_fringe"])
    text = [s.comment for s in steps]
    chose_via = text.index("Fringe (option 6, to mirror it): choose option 6")
    mirrored = text.index("Fringe: mirror it")
    chose = text.index("Fringe: choose option 1")
    assert chose_via < mirrored < chose
    assert text.count("Fringe: mirror it") == 1


def test_colour_first_colours_another_option_then_moves(menu_map):
    from tfb.planner import plan

    steps = plan({"features": {"cheeks": {"option": 6, "colour_first": {"via": 1, "colour": {"palette_index": 34}}}}},
                 menu_map, only=["cheeks"])
    text = [s.comment for s in steps]
    via = next(i for i, c in enumerate(text) if "to colour it" in c and "choose" in c)
    pick = next(i for i, c in enumerate(text) if "pick" in c)
    target = text.index("Cheeks, freckles and facial details: choose option 7")
    assert via < pick < target
