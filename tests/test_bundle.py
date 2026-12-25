"""The desktop builds' file list: FFmpeg out, Pillow's libraries and everything still needed kept."""

import importlib.util
import sys
from pathlib import Path

from conftest import ROOT


def load():
    spec = importlib.util.spec_from_file_location("bundle", ROOT / "driver" / "desktop" / "bundle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_windows_leaves_out_the_ffmpeg_dll(monkeypatch, tmp_path):
    bundle = load()
    monkeypatch.setattr(sys, "platform", "win32")
    kept = ("cv2/cv2.pyd", "x/cv2.pyd", "EXTENSION")
    out, datas = bundle.without_video([kept, ("cv2/opencv_videoio_ffmpeg500_64.dll", "x/f.dll", "BINARY")], [], tmp_path)
    assert out == [kept] and datas == []


def test_mac_keeps_what_others_use(monkeypatch, tmp_path):
    bundle = load()
    dy = "/sp/cv2/.dylibs/"
    links = {"cv2.abi3.so": ["libavcodec.61.dylib", "libavif.16.dylib"], "libavif.16.dylib": ["libaom.3.dylib"],
             "libavcodec.61.dylib": ["libx264.164.dylib", "libtiff.6.dylib"], "_ssl.so": ["libssl.3.dylib"],
             "libssl.3.dylib": ["libcrypto.3.dylib"], "_imaging.so": ["libtiff.6.dylib"]}
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(bundle, "_linked", lambda lib: links.get(lib.name, []))
    monkeypatch.setattr(bundle, "_stand_in", lambda lib, symbols, out: out / lib.name)
    monkeypatch.setattr(bundle.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": ""}))
    names = ["libavcodec.61", "libavif.16", "libaom.3", "libx264.164", "libtiff.6", "libssl.3", "libcrypto.3"]
    binaries = [("cv2/cv2.abi3.so", "/sp/cv2/cv2.abi3.so", "EXTENSION"), ("_ssl.so", "/py/_ssl.so", "EXTENSION"),
                ("PIL/_imaging.so", "/sp/PIL/_imaging.so", "EXTENSION"),
                ("PIL/.dylibs/libtiff.6.dylib", "/sp/PIL/.dylibs/libtiff.6.dylib", "BINARY"),
                *[(f"cv2/.dylibs/{n}.dylib", f"{dy}{n}.dylib", "BINARY") for n in names]]
    datas = [(f"{n}.dylib", f"cv2/.dylibs/{n}.dylib", "SYMLINK") for n in names]
    out, links_out = bundle.without_video(binaries, datas, tmp_path)
    cv2s = {Path(src).name: src for dest, src, _ in out if dest.startswith("cv2/.dylibs")}
    assert set(cv2s) == {f"{n}.dylib" for n in names} - {"libx264.164.dylib", "libtiff.6.dylib"}
    assert cv2s["libavcodec.61.dylib"].startswith(str(tmp_path))   # the stand-in, not FFmpeg
    pointed = {dest: src for dest, src, _ in links_out}
    assert pointed["libtiff.6.dylib"] == "PIL/.dylibs/libtiff.6.dylib"   # Pillow's own copy
    assert "libx264.164.dylib" not in pointed


def test_licences_name_what_is_inside(tmp_path):
    text = load().licences(ROOT, tmp_path / "licences.txt").read_text("utf-8")
    assert text.count("MIT License") >= 2 and "numpy" in text and "Apache License" in text
