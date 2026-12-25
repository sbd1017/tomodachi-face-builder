"""Rebuild a Mii someone shared: .ltd file -> character spec.

A .ltd holds the game's own record of a Mii (CharInfoEx, 152 bytes) plus its face paint. Nothing is
written to the game: the numbers are turned into creator choices and entered with the normal driver.

The tables in config/part_ids.json were measured on the console: choose a part, read which number
the creator stored. The record's layout comes from the charinfo-ex project (MIT).
"""

from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

FIELDS = """fontRegion gender height build regionMove faceFlags facelineType facelineColor
wrinkle0 wrinkle0Scale wrinkle0Aspect wrinkle0X wrinkle0Y wrinkle1 wrinkle1Scale wrinkle1Aspect wrinkle1X wrinkle1Y
makeup0 makeup0Color makeup0Scale makeup0Aspect makeup0X makeup0Y makeup1 makeup1Color makeup1Scale makeup1Aspect makeup1X makeup1Y
hairType hairColor0 hairColor1 hairTypeFront hairTypeBack hairStyle earType earScale earY
eyeType eyeColor eyeScale eyeAspect eyeRotate eyeX eyeY eyeShadowColor
eyePupilType eyePupilScale eyePupilAspect eyePupilRotate eyePupilX eyePupilY
eyelashUpperType eyelashUpperScale eyelashUpperAspect eyelashUpperRotate eyelashUpperX eyelashUpperY
eyelashLowerType eyelashLowerScale eyelashLowerAspect eyelashLowerRotate eyelashLowerX eyelashLowerY
eyeStrokeUpperType eyeStrokeUpperScale eyeStrokeUpperAspect eyeStrokeUpperRotate eyeStrokeUpperX eyeStrokeUpperY
eyeStrokeLowerType eyeStrokeLowerScale eyeStrokeLowerAspect eyeStrokeLowerRotate eyeStrokeLowerX eyeStrokeLowerY
eyebrowType eyebrowColor eyebrowScale eyebrowAspect eyebrowRotate eyebrowX eyebrowY noseType noseScale noseY
mouthType mouthColor mouthScale mouthAspect mouthRotate mouthY beardType beardColor stubbleType stubbleColor
mustacheType mustacheColor mustacheScale mustacheAspect mustacheY glassType1 glassColor1 glassScale glassAspect glassY
glassType2 glassColor2 moleScale moleX moleY unkDefault45""".split()

# faceFlags bits
BANGS_MIRRORED, BACK_SUB_COLOUR, BANGS_SUB_COLOUR, EYE_AREA, LIP, MOUSTACHE_FLIP, MOLE = 2, 4, 8, 16, 32, 64, 128
TYING_VIA = 60  # a long back with all three tying styles (and the mirror button): tie it here, then pick a short back

COLOUR_FIELD = {"skin": "facelineColor", "hair": "hairColor0", "eyebrows": "eyebrowColor", "eyes": "eyeColor",
                "mouth": "mouthColor", "glasses": "glassColor1", "glasses_lens": "glassColor2",
                "facial_hair": "stubbleColor", "facial_hair_b": "mustacheColor", "facial_hair_c": "beardColor",
                "makeup": "makeup0Color", "cheeks": "makeup1Color", "eye_area": "eyeShadowColor"}
# Eye sub-tabs only exist while the eyes aren't None.
EYE_TABS = ("eyelashes_upper", "eyelashes_lower", "eyelids", "eye_bags", "eye_area", "eye_highlights")
SIMPLE = ("eyebrows", "eyes") + EYE_TABS + ("nose", "mouth", "ears", "glasses", "face_features", "face_features_lower",
                                             "facial_hair", "facial_hair_b", "facial_hair_c", "mole", "makeup", "cheeks")
# Options whose palette button is greyed out (seen on the console). Their stored colour is whatever the
# part had before, so an exact copy sets the colour on another option first (see colour_steps_first).
NO_COLOUR_OPTIONS = {"facial_hair": (1, 2, 3), "cheeks": (6,), "hair": (0,)}


class NotAMiiFile(ValueError):
    pass


def _text(b: bytes) -> str:
    """A stored UTF-16 name, without control characters (one file stores "Rick Sanche\\bz";
    the game shows it as "Rick Sanchez")."""
    t = b.decode("utf-16le", "replace").split("\0")[0]
    return "".join(ch for ch in t if ch.isprintable())


def parse_charinfo(d: bytes) -> dict:
    """The 152-byte CharInfoEx as {field: number}, plus its name."""
    if len(d) < 152:
        raise NotAMiiFile(f"only {len(d)} bytes")
    out: dict = {"name": _text(d[16:38])}
    o = 38
    for f in FIELDS:
        if f == "hairType":
            out[f] = struct.unpack_from("<H", d, o)[0]
            o += 2
        else:
            out[f] = d[o]
            o += 1
    return out


