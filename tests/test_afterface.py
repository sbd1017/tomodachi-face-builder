"""The screens after the face, against a small stand-in that shows each screen's sample points."""

import pytest
from PIL import Image

from mock_sysbot import MockSysBot
from tfb.afterface import AfterFace, AfterFaceError, missing_key
from tfb.sysbot import SysBot

ORDER = ["body", "keyboard", "name", "gender", "pronouns", "dating", "outfit", "birthday", "voice", "family",
         "personality", "summary", "island"]


class AfterSim:
    def __init__(self, menu_map):
        self.c = menu_map["after_face"]
        self.screen = "body"
        self.log = []
        self.taps = []
        self.keyboard_plus = 0
        self.gender_row = 0
        self.from_gender = False
        self.ask_adult = False  # the birthday's age was left empty
        self.custom = False
        self.vrow = 0
        self.vpos = {"speed": 25, "pitch": 28, "depth": 28, "rise": 30}
        self.lose = 0  # right presses on a voice slider to drop, to test the read-back

    def go(self):
        self.screen = ORDER[ORDER.index(self.screen) + 1]

    def command(self, line):
        p = line.split()
        if p[0] == "touch":
            self.taps.append((int(p[1]), int(p[2])))
        if p[0] == "press" and p[1] == "DLEFT" and self.screen == "voice" and self.custom and self.vrow < 4:
            self.vpos[list(self.vpos)[self.vrow]] = 0
        if p[0] != "click":
            return
        b = p[1]
        self.log.append((self.screen, b))
        s = self.screen
        if s == "voice" and b == "R":
            self.custom = True
        if s == "voice" and self.custom and b == "DDOWN":
            self.vrow += 1
        if s == "voice" and self.custom and b == "DRIGHT" and self.vrow < 4:
            if self.lose:
                self.lose -= 1
            else:
                key = list(self.vpos)[self.vrow]
                self.vpos[key] = min(self.vpos[key] + 1, 50)
        if s == "birthday" and b == "PLUS" and self.ask_adult:
            self.screen = "child_adult"
            return
        if s == "child_adult" and b == "A":
            self.screen = "voice"
            return
        if s == "gender" and b == "DDOWN":
            self.gender_row += 1
        if s == "gender" and b == "X":
            self.screen, self.from_gender = "dating", True
        elif s == "gender" and b == "PLUS" and self.gender_row < 2:  # male and female skip three screens
            self.screen = "birthday"
        elif s == "dating" and b == "PLUS" and self.from_gender:
            self.screen, self.from_gender = "gender", False
        elif s == "keyboard" and b == "PLUS":
            self.keyboard_plus += 1
            if self.keyboard_plus == 2:
                self.go()
        elif b == "PLUS" and s in ("body", "name", "gender", "dating", "birthday", "voice", "personality", "summary"):
            self.go()
        elif b == "A" and s in ("pronouns", "outfit", "family"):
            self.go()

    def render(self, _commands=None):
        img = Image.new("RGB", (1280, 720), (10, 10, 10))
        for x, y, r, g, b in self.c["screens"].get(self.screen, []):
            img.paste((r, g, b), (x - 4, y - 4, x + 5, y + 5))  # big enough to survive the JPEG
        if self.screen == "voice" and self.custom:
            vc = self.c["voice_custom"]
            for key, y in vc["rows"].items():
                x = round(vc["x0"] + vc["step"] * self.vpos[key])
                img.paste((255, 255, 255), (x - 11, y - 26, x + 12, y - 2))
        return img


SPEC = {"name": "Ada Li", "birthday": {"day": 3, "month": 11}, "body": {"height": -2, "build": 1},
        "profile": {"gender": "female", "pronouns": "she", "voice_preset": [1, 2], "dont_age": True},
        "personality": {"sliders": {"movement": 7, "speech": 2, "energy": 2, "thinking": 3, "overall": 8}}}


def run(menu_map, reply, spec=SPEC):
    sim = AfterSim(menu_map)
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            added = AfterFace(bot, menu_map, out=lambda s: None, ask=lambda p: reply).run(spec)
        finally:
            bot.close()
    return sim, added


def pressed(sim, screen):
    return [b for s, b in sim.log if s == screen]


def test_stops_on_the_summary_without_a_typed_add(menu_map):
    sim, added = run(menu_map, "")
    assert not added and sim.screen == "summary"
    assert "PLUS" not in pressed(sim, "summary")


def test_adds_only_on_add(menu_map):
    sim, added = run(menu_map, "add")
    assert added and sim.screen == "island"


