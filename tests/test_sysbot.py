import pytest

from mock_sysbot import MockSysBot
from tfb.inputs import parse_token
from tfb.sysbot import SysBot, SysBotError


def test_commands_reach_the_mock(mock, bot):
    bot.click("A")
    bot.click("DRIGHT", 2)
    bot.press("ZL")
    bot.release("ZL")
    bot.stick("LEFT", 0, -32768, duration=0.01)
    bot.execute(parse_token("hold:B:0.01"))
    bot.sync()
    assert mock.inputs() == [
        "click A", "click DRIGHT", "click DRIGHT", "press ZL", "release ZL",
        "setStick LEFT 0 -32768", "setStick LEFT 0 0", "press B", "release B",
    ]


def test_version_and_screenshot(bot):
    assert bot.version() == "mock-2.4"
    img = bot.screenshot()
    assert img.size == (1280, 720)


def test_screenshot_after_inputs_is_in_order(mock, bot):
    bot.click("A")
    bot.screenshot()
    assert mock.commands[-1] == "pixelPeek"


def test_dry_run_sends_nothing():
    seen = []
    b = SysBot(None, dry_run=True, on_command=seen.append)
    b.connect()
    b.click("A")
    b.hold("B", 5)  # no sleeping in dry run
    assert seen == ["click A", "press B", "release B"]
    assert b.screenshot().size == (1280, 720)


def test_unknown_button_refused(bot):
    # sys-botbase presses A for unknown tokens, so the client must refuse them itself.
    with pytest.raises(ValueError):
        bot.click("a")
    with pytest.raises(ValueError):
        bot.click("JUMP")


def test_no_host_is_a_clear_error():
    with pytest.raises(SysBotError, match="No Switch IP"):
        SysBot(None).connect()


def test_unreachable_host():
    with pytest.raises(SysBotError, match="Can't reach"):
        SysBot("127.0.0.1", 1, timeout=0.5).connect()


def test_reconnects_after_server_restart():
    m = MockSysBot().start()
    port = m.port
    b = SysBot(m.host, port, input_delay=0, timeout=1, sleep=lambda s: None)
    b.connect()
    b.click("A")
    b.sync()
    m.stop()
    m2 = MockSysBot(port=port).start()
    try:
        # The first send may appear to succeed on the dead socket; the reply-bearing call must recover.
        b.click("B")
        assert b.version() == "mock-2.4"
        b.click("X")
        b.sync()
        assert "click X" in m2.inputs()
    finally:
        b.close()
        m2.stop()


def test_waits_for_a_switch_that_drops_off_the_network():
    import threading, time

    m = MockSysBot().start()
    port = m.port
    # One quick try (half a second), so only the wait can still find it when it's back after 1.5 seconds.
    b = SysBot(m.host, port, input_delay=0, timeout=0.5, reconnect_attempts=0, patience=10)
    b.connect()
    m.stop()
    back: list = []
    threading.Timer(1.5, lambda: back.append(MockSysBot(port=port).start())).start()
    try:
        t = time.monotonic()
        assert b.version() == "mock-2.4"
        assert time.monotonic() - t >= 1.4
    finally:
        b.close()
        for x in back:
            x.stop()


def test_gives_up_when_the_switch_stays_away():
    m = MockSysBot().start()
    port = m.port
    import time

    # A real (short) sleep: a no-op one makes the wait hammer a closed port, and macOS then rate-limits localhost
    # replies, which upsets the tests after it.
    b = SysBot(m.host, port, input_delay=0, timeout=0.2, patience=0.5, sleep=lambda s: time.sleep(min(s, 0.1)))
    b.connect()
    m.stop()
    with pytest.raises(SysBotError, match="Lost connection"):
        b.version()


def test_no_wait_after_stop(tmp_path, monkeypatch):
    stop = tmp_path / "stop"
    monkeypatch.setenv("TFB_STOP", str(stop))
    import socket, time

    with socket.socket() as s:  # a port nothing listens on: the Switch is gone
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    b = SysBot("127.0.0.1", port, input_delay=0, timeout=0.2, reconnect_attempts=0, patience=30, sleep=lambda s: None)
    stop.touch()
    with pytest.raises(KeyboardInterrupt):
        b.click("A")
    t = time.monotonic()
    with pytest.raises(SysBotError):
        b.version()  # what follows Stop (letting go of buttons) fails at once rather than waiting 30 s
    assert time.monotonic() - t < 3


def test_emergency_stop_releases_on_ctrl_c(mock, bot):
    with pytest.raises(KeyboardInterrupt):
        with bot.emergency_stop():
            bot.press("A")
            raise KeyboardInterrupt
    bot.sync()
    inputs = mock.inputs()
    assert inputs[0] == "press A"
    assert "release A" in inputs and "release ZR" in inputs
    assert inputs[-2:] == ["setStick LEFT 0 0", "setStick RIGHT 0 0"]


def test_empty_pixelpeek_reply_is_an_error():
    m = MockSysBot(screen=None).start()
    m.handle = lambda line: "" if line == "pixelPeek" else None  # type: ignore[method-assign]
    try:
        b = SysBot(m.host, m.port, timeout=1)
        b.connect()
        with pytest.raises(SysBotError, match="empty"):
            b.screenshot()
    finally:
        m.stop()


def test_a_refused_connection_is_tried_again(monkeypatch):
    import socket as socket_
    from tfb import sysbot as sb

    calls = []

    class FakeSock:
        def settimeout(self, t): pass
        def setsockopt(self, *a): pass
        def close(self): pass

    def create(addr, timeout=None):
        calls.append(addr)
        if len(calls) < 3:
            raise ConnectionRefusedError(61, "Connection refused")
        return FakeSock()

    monkeypatch.setattr(socket_, "create_connection", create)
    bot = sb.SysBot("10.0.0.2", 6000, sleep=lambda s: None)
    bot.connect()
    assert len(calls) == 3

    calls.clear()
    monkeypatch.setattr(socket_, "create_connection", lambda addr, timeout=None: (calls.append(addr), (_ for _ in ()).throw(ConnectionRefusedError(61, "Connection refused")))[1])
    with pytest.raises(sb.SysBotError, match="Can't reach"):
        bot.connect()
    assert len(calls) == 3


def test_a_switch_that_answered_is_waited_for_when_it_drops_off_the_wifi(monkeypatch):
    # "Host is down" on a new connection, an hour into a copy (30 Nov 2026): waited for, not a crash
    import socket
    from tfb import sysbot as SB

    m = MockSysBot().start()
    try:
        real = socket.create_connection
        SysBot(m.host, m.port, input_delay=0).connect()  # it has answered once
        down = [2]

        def flaky(addr, timeout=None):
            if down[0]:
                down[0] -= 1
                raise OSError(64, "Host is down")
            return real(addr, timeout=timeout)

        monkeypatch.setattr(SB.socket, "create_connection", flaky)
        b = SysBot(m.host, m.port, input_delay=0, patience=30, sleep=lambda s: None)  # a new object, as the harness opens
        assert b.version() == "mock-2.4"
        assert down[0] == 0
    finally:
        m.stop()


def test_a_switch_that_never_answered_fails_at_once(monkeypatch):
    from tfb import sysbot as SB

    def dead(addr, timeout=None):
        raise OSError(64, "Host is down")

    monkeypatch.setattr(SB.socket, "create_connection", dead)
    b = SysBot("192.0.2.1", 6000, input_delay=0, patience=30, sleep=lambda s: (_ for _ in ()).throw(AssertionError("waited")))
    with pytest.raises(SysBotError):
        b.connect()
