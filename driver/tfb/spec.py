"""Load and validate character specs."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema

from . import config as cfg
from .inputs import is_todo


class SpecError(ValueError):
    pass


def validate(spec: dict, schema: dict | None = None) -> list[str]:
    """Schema errors plus sanity checks against creator_options.yaml (option counts)."""
    schema = schema or cfg.load_schema()
    validator = jsonschema.Draft202012Validator(schema)
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in validator.iter_errors(spec)]
    if errors:
        return errors
    if cfg.CREATOR_OPTIONS.exists():
        creator = cfg.load_yaml(cfg.CREATOR_OPTIONS)
        counts = {c["id"]: c.get("option_count") for c in creator.get("categories") or [] if "id" in c}
        for cat_id, feat in (spec.get("features") or {}).items():
            n = counts.get(cat_id)
            opt = feat.get("option")
            if opt is not None and n is not None and not is_todo(n) and opt >= int(n):
                errors.append(f"features/{cat_id}/option: {opt} is out of range (the game has {n} options, 0-based)")
    return errors


def load(path: Path | str) -> dict:
    path = Path(path)
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpecError(f"Can't read {path}: {exc}") from exc
    errors = validate(spec)
    if errors:
        raise SpecError(f"{path} isn't a valid character spec:\n  " + "\n  ".join(errors))
    return spec