def test_enters_what_the_spec_says(menu_map):
    sim, _ = run(menu_map, "")
    assert pressed(sim, "body") == ["DLEFT", "DLEFT", "DDOWN", "DRIGHT", "PLUS"]
    assert pressed(sim, "gender") == ["DDOWN", "A", "PLUS"]
    assert pressed(sim, "pronouns") == [] and pressed(sim, "outfit") == []  # only for non-binary
    assert pressed(sim, "birthday") == ["DLEFT"] + ["DUP"] * 3 + ["DRIGHT"] + ["DUP"] * 10 + ["DRIGHT", "DUP", "DRIGHT", "A", "PLUS"]
    assert pressed(sim, "voice") == ["DDOWN", "DRIGHT", "DRIGHT", "A", "PLUS"]
    assert pressed(sim, "family") == ["DDOWN", "A"]
    p = pressed(sim, "personality")
    assert p.count("A") == 5 and p[-1] == "PLUS"


def test_non_binary_gets_the_extra_screens(menu_map):
    spec = {**SPEC, "profile": {"gender": "non-binary", "pronouns": "she", "outfit": "either"}}
    sim, _ = run(menu_map, "", spec)
    assert pressed(sim, "gender") == ["DDOWN", "DDOWN", "A", "PLUS"]
    assert pressed(sim, "pronouns") == ["DDOWN", "A"]
    assert pressed(sim, "dating") == ["PLUS"]
    assert pressed(sim, "outfit") == ["DRIGHT", "A"]


def test_dating_is_behind_x_for_male_and_female(menu_map):
    spec = {**SPEC, "profile": {**SPEC["profile"], "dating": []}}
    sim, _ = run(menu_map, "", spec)
    assert pressed(sim, "gender") == ["DDOWN", "A", "X", "PLUS"]
    assert pressed(sim, "dating") == ["PLUS"]


def test_types_the_name_with_shift_and_space(menu_map):
    sim, _ = run(menu_map, "")
    kb = menu_map["after_face"]["keyboard"]
    shift, space = tuple(kb["shift"]), tuple(kb["space"])
    assert sim.taps.count(shift) == 2 and sim.taps.count(space) == 1
    assert sim.taps[0] == shift and sim.taps[1] == (100, 492)  # A
    assert sim.taps[2] == (292, 492) and sim.taps[3] == (100, 492)  # d, a


def test_a_wrong_screen_stops_it(menu_map):
    sim = AfterSim(menu_map)
    sim.screen = "family"
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            with pytest.raises(AfterFaceError, match="expected the body screen"):
                AfterFace(bot, menu_map, out=lambda s: None, ask=lambda p: "add").run(SPEC)
        finally:
            bot.close()
    assert not sim.log


def test_names_it_cannot_type_are_refused(menu_map):
    kb = menu_map["after_face"]["keyboard"]
    assert missing_key("Mitzï", kb) is None  # ï is on the accent page
    assert missing_key("Ada Li", kb) is None
    assert missing_key("ミク", kb) == "ミ"


def test_punctuation_and_accents_switch_pages_and_come_back(menu_map):
    from tfb.afterface import key_taps
    kb = menu_map["after_face"]["keyboard"]
    tab = {p: tuple(v["tab"]) for p, v in kb["pages"].items()}
    # - and . are on the ABC page: no page change
    assert tab["symbols"] not in key_taps("Spider-Man", kb) and len(key_taps("Mr. Boss", kb)) == len("Mr. Boss") + 2
    # é is on the first accent page, then back to ABC for the rest
    assert key_taps("Sé", kb) == [tuple(kb["shift"]), (196, 492), tab["accents"], (868, 428)]
    assert key_taps("éa", kb)[2:] == [tab["abc"], (100, 492)]
    # & is only on #+=; staying there for a second &, and the symbols page's - is used while there
    assert key_taps("M&&-", kb) == [tuple(kb["shift"]), (676, 556), tab["symbols"], (676, 428), (676, 428), (1060, 364)]
    # capitals of accented letters: Shift, then the small letter's key
    assert key_taps("Á", kb) == [tab["accents"], tuple(kb["shift"]), (196, 364)]


def test_a_name_it_cannot_type_is_left_to_you_and_it_carries_on(menu_map):
    sim = AfterSim(menu_map)
    asked = []

    def ask(prompt):
        asked.append(prompt)
        if sim.screen == "keyboard" and len(asked) == 1:
            return ""  # pressed Enter too early: it asks again
        if sim.screen == "keyboard":
            sim.screen = "name"  # you typed it and pressed OK
        return ""

    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            AfterFace(bot, menu_map, out=lambda s: None, ask=ask).run({**SPEC, "name": "ミク"})
        finally:
            bot.close()
    assert sim.screen == "summary" and not sim.taps
    assert sum("on that screen" in p for p in asked) == 2


