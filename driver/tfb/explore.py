"""Teleop: drive the Switch from the Mac keyboard with a live screenshot preview.

Runs a small local web server (http://127.0.0.1:8765) so the preview and keyboard
capture work in any browser without GUI toolkits. The calibration wizard reuses it
to record input paths and to read pixel positions/colours you click on.
"""

from __future__ import annotations

import io
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

from PIL import Image

from .inputs import TokenError, parse_token
from .sysbot import SysBot, SysBotError

log = logging.getLogger("tfb.explore")


def compress_path(tokens: list[str]) -> list[str]:
    """['DRIGHT', 'DRIGHT', 'A'] -> ['DRIGHT*2', 'A']"""
    out: list[str] = []
    for tok in tokens:
        base, _, n = tok.partition("*")
        count = int(n) if n else 1
        if out and ":" not in base:
            pbase, _, pn = out[-1].partition("*")
            if pbase == base and ":" not in pbase:
                count += int(pn) if pn else 1
                out[-1] = f"{base}*{count}" if count > 1 else base
                continue
        out.append(f"{base}*{count}" if count > 1 else base)
    return out


class Teleop:
    def __init__(self, bot: SysBot, *, poll: float = 1.5, port: int = 8765, host: str = "127.0.0.1"):
        self.bot = bot
        self.poll = poll
        self.port = port
        self.host = host
        self.latest_jpeg: bytes | None = None
        self.latest_image: Image.Image | None = None
        self.shot_time = 0.0
        self.error = ""
        self.status = "Drive with the keyboard. Click the preview to read a pixel position and colour."
        self.recording: list[str] | None = None
        self.last_click: dict | None = None
        self.history: list[str] = []
        self._stop = threading.Event()
        self._refresh = threading.Event()
        self._server: ThreadingHTTPServer | None = None
        self._threads: list[threading.Thread] = []

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    # -- control -------------------------------------------------------------

    def send(self, token: str) -> None:
        step = parse_token(token)
        self.bot.execute(step)
        self.history = (self.history + [token])[-40:]
        if self.recording is not None:
            self.recording.append(token)
        self._refresh.set()

    def reattach(self) -> None:
        """Fresh virtual controller, for when the Switch has dropped it (not recorded)."""
        self.bot.reattach()
        self.history = (self.history + ["(reattach)"])[-40:]
        self._refresh.set()

    def start_recording(self) -> None:
        self.recording = []

    def stop_recording(self) -> list[str]:
        rec = compress_path(self.recording or [])
        self.recording = None
        return rec

    def snapshot(self) -> Image.Image:
        """Fresh screenshot (blocking)."""
        img = self.bot.screenshot()
        self._store(img)
        return img

    def _store(self, img: Image.Image) -> None:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
        self.latest_jpeg = buf.getvalue()
        self.latest_image = img
        self.shot_time = time.time()

    def pixel(self, x: int, y: int, radius: int = 2) -> str:
        img = self.latest_image
        if img is None:
            return ""
        x0, y0 = max(0, x - radius), max(0, y - radius)
        box = img.crop((x0, y0, min(img.width, x + radius + 1), min(img.height, y + radius + 1)))
        pixels = list(box.getdata())
        r = sorted(p[0] for p in pixels)[len(pixels) // 2]
        g = sorted(p[1] for p in pixels)[len(pixels) // 2]
        b = sorted(p[2] for p in pixels)[len(pixels) // 2]
        return f"#{r:02x}{g:02x}{b:02x}"

    # -- threads -------------------------------------------------------------

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            try:
                img = self.bot.screenshot()
                self._store(img)
                self.error = ""
            except (SysBotError, OSError) as exc:
                self.error = str(exc)
            self._refresh.wait(self.poll)
            self._refresh.clear()

    def start(self) -> str:
        handler = _make_handler(self)
        self._server = ThreadingHTTPServer((self.host, self.port), handler)
        self._server.daemon_threads = True
        t1 = threading.Thread(target=self._server.serve_forever, daemon=True)
        t2 = threading.Thread(target=self._poll_loop, daemon=True)
        self._threads = [t1, t2]
        for t in self._threads:
            t.start()
        return self.url

    def stop(self) -> None:
        self._stop.set()
        self._refresh.set()
        if self._server:
            self._server.shutdown()
            self._server.server_close()


def _make_handler(tele: Teleop):
    page = resources.files("tfb").joinpath("teleop.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # quiet
            log.debug(fmt, *args)

        def _json(self, data: dict, code: int = 200) -> None:
            body = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if self.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            elif self.path.startswith("/screen.jpg"):
                data = tele.latest_jpeg or b""
                self.send_response(200 if data else 204)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif self.path == "/state":
                self._json({
                    "status": tele.status,
                    "error": tele.error,
                    "recording": tele.recording,
                    "history": tele.history[-12:],
                    "last_click": tele.last_click,
                    "shot_time": tele.shot_time,
                    "poll": tele.poll,
                })
            else:
                self.send_error(404)

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                return self._json({"ok": False, "error": "bad json"}, 400)
            if self.path == "/input":
                try:
                    tele.send(str(data.get("token", "")))
                except (TokenError, ValueError) as exc:
                    return self._json({"ok": False, "error": str(exc)}, 400)
                except SysBotError as exc:
                    return self._json({"ok": False, "error": str(exc)}, 502)
                return self._json({"ok": True})
            if self.path == "/click":
                x, y = int(data.get("x", 0)), int(data.get("y", 0))
                tele.last_click = {"x": x, "y": y, "hex": tele.pixel(x, y), "t": time.time()}
                return self._json({"ok": True, **tele.last_click})
            if self.path == "/reattach":
                try:
                    tele.reattach()
                except SysBotError as exc:
                    return self._json({"ok": False, "error": str(exc)}, 502)
                return self._json({"ok": True})
            if self.path == "/refresh":
                tele._refresh.set()
                return self._json({"ok": True})
            self.send_error(404)

    return Handler


def run_explore(bot: SysBot, *, poll: float = 1.5, port: int = 8765, open_browser: bool = True) -> None:
    import webbrowser

    tele = Teleop(bot, poll=poll, port=port)
    url = tele.start()
    print(f"Teleop running at {url}  (Ctrl+C here to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        with bot.emergency_stop():
            while True:
                time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopped. Buttons released, sticks centred.")
    finally:
        tele.stop()


def save_screenshot(tele: Teleop, path: Path) -> Image.Image:
    img = tele.snapshot()
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return img
