# PyInstaller recipe for Face Builder.app (run build.sh rather than this directly).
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
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Face Builder", console=False, argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Face Builder")
app = BUNDLE(
    coll,
    name="Face Builder.app",
    bundle_identifier="app.facebuilder.mac",
    icon=str(REPO / "driver" / "desktop" / "icon.icns"),
    info_plist={
        "CFBundleShortVersionString": "1.0.2",
        "CFBundleVersion": "1.0.2",
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        # macOS asks before an app talks to devices on the home network; the Switch is one.
        "NSLocalNetworkUsageDescription": "Face Builder talks to your Switch on your home network to press its buttons and see its screen.",
    },
)
