"""Face Builder's desktop window (Mac first; Windows built the same way). The same program runs tfb commands for
it (`--tfb ...`)."""

import os
import sys
import threading
import urllib.request
from pathlib import Path

if sys.platform == "darwin":
    DATA = Path.home() / "Library" / "Application Support" / "Face Builder"
elif os.name == "nt":
    DATA = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Face Builder"
else:
    DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "face-builder"


def reattach_pipes() -> None:
    """A windowed build (Windows) starts with no sys.stdin/stdout even when it was given pipes: use them."""
    import io

    for name, fd, mode in (("stdin", 0, "r"), ("stdout", 1, "w"), ("stderr", 2, "w")):
        if getattr(sys, name) is None:
            try:
                stream = io.open(fd, mode, encoding="utf-8", errors="replace", buffering=1 if mode == "w" else -1, closefd=False)
            except OSError:
                continue
            setattr(sys, name, stream)


def line_by_line() -> None:
    """Send each line of a job's output on as it's written, so the window's log keeps up. The job runner sets
    PYTHONUNBUFFERED, but the built Mac app doesn't take it from the environment, so a pipe got 8 KB blocks: on
    10 December a copy's progress reached the window in two bursts, up to three minutes late. The same goes for
    PYTHONIOENCODING: without UTF-8 said here, Windows writes in the PC's own language's letters and the window's log
    showed a Japanese name as question marks (26 December)."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(line_buffering=True, encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    if sys.stdin is not None and hasattr(sys.stdin, "reconfigure"):
        try:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")  # answers come from the window as UTF-8 too
        except (OSError, ValueError):
            pass


# Straight to this computer, whatever proxy the system is set to use
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def running(port: int) -> str | None:
    """The address of a Face Builder already serving on this Mac (from tfb app, say), or None."""
    import json

    url = f"http://127.0.0.1:{port}/"
    try:
        with DIRECT.open(url + "api/hello", timeout=2) as r:
            if json.loads(r.read()).get("app") == "face-builder":
                return url
    except (OSError, ValueError, AttributeError):
        pass
    return None


def shown(url: str) -> bool:
    """Ask the Face Builder already open at `url` to come to the front. False when it has no window (tfb app) or is an
    older version."""
    import json

    if os.name == "nt":  # Windows lets only the program just opened bring a window forward, unless it passes that on
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    try:
        ask = urllib.request.Request(url + "api/show", data=b"{}", headers={"X-TFB": "1"}, method="POST")
        with DIRECT.open(ask, timeout=5) as r:
            return bool(json.loads(r.read()).get("shown"))
    except (OSError, ValueError, AttributeError):
        return False


def to_front(window) -> None:
    """Bring the window forward, out of the taskbar or Dock if it was minimised. Called from the server's thread."""
    if os.name == "nt":
        import ctypes

        from System import Action

        def raise_it() -> None:
            hwnd = ctypes.c_void_p(window.native.Handle.ToInt64())
            if ctypes.windll.user32.IsIconic(hwnd):
                ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE: as it was, full screen or not
            ctypes.windll.user32.SetForegroundWindow(hwnd)

        window.native.BeginInvoke(Action(raise_it))
    elif sys.platform == "darwin":
        from AppKit import NSApp
        from PyObjCTools import AppHelper

        def raise_it() -> None:
            if window.native.isMiniaturized():
                window.native.deminiaturize_(None)
            window.native.makeKeyAndOrderFront_(None)
            NSApp.activateIgnoringOtherApps_(True)

        AppHelper.callAfter(raise_it)


def fitted(width: int, height: int, area: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """(x, y, width, height) of a window in the middle of `area` (x, y, width, height), no bigger than it."""
    x, y, w, h = area
    width, height = min(width, w), min(height, h)
    return x + (w - width) // 2, y + (h - height) // 2, width, height


def fit_screen(window) -> None:
    """Before the window shows: within the screen's free part (not under the taskbar, menu bar or Dock), and centred.
    On a 1366x768 laptop with Windows it hung off the right and the bottom, its X out of reach (25 December). Done with
    the system's own window, whose size and screen are in the same units whatever the display's scaling."""
    if os.name == "nt":
        from System.Drawing import Point, Size
        from System.Windows.Forms import FormStartPosition, Screen

        form = window.native
        a = Screen.FromControl(form).WorkingArea
        x, y, w, h = fitted(form.Width, form.Height, (a.X, a.Y, a.Width, a.Height))
        form.MinimumSize = Size(min(form.MinimumSize.Width, w), min(form.MinimumSize.Height, h))
        form.StartPosition = FormStartPosition.Manual
        form.Size = Size(w, h)
        form.Location = Point(x, y)
    elif sys.platform == "darwin":
        from Foundation import NSMakeRect

        ns = window.native
        screen = ns.screen()
        if screen is None:
            return
        a, now = screen.visibleFrame(), ns.frame()
        x, y, w, h = fitted(int(now.size.width), int(now.size.height),
                            (int(a.origin.x), int(a.origin.y), int(a.size.width), int(a.size.height)))
        ns.setFrame_display_(NSMakeRect(x, y, w, h), False)


def no_downloads_panel(window) -> None:
    """Windows' web view opens its own Downloads panel over the window's top corner after a file is saved, and leaves
    it there, over Person / Celebrity / Animal. You've just said where to save, so it isn't needed."""
    if os.name != "nt":
        return
    from System import Action

    def handled(_sender, args) -> None:
        args.Handled = True

    def add() -> None:
        window.native.browser.webview.CoreWebView2.DownloadStarting += handled

    window.native.Invoke(Action(add))


def main() -> None:
    bundle = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    os.environ.setdefault("TFB_ROOT", str(bundle))
    if getattr(sys, "frozen", False):
        os.environ.setdefault("TFB_DATA", str(DATA))
    if len(sys.argv) > 1 and sys.argv[1] == "--tfb":
        if os.name == "nt":  # the window's Stop sends Ctrl+Break: let go of every button, as Ctrl+C does
            import signal

            signal.signal(signal.SIGBREAK, signal.default_int_handler)
        reattach_pipes()
        line_by_line()
        from tfb.cli import app

        sys.argv = ["tfb", *sys.argv[2:]]
        app(prog_name="tfb")
        return

    import webview  # pywebview: a native window (WebKit) without a browser

    # Download JSON and Save item file ask where to save. Off (pywebview's default), the file opened in the window in
    # the app's place, with no way back but to quit.
    webview.settings["ALLOW_DOWNLOADS"] = True
    httpd = app = None
    url = running(8780)
    if url and shown(url):  # opened twice: a second window would stop working when the first one closed
        return
    if url is None:  # one server per computer, so two windows never drive the Switch at once
        from tfb.app import make_server

        httpd, app = make_server(8780)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    window = webview.create_window("Face Builder", url, width=1320, height=900, min_size=(900, 600))

    def closing() -> None:
        if app:
            app.close()  # lets go of every button on the Switch, as Stop does, before the app ends

    if app:
        app.show = lambda: to_front(window)
    window.events.closing += closing
    window.events.before_show += lambda: fit_screen(window)

    done: list[bool] = []

    def loaded() -> None:
        if not done:  # once: a reload keeps the same web view
            done.append(True)
            no_downloads_panel(window)

    window.events.loaded += loaded
    store = Path(os.environ.get("TFB_DATA") or bundle / "driver" / "app-data") / "window"
    store.mkdir(parents=True, exist_ok=True)
    webview.start(private_mode=False, storage_path=str(store))
    if httpd:
        httpd.shutdown()


if __name__ == "__main__":
    main()
