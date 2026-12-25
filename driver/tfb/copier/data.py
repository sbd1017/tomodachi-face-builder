"""Where the picture copier finds its pictures of the parts.

They're screenshots of the game, taken on the user's own console, so they live in the user's data folder
(calibration/, under TFB_DATA in the Mac app) and never in the repo:

- catalogue/<part>/NNN.jpg: every option on a bald Mii (tfb catalogue);
- catalogue/front/: hair fringes, backs and tied backs from the front, and the bald head;
- catalogue_var/: each eye at its rotation steps, the eye builder's pictures, each mouth with its lip button pressed
  and each blush in black (copier/capture.py takes all of these).

The slider steps are measured numbers, not pictures, and ship in config/.
"""
from __future__ import annotations

from functools import lru_cache

from .. import config as cfg


def cat() -> str:
    return str(cfg.CALIBRATION / "catalogue")


def var() -> str:
    return str(cfg.CALIBRATION / "catalogue_var")


def root() -> str:
    return str(cfg.ROOT)


def measured() -> str:
    """Numbers measured over a benchmark of shared Miis (each option's usual score), shipped in config/copier/."""
    return str(cfg.CONFIG / "copier")


@lru_cache(maxsize=None)
def extras_geometry() -> dict:
    p = cfg.CONFIG / "extras_geometry.yaml"
    return cfg.load_yaml(p) if p.exists() else {}


LABELS = {"catalogue": "the catalogue of parts", "front": "fringes and backs facing forwards",
          "ties": "tied backs", "eyes": "eyes at each rotation", "stack": "the eye builder's pictures", "lips": "mouths with the lip button pressed",
          "cheeks": "blush in black"}


def missing() -> list[str]:
    """What the copier still needs pictured on this console, with how many pictures (empty when it can copy)."""
    from .capture import to_do

    return [f"{LABELS[k]} ({n})" for k, n in to_do(cfg.load_yaml(cfg.MENU_MAP)).items() if n]


def ready() -> bool:
    return not missing()
