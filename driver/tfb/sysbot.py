"""TCP client for sys-botbase (see docs/sys-botbase.md for the protocol).

Commands are ASCII lines ending in CRLF. Only a few commands reply (pixelPeek,
getVersion, peek...); button and stick commands are fire-and-forget, so the client
never waits for a reply unless the command is known to send one.
"""

from __future__ import annotations

import io
import os
import logging
import socket
import threading
import time
from contextlib import contextmanager
from typing import Callable, Iterator

from PIL import Image, ImageDraw

from .inputs import BUTTONS, Step

log = logging.getLogger("tfb.sysbot")

DEFAULT_PORT = 6000
TERMINATOR = "\r\n"


class SysBotError(RuntimeError):
    pass


# Switches that have answered in this process: once one has, a lost connection to it is waited for (patience), even
# on a new connection object (the research harness opens one for every picture of the creator)
_ANSWERED: set = set()


class SysBot:
    def __init__(
        self,
        host: str | None,
        port: int = DEFAULT_PORT,
        *,
        timeout: float = 5.0,
        dry_run: bool = False,
        input_delay: float = 0.15,
        speed: float = 1.0,
        reconnect_attempts: int = 3,
        patience: float = 180.0,
        on_command: Callable[[str], None] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.dry_run = dry_run
        self.input_delay = input_delay
        self.speed = max(0.1, speed)
        self.reconnect_attempts = reconnect_attempts
        self.patience = patience  # after the quick retries: how long to wait for a Switch that dropped off the network
        self.on_command = on_command
        self._sleep = sleep
        self.keyboard_known = True  # False when the console's language isn't one the keyboard was mapped in
        self._sock: socket.socket | None = None
        self._buf = b""
        self._lock = threading.RLock()
        self.sent: list[str] = []  # every command, including dry-run ones
        # The app window's Stop: a file that appears when it's pressed. Checked before every command, so it stops
        # the same way on every system (a signal can't reach a windowed program's jobs on Windows).
        self._stop_file = os.environ.get("TFB_STOP") or None
        self._stopped = False

    # -- connection ---------------------------------------------------------

    def connect(self) -> None:
        if self.dry_run:
            return
        if not self.host:
            raise SysBotError("No Switch IP set. Use --host, TFB_HOST, or .env (TFB_HOST=192.168.x.x).")
        with self._lock:
            self.close()
            tries = 1 if self._stopped else 1 + min(2, self.reconnect_attempts)  # after Stop: fail at once
            attempt, deadline = 0, None
            while True:
                try:
                    sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
                    break
                except ConnectionRefusedError as exc:
                    # sys-botbase now and then refuses a new connection for a moment mid-copy (twice in one copy,
                    # 29 Nov 2026, with the Switch fine before and after): try again shortly before giving up
                    attempt += 1
                    if attempt >= tries:
                        raise SysBotError(f"Can't reach sys-botbase at {self.host}:{self.port}: {exc}") from exc
                    self._sleep(3.0)
                except OSError as exc:
                    # a Switch that answered before and dropped off the Wi-Fi ("Host is down", then "Network is
                    # unreachable": twice in one hour-long copy, 30 Nov 2026, answering again within minutes) is
                    # waited for, as send() waits; one that never answered (a wrong IP) fails at once
                    if (self.host, self.port) not in _ANSWERED or self._stopped or self.patience <= 0:
                        raise SysBotError(f"Can't reach sys-botbase at {self.host}:{self.port}: {exc}") from exc
                    if deadline is None:
                        deadline = time.monotonic() + self.patience
                        log.warning("The Switch can't be reached (%s). Waiting up to %d seconds for it (is it on, "
                                    "awake and on the Wi-Fi?)", exc, self.patience)
                    if time.monotonic() > deadline:
                        raise SysBotError(f"Can't reach sys-botbase at {self.host}:{self.port}: {exc}") from exc
                    if self._stop_file and os.path.exists(self._stop_file):
                        self._stopped = True
                        raise KeyboardInterrupt("Stop pressed in the app")
                    self._sleep(5.0)
            _ANSWERED.add((self.host, self.port))
            sock.settimeout(self.timeout)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self._sock = sock
            self._buf = b""
            log.info("connected to %s:%s", self.host, self.port)

    def close(self) -> None:
        with self._lock:
            if self._sock is not None:
                try:
                    self._sock.close()
                except OSError:
                    pass
            self._sock = None

    def __enter__(self) -> "SysBot":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- low level ----------------------------------------------------------

    def send(self, command: str, *, expect_reply: bool = False, reply_timeout: float | None = None) -> str | None:
        """Send one command; return the reply line if `expect_reply`."""
        if self._stop_file and not self._stopped and os.path.exists(self._stop_file):
            self._stopped = True  # once: what follows (letting go of every button) still goes through
            raise KeyboardInterrupt("Stop pressed in the app")
        self.sent.append(command)
        if self.on_command:
            self.on_command(command)
        if self.dry_run:
            log.info("[dry-run] %s", command)
            return None
        last_exc: Exception | None = None
        for attempt in range(self.reconnect_attempts + 1):
            try:
                return self._attempt(command, expect_reply, reply_timeout)
            except (OSError, SysBotError) as exc:
                last_exc = exc
                log.warning("send %r failed (%s), reconnecting (%d/%d)", command, exc, attempt + 1, self.reconnect_attempts)
            self._sleep(min(2.0, 0.5 * (attempt + 1)))
        # A Wi-Fi blip can outlast the quick retries. Wait for the Switch to answer again, then send it once more.
        # A Switch that answers straight away but still fails this command doesn't get a second wait, except a reply
        # that only timed out: on slow Wi-Fi a screenshot (280 KB) took 12-20 s for a quarter of an hour (2026-11-23).
        # Asking again for a reply is harmless, so that's tried for up to 5 times the patience.
        start = time.monotonic()
        while self._wait_for_switch():
            try:
                return self._attempt(command, expect_reply, reply_timeout)
            except (OSError, SysBotError) as exc:
                last_exc = exc
                if not (expect_reply and isinstance(exc, TimeoutError)) or time.monotonic() - start > 5 * self.patience:
                    break
            self._sleep(2.0)
        raise SysBotError(f"Lost connection to sys-botbase: {last_exc}")

    def _attempt(self, command: str, expect_reply: bool, reply_timeout: float | None) -> str | None:
        with self._lock:
            try:
                if self._sock is None:
                    self.connect()
                assert self._sock is not None
                if expect_reply:
                    self._drain()
                self._sock.sendall((command + TERMINATOR).encode("ascii"))
                if expect_reply:
                    return self._readline(reply_timeout or max(self.timeout, 10.0))
                return None
            except (OSError, SysBotError):
                self.close()
                raise

    def _wait_for_switch(self) -> bool:
        """True once sys-botbase answers getVersion again, within `patience` seconds. Stop still works."""
        if self.patience <= 0 or self._stopped:  # after Stop, letting go of the buttons mustn't wait a minute
            return False
        deadline = time.monotonic() + self.patience
        log.warning("The Switch stopped answering. Waiting up to %d seconds for it (is it on, awake and on the Wi-Fi?)",
                    self.patience)
        while time.monotonic() < deadline:
            if self._stop_file and not self._stopped and os.path.exists(self._stop_file):
                self._stopped = True
                raise KeyboardInterrupt("Stop pressed in the app")
            try:
                with self._lock:
                    self.connect()
                    assert self._sock is not None
                    self._drain()
                    self._sock.sendall(("getVersion" + TERMINATOR).encode("ascii"))
                    if self._readline(min(self.timeout, 3.0)):
                        log.warning("The Switch is answering again: carrying on.")
                        return True
            except (OSError, SysBotError):
                self.close()
            self._sleep(2.0)
        return False

    def _drain(self) -> None:
        """Throw away stray bytes (e.g. echoes) so the next reply lines up with its command."""
        assert self._sock is not None
        self._buf = b""
        self._sock.setblocking(False)
        try:
            while self._sock.recv(1 << 16):
                pass
        except (BlockingIOError, InterruptedError):
            pass
        finally:
            self._sock.setblocking(True)
            self._sock.settimeout(self.timeout)

    def _readline(self, timeout: float) -> str:
        assert self._sock is not None
        deadline = time.monotonic() + timeout
        while b"\n" not in self._buf:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SysBotError("Timed out waiting for a reply")
            self._sock.settimeout(remaining)
            chunk = self._sock.recv(1 << 16)
            if not chunk:
                raise SysBotError("Connection closed by the Switch")
            self._buf += chunk
        line, _, self._buf = self._buf.partition(b"\n")
        self._sock.settimeout(self.timeout)
        return line.decode("ascii", errors="replace").strip()

    def pause(self, seconds: float) -> None:
        if seconds > 0 and not self.dry_run:
            self._sleep(seconds / self.speed)

    # -- commands -----------------------------------------------------------

    def configure(self, key: str, value: int | str) -> None:
        self.send(f"configure {key} {value}")

    def version(self) -> str:
        reply = self.send("getVersion", expect_reply=True)
        return reply or "dry-run"

    def sync(self) -> None:
        """Barrier: sys-botbase runs one line per loop, so a getVersion reply means every earlier input has run."""
        if not self.dry_run:
            self.version()

    def prime(self) -> None:
        """The first press after the virtual controller attaches can be dropped; spend it on a no-op button.

        sys-botbase keeps the controller's sticks where the last connection left them. A stick left pushed
        over (a run stopped mid-move) overrides the d-pad, so every grid move after that went nowhere: centre
        both first."""
        self.centre_sticks()
        self.send("click UNUSED")
        self.pause(0.3)

    def reattach(self) -> None:
        """Start with a fresh virtual controller.

        The Switch can drop the virtual controller (for example on Controllers > Change Grip/Order)
        while sys-botbase still thinks it's attached, and then every input goes nowhere. Detaching
        and attaching again fixes that. Buttons survive a detach, so release everything first.
        """
        self.release_all()
        self.send("detachController")
        self.pause(0.5)
        self.prime()

    def ping(self) -> tuple[str, float]:
        start = time.monotonic()
        ver = self.version()
        return ver, (time.monotonic() - start) * 1000

    def click(self, button: str, count: int = 1, gap: float | None = None) -> None:
        """Click `count` times, `gap` seconds apart (default input_delay; the game drops presses that
        come too fast while the Mii is animating, so slider presses use a longer gap)."""
        _check(button)
        for _ in range(count):
            self.send(f"click {button}")
            self.pause(self.input_delay if gap is None else max(gap, self.input_delay))

    def touch(self, x: int, y: int) -> None:
        """Tap the touchscreen (screen pixels, 1280x720)."""
        self.send(f"touch {int(x)} {int(y)}")

    def touch_draw(self, points: list[tuple[int, int]]) -> None:
        """Drag through the points (sys-botbase steps one point per pollRate, on its own thread)."""
        self.send("touchDraw " + " ".join(f"{int(x)} {int(y)}" for x, y in points))

    def press(self, button: str) -> None:
        _check(button)
        self.send(f"press {button}")

    def release(self, button: str) -> None:
        _check(button)
        self.send(f"release {button}")

    def hold(self, button: str, seconds: float) -> None:
        self.press(button)
        try:
            if not self.dry_run:
                self._sleep(seconds)  # holds are about real time, not run speed
        finally:
            self.release(button)
        self.pause(self.input_delay)

    def stick(self, side: str, x: int, y: int, duration: float | None = None) -> None:
        side = side.upper()
        if side not in ("LEFT", "RIGHT"):
            raise ValueError("side must be LEFT or RIGHT")
        self.send(f"setStick {side} {x} {y}")
        if duration is not None:
            try:
                if not self.dry_run:
                    self._sleep(duration)
            finally:
                self.send(f"setStick {side} 0 0")
            self.pause(self.input_delay)

    def centre_sticks(self) -> None:
        for side in ("LEFT", "RIGHT"):
            self.send(f"setStick {side} 0 0")

    def release_all(self) -> None:
        """Emergency stop: let go of every button and centre both sticks."""
        for btn in BUTTONS:
            try:
                self.send(f"release {btn}")
            except SysBotError:
                break
        try:
            self.centre_sticks()
        except SysBotError:
            pass

    def screenshot_jpeg(self) -> bytes:
        if self.dry_run:
            return placeholder_jpeg("dry run")
        reply = self.send("pixelPeek", expect_reply=True, reply_timeout=max(self.timeout, 15.0))
        if not reply:
            raise SysBotError("pixelPeek returned an empty line (capture failed; try again, or the game may block captures)")
        try:
            data = bytes.fromhex(reply or "")
        except ValueError as exc:
            raise SysBotError(f"pixelPeek reply wasn't hex ({len(reply or '')} chars)") from exc
        live = os.environ.get("TFB_LIVE")  # the app window shows what the driver last saw
        if live:
            try:
                tmp = f"{live}.tmp"
                with open(tmp, "wb") as fh:
                    fh.write(data)
                os.replace(tmp, live)
            except OSError:
                pass
        return data

    def screenshot(self) -> Image.Image:
        data = self.screenshot_jpeg()
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except Exception as exc:  # noqa: BLE001 - PIL raises many types
            raise SysBotError(f"pixelPeek returned {len(data)} bytes that aren't an image") from exc
        return img.convert("RGB")

    # -- steps --------------------------------------------------------------

    def execute(self, step: Step) -> None:
        if step.kind == "click":
            self.click(step.button or "", step.count, step.seconds or None)
        elif step.kind == "hold":
            self.hold(step.button or "", step.seconds)
        elif step.kind == "press":
            self.press(step.button or "")
        elif step.kind == "release":
            self.release(step.button or "")
        elif step.kind == "wait":
            self.pause(step.seconds)
        elif step.kind == "stick":
            side, x, y = step.stick or ("LEFT", 0, 0)
            self.stick(side, x, y, step.seconds)
        else:
            raise ValueError(f"step kind {step.kind!r} isn't a Switch input")

    @contextmanager
    def emergency_stop(self) -> Iterator["SysBot"]:
        """Ctrl+C (or any error) releases all buttons and centres the sticks."""
        try:
            yield self
        except BaseException:
            log.warning("stopping: releasing all buttons and centring sticks")
            try:
                self.release_all()
            except Exception:  # noqa: BLE001
                pass
            raise


def _check(button: str) -> None:
    if button not in BUTTONS:
        raise ValueError(f"unknown button {button!r}")


def placeholder_image(text: str = "no screen", size: tuple[int, int] = (1280, 720)) -> Image.Image:
    img = Image.new("RGB", size, (24, 26, 32))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, size[0], 72], fill=(40, 44, 56))
    draw.text((24, 26), "Tomodachi Face Builder", fill=(200, 200, 210))
    draw.text((24, size[1] // 2), text, fill=(230, 230, 240))
    return img


def placeholder_jpeg(text: str = "no screen") -> bytes:
    buf = io.BytesIO()
    placeholder_image(text).save(buf, "JPEG", quality=80)
    return buf.getvalue()
