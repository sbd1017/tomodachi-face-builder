"""Character spec + menu map (format 2) -> explicit list of input steps.

The creator has no fixed start screen, so navigation is built from things that are always true:

- `Y` puts the cursor on the open category's icon in the left bar, from anywhere outside a
  palette. A `bar` step reads which category is open and moves to the right one.
- D-pad right from the bar lands on the first column of the top visible row of the grid. Where
  that row is depends on the scroll, so a `seek` step reads the scrollbar and the cursor and moves
  to the option before pressing A.
- From that same row, right past the last column reaches the right-hand column's top item (the
  palette button, or the first adjustment button when there's no colour).
- In a palette, holding the left stick left and then up parks the cursor on the first preset.
- Adjustment buttons grey out at their limits, so "press left max times, then right value times"
  is exact without knowing where the value started.

Anything the menu map still has as TODO(calibrate) becomes a `manual` step, so a plan always
exists. Human-facing text counts from 1; the spec stores 0-based indices.
"""

from __future__ import annotations

from typing import Any

from .inputs import Step, clicks, is_todo

STICK_LEFT = (-0x8000, 0)
STICK_UP = (0, 0x7FFF)
STICK_RIGHT = (0x7FFF, 0)
COLS = 5

# Features whose values live outside spec["features"], set after "I'm done!" (not mapped yet).
AFTER_FACE = ("body", "voice", "personality")


class Uncalibrated(Exception):
    def __init__(self, what: str):
        super().__init__(what)
        self.what = what


def category_values(spec: dict, cat_id: str) -> dict | None:
    """What the spec wants for a feature: {option, colour, sliders, skip, note} or None."""
    feat = (spec.get("features") or {}).get(cat_id)
    if not feat:
        return None
    return {
        "option": feat.get("option"),
        "colour": feat.get("colour"),
        "sliders": feat.get("sliders") or {},
        "tying": feat.get("tying"),
        "tying_via": feat.get("tying_via"),
        "flip": feat.get("flip", False),
        "mirror_first": feat.get("mirror_first"),
        "colour_first": feat.get("colour_first"),
        "relative": feat.get("relative", False),
        "no_reset": feat.get("no_reset", False),
        "lip_toggle": feat.get("lip_toggle", False),
        "upside_down": feat.get("upside_down", False),
        "tabs": feat.get("tabs"),
        "skip": feat.get("skip", False),
        "note": feat.get("note"),
    }


def describe_values(label: str, values: dict) -> str:
    bits = []
    if values.get("option") is not None:
        bits.append(f"option {int(values['option']) + 1}")
    col = values.get("colour") or {}
    if col:
        bits.append("colour " + colour_text(col))
    for k, v in (values.get("sliders") or {}).items():
        bits.append(f"{k} {v}")
    if values.get("tying") is not None:
        bits.append(f"tying style {int(values['tying']) + 1}")
    if values.get("flip") or values.get("mirror_first") is not None:
        bits.append("mirrored")
    if values.get("lip_toggle"):
        bits.append("lip toggle")
    if values.get("upside_down"):
        bits.append("upside down")
    return f"{label}: " + ("; ".join(bits) if bits else "leave as is")


def colour_text(col: dict) -> str:
    idx = col.get("palette_index")
    parts = []
    if idx is not None:
        idx = int(idx)
        if idx >= 100:
            parts.append(f"preset {idx - 99}")
        else:
            parts.append(f"grid row {idx // 10 + 1}, col {idx % 10 + 1}")
    if col.get("hex"):
        parts.append(col["hex"])
    return " / ".join(parts) or "?"


