"""Does the built Face Builder.exe work in its own window on Windows? For GitHub's Windows machines
(.github/workflows/windows-window.yml): it opens the app as a person would, clicks with the real mouse, types in the
real file windows, and saves a screenshot of each step. The Switch is tests/mock_sysbot.py.
usage: python windows_check.py "path/to/Face Builder.exe" shots-folder"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as W
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request
import winreg
from pathlib import Path

import pyautogui
import websocket
from PIL import ImageGrab

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests"))
from mock_sysbot import MockSysBot  # noqa: E402

EXE, SHOTS = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
SHOTS.mkdir(parents=True, exist_ok=True)
user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
pyautogui.FAILSAFE = False
sys.stdout.reconfigure(encoding="utf-8")
results: list[tuple[str, bool, str]] = []


def shot(name: str) -> None:
    ImageGrab.grab(all_screens=True).save(SHOTS / f"{len(results):02d}-{name}.png")


def windows(cls: str | None = None, title: str | None = None) -> list[int]:
    out: list[int] = []

    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def each(h, _):
        c, t = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, c, 256)
        user32.GetWindowTextW(h, t, 256)
        if user32.IsWindowVisible(h) and (cls is None or c.value == cls) and (title is None or t.value == title):
            out.append(h)
        return True
    user32.EnumWindows(each, 0)
    return out


def rect(h: int) -> tuple[int, int, int, int]:
    r = W.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def page_rect(h: int) -> tuple[int, int, int, int]:
    """Where the web page is on the screen: the window's innermost Chromium child."""
    found: list[int] = []

    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def each(c, _):
        n = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(c, n, 256)
        if n.value == "Chrome_RenderWidgetHostHWND":
            found.append(c)
        return True
    user32.EnumChildWindows(h, each, 0)
    return rect(found[-1])


def until(what: str, test, seconds: float = 30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = test()
        if got:
            return got
        time.sleep(0.3)
    raise AssertionError(f"waited {seconds:.0f} s for {what}")


class Page:
    """The app's page, read through WebView2's debugging port. Clicks go through the real mouse."""

    def __init__(self) -> None:
        def target():
            try:
                rows = json.loads(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=2).read())
            except OSError:
                return None
            return next((r for r in rows if r["type"] == "page" and "127.0.0.1" in r["url"]), None)
        self.ws = websocket.create_connection(until("the page", target, 60)["webSocketDebuggerUrl"], timeout=60)
        self.n = 0

    def js(self, code: str):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": "Runtime.evaluate",
                                 "params": {"expression": code, "returnByValue": True, "awaitPromise": True}}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.n:
                r = m["result"]
                assert "exceptionDetails" not in r, r["exceptionDetails"]
                return r["result"].get("value")

    def click(self, text: str, tag: str = "button") -> None:
        at = until(f"the {text!r} {tag}", lambda: self.js(f"""(() => {{
            const e = [...document.querySelectorAll({json.dumps(tag)})].find(x => x.textContent.trim() === {json.dumps(text)} && !x.disabled);
            if (!e) return null; e.scrollIntoView({{block: "center"}}); const r = e.getBoundingClientRect();
            return [(r.x + r.width / 2) * devicePixelRatio, (r.y + r.height / 2) * devicePixelRatio]; }})()"""), 20)
        time.sleep(0.3)
        left, top, *_ = page_rect(main())
        pyautogui.click(left + at[0], top + at[1])
        time.sleep(0.6)

    def text(self, selector: str = "main") -> str:
        return self.js(f"document.querySelector({json.dumps(selector)})?.innerText ?? ''")


def main() -> int:
    return until("the Face Builder window", lambda: windows(title="Face Builder"), 60)[0]


def file_windows() -> list[int]:
    return windows(cls="#32770", title="Open") + windows(cls="#32770", title="Save As")  # Windows has dialogs of its own


def file_window(path: Path) -> None:
    """Type a path into the Open or Save window and press Enter."""
    h = until("a file window", file_windows, 20)[0]
    time.sleep(1.5)
    shot("file-window")
    user32.SetForegroundWindow(h)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.write(str(path), interval=0.01)
    pyautogui.press("enter")
    until("the file window to close", lambda: not file_windows(), 15)
    time.sleep(1)


