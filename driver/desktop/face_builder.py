"""Face Builder's desktop window (Mac first; Windows built the same way). The same program runs tfb commands for
it (`--tfb ...`)."""

import os
import sys
import threading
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
    10 December a copy's progress reached the window in two bursts, up to three minutes late."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(line_buffering=True)
            except (OSError, ValueError):
                pass


def running(port: int) -> str | None:
    """The address of a Face Builder already serving on this Mac (from tfb app, say), or None."""
    import json
    import urllib.request

    url = f"http://127.0.0.1:{port}/"
    try:
        with urllib.request.urlopen(url + "api/hello", timeout=2) as r:
            if json.loads(r.read()).get("app") == "face-builder":
                return url
    except (OSError, ValueError):
        pass
    return None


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
    if url is None:  # one server per Mac, so two windows never drive the Switch at once
        from tfb.app import make_server

        httpd, app = make_server(8780)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    window = webview.create_window("Face Builder", url, width=1320, height=900, min_size=(900, 600))

    def closing() -> None:
        if app:
            app.close()  # lets go of every button on the Switch, as Stop does, before the app ends

    window.events.closing += closing
    store = Path(os.environ.get("TFB_DATA") or bundle / "driver" / "app-data") / "window"
    store.mkdir(parents=True, exist_ok=True)
    webview.start(private_mode=False, storage_path=str(store))
    if httpd:
        httpd.shutdown()


if __name__ == "__main__":
    main()
