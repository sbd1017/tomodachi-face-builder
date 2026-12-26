"""Copy the picture copier's research modules into the app's package, driver/tfb/copier/.

The copier is still tuned in driver/calibration/scripts (gitignored: they sit beside the game screenshots they're
tuned on). This writes the shipped copy from them, so there is one place to change the logic:

    driver/.venv/bin/python tools/sync_copier.py           # write the package
    driver/.venv/bin/python tools/sync_copier.py --check   # and compare its answers with the scripts'

Only imports and data paths change: the part pictures are found through tfb.copier.data (the app's own data
folder, TFB_DATA), research-only functions (benchmarks against shared files) are left out, and the extras'
slider steps, measured on the console, are written to config/extras_geometry.yaml. Code is never edited by hand
in the package: change the script, then sync.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "driver" / "calibration" / "scripts"
DST = ROOT / "driver" / "tfb" / "copier"

# research module -> package module
MODULES = {
    "portface": "face",
    "porthair": "hair",
    "portlines": "hairlines",
    "hairpick": "hairpick",
    "portparts": "parts",
    "portsliders": "sliders",
    "portpartcol": "partcol",
    "porteyecol": "eyecol",
    "portbeard": "beard",
    "portextras": "extras",
    "portpaint": "paintmap",
    "faceregion": "faceregion",
    "paintregion": "paintregion",
    "portplace2": "place",
    "eyestack": "eyestack",
    "eyefit": "eyefit",
    "mouthnose": "mouthnose",
    "portcheeks": "cheeks",
    "copycore": "copy",
}
# top-level functions that only the research benchmarks use (they read shared files the app doesn't have)
DROP = {"portsliders": {"bench_one"}, "portpaint": {"fit_map"}}

PATHS = [
    (r'^CAT = os\.path\.join\(HERE, "\.\.", "catalogue", "eyes"\)$', 'CAT = os.path.join(_data.cat(), "eyes")'),
    (r'^CAT = os\.path\.join\(os\.path\.dirname\((os\.path\.abspath\()?__file__\)?\), "\.\.", "catalogue"\)$', "CAT = _data.cat()"),
    (r'^VAR = os\.path\.join\(os\.path\.dirname\(os\.path\.abspath\(__file__\)\), "\.\.", "catalogue_var"\)(\s*#.*)?$',
     r"VAR = _data.var()\1"),
    (r'^ROOT = os\.path\.join\(HERE, "\.\.", "\.\.", "\.\."\)$', "ROOT = _data.root()"),
    # the score baselines are measured numbers: they ship in config/copier/
    (r'^(\s+)p = os\.path\.join\(VAR, f"baseline_\{part\}\.json"\)$', r'\1p = os.path.join(_data.measured(), f"baseline_{part}.json")'),
    (r'^(\s+)f = os\.path\.join\(VAR, "eye_details\.json"\)$', r'\1f = os.path.join(_data.measured(), "eye_details.json")'),
    (r'^(\s+)f = os\.path\.join\(VAR, "part_priors\.json"\)$', r'\1f = os.path.join(_data.measured(), "part_priors.json")'),
    (r'^(\s+)f = os\.path\.join\(VAR, "cheek_priors\.json"\)$', r'\1f = os.path.join(_data.measured(), "cheek_priors.json")'),
]


def _imports(line: str) -> str | None:
    """The line with research imports made package-relative; None to drop it."""
    if re.search(r"\.path\.insert\(", line) or re.match(r"^\s*import sys as _s\s*$", line):
        return None
    m = re.match(r"^(\s*)import (\w+) as (\w+)(.*)$", line)
    if m and m[2] in MODULES:
        return f"{m[1]}from . import {MODULES[m[2]]} as {m[3]}{m[4]}"
    m = re.match(r"^(\s*)import (\w+)(\s*#.*)?$", line)
    if m and m[2] in MODULES:
        return f"{m[1]}from . import {MODULES[m[2]]} as {m[2]}{m[3] or ''}"
    m = re.match(r"^(\s*)from (\w+) import (.+)$", line)
    if m and m[2] in MODULES:
        return f"{m[1]}from .{MODULES[m[2]]} import {m[3]}"
    if m and m[2] == "tfb":
        return f"{m[1]}from .. import {m[3]}"
    return line


def _cut(src: str, drop: set[str]) -> str:
    """The source without the named top-level functions and the __main__ block."""
    tree = ast.parse(src)
    lines = src.splitlines()
    gone = set()
    for node in tree.body:
        main = isinstance(node, ast.If) and "__main__" in ast.unparse(node.test)
        if main or (isinstance(node, ast.FunctionDef) and node.name in drop):
            start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            gone.update(range(start, node.end_lineno + 1))
    return "\n".join(l for i, l in enumerate(lines, 1) if i not in gone).rstrip() + "\n"


def convert(name: str) -> str:
    src = (SRC / f"{name}.py").read_text()
    src = _cut(src, DROP.get(name, set()))
    out, need_data = [], False
    for line in src.splitlines():
        for pat, rep in PATHS:
            if re.match(pat, line):
                line, need_data = re.sub(pat, rep, line), True
        # the script runs on the Mac, where text is UTF-8; Windows would read it in the PC's own language's encoding
        line = re.sub(r"(?<!\.)\bopen\((os\.path\.join\([^()]*\)|\w+)\)", r'open(\1, encoding="utf-8")', line)
        line = _imports(line)
        if line is None:
            continue
        out.append(line)
    text = "\n".join(out) + "\n"
    if name == "portsliders":  # the extras' slider steps: the measured numbers, from config
        text = re.sub(r'(    for f in glob\.glob\(os\.path\.join\(HERE, "\.\.", "practice", "geom", "\*\.json"\)\):\n'
                      r'(?:.*\n)*?)(?=    return out\n)', "    out.update(_data.extras_geometry())\n", text, count=1)
        need_data = True
    for mod in ("sys", "json", "glob"):  # imports only the dropped path lines or benchmarks used
        if not re.search(rf"\b{mod}\.", re.sub(rf"^\s*import {mod}\s*$", "", text, flags=re.M)):
            text = re.sub(rf"^\s*import {mod}\s*\n", "", text, flags=re.M)
    if not re.search(r"\bImage\.", text):
        text = re.sub(r"^from PIL import Image\n", "", text, flags=re.M)
    if "HERE" in text and not re.search(r"^HERE = ", text, re.M):
        raise SystemExit(f"{name}: HERE is used but not defined after the conversion")
    if need_data:  # after the module's own imports
        lines = text.splitlines()
        at = max(i for i, l in enumerate(lines) if re.match(r"^(import|from) ", l)) + 1
        lines.insert(at, "from . import data as _data")
        text = "\n".join(lines) + "\n"
    head = f"# Generated from driver/calibration/scripts/{name}.py by tools/sync_copier.py: change that, then sync.\n"
    return head + text


def extras_geometry() -> dict:
    sys.path.insert(0, str(SRC)); sys.path.insert(0, str(ROOT / "driver"))
    import portsliders
    return portsliders.extras_geometry()


def write() -> None:
    DST.mkdir(exist_ok=True)
    for src, dst in MODULES.items():
        (DST / f"{dst}.py").write_text(convert(src))
    import yaml
    g = extras_geometry()
    (ROOT / "config" / "extras_geometry.yaml").write_text(
        "# The extras' slider steps (per press: dx, dy in paint-canvas px; w, h against the default at each value),\n"
        "# measured on the console by geomx.py and written by tools/sync_copier.py.\n"
        + yaml.safe_dump(json.loads(json.dumps(g)), default_flow_style=None, sort_keys=True, width=200))
    measured = ROOT / "config" / "copier"
    measured.mkdir(exist_ok=True)
    var = SRC.parent / "catalogue_var"
    for f in sorted([*var.glob("baseline_*.json"), *var.glob("eye_details.json"), *var.glob("part_priors.json"), *var.glob("cheek_priors.json")]):
        (measured / f.name).write_text(json.dumps(json.loads(f.read_text()), indent=1, sort_keys=True) + "\n")
    print(f"wrote {len(MODULES)} modules to {DST.relative_to(ROOT)} and config/extras_geometry.yaml, config/copier/")
    r = subprocess.run([sys.executable, "-m", "pyflakes", str(DST)], capture_output=True, text=True)
    if r.stdout.strip():
        print("pyflakes:\n" + r.stdout)


if __name__ == "__main__":
    write()
    if "--check" in sys.argv:
        subprocess.run([sys.executable, str(ROOT / "tools" / "check_copier.py")], check=False)