def face_paint_text(spec: dict) -> str:
    fp = spec.get("face_paint") or {}
    layers = fp.get("layers") or []
    if not fp.get("enabled") or not layers:
        return ""
    lines = ["Face paint (by hand): Face paint icon > Add face paint"]
    for i, layer in enumerate(layers, 1):
        col = layer.get("colour") or {}
        colour = colour_text(col) if col else ""
        where = ""
        if layer.get("x") is not None and layer.get("y") is not None:
            where = f" at {round(layer['x'] * 100)}% across, {round(layer['y'] * 100)}% down"
        tool = f" with {layer['tool']}" if layer.get("tool") else ""
        desc = f" - {layer['description']}" if layer.get("description") else ""
        lines.append(f"  {i}. {layer['kind']}{tool} {colour}{where}{desc}".rstrip())
    return "\n".join(lines)


def _num(value: Any, what: str) -> int:
    if is_todo(value):
        raise Uncalibrated(what)
    return int(value)


def _stick(xy: tuple[int, int], seconds: float, comment: str, cat: str) -> Step:
    return Step("stick", stick=("LEFT", xy[0], xy[1]), seconds=seconds, comment=comment, category=cat)


def grid_count(fmap: dict) -> int:
    """Items in the grid shown with this feature (to know how far right the right column is)."""
    opts = fmap.get("options") or {}
    count = opts.get("count", fmap.get("grid_count"))
    return _num(count, "options.count") + int(opts.get("extra", 0))


# Gaps between repeated presses (meta.slider_gap / meta.move_gap override them). Each slider press
# animates the Mii and the game drops presses that come faster than ~0.2 s (measured on the
# console: 2 of 4 lost at 0.15 s, none at 0.25 s).
GAPS = {"slider": 0.3, "move": 0.25}


def set_gaps(meta: dict) -> None:
    GAPS["slider"] = float(meta.get("slider_gap", 0.3))
    GAPS["move"] = float(meta.get("move_gap", 0.25))


def _clicks(button: str, count: int, comment: str, cat: str, gap: float) -> list[Step]:
    steps = clicks(button, count, comment, cat)
    for s in steps:
        s.seconds = gap
    return steps


def to_right_column(fmap: dict, label: str, cat: str) -> list[Step]:
    """From the bar: into the grid's top visible row, then right to the right column's top item."""
    across = min(COLS, grid_count(fmap))
    return [Step("ensure_bar", comment="cursor on the left bar?", category=cat),
            Step("click", button="DRIGHT", comment=f"{label}: into the grid (top visible row)", category=cat)] + \
        _clicks("DRIGHT", across, f"{label}: right to the palette/adjustment buttons", cat, GAPS["move"]) + \
        [Step("ensure_right", comment="cursor in the right-hand column?", category=cat,
              target={"palette": int(fmap.get("palettes_above", 1 if fmap.get("colour") else 0)) > 0})]


def grid_pos(index: int, opts: dict) -> tuple[int, int]:
    """(row, column) of an option. Rows hold COLS options, except any in options.short_rows
    (glasses has a short row in the middle of its grid)."""
    short = opts.get("short_rows") or {}
    row, left = 0, index
    while left >= (n := int(short.get(row, COLS))):
        left -= n
        row += 1
    return row, left


def grid_rows(count: int, opts: dict) -> int:
    return grid_pos(count - 1, opts)[0] + 1


def option_steps(fmap: dict, index: int, label: str, cat: str) -> list[Step]:
    opts = fmap.get("options") or {}
    count = _num(opts.get("count"), "options.count")
    if not 0 <= index < count:
        raise ValueError(f"option {index + 1} is beyond the {count} options")
    rows = grid_rows(count, opts)
    row, col = grid_pos(index, opts)
    return [
        Step("click", button="DRIGHT", comment=f"{label}: into the grid (top visible row)", category=cat),
        Step("seek", comment=f"{label}: go to option {index + 1}", category=cat,
             target={"index": index, "row": row, "col": col, "rows": rows, "count": count, "tabbed": bool(fmap.get("tab"))}),
        Step("click", button="A", comment=f"{label}: choose option {index + 1}", category=cat),
        Step("click", button="Y", comment="back to the bar", category=cat),
    ]


