"""A Mii page on TomodachiShare with no file: its uploader's numbers become a character spec.

The numbers count presses from the part's default, so they go straight into a spec's relative
sliders. Parts are often left out of them, and the uploader may have counted some other way (some
say "from the lowest"), so this gets close rather than exact; only a .ltd file is exact.
"""

from __future__ import annotations

from .shared import NO_COLOUR_OPTIONS

# (the site's section path) -> spec feature
SECTIONS = {
    ("eyebrows",): "eyebrows",
    ("eyes", "main"): "eyes",
    ("eyes", "eyelashesTop"): "eyelashes_upper",
    ("eyes", "eyelashesBottom"): "eyelashes_lower",
    ("eyes", "eyelidTop"): "eyelids",
    ("eyes", "eyelidBottom"): "eye_bags",
    ("eyes", "pupil"): "eye_highlights",
    ("nose",): "nose",
    ("lips",): "mouth",
    ("ears",): "ears",
    ("glasses",): "glasses",
    ("other", "wrinkles1"): "face_features",
    ("other", "wrinkles2"): "face_features_lower",
    ("other", "beard"): "facial_hair",
    ("other", "moustache"): "facial_hair_b",
    ("other", "goatee"): "facial_hair_c",
    ("other", "mole"): "mole",
    ("other", "eyeShadow"): "makeup",
    ("other", "blush"): "cheeks",
}
SLIDERS = {"height": "vertical", "distance": "spacing", "rotation": "rotation", "size": "size", "stretch": "stretch"}
# Where each feature's own preset colours start in the site's numbering.
PRESET_START = {"hair": 0, "hair_sub_colour": 0, "eyebrows": 0, "facial_hair": 0, "facial_hair_b": 0, "facial_hair_c": 0,
                "skin": 108, "eyes": 122, "mouth": 128, "glasses": 133, "glasses_lens": 133, "makeup": 139, "eye_area": 139, "cheeks": 139}
LOWEST_WORDS = ("as low", "lowest", "as small", "smallest")


def colour(feature: str, n: int) -> dict:
    """The site's colour number as a palette choice: 8-107 is the 100-colour grid, the rest presets.
    Only skin's presets are colours of their own; other parts' presets are grid colours, so those
    become the grid colour itself (measured on the console, config/palette.yaml "presets")."""
    if 8 <= n < 108:
        return {"palette_index": n - 8}
    k = n - PRESET_START.get(feature, 0)
    if feature != "skin":
        from .shared import _presets

        row = _presets().get(feature) or []
        if 0 <= k < len(row):
            return {"palette_index": row[k]}
    return {"palette_index": 100 + k}


def counts_from_lowest(info: dict) -> bool:
    text = (info.get("description") or "").lower()
    return any(w in text for w in LOWEST_WORDS)