@dataclass
class SharedMii:
    char: dict
    name: str = ""
    canvas: bytes | None = None       # 256x256 RGBA, the face paint
    has_paint: bool = False
    extra: dict = field(default_factory=dict)


CANVAS_MARK = b"\xa3\xa3\xa3\xa3"
CANVAS_BYTES = 262144
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


def _canvas(data: bytes) -> bytes | None:
    """The compressed face paint after the record, or None. Files without paint have an empty section.
    The frame ends itself: the bytes after it (and any that look like a marker inside it) don't count."""
    at = data.find(CANVAS_MARK, 427)
    if at < 0 or data[at + 4:at + 8] != ZSTD_MAGIC:
        return None
    try:
        import zstandard
    except ImportError as exc:
        raise NotAMiiFile("reading face paint needs the zstandard package") from exc
    try:
        raw = zstandard.ZstdDecompressor().decompressobj().decompress(data[at + 4:])
    except zstandard.ZstdError as exc:
        raise NotAMiiFile("this file's face paint is damaged") from exc
    return raw if len(raw) == CANVAS_BYTES else None


def parse_ltd(data: bytes) -> SharedMii:
    if len(data) < 427 or data[4:8] != b"\x98\0\0\0":
        raise NotAMiiFile("this isn't a .ltd Mii file")
    char = parse_charinfo(data[8:160])
    name = _text(data[232:296]) or char["name"]
    mii = SharedMii(char=char, name=name)
    mii.extra["personality"] = list(struct.unpack_from("<5i", data, 160))
    mii.extra["rows"] = list(struct.unpack_from("<18i", data, 160))
    mii.extra["dating"] = [g for g, on in zip(("male", "female", "non-binary"), data[424:427]) if on]
    raw = _canvas(data)
    if raw:
        mii.canvas = raw
        mii.has_paint = any(raw[3::4])
    return mii


def _gob_table():
    """Where each byte of a 64x8-byte block sits in the console's graphics memory layout."""
    return [[((y & 6) << 5) + ((y & 1) << 4) + ((x & 32) << 3) + ((x & 16) << 1) + (x & 15) for x in range(64)] for y in range(8)]