def colour_steps(fmap: dict, colour: dict, meta: dict, label: str, cat: str, palette_hex: str | None) -> list[Step]:
    cmap = fmap.get("colour") or {}
    idx = colour.get("palette_index")
    if idx is None:
        raise Uncalibrated("palette_index missing in spec")
    idx = int(idx)
    pcols = _num(cmap.get("preset_cols", 1), "colour.preset_cols")
    hold = float(meta.get("stick_hold", 3.0))
    nudge = float(meta.get("stick_nudge", 0.2))
    button = int(fmap.get("palette_button", 0))
    steps = to_right_column(fmap, label, cat)
    if fmap.get("tick_box"):
        # Palette, tick box, second palette: the second one is greyed until the box is ticked.
        steps += _clicks("DDOWN", 1, f"{label}: down to the tick box", cat, GAPS["move"])
        steps.append(Step("tick", comment=f"{label}: tick the box if it isn't", category=cat))
        steps += _clicks("DDOWN", 1, f"{label}: down to its palette", cat, GAPS["move"])
    else:
        steps += _clicks("DDOWN", button, f"{label}: down to palette button {button + 1}", cat, GAPS["move"])
    steps.append(Step("click", button="A", comment=f"{label}: open the palette", category=cat))
    steps.append(Step("ensure_palette", comment=f"{label}: palette open?", category=cat))
    steps.append(_stick(STICK_LEFT, min(hold, 1.5), "park on the presets (left)", cat))
    steps.append(_stick(STICK_UP, hold, "park on the first preset (up)", cat))
    if idx >= 100:
        p = idx - 100
        presets = _num(cmap.get("presets"), "colour.presets")
        if p >= presets:
            raise ValueError(f"preset {p + 1} is beyond the {presets} presets")
        r, c = divmod(p, pcols)
        steps += _clicks("DDOWN", r, f"{label}: preset row {r + 1}", cat, GAPS["move"])
        steps += [_stick(STICK_RIGHT, nudge, f"{label}: preset column {c + 1}", cat) for _ in range(c)]
    else:
        if not 0 <= idx < 100:
            raise ValueError(f"palette index {idx} is outside the 100-colour grid")
        r, c = divmod(idx, 10)
        steps += [_stick(STICK_RIGHT, nudge, "into the colour grid, top-left" if i == pcols - 1 else "across the presets", cat)
                  for i in range(pcols)]
        steps += _clicks("DDOWN", r, f"{label}: colour row {r + 1}", cat, GAPS["move"])
        steps += _clicks("DRIGHT", c, f"{label}: colour column {c + 1}", cat, GAPS["move"])
    steps.append(Step("click", button="A", comment=f"{label}: pick {colour_text(colour)}", category=cat))
    steps.append(Step("click", button="B", comment="close the palette", category=cat))
    steps.append(Step("wait", seconds=0.3, comment="let the palette close", category=cat))
    if palette_hex:
        steps.append(Step("colour_check", comment=f"{label}: palette button shows the new colour?", category=cat,
                          target={"hex": palette_hex, "button": button}))
    steps.append(Step("click", button="Y", comment="back to the bar", category=cat))
    return steps


def hair_tab(spec: dict) -> dict:
    """The hair tab whose right-hand column is live: the one the character's hair was last chosen on."""
    for cat, index in (("hair_back", 2), ("hair_fringe", 1)):
        values = category_values(spec, cat)
        if values and values.get("option"):
            return {"index": index}
    return {"index": 0}


def tying_steps(fmap: dict, tying: int, label: str, cat: str) -> list[Step]:
    """Back hair's tying style (0-2, long back hair only). Coming down from the second palette the
    cursor lands on the middle one."""
    if not 0 <= tying <= 2:
        raise ValueError(f"tying style {tying} isn't one of 0, 1, 2")
    steps = to_right_column(fmap, label, cat)
    steps += _clicks("DDOWN", 3, f"{label}: down to the tying styles", cat, GAPS["move"])
    if tying != 1:
        steps += _clicks("DLEFT" if tying == 0 else "DRIGHT", 1, f"{label}: tying style {tying + 1}", cat, GAPS["move"])
    steps.append(Step("click", button="A", comment=f"{label}: pick tying style {tying + 1}", category=cat))
    steps.append(Step("click", button="Y", comment="back to the bar", category=cat))
    return steps


