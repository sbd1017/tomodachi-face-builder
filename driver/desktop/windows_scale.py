"""Sets the main display's scaling on a Windows machine, as Settings > Display > Scale does, for the window check
(.github/workflows/windows-window.yml). Windows has no documented call for it; this is the one Settings makes.
usage: python windows_scale.py 125"""

import ctypes
import ctypes.wintypes as W
import sys
import time

STEPS = [100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500]
user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))


class Luid(ctypes.Structure):
    _fields_ = [("low", W.DWORD), ("high", W.LONG)]


class Header(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int32), ("size", W.UINT), ("adapter", Luid), ("id", W.UINT)]


class Get(ctypes.Structure):
    _fields_ = [("header", Header), ("least", ctypes.c_int32), ("now", ctypes.c_int32), ("most", ctypes.c_int32)]


class Set(ctypes.Structure):
    _fields_ = [("header", Header), ("steps", ctypes.c_int32)]


class Source(ctypes.Structure):
    _fields_ = [("adapter", Luid), ("id", W.UINT), ("mode", W.UINT), ("status", W.UINT)]


def main(want: int) -> None:
    paths, modes = W.UINT(), W.UINT()
    assert not user32.GetDisplayConfigBufferSizes(2, ctypes.byref(paths), ctypes.byref(modes))
    path, mode = (ctypes.c_byte * (72 * paths.value))(), (ctypes.c_byte * (64 * modes.value))()
    assert not user32.QueryDisplayConfig(2, ctypes.byref(paths), path, ctypes.byref(modes), mode, None)
    src = Source.from_buffer(path)
    got = Get(Header(-3, ctypes.sizeof(Get), src.adapter, src.id))
    assert not user32.DisplayConfigGetDeviceInfo(ctypes.byref(got)), "can't read the scaling"
    print(f"steps from the recommended scaling: {got.least} to {got.most}, now {got.now}")
    ask = Set(Header(-4, ctypes.sizeof(Set), src.adapter, src.id), STEPS.index(want) + got.least)
    assert not user32.DisplayConfigSetDeviceInfo(ctypes.byref(ask)), "can't set the scaling"
    time.sleep(3)
    dpi = user32.GetDpiForSystem(), W.UINT(), W.UINT()
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    monitor = user32.MonitorFromPoint(W.POINT(0, 0), 1)
    ctypes.windll.shcore.GetDpiForMonitor(ctypes.c_void_p(monitor), 0, ctypes.byref(dpi[1]), ctypes.byref(dpi[2]))
    print(f"now {dpi[1].value * 100 // 96}% (system {dpi[0] * 100 // 96}%)")
    assert dpi[1].value * 100 // 96 == want


main(int(sys.argv[1]))