def canvas_rgba(raw: bytes):
    """The canvas as a 256x256 RGBA array: unscrambled from graphics memory, colours brought back
    from the stored linear values. Checked against the pictures the sharing site shows."""
    import numpy as np

    gob = np.array(_gob_table())
    block = 16  # 16 x 8 rows to a block
    ys, xs = np.mgrid[0:256, 0:1024]
    rows = ys // 8
    where = ((rows // block) * 16 + xs // 64) * block * 512 + (rows % block) * 512 + gob[ys % 8, xs % 64]
    a = np.frombuffer(raw, dtype=np.uint8)[where].reshape(256, 256, 4).copy()
    a[..., :3] = np.round(255 * (a[..., :3] / 255.0) ** (1 / 2.2)).astype(np.uint8)
    a[a[..., 3] == 0] = 0
    return a


def save_paint(mii: SharedMii, path: Path, max_colours: int = 128) -> dict | None:
    """Write the face paint as a PNG, ready for the painter. The spec's face_paint block, or None."""
    if not mii.has_paint or mii.canvas is None:
        return None
    import numpy as np
    from PIL import Image

    a = canvas_rgba(mii.canvas)
    # The pen is solid, so a soft edge from an imported picture has to be either painted or not.
    a[a[..., 3] < 128] = 0
    a[a[..., 3] >= 128, 3] = 255
    Image.fromarray(a, "RGBA").save(path)
    n = len(np.unique(a[a[..., 3] > 0][:, :3], axis=0))
    return {"enabled": True, "image": str(path), "colours": min(n, max_colours), "smooth": 0, "cover_head": False}


SITE = "https://api.tomodachishare.com"
AGENT = "tfb-mii-rebuilder"


def mii_id_from(source: str) -> str | None:
    """The id in a TomodachiShare link, or a bare number."""
    import re

    s = source.strip()
    if s.isdigit():
        return s
    m = re.search(r"tomodachishare\.com/(?:api/)?mii/(\d+)", s)
    return m.group(1) if m else None


def fetch_shared(mii_id: str) -> tuple[bytes | None, dict]:
    """One Mii from TomodachiShare: its .ltd (None if it has no file) and its page's details."""
    import urllib.request

    def get(url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": AGENT})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()

    info = json.loads(get(f"{SITE}/api/mii/{mii_id}/info"))
    data = get(f"{SITE}/mii/{mii_id}/download") if info.get("isFromSaveFile") else None
    return data, info


def file_slug(name: str) -> str:
    """The name as a file name. Names in other alphabets lose their letters, so they get a mark of their own: without
    it every such Mii was saved as shared-mii, each over the last."""
    import unicodedata
    import zlib

    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "mii"
    lost = any(ord(c) > 127 and c.isalpha() for c in unicodedata.normalize("NFKD", name))
    return f"{slug}-{zlib.crc32(name.encode()):08x}" if lost else slug


def search_words(words: str) -> str:
    """The words as TomodachiShare's search takes them: plain letters, numbers, spaces and - _ ' only, 64 at most. It
    answers 400 to anything else ("harley & joker", "café"). ValueError when nothing is left."""
    import unicodedata

    plain = "".join(c for c in unicodedata.normalize("NFKD", words.replace("\u2019", "'")) if not unicodedata.combining(c))
    out = " ".join(re.sub(r"[^A-Za-z0-9 _'.-]+", " ", plain).split())[:64].strip()
    if not out:
        raise ValueError("TomodachiShare's search only takes the letters A to Z and numbers. Find the Mii on the site and "
                         "paste its address instead.")
    return out


def search(words: str, limit: int = 10) -> list[dict]:
    """Switch Miis on TomodachiShare matching the words: those with a file first, then by likes."""
    import time
    import urllib.parse
    import urllib.request

    words = search_words(words)

    def page(extra: str) -> list[dict]:
        url = f"{SITE}/api/mii/list?q={urllib.parse.quote(words)}&platform=SWITCH&sort=likes&limit={limit}{extra}"
        req = urllib.request.Request(url, headers={"User-Agent": AGENT})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read()).get("miis") or []

    exact = page("&isFromSaveFile=true")
    time.sleep(1)  # the site limits fast callers
    seen = {m["id"] for m in exact}
    rows = [{**m, "exact": True} for m in exact]
    rows += [{**m, "exact": False} for m in page("") if m["id"] not in seen]
    return rows[:limit]


def fetch_image(mii_id: str, kind: str) -> bytes | None:
    """A Mii's picture from TomodachiShare (features, facepaint, mii), or None if it has none."""
    import urllib.error
    import urllib.request

    req = urllib.request.Request(f"{SITE}/mii/{mii_id}/image?type={kind}", headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


# Where the creator keeps the Mii it's editing, relative to the game's heap, in game build
# b39fef373fb12154. Read only. Tried in order; the first has height and build live.
RECORD_AT = (0xBA3F53A4, 0x8A925E40, 0xBA723BC0, 0xBA725620)


def read_live(bot, want: dict, tables: dict) -> dict | None:
    """The record in the creator's memory that best matches `want`, or None if none looks like it."""
    rel = relevant_fields(want, tables)
    best, score = None, 0
    for addr in RECORD_AT:
        try:
            reply = bot.send(f"peek 0x{addr:X} 152", expect_reply=True, reply_timeout=20)
            got = parse_charinfo(bytes.fromhex((reply or "").strip()))
        except (ValueError, OSError, NotAMiiFile):
            continue
        n = sum(want[f] == got.get(f) for f in rel)
        if n > score:
            best, score = got, n
    return best if rel and score >= len(rel) * 0.6 else None


def load_tables(root: Path | None = None) -> dict:
    from . import config as cfg

    root = root or cfg.ROOT
    return json.loads((root / "config" / "part_ids.json").read_text(encoding="utf-8"))


def _option(tables: dict, feature: str, values: list[int]) -> int | None:
    rows = tables["options"][feature]["table"]
    try:
        return rows.index(values)
    except ValueError:
        return None


def _key_values(tables: dict, feature: str, char: dict) -> list[int]:
    out = []
    for k in tables["options"][feature]["key"]:
        out.append((1 if char["faceFlags"] & int(k[4:]) else 0) if k.startswith("flag") else char[k])
    return out


def slider_position(sl: dict, raw: int) -> int:
    """Right-button presses from the left limit that give this stored value."""
    delta = (raw - sl["k"]) * sl["sign"]
    return delta % sl["ring"] if sl.get("ring") else delta


def wrap_presses(sl: dict, want: int, have: int) -> int:
    n = sl["wrap"]
    d = (want - have) % n
    if d > n // 2:
        d -= n
    return d * sl["sign"]


def ring_presses(sl: dict, want: int, have: int, other_way: bool = False) -> int:
    """Eye details store an offset from the eye shape's own default, wrapped round. Where the buttons'
    limits fall depends on the eye shape, so the short way round is only the likely one: reading the
    record back shows when it was blocked, and then it's the other way."""
    n = sl["ring"]
    d = (want - have) % n
    if d > n // 2:
        d -= n
    if other_way and d:
        d += n if d < 0 else -n
    return d * sl["sign"]


def apply_option(tables: dict, feature: str, option: int, state: dict) -> None:
    """What choosing an option does to the record, as measured."""
    opt = tables["options"][feature]
    for k, v in zip(opt["key"], opt["table"][option]):
        if k.startswith("flag"):
            bit = int(k[4:])
            state["faceFlags"] = (state["faceFlags"] | bit) if v else (state["faceFlags"] & ~bit)
        else:
            state[k] = (v | (state[k] & 3)) if k == "hairStyle" else v
    side = (opt.get("side") or [{}] * (option + 1))[option]
    for k, v in side.items():
        if k == "flags":
            mask = opt["flag_mask"]
            state["faceFlags"] = (state["faceFlags"] & ~mask) | v
        else:
            state[k] = v


def colour_choice(tables: dict, raw: int, palette: dict | None = None, skin: bool = False) -> dict | None:
    cols = tables["colours"]
    if skin and raw in cols["skin_presets"]:
        return {"palette_index": 100 + cols["skin_presets"].index(raw)}
    if raw in cols["grid"]:
        i = cols["grid"].index(raw)
        c = {"palette_index": i}
        if palette and i in palette:
            c["hex"] = palette[i]
        return c
    return None


@dataclass
class Conversion:
    spec: dict
    gaps: list[str]


def colour_via(tables: dict, feature: str) -> int:
    """An option of this part whose palette works: not None, not greyed out."""
    off = NO_COLOUR_OPTIONS.get(feature, ())
    return next(o for o in range(1, len(tables["options"][feature]["table"])) if o not in off)


def mirror_steps(tables: dict, feature: str, option: int | None) -> dict:
    """How to mirror a part. Some options grey out the mirror button, but the setting carries over
    from the option before, so mirror one that has it first (measured on the console)."""
    off = (tables.get("mirror_off") or {}).get(feature) or []
    if option is None or option not in off:
        return {"flip": True}
    via = next(o for o in range(len(tables["options"][feature]["table"])) if o not in off)
    return {"mirror_first": via}


def to_spec(char: dict, tables: dict, palette: dict | None = None, name: str = "") -> Conversion:
    """Turn a stored record into creator choices. `gaps` names anything that can't be reached."""
    gaps: list[str] = []
    state = dict(tables["base"])
    feats: dict[str, dict] = {}

    def want_colour(feature: str, skin: bool = False, into: str | None = None) -> None:
        fld = COLOUR_FIELD[feature]
        if char[fld] == state[fld]:
            return
        c = colour_choice(tables, char[fld], palette, skin)
        if c is None:
            gaps.append(f"{feature} colour {char[fld]}")
            return
        feats.setdefault(into or feature, {})["colour"] = c
        state[fld] = char[fld]

    def choose(feature: str, values: list[int]) -> int | None:
        opt = _option(tables, feature, values)
        if opt is None:
            gaps.append(f"{feature} {values}")
            return None
        if _key_values(tables, feature, state) != values or feature in ("face_shape", "hair", "hair_fringe", "hair_back"):
            feats.setdefault(feature, {})["option"] = opt
        apply_option(tables, feature, opt, state)
        return opt

    choose("face_shape", [char["facelineType"]])
    want_colour("skin", skin=True)

    # Hair: a set, or a fringe and a back piece. The colour lives on the first tab either way.
    want_colour("hair")
    sets = [r[0] for r in tables["options"]["hair"]["table"]]
    flags = char["faceFlags"]
    tabs: list[int] = []
    if char["hairType"] in sets:
        if choose("hair", [char["hairType"]]) in NO_COLOUR_OPTIONS["hair"] and "colour" in feats.get("hair", {}):
            # Bald has no palette, so colour another set first; the colour carries over.
            feats["hair"]["colour_first"] = {"via": colour_via(tables, "hair"), "colour": feats["hair"].pop("colour")}
        if flags & BANGS_MIRRORED:
            feats["hair"].update(mirror_steps(tables, "hair", feats["hair"].get("option")))
        if flags & BACK_SUB_COLOUR:
            tabs.append(0)
    else:
        opt = choose("hair_fringe", [char["hairTypeFront"]])
        if flags & BANGS_MIRRORED:
            feats.setdefault("hair_fringe", {}).update(mirror_steps(tables, "hair_fringe", opt))
        back = [char["hairType"], char["hairTypeBack"], char["hairStyle"] & 12]
        choose("hair_back", back)
        tie = char["hairStyle"] & 3
        if tie:
            hb = feats.setdefault("hair_back", {})
            hb["tying"] = {3: 1, 1: 2, 2: 2}[tie]
            if tie == 2:
                hb["flip"] = True
        state["hairStyle"] = char["hairStyle"]
        if flags & BANGS_SUB_COLOUR:
            tabs.append(1)
        if flags & BACK_SUB_COLOUR:
            tabs.append(2)
    if tabs:
        c = colour_choice(tables, char["hairColor1"], palette)
        if c is None:
            gaps.append(f"hair sub colour {char['hairColor1']}")
        else:
            feats["hair_sub_colour"] = {"colour": c, "tabs": tabs}

    no_eyes = char["eyeType"] == tables["options"]["eyes"]["table"][0][0]
    for feature in SIMPLE:
        if feature in EYE_TABS and no_eyes:
            continue
        opt = choose(feature, _key_values(tables, feature, char))
        if opt is None:
            continue
        is_none = opt == 0 and feature not in ("ears",)
        if feature in COLOUR_FIELD and not is_none:
            if opt not in NO_COLOUR_OPTIONS.get(feature, ()):
                want_colour(feature)
            elif char[COLOUR_FIELD[feature]] != state[COLOUR_FIELD[feature]]:
                c = colour_choice(tables, char[COLOUR_FIELD[feature]], palette)
                if c is None:
                    gaps.append(f"{feature} colour {char[COLOUR_FIELD[feature]]}")
                else:
                    feats.setdefault(feature, {})["colour_first"] = {"via": colour_via(tables, feature), "colour": c}
                    state[COLOUR_FIELD[feature]] = char[COLOUR_FIELD[feature]]
        sl_map = tables["sliders"].get(feature) or {}
        if is_none or (feature == "ears" and opt == 0):
            continue
        moves: dict[str, int] = {}
        for sid, sl in sl_map.items():
            fld = sl["field"]
            if char[fld] == state[fld]:
                continue
            if sl.get("wrap"):
                moves[sid] = wrap_presses(sl, char[fld], state[fld])
            elif sl.get("ring"):
                moves[sid] = ring_presses(sl, char[fld], state[fld])
            else:
                have, want = slider_position(sl, state[fld]), slider_position(sl, char[fld])
                # A slider's far end moves with the part chosen, so the measured range is only a guide:
                # press anyway, and reading the record back says whether it got there.
                moves[sid] = want - have
        if moves:
            f = feats.setdefault(feature, {})
            f["sliders"] = moves
            f["relative"] = True
    if char["glassType2"] and char["glassType1"]:
        want_colour("glasses_lens")
    # Toggles that aren't part choices.
    if (char["faceFlags"] ^ state["faceFlags"]) & LIP and char["mouthType"] != tables["options"]["mouth"]["table"][0][0]:
        feats.setdefault("mouth", {})["lip_toggle"] = True
    if char["faceFlags"] & MOUSTACHE_FLIP and char["mustacheType"]:
        feats.setdefault("facial_hair_b", {})["upside_down"] = True
    for f in feats.values():
        f["source"] = "manual"
    spec = {"name": name or char.get("name") or "Shared Mii", "features": feats}
    return Conversion(spec=spec, gaps=gaps)


# The file's order for the five personality rows, as the tools that import .ltd files into the game read
# it (TomodachiShare's reader). The game screen calls "thinking" Attitude. Searching the creator's memory
# while setting them didn't find where it keeps them, so this isn't checked on the console.
PERSONALITY_ORDER = ("thinking", "energy", "speech", "overall", "movement")
GENDER_NAMES = ("male", "female", "non-binary")


def profile_of(mii: SharedMii, today=None) -> dict:
    """Spec fields for the screens after the face. Body sliders count presses from the default (64).

    The 18 numbers at 160: rows 0-4 personality, 5 depth, 6 speed, 7 melody (0-5), 8 pitch, 9 rise and
    fall (-25..25), 14 birth year, 15 day, 16 fixed age, 17 month. The voice rows were checked against
    the console's Simple presets: 33 of 370 files match one exactly this way, 5 at most any other way.
    A birth year means the Mii ages; a fixed age with no year means Don't age; neither leaves the age
    empty (the game then asks child or adult; which one isn't known, so adult). Month 0: no birthday."""
    import datetime

    char = mii.char
    gender = GENDER_NAMES[char["gender"]] if char["gender"] < 3 else "non-binary"
    out: dict = {"body": {"height": char["height"] - 64, "build": char["build"] - 64},
                 "profile": {"gender": gender, "dating": mii.extra.get("dating") or []}}
    rows = mii.extra.get("personality") or []
    if len(rows) == 5 and all(1 <= v <= 8 for v in rows):
        out["personality"] = {"sliders": dict(zip(PERSONALITY_ORDER, rows))}
    r = mii.extra.get("rows") or []
    if len(r) == 18:
        voice = {"speed": r[6], "pitch": r[8], "depth": r[5], "rise": r[9] + 25, "melody": r[7] + 1}
        if all(0 <= voice[k] <= 50 for k in ("speed", "pitch", "depth", "rise")) and 1 <= voice["melody"] <= 6:
            out["profile"]["voice_custom"] = voice
        year, day, age, month = r[14], r[15], r[16], r[17]
        has_day = 1 <= month <= 12 and 1 <= day <= 31
        out["birthday"] = {"day": day, "month": month} if has_day else None
        if year != -1:
            today = today or datetime.date.today()
            passed = has_day and (month, day) <= (today.month, today.day)
            out["profile"]["age"] = max(today.year - year - (0 if passed or not has_day else 1), 0)
        elif age != -1:
            out["profile"]["age"] = age
            out["profile"]["dont_age"] = True
        else:
            out["profile"]["age"] = None
    return out


def visible_flags(char: dict, tables: dict) -> int:
    """faceFlags without leftovers: a set has no fringe, so a fringe tick stored with one doesn't show."""
    flags = char["faceFlags"]
    if char["hairType"] in [r[0] for r in tables["options"]["hair"]["table"]]:
        flags &= ~BANGS_SUB_COLOUR
    return flags


def relevant_fields(char: dict, tables: dict) -> list[str]:
    """The fields that decide how this Mii looks: unused parts' leftovers are left out."""
    skip = {"fontRegion", "gender", "regionMove", "unkDefault45", "height", "build"}
    o = tables["options"]
    sets = [r[0] for r in o["hair"]["table"]]
    if char["hairType"] in sets:
        skip |= {"hairTypeFront", "hairTypeBack", "hairStyle"}

    def unused(type_val: int, none_val: int, names: list[str]) -> None:
        if type_val == none_val:
            skip.update(names)

    prefix = lambda p: [f for f in FIELDS if f.startswith(p)]
    unused(char["eyeType"], o["eyes"]["table"][0][0], prefix("eye"))
    for t, p in (("eyelashUpperType", "eyelashUpper"), ("eyelashLowerType", "eyelashLower"),
                 ("eyeStrokeUpperType", "eyeStrokeUpper"), ("eyeStrokeLowerType", "eyeStrokeLower"),
                 ("eyePupilType", "eyePupil")):
        unused(char[t], 0, prefix(p))
    unused(char["eyebrowType"], o["eyebrows"]["table"][0][0], prefix("eyebrow"))
    unused(char["noseType"], o["nose"]["table"][0][0], prefix("nose"))
    unused(char["mouthType"], o["mouth"]["table"][0][0], prefix("mouth"))
    unused(char["glassType1"], 0, prefix("glass"))
    if not char["glassType2"]:
        skip.add("glassColor2")
    unused(char["wrinkle0"], 0, prefix("wrinkle0"))
    unused(char["wrinkle1"], 0, prefix("wrinkle1"))
    unused(char["makeup0"], 0, prefix("makeup0"))
    unused(char["makeup1"], 0, prefix("makeup1"))
    unused(char["stubbleType"], 0, ["stubbleColor"])
    unused(char["beardType"], 0, ["beardColor"])
    unused(char["mustacheType"], 0, prefix("mustache"))
    if not char["faceFlags"] & MOLE:
        skip.update(prefix("mole"))
    if not char["faceFlags"] & EYE_AREA:
        skip.add("eyeShadowColor")
    if not visible_flags(char, tables) & (BACK_SUB_COLOUR | BANGS_SUB_COLOUR):
        skip.add("hairColor1")
    if char["earType"] == 0:
        skip.update(["earScale", "earY"])
    return [f for f in FIELDS if f not in skip]


def compare(want: dict, got: dict, tables: dict) -> list[str]:
    """Differences that matter, as text."""
    out = []
    for f in relevant_fields(want, tables):
        if f == "faceFlags":
            have = dict(want, faceFlags=got.get(f, 0))
            if visible_flags(want, tables) != visible_flags(have, tables):
                out.append(f"{f}: wanted {want[f]}, got {got.get(f)}")
        elif want[f] != got.get(f):
            out.append(f"{f}: wanted {want[f]}, got {got.get(f)}")
    return out


@lru_cache(maxsize=1)
def _presets() -> dict:
    from . import config as cfg

    return cfg.load_yaml(cfg.PALETTE).get("presets") or {}


def grid_preset(feature: str, index: int) -> int:
    """The grid colour a part's preset (palette_index 100+) is: only skin has colours of its own."""
    return _presets()[feature][index - 100]


def _hair_tab(spec: dict) -> int:
    from .planner import hair_tab

    return int(hair_tab(spec)["index"])


def correction(spec: dict, want: dict, got: dict, tables: dict, blocked: set[str] | None = None) -> dict:
    """A small spec that puts right what reading the record back found wrong, from where it is now.
    `blocked`: fields an earlier correction couldn't move, which need the other way round."""
    feats: dict[str, dict] = {}
    slider_of = {sl["field"]: (f, sid, sl) for f, sls in tables["sliders"].items() for sid, sl in sls.items()}
    colour_of = {v: k for k, v in COLOUR_FIELD.items()}
    key_of = {k: f for f, o in tables["options"].items() for k in o["key"] if not k.startswith("flag")}
    done = []
    wrong = {x.split(":")[0] for x in compare(want, got, tables)}
    for fld in relevant_fields(want, tables):
        if fld not in wrong:
            continue
        if fld in slider_of:
            f, sid, sl = slider_of[fld]
            if sl.get("wrap"):
                v = wrap_presses(sl, want[fld], got[fld])
            elif sl.get("ring"):
                v = ring_presses(sl, want[fld], got[fld], other_way=fld in (blocked or ()))
            else:
                v = slider_position(sl, want[fld]) - slider_position(sl, got[fld])
            e = feats.setdefault(f, {"relative": True, "no_reset": True, "sliders": {}})
            e.setdefault("sliders", {})[sid] = v
            e.update(relative=True, no_reset=True)
        elif fld in colour_of:
            c = colour_choice(tables, want[fld], skin=fld == "facelineColor")
            f = colour_of[fld]
            opt = _option(tables, f, _key_values(tables, f, want)) if f in tables["options"] else None
            if c and opt in NO_COLOUR_OPTIONS.get(f, ()):
                feats.setdefault(f, {}).update(colour_first={"via": colour_via(tables, f), "colour": c}, option=opt)
            elif c:
                feats.setdefault(f, {})["colour"] = c
                if f == "hair":  # on its own, the hair palette is only live on the tab in use
                    feats[f]["tabs"] = [_hair_tab(spec)]
        elif fld == "hairColor1":
            sub = spec["features"].get("hair_sub_colour")
            if sub:
                feats["hair_sub_colour"] = sub if sub.get("tabs") else {**sub, "tabs": [_hair_tab(spec)]}
        elif fld == "hairStyle":
            hb = spec["features"].get("hair_back") or {}
            if hb.get("tying") is not None:
                # Pressed directly and still off: the back may be a short one, whose tying styles are
                # greyed out. Tie a long back first; the tying style carries over to the short one.
                fix = feats.setdefault("hair_back", {})
                fix["tying_via"] = {"option": TYING_VIA, "tying": hb["tying"], "flip": bool(hb.get("flip"))}
                if hb.get("option") is not None:
                    fix.setdefault("option", hb["option"])
        elif fld == "faceFlags":
            bits = want[fld] ^ got[fld]
            if bits & LIP:
                feats.setdefault("mouth", {})["lip_toggle"] = True
            if bits & MOUSTACHE_FLIP and want[fld] & MOUSTACHE_FLIP:
                feats.setdefault("facial_hair_b", {})["upside_down"] = True
            if bits & BANGS_MIRRORED:
                if "hair" in spec["features"]:
                    opt = _option(tables, "hair", [want["hairType"]])
                    m = mirror_steps(tables, "hair", opt)
                    feats.setdefault("hair", {}).update(m)
                    if "mirror_first" in m:
                        feats["hair"]["option"] = opt
                else:
                    opt = _option(tables, "hair_fringe", [want["hairTypeFront"]])
                    m = mirror_steps(tables, "hair_fringe", opt)
                    feats.setdefault("hair_fringe", {}).update(m)
                    if "mirror_first" in m:
                        feats["hair_fringe"]["option"] = opt
            if bits & (BACK_SUB_COLOUR | BANGS_SUB_COLOUR) and spec["features"].get("hair_sub_colour"):
                sub = spec["features"]["hair_sub_colour"]
                feats["hair_sub_colour"] = sub if sub.get("tabs") else {**sub, "tabs": [_hair_tab(spec)]}
            if bits & EYE_AREA:
                feats.setdefault("eye_area", {})["option"] = 1 if want[fld] & EYE_AREA else 0
            if bits & MOLE:
                feats.setdefault("mole", {})["option"] = 1 if want[fld] & MOLE else 0
        elif fld in key_of:
            f = key_of[fld]
            opt = _option(tables, f, _key_values(tables, f, want))
            if opt is not None:
                feats.setdefault(f, {})["option"] = opt
        done.append(fld)
    return {"features": feats}


def enter_and_check(bot, spec: dict, want: dict, tables: dict, menu_map: dict, palettes: dict | None, run, tries: int = 3,
                    start: str | None = None) -> tuple[list[str], int]:
    """Enter the parts with `run(steps)`, read the record back, and correct what's off.
    `start` carries on a copy that stopped: only the parts from there on are entered, and the read-back puts right
    anything before it that isn't as the file has it.
    Returns (what's still different, or ["unread"] if the memory couldn't be read; corrections made)."""
    from .planner import plan

    parts = [k for k in menu_map["order"] if k in spec["features"]]
    if start in parts:
        parts = parts[parts.index(start):]
    run(plan(spec, menu_map, only=parts, palettes=palettes))
    fixes = 0
    blocked: set[str] = set()
    before: dict | None = None
    ring_fields = {sl["field"] for sls in tables["sliders"].values() for sl in sls.values() if sl.get("ring")}
    for _ in range(tries):
        got = read_live(bot, want, tables)
        if got is None:
            return ["unread"], fixes
        diffs = compare(want, got, tables)
        if not diffs:
            return [], fixes
        # A slider that ran into its limit: the first pass (or last correction) went the wrong way.
        # (A lost press would also land here: going the long way round fixes that too, if slowly.)
        for fld in relevant_fields(want, tables):
            if fld in ring_fields and want[fld] != got.get(fld):
                # Near the target after a lost press, the short way still works; far off means blocked.
                sl = next(sl for sls in tables["sliders"].values() for sl in sls.values() if sl["field"] == fld)
                short = abs(ring_presses(sl, want[fld], got[fld]))
                if short > 2 or (before is not None and before.get(fld) == got.get(fld)):
                    blocked.add(fld)
                elif before is not None:
                    # It moved, so nothing stopped it: what's left is a dropped press, put right the short way
                    # (going round again would only run back into the limit; seen 2026-11-09).
                    blocked.discard(fld)
        fix = correction(spec, want, got, tables, blocked)
        if not fix["features"]:
            return diffs, fixes
        fixes += 1
        before = dict(got)
        run(plan(fix, menu_map, only=[k for k in menu_map["order"] if k in fix["features"]], palettes=palettes))
    got = read_live(bot, want, tables)
    return (compare(want, got, tables) if got else ["unread"]), fixes


def simulate(spec: dict, tables: dict) -> dict:
    """What the record should hold after the spec is entered, from the measured tables."""
    state = dict(tables["base"])
    cols = tables["colours"]

    def raw_colour(c: dict, feature: str) -> int:
        i = int(c["palette_index"])
        if i < 100:
            return cols["grid"][i]
        if feature == "skin":
            return cols["skin_presets"][i - 100]
        return cols["grid"][grid_preset(feature, i)]  # other parts' presets are grid colours

    feats = spec["features"]
    for feature, f in feats.items():
        if feature in ("hair_sub_colour",):
            continue
    order = ["face_shape", "skin", "hair", "hair_fringe", "hair_back", "hair_sub_colour", *SIMPLE, "glasses_lens"]
    for feature in order:
        f = feats.get(feature)
        if not f:
            continue
        if f.get("option") is not None:
            apply_option(tables, feature, int(f["option"]), state)
        if f.get("colour_first") and feature in COLOUR_FIELD:
            state[COLOUR_FIELD[feature]] = raw_colour(f["colour_first"]["colour"], feature)
        if f.get("colour") and feature in COLOUR_FIELD:
            state[COLOUR_FIELD[feature]] = raw_colour(f["colour"], feature)
        if feature == "hair_sub_colour":
            state["hairColor1"] = raw_colour(f["colour"], feature)
            for tab in f.get("tabs") or [_hair_tab(spec)]:  # the planner ticks the tab in use
                state["faceFlags"] |= BANGS_SUB_COLOUR if tab == 1 else BACK_SUB_COLOUR
        for sid, v in (f.get("sliders") or {}).items():
            sl = tables["sliders"][feature][sid]
            if not f.get("relative") and not sl.get("wrap"):
                # Presses from the left limit, as the planner enters them (an uploader's typed numbers).
                raw = sl["k"] + v * sl["sign"]
                state[sl["field"]] = raw % sl["ring"] if sl.get("ring") else raw
            elif sl.get("wrap"):
                state[sl["field"]] = (state[sl["field"]] + v * sl["sign"]) % sl["wrap"]
            else:
                state[sl["field"]] = (state[sl["field"]] + v * sl["sign"]) % sl["ring"] if sl.get("ring") else state[sl["field"]] + v * sl["sign"]
        if feature == "hair_back":
            if f.get("tying_via"):
                f = {**f, **{k: f["tying_via"][k] for k in ("tying", "flip")}}
            if f.get("tying") is not None:
                state["hairStyle"] = (state["hairStyle"] & 12) | {0: 0, 1: 3, 2: 1}[int(f["tying"])]
                if f.get("flip"):
                    state["hairStyle"] = (state["hairStyle"] & 12) | 2
        elif f.get("flip") or f.get("mirror_first") is not None:
            state["faceFlags"] ^= BANGS_MIRRORED
        if f.get("lip_toggle"):
            state["faceFlags"] ^= LIP
        if f.get("upside_down"):
            state["faceFlags"] |= MOUSTACHE_FLIP
    return state