def step(name: str):
    def run(fn):
        try:
            said, ok = fn() or "", True
        except Exception as exc:  # noqa: BLE001 - note it and go on to the next step
            said, ok = f"{type(exc).__name__}: {exc}", False
            traceback.print_exc()
        try:
            shot(name.replace(" ", "-"))
        except OSError as exc:
            said += f" (no screenshot: {exc})"
        results.append((name, ok, str(said)))
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {said}", flush=True)
        return fn
    return run


def clipboard() -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Clipboard -Raw"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def running() -> list[str]:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Face Builder.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return [ln for ln in out.splitlines() if "Face Builder" in ln]


files = Path(tempfile.mkdtemp(prefix="fb-check-"))  # what's typed into the file windows, so plain letters only
# As on many a real PC: a user name and folders outside the Latin alphabet, and .js down as plain text, which some
# programs do to Windows' list of file types (the app's window then stayed empty)
data = files / "Zo\u00eb \u540d\u524d" / "Face Builder"
data.mkdir(parents=True)
EXE = EXE.parent.rename(EXE.parent.with_name("Zo\u00eb \u540d\u524d")) / EXE.name
with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.js") as key:
    winreg.SetValueEx(key, "Content Type", 0, winreg.REG_SZ, "text/plain")
bot = MockSysBot(port=6123).start()
env = {**os.environ, "TFB_DATA": str(data), "PYTHONUTF8": "0", "TFB_HOST": "127.0.0.1", "TFB_PORT": "6123"}
env.pop("PYTHONPATH", None)
# The debugging port, asked for as a policy on this machine: the window library sets its own arguments, which win over
# the environment's, and the app itself never opens one
for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
    with winreg.CreateKey(hive, r"Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments") as key:
        winreg.SetValueEx(key, "Face Builder.exe", 0, winreg.REG_SZ, "--remote-debugging-port=9333 --remote-allow-origins=*")
app = subprocess.Popen([str(EXE)], env=env)
page: Page | None = None


@step("opens")
def _():
    global page
    began = time.monotonic()
    h = main()
    page = Page()
    until("the page to draw", lambda: "Drop photos here" in page.text(), 40)
    took = time.monotonic() - began
    time.sleep(2)
    l, t, r, b = rect(h)
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    said = f"{took:.0f} s; window {l},{t} to {r},{b} on a {sw}x{sh} screen"
    if not (l >= -10 and t >= -10 and r <= sw + 10 and b <= sh + 10):
        raise AssertionError("doesn't fit the screen: " + said)
    return said


@step("reads a photo")
def _():
    page.js("window.__errs = []; addEventListener('error', e => __errs.push(e.message)); 0")
    page.click("choose files", "span, label, a, b, strong, u")
    pic = files / "photo.jpg"
    shutil.copy(REPO / "docs/examples/harley-quinn.jpg", pic)
    file_window(pic)
    until("the face reader", lambda: page.js("!!document.querySelector('main canvas')") and "Finding the face" not in page.text(), 90)
    said = page.text()
    assert "unavailable" not in said, said[:600]
    return "No face found" if "No face found" in said else "face found"


@step("downloads a character")
def _():
    page.click("Photo & colours")
    page.js("(() => { const i = document.querySelector('input[placeholder=Required]'); i.focus(); i.select(); })()")
    pyautogui.write("Check", interval=0.03)
    pyautogui.press("tab")
    page.click("Summary & save")
    page.click("Download JSON")
    out = files / "saved.json"
    file_window(out)
    until("the saved file", out.exists, 10)
    assert json.loads(out.read_text(encoding="utf-8"))["name"] == "Check"
    assert "Entry checklist".lower() in page.text().lower(), "the app has gone from its window"
    return f"{out.stat().st_size} bytes"


@step("finds the Switch")
def _():
    page.click("On the Switch")
    until("Switch connected", lambda: "Switch connected" in page.text(), 20)
    until("its screen", lambda: page.js("!!document.querySelector('.sw-screen:not([hidden])')?.naturalWidth"), 20)


@step("runs and stops a job")
def _():
    page.click("Make it on the Switch")
    page.click("Start")
    until("the job to press something", lambda: any(c.startswith("click") for c in bot.commands), 30)
    began = time.monotonic()
    page.click("Stop")
    until("it to stop", lambda: "Stopped" in page.text(), 15)
    took = time.monotonic() - began
    assert took < 5, f"took {took:.1f} s to stop"
    return f"stopped in {took:.1f} s"


