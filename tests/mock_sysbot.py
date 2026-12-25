"""A fake sys-botbase for testing without the console.

Speaks the same line protocol (CRLF-terminated ASCII commands on TCP), records
every command it receives, and answers pixelPeek with a hex-encoded JPEG and
getVersion with a version string. Button and stick commands get no reply, just
like the real thing.

Run it standalone:   python tests/mock_sysbot.py --port 6000
Then point the driver at it:   tfb --host 127.0.0.1 ping
"""

from __future__ import annotations

import argparse
import io
import socketserver
import threading
from typing import Callable

from PIL import Image, ImageDraw

VERSION = "mock-2.4"


def default_screen(commands: list[str]) -> Image.Image:
    img = Image.new("RGB", (1280, 720), (30, 33, 40))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 1280, 96], fill=(52, 58, 72))
    draw.text((24, 36), "MOCK SWITCH", fill=(235, 235, 240))
    inputs = [c for c in commands if not c.startswith(("pixelPeek", "get", "configure"))]
    draw.text((24, 130), f"{len(inputs)} inputs received", fill=(200, 200, 210))
    for i, cmd in enumerate(inputs[-20:]):
        draw.text((24, 170 + i * 24), cmd, fill=(160, 200, 255))
    return img


class MockSysBot:
    def __init__(self, host: str = "127.0.0.1", port: int = 0,
                 screen: Callable[[list[str]], Image.Image] | None = None, verbose: bool = False,
                 sim=None):
        self.commands: list[str] = []
        self.sim = sim  # a creator_sim.CreatorSim: inputs drive it and screenshots show it
        if sim is not None and screen is None:
            screen = sim.render
        self.clients: list = []
        self.screen = screen or default_screen
        self.verbose = verbose
        self.blank_screens = False  # True: pixelPeek answers an empty line (capture blocked)
        self.game = {"getTitleID": "010051F0207B2000", "getBuildID": "b39fef373fb12154", "getSystemLanguage": "12"}
        self.lock = threading.Lock()
        mock = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                mock.clients.append(self.request)
                buf = b""
                while True:
                    chunk = self.request.recv(4096)
                    if not chunk:
                        return
                    buf += chunk
                    while b"\r\n" in buf:
                        raw, _, buf = buf.partition(b"\r\n")
                        reply = mock.handle(raw.decode("ascii", errors="replace").strip())
                        if reply is not None:
                            self.request.sendall(reply.encode("ascii") + b"\n")

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.server = Server((host, port), Handler)
        self.host, self.port = self.server.server_address[:2]
        self._thread: threading.Thread | None = None

    def handle(self, line: str) -> str | None:
        if not line:
            return None
        with self.lock:
            self.commands.append(line)
            snapshot = list(self.commands)
        if self.verbose:
            print(f"<- {line}")
        cmd = line.split()[0]
        if self.sim is not None:
            with self.lock:
                self.sim.command(line)
        if cmd == "getVersion":
            return VERSION
        if cmd in self.game:  # getTitleID, getBuildID, getSystemLanguage: the mapped game by default
            return self.game[cmd]
        if cmd == "pixelPeek":
            if self.blank_screens:
                return ""
            buf = io.BytesIO()
            options = getattr(self.sim, "jpeg_options", None) or {"quality": 85}
            self.screen(snapshot).convert("RGB").save(buf, "JPEG", **options)
            return buf.getvalue().hex()
        if cmd in ("peek", "peekMain", "peekAbsolute"):
            size = int(line.split()[-1], 0) if len(line.split()) > 2 else 4
            return "00" * size
        return None  # click/press/release/setStick/configure: no reply

    def inputs(self) -> list[str]:
        with self.lock:
            return [c for c in self.commands if not c.startswith(("pixelPeek", "get", "configure"))]

    def start(self) -> "MockSysBot":
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        """Stop listening and drop every connected client (like the Switch going to sleep)."""
        self.server.shutdown()
        self.server.server_close()
        for sock in self.clients:
            try:
                sock.shutdown(2)
                sock.close()
            except OSError:
                pass

    def __enter__(self) -> "MockSysBot":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Fake sys-botbase server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=6000)
    ap.add_argument("-q", "--quiet", action="store_true")
    ap.add_argument("--sim", action="store_true", help="Simulate the Mii creator (needs config/menu_map.yaml)")
    args = ap.parse_args(argv)
    sim = None
    if args.sim:
        from pathlib import Path

        import yaml
        from creator_sim import CreatorSim

        root = Path(__file__).resolve().parents[1]
        mm = yaml.safe_load((root / "config/menu_map.yaml").read_text(encoding="utf-8"))
        pal = yaml.safe_load((root / "config/palette.yaml").read_text(encoding="utf-8"))
        sim = CreatorSim(mm, pal, hold_threshold=0.5)
    mock = MockSysBot(args.host, args.port, verbose=not args.quiet, sim=sim)
    print(f"Mock sys-botbase listening on {mock.host}:{mock.port} (Ctrl+C to stop)")
    try:
        mock.server.serve_forever()
    except KeyboardInterrupt:
        print(f"\nStopped after {len(mock.commands)} commands.")
    finally:
        mock.server.server_close()


if __name__ == "__main__":
    main()
