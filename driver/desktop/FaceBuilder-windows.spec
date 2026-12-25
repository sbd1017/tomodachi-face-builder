# PyInstaller recipe for Face Builder on Windows (built by .github/workflows/windows-app.yml; not yet run on a PC).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

REPO = Path(SPECPATH).resolve().parents[1]
sys.path.insert(0, SPECPATH)
from bundle import licences, without_video  # noqa: E402

a = Analysis(
    [str(REPO / "driver" / "desktop" / "face_builder.py")],
    pathex=[str(REPO / "driver")],
    datas=[
        (str(REPO / "config"), "config"),
        (str(REPO / "specs" / "examples"), "specs/examples"),
        (str(REPO / "web" / "dist"), "web/dist"),
        (str(REPO / "driver" / "tfb" / "teleop.html"), "tfb"),
        (str(licences(REPO, Path(workpath) / "licences.txt")), "."),
    ],
    hiddenimports=collect_submodules("tfb") + collect_submodules("webview"),
    excludes=["tkinter", "pytest", "IPython", "matplotlib"],
)
a.binaries, a.datas = without_video(a.binaries, a.datas, Path(workpath))
pyz = PYZ(a.pure)
# No console window. The window's jobs run this same program with --tfb and pipes for its input and output;
# face_builder.py reattaches those, since a windowed program starts without them.
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Face Builder", console=False,
          icon=str(REPO / "driver" / "desktop" / "icon.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="Face Builder")
