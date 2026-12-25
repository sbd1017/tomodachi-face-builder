"""What the desktop builds change about PyInstaller's file list: no video libraries, and everyone's licence texts.

OpenCV's Mac package for Apple silicon links FFmpeg, built with GPL encoders (x264, x265), and Windows' carries an
FFmpeg .dll. Face Builder only uses OpenCV on still pictures, so neither belongs in an MIT app's download."""

import json
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

FFMPEG = re.compile(r"lib(avcodec|avformat|avutil|avdevice|avfilter|swscale|swresample|postproc)\.")


def _linked(lib: Path) -> list[str]:
    out = subprocess.run(["otool", "-L", str(lib)], capture_output=True, text=True, check=True).stdout
    return [Path(line.split(" (")[0].strip()).name for line in out.splitlines()[1:]]


def _stand_in(lib: Path, symbols: list[str], out: Path) -> Path:
    """A library with the same name and version whose every function returns 0."""
    arch = subprocess.run(["lipo", "-archs", str(lib)], capture_output=True, text=True, check=True).stdout.split()[0]
    own = subprocess.run(["otool", "-L", str(lib)], capture_output=True, text=True, check=True).stdout.splitlines()[1]
    compat, current = re.search(r"compatibility version ([\d.]+), current version ([\d.]+)", own).groups()
    out.mkdir(parents=True, exist_ok=True)
    source = out / (lib.name + ".c")
    source.write_text("".join(f"long {s.removeprefix('_')}(void) {{ return 0; }}\n" for s in symbols) or "int unused;\n")
    made = out / lib.name
    subprocess.run(["clang", "-w", "-fno-builtin", "-dynamiclib", "-arch", arch, "-mmacosx-version-min=12.0",
                    "-install_name", f"@rpath/{lib.name}", "-compatibility_version", compat, "-current_version", current,
                    "-o", str(made), str(source)], check=True)
    return made


def without_video(binaries, datas, work: Path):
    """The same two lists without FFmpeg, or anything only FFmpeg needed (PyInstaller's links to them are in datas)."""
    binaries = [b for b in binaries if "videoio_ffmpeg" not in b[0]]
    if sys.platform != "darwin":
        return binaries, datas
    libs = {Path(src).name: Path(src) for _, src, kind in binaries if kind != "SYMLINK" and "cv2/.dylibs" in str(src)}
    if not any(FFMPEG.match(n) for n in libs):
        return binaries, datas
    cv2 = next(Path(src) for _, src, _ in binaries if Path(src).name == "cv2.abi3.so")
    wanted: dict[str, list[str]] = {}
    for line in subprocess.run(["nm", "-mu", str(cv2)], capture_output=True, text=True, check=True).stdout.splitlines():
        if m := re.search(r"external (\S+) \(from (\S+)\)", line):
            wanted.setdefault(m[2], []).append(m[1])
    # PyInstaller has one link per library name, and Pillow's may point at OpenCV's copy: those go to Pillow's own,
    # and a library only OpenCV has stays if anything else asks for it.
    others = {Path(src).name: dest for dest, src, kind in binaries if kind != "SYMLINK" and "cv2/.dylibs" not in str(src)}
    swapped, keep, todo = {}, set(), [cv2]
    for _, src, kind in binaries:
        if kind != "SYMLINK" and "cv2/.dylibs" not in str(src) and Path(src) != cv2:
            for name in _linked(Path(src)):
                if name in libs and name not in others and name not in keep:
                    keep.add(name)
                    todo.append(libs[name])
    while todo:
        for name in _linked(todo.pop()):
            if name not in libs or name in keep:
                continue
            keep.add(name)
            if FFMPEG.match(name):
                stem = name.removesuffix(".dylib")
                swapped[name] = _stand_in(libs[name], wanted.get(stem, []), work / "stand-ins")
            else:
                todo.append(libs[name])
    out, dropped = [], set()
    for dest, src, kind in binaries:
        name = Path(src).name
        if "cv2/.dylibs" in str(src) and name in libs:
            if name not in keep:
                dropped.add(name)
                continue
            src = str(swapped.get(name, src))
        out.append((dest, src, kind))
    print(f"without_video: {len(swapped)} stand-ins, {len(dropped)} libraries left out")
    links = []
    for dest, src, kind in datas:
        if kind == "SYMLINK" and Path(src).name in dropped:
            if Path(src).name not in others:
                continue
            src = others[Path(src).name]
        links.append((dest, src, kind))
    return out, links


# The Python packages inside the app (PyInstaller itself is there as its bootloader, whose licence allows any app).
PACKAGES = ["attrs", "bottle", "jsonschema", "jsonschema-specifications", "numpy", "opencv-python-headless", "pillow",
            "proxy_tools", "pyinstaller", "pyobjc-core", "pyobjc-framework-Cocoa", "pyobjc-framework-Quartz",
            "pyobjc-framework-Security", "pyobjc-framework-WebKit", "pythonnet", "clr_loader", "cffi", "pywebview",
            "PyYAML", "referencing", "rich", "markdown-it-py", "mdurl", "Pygments", "rpds-py", "shellingham", "typer",
            "annotated-doc", "typing_extensions", "zstandard"]
WEB = ["@mediapipe/tasks-vision", "ajv", "ajv-formats", "js-yaml", "fast-deep-equal", "fast-uri", "json-schema-traverse"]
LICENCE = re.compile(r"(licen[cs]e|copying|notice)", re.I)


def licences(repo: Path, out: Path) -> Path:
    """One text file with the licence of everything in the app."""
    parts = ["Face Builder is MIT licensed (its licence is first). The app also contains the open-source work below.\n",
             _part("Face Builder", (repo / "LICENSE").read_text("utf-8"))]
    python = Path(sys.base_prefix)
    text = next((p for p in [python / "LICENSE.txt", *python.glob("lib/python3*/LICENSE.txt")] if p.exists()), None)
    parts.append(_part(f"Python {sys.version.split()[0]}", text.read_text("utf-8") if text else
                       "Python Software Foundation License: https://docs.python.org/3/license.html"))
    for name in PACKAGES:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        files = [f for f in dist.files or [] if ".dist-info" in str(f) and LICENCE.search(f.name)]
        texts = [dist.locate_file(f).read_text("utf-8", errors="replace") for f in files]
        named = dist.metadata.get("License-Expression") or dist.metadata.get("License") or ""
        parts.append(_part(f"{name} {dist.version}", "\n\n".join(texts) or f"Licence: {named.strip() or 'see its page'}\n"
                           f"https://pypi.org/project/{name}/"))
    for name in WEB:
        at = repo / "web" / "node_modules" / name
        if not at.exists():
            continue
        about = json.loads((at / "package.json").read_text("utf-8"))
        texts = [p.read_text("utf-8", errors="replace") for p in sorted(at.iterdir()) if p.is_file() and LICENCE.search(p.name)]
        parts.append(_part(f"{name} {about['version']}", "\n\n".join(texts) or f"Licence: {about.get('license')}"))
    parts.append(_part("Face models: Face Landmarker, Selfie Multiclass, Magic Touch",
                       "Made by Google for MediaPipe, Apache License 2.0.\nhttps://ai.google.dev/edge/mediapipe"))
    parts.append(_part("Apache License 2.0", (Path(__file__).parent / "apache-2.0.txt").read_text("utf-8")))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), "utf-8")
    return out


def _part(title: str, text: str) -> str:
    return f"{'=' * 78}\n{title}\n{'=' * 78}\n\n{text.strip()}\n"
