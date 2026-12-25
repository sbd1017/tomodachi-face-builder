"""`tfb todo`: list every TODO(calibrate) placeholder with its file, line and YAML key path."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import config as cfg
from .inputs import TODO

SCAN = ("config", "driver/tfb", "web/src", "docs")
SUFFIXES = {".yaml", ".yml", ".json", ".py", ".ts", ".md"}


@dataclass
class Todo:
    file: str  # repo-relative, with / on every system
    line: int
    key: str
    text: str


def yaml_key_path(lines: list[str], index: int) -> str:
    """Reconstruct a dotted key path for line `index` from indentation."""
    path: list[str] = []
    line = lines[index]
    indent = len(line) - len(line.lstrip(" "))
    own = line.strip().lstrip("- ").split(":", 1)[0]
    if ":" in line.strip():
        path.append(own)
    for prev in reversed(lines[:index]):
        stripped = prev.strip()
        if not stripped or stripped.startswith("#"):
            continue
        pin = len(prev) - len(prev.lstrip(" "))
        if pin >= indent:
            continue
        if stripped.startswith("- "):
            item = stripped[2:]
            if item.startswith("id:"):
                path.append(item[3:].strip())  # name list items by their id
            elif ":" in item:
                path.append(item.split(":", 1)[0])
        elif ":" in stripped:
            path.append(stripped.split(":", 1)[0])
        indent = pin
        if pin == 0:
            break
    return ".".join(reversed(path))


def find_todos(root: Path | None = None) -> list[Todo]:
    root = root or cfg.ROOT
    out: list[Todo] = []
    for sub in SCAN:
        base = root / sub
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if path.suffix not in SUFFIXES or not path.is_file() or "node_modules" in path.parts:
                continue
            if path.name in ("todo.py",) or path.parent.name == "tests":
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            for i, line in enumerate(lines):
                if TODO not in line:
                    continue
                key = yaml_key_path(lines, i) if path.suffix in (".yaml", ".yml") else ""
                out.append(Todo(path.relative_to(root).as_posix(), i + 1, key, line.strip()))
    return out


def summarise(todos: list[Todo]) -> str:
    if not todos:
        return "No TODO(calibrate) placeholders left."
    lines = []
    by_file: dict[Path, list[Todo]] = {}
    for t in todos:
        by_file.setdefault(t.file, []).append(t)
    for file, items in by_file.items():
        lines.append(f"{file}  ({len(items)})")
        for t in items:
            label = t.key or t.text[:90]
            lines.append(f"  {t.line:5}  {label}")
    lines.append(f"\n{len(todos)} placeholder(s). Calibrate with `tfb calibrate`; edit config/*.yaml for the rest.")
    return "\n".join(lines)