def test_another_language_leaves_every_name_to_you(menu_map):
    sim = AfterSim(menu_map)

    def ask(prompt):
        if sim.screen == "keyboard":
            sim.screen = "name"
        return ""

    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        bot.keyboard_known = False
        try:
            AfterFace(bot, menu_map, out=lambda s: None, ask=ask).run(SPEC)
        finally:
            bot.close()
    assert sim.screen == "summary" and not sim.taps


def test_the_planner_adds_the_step_only_with_a_profile(menu_map):
    from tfb.planner import plan
    spec = {"name": "x", "subject_type": "person", "features": {}, "profile": {"gender": "male"}}
    assert "after_face" in [s.kind for s in plan(spec, menu_map)]
    del spec["profile"]
    assert "after_face" not in [s.kind for s in plan(spec, menu_map)]


def _screen(menu_map, name, drop=0):
    img = Image.new("RGB", (1280, 720), (10, 10, 10))
    for x, y, r, g, b in menu_map["after_face"]["screens"][name][drop:]:
        img.paste((r, g, b), (x - 4, y - 4, x + 5, y + 5))
    return img


def test_the_summary_is_known_with_a_lit_button(menu_map):
    # A lit Edit face or Pronouns button covers some of the summary's points; + must still be refused there.
    af = AfterFace(None, menu_map, out=lambda s: None)
    lit = _screen(menu_map, "summary", drop=3)
    assert af.on_summary(lit) and af.current(lit) == "summary"
    for other in ORDER[:-2]:
        assert not af.on_summary(_screen(menu_map, other)), other


def test_custom_voice_sets_and_checks_each_slider(menu_map):
    voice = {"speed": 12, "pitch": 0, "depth": 50, "rise": 31, "melody": 4}
    spec = {**SPEC, "profile": {**SPEC["profile"], "voice_custom": voice}}
    sim = AfterSim(menu_map)
    sim.lose = 1  # one press lost on Speed: the read-back has to catch it
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            AfterFace(bot, menu_map, out=lambda s: None, ask=lambda p: "").run(spec)
        finally:
            bot.close()
    assert sim.vpos == {k: voice[k] for k in ("speed", "pitch", "depth", "rise")}
    v = pressed(sim, "voice")
    assert v[0] == "R" and v[-1] == "PLUS"
    assert v[-12:] == ["DDOWN"] + ["DLEFT"] * 6 + ["DRIGHT"] * 3 + ["A", "PLUS"]  # melody 4, then Okay


def test_birthday_left_empty_asks_child_or_adult(menu_map):
    spec = {**SPEC, "birthday": None, "profile": {**SPEC["profile"], "age": None, "dont_age": False}}
    sim = AfterSim(menu_map)
    sim.ask_adult = True
    with MockSysBot(sim=sim) as mock:
        bot = SysBot(mock.host, mock.port, input_delay=0, timeout=5, speed=1000)
        bot.connect()
        try:
            AfterFace(bot, menu_map, out=lambda s: None, ask=lambda p: "").run(spec)
        finally:
            bot.close()
    assert pressed(sim, "birthday") == ["DRIGHT", "PLUS"]
    assert pressed(sim, "child_adult") == ["DDOWN", "A"]


def test_child_ages_go_down_from_18(menu_map):
    spec = {**SPEC, "profile": {**SPEC["profile"], "age": 12, "dont_age": True}}
    sim, _ = run(menu_map, "", spec)
    assert pressed(sim, "birthday") == (["DLEFT"] + ["DUP"] * 3 + ["DRIGHT"] + ["DUP"] * 10 + ["DRIGHT", "DUP"]
                                        + ["DDOWN"] * 6 + ["DRIGHT", "A", "PLUS"])


def test_a_preset_voice_is_picked_as_the_preset(menu_map):
    r, c, *v = menu_map["after_face"]["voice_custom"]["presets"][2]
    voice = dict(zip(("speed", "pitch", "depth", "rise", "melody"), v))
    spec = {**SPEC, "profile": {**SPEC["profile"], "voice_custom": voice}}
    sim, _ = run(menu_map, "", spec)
    assert pressed(sim, "voice") == ["DDOWN"] * r + ["DRIGHT"] * c + ["A", "PLUS"]
