"""Repo paths, YAML config loading and settings (.env)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(os.environ.get("TFB_ROOT", Path(__file__).resolve().parents[2]))  # what ships: config, examples, the web app
CONFIG = ROOT / "config"
DRIVER = ROOT / "driver"
EXAMPLES = ROOT / "specs" / "examples"

# The user's own files. In the repo they sit beside the code; the Mac app sets TFB_DATA to a folder in
# ~/Library/Application Support, because an app's own folder can't be written to.
DATA = Path(os.environ["TFB_DATA"]) if os.environ.get("TFB_DATA") else None
SPECS = (DATA or ROOT) / "specs"
CALIBRATION = DATA / "calibration" if DATA else DRIVER / "calibration"
SCREENS = CALIBRATION / "screens"
RUNS = DATA / "runs" if DATA else DRIVER / "runs"
APP_DATA = DATA / "app" if DATA else DRIVER / "app-data"
ENV_FILE = (DATA or ROOT) / ".env"

MENU_MAP = CONFIG / "menu_map.yaml"
CREATOR_OPTIONS = CONFIG / "creator_options.yaml"
PERSONALITIES = CONFIG / "personalities.yaml"
PALETTE = CONFIG / "palette.yaml"
SCHEMA = CONFIG / "character.schema.json"


def load_yaml(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def save_yaml(path: Path, data: Any, header: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        if header:
            for line in header.strip().splitlines():
                fh.write(f"# {line}\n" if line else "#\n")
            fh.write("\n")
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True, width=100)
    tmp.replace(path)


def load_schema() -> dict:
    with open(SCHEMA, encoding="utf-8") as fh:
        return json.load(fh)


def read_env(path: Path | None = None) -> dict[str, str]:
    """Minimal .env reader (KEY=value lines). Real environment variables win."""
    env: dict[str, str] = {}
    path = path or ENV_FILE
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if k.startswith("TFB_")})
    return env


def switch_host(cli_host: str | None) -> str | None:
    return cli_host or read_env().get("TFB_HOST")


def switch_port(cli_port: int | None) -> int:
    if cli_port:
        return cli_port
    return int(read_env().get("TFB_PORT", "6000"))