def flip_steps(fmap: dict, label: str, cat: str) -> list[Step]:
    """The mirror button at the bottom of the hair column. It toggles, so press once on a fresh choice."""
    steps = to_right_column(fmap, label, cat)
    steps += _clicks("DDOWN", int(fmap.get("flip_below", 3)), f"{label}: down to the mirror button", cat, GAPS["move"])
    steps.append(Step("click", button="A", comment=f"{label}: mirror it", category=cat))
    steps.append(Step("click", button="Y", comment="back to the bar", category=cat))
    return steps


def toggle_steps(fmap: dict, below: int, right: bool, label: str, what: str, cat: str) -> list[Step]:
    """A button further down the right-hand column: the mouth's lip toggle, the moustache's flip."""
    steps = to_right_column(fmap, label, cat)
    steps += _clicks("DDOWN", below, f"{label}: down to {what}", cat, GAPS["move"])
    if right:
        steps += _clicks("DRIGHT", 1, f"{label}: {what}, right button", cat, GAPS["move"])
    steps.append(Step("click", button="A", comment=f"{label}: {what}", category=cat))
    steps.append(Step("click", button="Y", comment="back to the bar", category=cat))
    return steps


def slider_steps(fmap: dict, wanted: dict[str, Any], label: str, cat: str,
                 relative: bool = False, no_reset: bool = False) -> tuple[list[Step], list[Step]]:
    """(steps, manual pieces). Values count right-button presses from the left limit, or with
    relative, presses from the part's default (+ right, - left) after pressing Reset. With no_reset
    they count from wherever it is now (a correction after reading the record back)."""
    smaps = fmap.get("sliders") or {}
    todo: list[Step] = []
    ok = []
    for sid, val in wanted.items():
        sm = smaps.get(sid)
        try:
            if not sm:
                raise Uncalibrated(f"sliders.{sid}")
            row = _num(sm.get("row"), f"sliders.{sid}.row")
            v = round(float(val))
            if relative or sm.get("wraps"):
                ok.append((row, sid, v, None, ""))
                continue
            hi = _num(sm.get("max"), f"sliders.{sid}.max")
            note = f" (clamped from {val})" if not 0 <= v <= hi else ""
            ok.append((row, sid, min(max(v, 0), hi), hi, note))
        except Uncalibrated as exc:
            todo.append(_manual_piece(cat, f"{label}: set {sid} to {val}", exc))
    if not ok:
        return [], todo
    above = int(fmap.get("palettes_above", 1 if fmap.get("colour") else 0))

    def to_buttons() -> list[Step]:
        return to_right_column(fmap, label, cat) + clicks("DDOWN", above, f"{label}: down to the adjustment buttons", cat)

    steps = to_buttons()
    if any(hi is None for _, _, _, hi, _ in ok) and not no_reset:
        # A slider without limits is counted from its default, so put everything back to default first.
        steps += clicks("DDOWN", 5, f"{label}: down to Reset", cat)
        steps.append(Step("click", button="A", comment=f"{label}: Reset (all adjustments back to default)", category=cat))
        steps.append(Step("wait", seconds=0.8, comment="let Reset finish", category=cat))
        steps.append(Step("click", button="Y", comment="back to the bar", category=cat))
        steps += to_buttons()
    cur = 0
    for row, sid, v, hi, note in sorted(ok):
        steps += clicks("DDOWN", row - cur, f"{label}: {sid} buttons", cat)
        cur = row
        settle = Step("wait", seconds=0.2 if GAPS["slider"] else 0, comment="let the cursor settle", category=cat)
        if hi is None:
            if v > 0:
                steps.append(Step("click", button="DRIGHT", comment=f"{label} {sid}: right button", category=cat))
                steps.append(settle)
                steps += _clicks("A", v, f"{label} {sid}: {v} right from the default", cat, GAPS["slider"])
                steps.append(Step("click", button="DLEFT", comment="back to the left button", category=cat))
            elif v < 0:
                steps.append(settle)
                steps += _clicks("A", -v, f"{label} {sid}: {-v} left from the default", cat, GAPS["slider"])
            continue
        steps.append(settle)
        steps += _clicks("A", hi + 2, f"{label} {sid}: left button to the limit", cat, GAPS["slider"])
        if v:
            steps.append(Step("click", button="DRIGHT", comment=f"{label} {sid}: right button", category=cat))
            steps.append(Step("wait", seconds=0.2 if GAPS["slider"] else 0, comment="let the cursor settle", category=cat))
            steps += _clicks("A", v, f"{label} {sid}: up to {v}{note}", cat, GAPS["slider"])
            steps.append(Step("click", button="DLEFT", comment="back to the left button", category=cat))
    steps.append(Step("click", button="Y", comment="back to the bar", category=cat))
    return steps, todo