def to_features(info: dict) -> dict:
    """Spec features from the page's numbers (parts the numbers name are the uploader's grid positions)."""
    ins = info.get("instructions") or {}
    feats: dict[str, dict] = {}
    absolute = counts_from_lowest(info)

    def section(path):
        node = ins
        for p in path:
            node = (node or {}).get(p)
        return node or {}

    for path, feature in SECTIONS.items():
        node = section(path)
        if not node:
            continue
        f: dict = {}
        t = node.get("type")
        if isinstance(t, bool):
            if t:
                f["option"] = 1
        elif t is not None:
            f["option"] = int(t)
        if node.get("color") is not None:
            f["colour"] = colour(feature, int(node["color"]))
        moves = {SLIDERS[k]: int(v) for k, v in node.items() if k in SLIDERS and v}
        if moves:
            f["sliders"] = moves
            f["relative"] = not absolute
        if node.get("hasLipstick"):
            f["lip_toggle"] = True
        if feature == "facial_hair_b" and node.get("isFlipped"):
            f["upside_down"] = True
        if feature == "glasses":
            if node.get("ringColor") is not None:
                f["colour"] = colour("glasses", int(node["ringColor"]))
            if node.get("shadesColor") is not None:
                feats["glasses_lens"] = {"colour": colour("glasses_lens", int(node["shadesColor"]))}
        if f:
            feats[feature] = f
    head = section(("head",))
    if head.get("type") is not None:
        feats["face_shape"] = {"option": int(head["type"])}
    if head.get("skinColor") is not None:
        feats["skin"] = {"colour": colour("skin", int(head["skinColor"]))}
    hair = section(("hair",))
    h: dict = {}
    if hair.get("color") is not None:
        h["colour"] = colour("hair", int(hair["color"]))
    if hair.get("set") is not None:
        h["option"] = int(hair["set"])
        if hair.get("isFlipped"):
            h["flip"] = True
    if h:
        feats["hair"] = h
    if hair.get("bangs") is not None:
        feats["hair_fringe"] = {"option": int(hair["bangs"])}
        if hair.get("isFlipped"):
            feats["hair_fringe"]["flip"] = True
    if hair.get("back") is not None:
        feats["hair_back"] = {"option": int(hair["back"])}
    if hair.get("subColor") is not None:
        feats["hair_sub_colour"] = {"colour": colour("hair_sub_colour", int(hair["subColor"]))}
    liner = section(("eyes", "eyeliner"))
    if liner.get("type"):
        feats["eye_area"] = {"option": 1}
        if liner.get("color") is not None:
            feats["eye_area"]["colour"] = colour("eye_area", int(liner["color"]))
    for f in feats.values():
        f["source"] = "manual"
    return feats


UNSURE_BELOW = 0.8


def build_spec(info: dict, read: dict | None, colours: dict | None = None) -> tuple[dict, list[str]]:
    """Spec from a page's numbers and what was read off its Features picture: parts (`read`) and
    colours (`colours`, palette indexes from tfb.portrait). The uploader's numbers win over both.
    Second value: warnings."""
    ins = info.get("instructions") or {}
    feats = to_features(info)
    notes: list[str] = []
    for feature, (option, score) in (read or {}).items():
        have = feats.setdefault(feature, {"source": "manual"})
        if have.get("option") is None:
            have["option"] = int(option)
            if score < UNSURE_BELOW:
                notes.append(f"{feature}: picked option {int(option) + 1} from the picture, but it isn't a clear match")
    for feature, index in (colours or {}).items():
        if feature == "hair" and feats.get("hair", {}).get("option") in NO_COLOUR_OPTIONS["hair"]:
            continue
        have = feats.setdefault(feature, {"source": "manual"})
        if "colour" not in have:
            have["colour"] = {"palette_index": int(index)}
            notes.append(f"{feature} colour read from the picture")
    if read is None:
        notes.append("no Features picture could be read, so only the numbers on the page are used")
    # Colours on parts nobody chose would land on the wrong screen; a tab needs its part chosen first.
    # None (option 0) is a choice: a new Mii has eyebrows and a nose, so leaving it out keeps them.
    for f in list(feats):
        if feats[f].get("option") is None and not (feats[f].get("colour") or feats[f].get("sliders")):
            del feats[f]
    # A part read as None has nothing to adjust.
    for f, e in feats.items():
        if e.get("option") == 0 and f not in ("face_shape", "ears", "hair", "hair_fringe", "hair_back"):
            e.pop("sliders", None)
            e.pop("relative", None)
            e.pop("colour", None)
    spec: dict = {"schema_version": 1, "name": info.get("name") or "Shared Mii", "subject_type": "person", "features": feats}
    if ins.get("height") is not None or ins.get("weight") is not None:
        spec["body"] = {"height": int(ins.get("height", 64)) - 64, "build": int(ins.get("weight", 64)) - 64}
    gender = str(info.get("gender") or "").lower()
    if gender in ("male", "female", "nonbinary", "non-binary"):
        spec["profile"] = {"gender": "non-binary" if gender.startswith("non") else gender,
                           "dating": [d.lower().replace("nonbinary", "non-binary") for d in ins.get("datingPreferences") or []]}
    pers = {k: int(v) + 1 for k, v in (ins.get("personality") or {}).items() if v is not None}
    if pers:
        spec["personality"] = {"sliders": pers}
    return spec, notes
