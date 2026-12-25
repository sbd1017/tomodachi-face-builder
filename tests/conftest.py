import copy
import json
import random
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "driver"))

from creator_sim import CreatorSim  # noqa: E402
from mock_sysbot import MockSysBot  # noqa: E402

_MENU_MAP = yaml.safe_load((ROOT / "config/menu_map.yaml").read_text(encoding="utf-8"))
_PALETTES = yaml.safe_load((ROOT / "config/palette.yaml").read_text(encoding="utf-8"))


def fast_menu_map() -> dict:
    """The real menu map with the waits cut down so tests run quickly against the simulator."""
    mm = copy.deepcopy(_MENU_MAP)
    mm["meta"].update(input_delay=0, settle=0, stick_hold=0.6, stick_nudge=0.1, slider_gap=0, move_gap=0)
    return mm


@pytest.fixture
def menu_map() -> dict:
    return fast_menu_map()


@pytest.fixture
def palettes() -> dict:
    return copy.deepcopy(_PALETTES)


@pytest.fixture
def person_spec() -> dict:
    return json.loads((ROOT / "specs/examples/alex-example-person.json").read_text(encoding="utf-8"))


@pytest.fixture
def fox_spec() -> dict:
    return json.loads((ROOT / "specs/examples/fox-example-animal.json").read_text(encoding="utf-8"))


def scrambled_sim(menu_map: dict, palettes: dict, seed: int = 3) -> CreatorSim:
    """A creator left in an awkward state: deep selections (so lists open scrolled), odd tabs."""
    sim = CreatorSim(menu_map, palettes, hold_threshold=0.4)
    rng = random.Random(seed)
    for bar in sim.bars:
        for tab in sim.tabs[bar]:
            if tab and tab.count:
                tab.selection = rng.randrange(tab.count)
    sim.active = 6
    sim.tab_of["eyes"] = 4
    sim.tab_of["hair"] = 2
    sim.tab_of["extras"] = 7
    return sim


@pytest.fixture
def sim(menu_map, palettes) -> CreatorSim:
    return scrambled_sim(menu_map, palettes)


@pytest.fixture
def mock():
    with MockSysBot() as m:
        yield m


@pytest.fixture
def sim_mock(sim):
    with MockSysBot(sim=sim) as m:
        yield m


@pytest.fixture
def bot(mock):
    from tfb.sysbot import SysBot

    b = SysBot(mock.host, mock.port, input_delay=0, timeout=3)
    b.connect()
    yield b
    b.close()


@pytest.fixture
def sim_bot(sim_mock):
    from tfb.sysbot import SysBot

    b = SysBot(sim_mock.host, sim_mock.port, input_delay=0, timeout=3)
    b.connect()
    yield b
    b.close()