def plan(spec: dict, menu_map: dict, only: list[str] | None = None, palettes: dict | None = None) -> list[Step]:
    features: dict = menu_map.get("features") or {}
    order: list[str] = list(menu_map.get("order") or features.keys())
    bar_order: list[str] = list((menu_map.get("bar") or {}).get("order") or [])
    meta = menu_map.get("meta") or {}
    set_gaps(meta)
    steps: list[Step] = []
    current_bar: int | None = None  # unknown until the first bar step

    for cat in order:
        if only and cat not in only:
            continue
        fmap = features.get(cat) or {}
        label = fmap.get("label") or cat.replace("_", " ").capitalize()

        if cat == "face_paint":
            fp = spec.get("face_paint") or {}
            if fp.get("image") and "face_paint" in bar_order and menu_map.get("paint"):
                # Drawn by touch: open Face paint, then Add face paint (the menu's first item).
                bar_index = bar_order.index("face_paint")
                steps.append(Step("wait", seconds=0, comment="=== Face paint ===", category=cat))
                steps.append(Step("bar", comment="open face paint", category=cat,
                                  target={"index": bar_index, "name": "face_paint", "count": len(bar_order), "assume": current_bar}))
                current_bar = bar_index
                steps.append(Step("click", button="DRIGHT", comment="Face paint: onto Add face paint", category=cat))
                steps.append(Step("click", button="A", comment="Face paint: Add face paint (opens the drawing screen)", category=cat))
                steps.append(Step("wait", seconds=2.5, comment="Face paint: let the drawing screen open", category=cat))
                steps.append(Step("paint", comment="Face paint: draw the image by touch, then ask before I'm done!", category=cat,
                                  target={"image": fp["image"], "colours": int(fp.get("colours") or 9),
                                          "smooth": int(fp.get("smooth", 1)),
                                          "cover_head": bool(fp.get("cover_head", True)),
                                          # Quick paint: 3x3 blocks (left out before 11 December, so faces always
                                          # took the 1 px pen whatever the box said)
                                          "pen": int(fp.get("pen") or 1)}))
                continue
            text = face_paint_text(spec)
            if text:
                steps.append(Step("manual", comment=text, category=cat))
            continue
        values = category_values(spec, cat)
        if values is None or values.get("skip"):
            continue
        summary = describe_values(label, values)
        if fmap.get("manual"):
            steps.append(Step("manual", comment=f"{summary} (set by hand)", category=cat))
            continue
        if not fmap or fmap.get("bar") not in bar_order:
            steps.append(Step("manual", comment=f"{summary} (not in the menu map; set by hand)", category=cat))
            continue

        if fmap["bar"] == "eyes" and int((fmap.get("tab") or {}).get("index", 0)) > 0:
            eyes = category_values(spec, "eyes")
            if eyes and eyes.get("option") == 0:
                # The eye sub-tabs (lashes, creases, highlights...) don't exist while the eyes are None.
                steps.append(Step("wait", seconds=0, comment=f"{label}: the eyes are None, so this tab isn't there", category=cat))
                continue

        if fmap.get("tick_box"):
            if values.get("tabs") and len(values["tabs"]) > 1:
                # Fringe and back each have their own tick; the colour is shared.
                for tab_index in values["tabs"][:-1]:
                    once = {**fmap, "tab": {**(fmap.get("tab") or {}), "index": int(tab_index)}}
                    bar_index = bar_order.index(fmap["bar"])
                    steps.append(Step("wait", seconds=0, comment=f"=== {label} (tab {int(tab_index) + 1}) ===", category=cat))
                    steps.append(Step("bar", comment=f"open {fmap['bar']}", category=cat,
                                      target={"index": bar_index, "name": fmap["bar"], "count": len(bar_order), "assume": current_bar}))
                    current_bar = bar_index
                    steps.append(Step("tab", comment=f"{label} tab", category=cat,
                                      target={"index": int(tab_index), "count": int(once["tab"]["count"]), "xs": list(once["tab"].get("xs") or [])}))
                    steps.append(Step("click", button="Y", comment="back to the bar", category=cat))
                    steps += colour_steps(once, values["colour"], meta, label, cat, swatch_hex(palettes, cat, values["colour"]))
            tab_now = {"index": int(values["tabs"][-1])} if values.get("tabs") else hair_tab(spec)
            fmap = {**fmap, "tab": {**(fmap.get("tab") or {}), **tab_now}}
        elif values.get("tabs") and values.get("option") is None and fmap.get("tab"):
            # A colour on its own (a correction): the tab whose right-hand column is live.
            fmap = {**fmap, "tab": {**fmap["tab"], "index": int(values["tabs"][-1])}}
        bar_index = bar_order.index(fmap["bar"])
        block: list[Step] = [Step("wait", seconds=0, comment=f"=== {label} ===", category=cat)]
        block.append(Step("bar", comment=f"open {fmap['bar']}", category=cat,
                          target={"index": bar_index, "name": fmap["bar"], "count": len(bar_order), "assume": current_bar}))
        current_bar = bar_index
        tab = fmap.get("tab")
        if tab:
            block.append(Step("tab", comment=f"{label} tab", category=cat,
                              target={"index": int(tab["index"]), "count": int(tab["count"]), "xs": list(tab.get("xs") or [])}))
            block.append(Step("click", button="Y", comment="back to the bar", category=cat))

        if values.get("mirror_first") is not None:
            # This option's mirror button is greyed out, but the mirror setting carries over from the
            # option chosen before it: mirror one that has the button, then move to this one.
            via = int(values["mirror_first"])
            try:
                block += option_steps(fmap, via, f"{label} (option {via + 1}, to mirror it)", cat)
                block += flip_steps(fmap, label, cat)
                # The game remembers the right-hand column, so step back into the grid before leaving,
                # or the next "into the grid" lands on the buttons instead.
                block += [Step("click", button="DRIGHT", comment=f"{label}: back in (to the buttons)", category=cat),
                          Step("click", button="DLEFT", comment=f"{label}: left into the grid", category=cat),
                          Step("click", button="Y", comment="back to the bar", category=cat)]
            except (Uncalibrated, ValueError) as exc:
                block.append(_manual_piece(cat, f"{label}: mirror option {via + 1} first", exc))
            values = {**values, "flip": False}
        if values.get("colour_first"):
            # This option's palette is greyed out, but the colour carries over from the option chosen
            # before it: colour one whose palette works, then move to this one.
            cf = values["colour_first"]
            via = int(cf["via"])
            try:
                block += option_steps(fmap, via, f"{label} (option {via + 1}, to colour it)", cat)
                block += colour_steps(fmap, cf["colour"], meta, label, cat, swatch_hex(palettes, cat, cf["colour"]))
                block += [Step("click", button="DRIGHT", comment=f"{label}: back in (to the buttons)", category=cat),
                          Step("click", button="DLEFT", comment=f"{label}: left into the grid", category=cat),
                          Step("click", button="Y", comment="back to the bar", category=cat)]
            except (Uncalibrated, ValueError) as exc:
                block.append(_manual_piece(cat, f"{label}: colour option {via + 1} first", exc))
        if values.get("tying_via"):
            # Short backs have no tying styles (greyed out), but a tying style set on a long back
            # carries over when a short back is chosen after it (measured 2026-11-09).
            tv = values["tying_via"]
            via = int(tv["option"])
            try:
                block += option_steps(fmap, via, f"{label} (option {via + 1}, to tie it)", cat)
                block += tying_steps(fmap, int(tv["tying"]), label, cat)
                if tv.get("flip"):
                    block += flip_steps(fmap, label, cat)
                # The Y after the tying pick can be lost; seen once, the seek then read the chosen
                # option's highlight as the cursor. Make sure of the bar before going into the grid.
                block.append(Step("ensure_bar", comment="cursor on the left bar?", category=cat))
            except (Uncalibrated, ValueError) as exc:
                block.append(_manual_piece(cat, f"{label}: tying style {int(tv['tying']) + 1} on option {via + 1} first", exc))
            values = {**values, "tying": None, "flip": False}
        if values.get("option") is not None:
            try:
                block += option_steps(fmap, int(values["option"]), label, cat)
            except (Uncalibrated, ValueError) as exc:
                block.append(_manual_piece(cat, f"{label}: choose option {int(values['option']) + 1}", exc))
        if (values.get("option") == 0 and (fmap.get("options") or {}).get("first_is_none")
                and (values.get("colour") or values.get("sliders"))):
            # None has no colour or adjustment buttons to reach.
            block.append(Step("wait", seconds=0, comment=f"{label}: None, so its colour and adjustments are left as they are", category=cat))
            values = {k: v for k, v in values.items() if k not in ("colour", "sliders")}
        if values.get("colour") and values.get("option") is not None and \
                int(values["option"]) in ((fmap.get("options") or {}).get("no_colour") or []):
            # Options such as facial hair's grey stubble shading have a greyed-out palette button.
            block.append(Step("wait", seconds=0, comment=f"{label}: option {int(values['option']) + 1} has no colour, so it's left as it is", category=cat))
            values = {k: v for k, v in values.items() if k != "colour"}
        if values.get("colour"):
            col = values["colour"]
            try:
                if not fmap.get("colour"):
                    raise Uncalibrated("colour")
                hex_ = swatch_hex(palettes, cat, col)
                block += colour_steps(fmap, col, meta, label, cat, hex_)
            except (Uncalibrated, ValueError) as exc:
                block.append(_manual_piece(cat, f"{label}: colour {colour_text(col)}", exc))
        if values.get("sliders"):
            try:
                s_steps, pieces = slider_steps(fmap, values["sliders"], label, cat, relative=bool(values.get("relative")), no_reset=bool(values.get("no_reset")))
                block += s_steps + pieces
            except (Uncalibrated, ValueError) as exc:
                block.append(_manual_piece(cat, f"{label}: adjustments {values['sliders']}", exc))
        if values.get("tying") is not None:
            block += tying_steps(fmap, int(values["tying"]), label, cat)
        if values.get("flip"):
            block += flip_steps(fmap, label, cat)
        if values.get("lip_toggle"):
            block += toggle_steps(fmap, int(fmap["lip_below"]), False, label, "the lip toggle", cat)
        if values.get("upside_down"):
            block += toggle_steps(fmap, int(fmap["flip_row"]) + 1, True, label, "the upside-down button", cat)
        steps += block

    known = set(order) | set(features) | set(AFTER_FACE)
    for cat in sorted((spec.get("features") or {}).keys()):
        if cat in known or (only and cat not in only):
            continue
        values = category_values(spec, cat)
        if values and not values.get("skip"):
            steps.append(Step("manual", comment=f"{describe_values(cat, values)} (not in the menu map; set by hand)", category=cat))

    if not only:
        finish = (menu_map.get("finish") or {}).get("path")
        if not finish or is_todo(finish) or any(is_todo(t) for t in finish):
            steps.append(Step("manual", comment="Press + (I'm done!) when you're happy with the face", category="finish"))
        else:
            steps.append(Step("confirm", path=list(finish), comment="Finish the face (+ I'm done!)", category="finish"))
        after = after_face_text(spec)
        if spec.get("profile") and menu_map.get("after_face"):
            steps.append(Step("after_face", comment="Enter the screens after the face, then ask before Add Mii",
                              category="after", target=spec))
        elif after:
            steps.append(Step("manual", comment=after, category="after"))
    if spec.get("notes"):
        steps.append(Step("manual", comment=f"Notes to fix by hand: {spec['notes']}", category="notes"))
    return steps