@step("copies a report")
def _():
    log = page.text()
    assert "Zo\u00eb \u540d\u524d" in log, "the log lost letters outside the Latin alphabet: " + log[-400:]
    page.click("Copy report")
    until("the report", lambda: page.js("!!document.querySelector('.sw-report')?.value"), 10)
    time.sleep(1)
    said, got = page.js("document.querySelector('.sw-report').previousElementSibling.textContent"), clipboard()
    assert got.startswith("Face Builder ") and "Windows" in got, f"clipboard has {got[:80]!r}; it said {said!r}"
    me = os.environ.get("USERNAME", "")
    assert "127.0.0.1" not in got and f"\\{me}\\" not in got, got
    print(got)
    return said[:7]


@step("opens a link in the browser")
def _():
    page.click("Open a new issue on GitHub", "a")
    until("a browser", lambda: windows(cls="Chrome_WidgetWin_1"), 30)
    time.sleep(4)
    assert "github.com" not in page.js("location.href")
    assert "On the Switch now".lower() in page.text().lower()


@step("saves an item file")
def _():
    subprocess.run(["taskkill", "/IM", "msedge.exe", "/F"], capture_output=True)
    user32.SetForegroundWindow(main())
    page.click("Make an item")
    r = page.js("(() => { const r = document.querySelector('main input[type=file]').getBoundingClientRect(); return [r.x + 40, r.y + r.height / 2].map(v => v * devicePixelRatio) })()")
    left, top, *_ = page_rect(main())
    pyautogui.click(left + r[0], top + r[1])
    file_window(files / "photo.jpg")
    until("the cut-out", lambda: "Describe it".lower() in page.text().lower(), 90)
    page.js("(() => { const i = [...document.querySelectorAll('input[type=text]')].find(x => x.placeholder === 'Burger'); i.focus(); i.scrollIntoView({block: 'center'}); })()")
    pyautogui.write("Burger", interval=0.03)
    pyautogui.press("tab")
    time.sleep(1)
    page.click("Save item file")
    out = files / "burger.json"
    file_window(out)
    until("the saved file", out.exists, 10)
    assert json.loads(out.read_text(encoding="utf-8"))["schema"] == "tfb-item"
    return f"{out.stat().st_size} bytes"


@step("opened a second time")
def _():
    h = main()
    user32.ShowWindow(h, 6)  # minimised, where it's easily forgotten
    time.sleep(1)
    assert user32.IsIconic(h)
    began = time.monotonic()
    code = subprocess.Popen([str(EXE)], env=env).wait(40)
    took = time.monotonic() - began
    until("the first window to come back", lambda: not user32.IsIconic(h) and user32.GetForegroundWindow() == h, 10)
    assert windows(title="Face Builder") == [h], "there's a second window"
    page.click("On the Switch")
    until("the page to answer", lambda: "Switch connected" in page.text(), 20)
    return f"the first one came to the front, exit code {code} after {took:.1f} s"


@step("closes in the middle of a job")
def _():
    page.click("On the Switch")
    page.click("Make it on the Switch")
    before = len(bot.commands)
    page.click("Start")
    until("the job to press something", lambda: any(c.startswith("click") for c in bot.commands[before:]), 30)
    errs = page.js("window.__errs")
    began = time.monotonic()
    user32.PostMessageW(main(), 0x0010, 0, 0)  # WM_CLOSE, as the X does
    app.wait(30)
    took = time.monotonic() - began
    time.sleep(2)
    left = running()
    assert not left, f"still running: {left}"
    kept = [json.loads(f.read_text(encoding="utf-8")) for f in (data / "app" / "results").glob("*.json")]
    assert len(kept) == 2 and all(k["status"] == "stopped" for k in kept), kept
    assert not errs, f"errors on the page: {errs}"
    return f"closed in {took:.1f} s, exit code {app.returncode}"


if app.poll() is None:
    app.kill()
bot.stop()
(SHOTS / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
bad = [r for r in results if not r[1]]
print(f"\n{len(results) - len(bad)} of {len(results)} fine")
sys.exit(bool(bad))