def after_face_text(spec: dict) -> str:
    lines = []
    name = spec.get("name")
    if name:
        line = f"Name: {name}" + (f", nickname: {spec['nickname']}" if spec.get("nickname") else "")
        if spec.get("birthday"):
            line += f", birthday: {spec['birthday']['day']}/{spec['birthday']['month']}"
        lines.append(line)
    body = spec.get("body") or {}
    if body:
        lines.append("Body: " + ", ".join(f"{k} {v}" for k, v in body.items()))
    voice = spec.get("voice") or {}
    if voice:
        lines.append("Voice: " + ", ".join(f"{k} {v}" for k, v in voice.items() if k != "type"))
    pers = spec.get("personality") or {}
    if pers.get("sliders"):
        lines.append("Personality: " + ", ".join(f"{k} {v}" for k, v in pers["sliders"].items())
                     + (f" ({pers.get('type')})" if pers.get("type") else ""))
    if not lines:
        return ""
    return "Set the rest by hand on the screens after the face:\n" + "\n".join(f"  {l}" for l in lines)


def swatch_hex(palettes: dict | None, cat: str, colour: dict) -> str | None:
    """The game's own colour for a palette index, from palette.yaml (for the colour check)."""
    if not palettes or colour.get("palette_index") is None:
        return None
    idx = int(colour["palette_index"])
    pal = palettes.get("palettes") or {}
    aliases = palettes.get("aliases") or {}
    slot = cat if cat in pal else aliases.get(cat)
    entries = []
    seen = set()
    while slot and slot not in seen:
        seen.add(slot)
        p = pal.get(slot) or {}
        if p.get("placeholder"):
            return None
        entries += p.get("entries") or []
        slot = p.get("extends")
    for e in entries:
        if e.get("index") == idx:
            return e.get("hex")
    return None


def _manual_piece(cat: str, text: str, exc: Exception) -> Step:
    why = exc.what if isinstance(exc, Uncalibrated) else str(exc)
    return Step("manual", comment=f"{text} by hand (not calibrated: {cat}.{why}); then press Y", category=cat)


def format_plan(steps: list[Step]) -> str:
    lines = []
    n = 0
    for step in steps:
        if step.kind == "wait" and step.seconds == 0 and step.comment.startswith("==="):
            lines.append("")
            lines.append(step.comment)
            continue
        n += 1
        if step.kind == "manual":
            first, *rest = step.comment.splitlines()
            lines.append(f"{n:4}. MANUAL  {first}")
            lines += [f"              {r}" for r in rest]
        else:
            lines.append(f"{n:4}. {step.describe()}")
    return "\n".join(lines).strip("\n") + "\n"


def count_inputs(steps: list[Step]) -> int:
    return sum(s.count if s.kind == "click" else 1 for s in steps if s.kind in ("click", "hold", "stick", "press", "release"))
