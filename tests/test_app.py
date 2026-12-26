"""The app window's server and jobs: prompts become buttons, writes need the app's header, and a job is the
same tfb command as in a terminal (here in dry-run, so nothing reaches a Switch)."""

import json
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from tfb import config as cfg
from tfb.app import App, make_handler
from tfb.jobs import Job, options


@pytest.mark.parametrize("prompt, want", [
    ("Press Enter to start (or type q to quit): ", [("", "Start"), ("q", "Quit")]),
    ("  Type 'add' to press Add Mii, which puts this Mii on the island, or anything else to leave it: ",
     [("add", "Press Add Mii"), ("", "Leave it")]),
    ("  Type 'done' to press + (I'm done!) now, or anything else to leave it open: ",
     [("done", "Press + (I'm done!) now"), ("", "Leave it open")]),
    ("  [r]etry this feature / [s]kip it / [c]ontinue anyway / [a]bort: ",
     [("r", "Retry this feature"), ("s", "Skip it"), ("c", "Continue anyway"), ("a", "Abort")]),
    ("  Press Enter when done (s=skip this feature, a=abort): ", [("", "Done"), ("s", "Skip this feature"), ("a", "Abort")]),
    ("  Close any open palette (B) so the creator shows its normal screen, then press Enter (a=abort): ",
     [("", "Continue"), ("a", "Abort")]),
    ("Finish it as 'Pizza' (salty, hot)? Type 'yes': ", [("yes", "Yes"), ("", "No")]),
    ("  next: Y  [Enter=do it, c=stop stepping, a=abort] ", [("", "Do it"), ("c", "Stop stepping"), ("a", "Abort")]),
])
def test_terminal_prompts_become_buttons(prompt, want):
    assert [(o["key"], o["label"]) for o in options(prompt)] == want


@pytest.mark.parametrize("prompt, answer, status", [
    ("Press Enter to start (or type q to quit): ", "q", "stopped"),  # Quit before it starts: nothing made (10 December)
    ("Press Enter to start (or type q to quit): ", "", "finished"),
    ("Press Enter to go on (or type q to leave it in the creator): ", "q", "finished"),  # the copy was made
])
def test_a_job_asks_and_is_answered(tmp_path, prompt, answer, status):
    script = tmp_path / "ask.py"
    script.write_text(f"x = input({prompt!r})\nprint('got', repr(x))\n", encoding="utf-8")
    import sys

    job = Job("test", [], "test", cwd=tmp_path, command=[sys.executable, "-u", str(script)])
    for _ in range(50):
        time.sleep(0.1)
        if job.question():
            break
    assert job.question() == prompt.strip()
    assert job.answer(answer)
    for _ in range(50):
        time.sleep(0.1)
        if job.status != "running":
            break
    assert job.status == status
    assert job.lines[-1] == f"got {answer!r}"


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "SPECS", tmp_path / "specs")
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<p>hi</p>", encoding="utf-8")
    app = App(web, tmp_path / "data")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), None)
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(app, port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}", app
    httpd.shutdown()


def call(url, method="GET", body=None, headers=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def test_writes_need_the_apps_header(server):
    url, _ = server
    assert call(f"{url}/api/specs/a.json", "PUT", {"name": "a"})[0] == 403
    code, _ = call(f"{url}/api/specs/a.json", "PUT", {"name": "a"}, {"X-TFB": "1"})
    assert code == 200
    code, body = call(f"{url}/api/specs")
    assert code == 200 and json.loads(body)[0]["name"] == "a"


def test_other_host_names_are_refused(server):
    url, _ = server
    assert call(f"{url}/api/specs", headers={"Host": "evil.example"})[0] == 403


def test_spec_names_and_jobs_are_checked(server):
    url, _ = server
    assert call(f"{url}/api/specs/..%2Fx.json", "PUT", {}, {"X-TFB": "1"})[0] == 400
    code, body = call(f"{url}/api/job", "POST", {"kind": "shared", "source": "rm -rf /"}, {"X-TFB": "1"})
    assert code == 400
    code, body = call(f"{url}/api/job", "POST", {"kind": "run", "file": "missing.json"}, {"X-TFB": "1"})
    assert code == 400 and b"Save the character first" in body


def test_pages_come_from_the_built_app(server):
    url, _ = server
    code, body = call(f"{url}/anything")
    assert code == 200 and body == b"<p>hi</p>"
    code, body = call(f"{url}/..%2F..%2Fetc%2Fpasswd")
    assert code == 403 or body == b"<p>hi</p>"  # never a file outside web/


def test_finding_a_switch_asks_only_its_version(tmp_path):
    """A stand-in sys-botbase on this machine is found; it's only asked getVersion."""
    import ipaddress
    import socket

    from tfb import discover

    got = []
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]

    def serve():
        conn, _ = srv.accept()
        with conn:
            got.append(conn.recv(64))
            conn.sendall(b"2.5\n")
    threading.Thread(target=serve, daemon=True).start()
    found = discover.find(port, networks=[ipaddress.ip_network("127.0.0.0/30")])
    srv.close()
    assert found == [{"host": "127.0.0.1", "version": "2.5"}]
    assert got == [b"getVersion\r\n"]


def test_failures_are_explained_in_plain_words():
    from tfb.jobs import problem

    assert "stopped answering" in problem(["Traceback", "tfb.sysbot.SysBotError: Can't reach sys-botbase at 1.2.3.4:6000: timed out"], "failed")
    assert "stopped answering" in problem(["tfb.sysbot.SysBotError: Lost connection to sys-botbase: [Errno 64] Host is down"], "failed")
    assert "paint screen" in problem(["Stopped: the paint editor isn't on screen (Face paint > Add face paint), or a dialog is open"], "failed")
    assert "screen expected" in problem(["Stopped: expected the item's name screen, so I stopped pressing buttons"], "failed")
    assert "keyboard" in problem(["Stopped: the keyboard map has no key for 'ø'"], "failed")
    assert "picture of its screen" in problem(["SysBotError: pixelPeek returned an empty line (capture failed; try again)"], "failed")
    assert "Find it for me" in problem(["SysBotError: No Switch IP set. Use --host, TFB_HOST, or .env (TFB_HOST=192.168.x.x)."], "failed")
    assert "From scratch" in problem(["Stopped: the creator isn't showing: open Add a Mii > From scratch first."], "failed")
    assert "rather than press Add Mii" in problem(["AfterFaceError: the summary is already showing, so I won't press + (Add Mii)"], "failed")
    assert "pen options" in problem(["PaintError: colour slot 3's editor didn't open"], "failed")
    framed = ["╭──── Traceback (most recent call last) ────╮", "│ ❱ 472 │ x  │", "╰──────────╯", "OddError: cannot read it at ", "0x1059d8860>"]
    assert "inside the app" in problem(framed, "failed") and "(OddError: cannot read it at 0x1059d8860>)" in problem(framed, "failed")
    # a character started with the creator not open: the last line is only where the log is (25 December)
    end = ["", "Result: aborted. Log and screenshots: /somewhere/runs/1"]
    said = "Stopped: stopped at face_shape: %s. Releasing all buttons and centring sticks."
    assert "From scratch" in problem([said % "the cursor isn't on the left bar after pressing Y (is a palette or dialog open?)", *end], "failed")
    assert problem([said % "the grid didn't settle", *end], "failed") == "It stopped at face shape: the grid didn't settle."
    assert "You ended it" in problem(["Stopped: aborted at eyes. Releasing all buttons and centring sticks.", *end], "failed")
    assert problem(["╭─ Error ──╮", "│ Invalid value: no name   │", "╰──────────╯"], "failed").endswith("Invalid value: no name")
    assert "Mii's page" in problem(["https://tomodachishare.com/user/1 isn't a file or a TomodachiShare link."], "failed")
    assert "carries on from where it stopped" in problem(
        ["Stopped: the Mii stays turned away: Face forwards (the right stick) didn't bring it round. Run it again to carry on from there."], "failed")
    assert "screen expected" in problem(["FitError: the Parts list didn't open"], "failed")
    assert "screen expected" in problem(["AfterFaceError: expected the voice screen, but it shows the name screen"], "failed")
    assert "sys-botbase is running" in problem(["FitError: couldn't read the creator's memory"], "failed")
    assert "voice setting" in problem(["AfterFaceError: couldn't set the voice's pitch to 20"], "failed")
    assert "Nothing to cut out" in problem(["PaintError: couldn't find anything to cut out in the photo"], "failed")
    assert problem(["Exact: all 60 stored numbers match the file."], "finished") is None
    assert problem([], "stopped").startswith("Stopped.")
    assert problem(["ValueError: odd"], "failed") == "It stopped with a problem: ValueError: odd"
    crash = problem(["Traceback (most recent call last):", '  File "x.py", line 3, in <module>', "KeyError: 'eyes'"], "failed")
    assert crash.startswith("Something went wrong inside the app") and "KeyError: 'eyes'" in crash
    assert "disk is full" in problem(["OSError: [Errno 28] No space left on device"], "failed")
    assert "out of memory" in problem(["Traceback (most recent call last):", "MemoryError"], "failed")
    assert "Download it again" in problem(["ModuleNotFoundError: No module named 'numpy'"], "failed")


def test_stop_reaches_the_job(tmp_path):
    """Stop must reach the job (Ctrl+C, or the stop file), so the runner lets go of every button."""
    import sys

    script = tmp_path / "hold.py"
    script.write_text(  # like the driver: stops on Ctrl+C, or when the stop file appears before its next command
        "import os, time\nprint('holding', flush=True)\ntry:\n    for _ in range(300):\n"
        "        if os.path.exists(os.environ['TFB_STOP']):\n            raise KeyboardInterrupt\n        time.sleep(0.1)\n"
        "except KeyboardInterrupt:\n    print('let go')\n", encoding="utf-8")
    job = Job("test", [], "test", cwd=tmp_path, command=[sys.executable, "-u", str(script)])
    for _ in range(50):
        time.sleep(0.1)
        if job.lines:
            break
    job.stop()
    for _ in range(50):
        time.sleep(0.1)
        if job.status != "running":
            break
    assert job.status == "stopped" and job.lines[-1] == "let go"


@pytest.mark.skipif(sys.platform != "darwin", reason="caffeinate is macOS's")
def test_a_job_keeps_the_mac_awake_until_it_ends(tmp_path):
    """Picturing the parts takes hours: the Mac mustn't go to sleep on its own while a job runs."""
    script = tmp_path / "wait.py"
    script.write_text("import time\nprint('working', flush=True)\ntime.sleep(1.5)\n", encoding="utf-8")
    job = Job("test", [], "test", cwd=tmp_path, command=[sys.executable, "-u", str(script)])
    assert job.awake is not None and job.awake.args[-2:] == ["-w", str(job.proc.pid)]
    time.sleep(0.3)
    assert job.awake.poll() is None  # held while the job runs
    for _ in range(60):
        time.sleep(0.1)
        if job.status != "running" and job.awake.poll() is not None:
            break
    assert job.status == "finished" and job.awake.poll() is not None  # and let go with it


def _held_job(app, tmp_path, script):
    path = tmp_path / "hold.py"
    path.write_text(script, encoding="utf-8")
    job = Job("shared", [], "Copy Peter", cwd=tmp_path, command=[sys.executable, "-u", str(path)])
    app.job = job
    job.keeper = threading.Thread(target=app._keep_result, args=(job, {"kind": "shared", "source": "3424"}), daemon=True)
    job.keeper.start()
    for _ in range(50):
        time.sleep(0.1)
        if job.lines:
            break
    return job


def test_closing_the_window_waits_for_the_job_to_let_go_and_keeps_it(tmp_path):
    """Closing the window stops the job as Stop does and waits for it to end before the app does, so it's in Made on
    this Mac (on 4 December it wasn't: the app ended first)."""
    app = App(tmp_path / "web", tmp_path / "data")
    job = _held_job(app, tmp_path, (
        "import os, time\nprint('holding', flush=True)\ntry:\n    for _ in range(300):\n"
        "        if os.path.exists(os.environ['TFB_STOP']):\n            raise KeyboardInterrupt\n        time.sleep(0.1)\n"
        "except KeyboardInterrupt:\n    time.sleep(0.5)\n    print('let go')\n"))
    app.close()
    assert job.status == "stopped" and job.lines[-1] == "let go"
    (got,) = app.recent()
    assert got["title"] == "Copy Peter" and got["status"] == "stopped"


def test_closing_the_window_ends_a_job_that_wont_stop(tmp_path):
    app = App(tmp_path / "web", tmp_path / "data")
    job = _held_job(app, tmp_path, (
        "import signal, time\nsignal.signal(signal.SIGINT, signal.SIG_IGN)\nprint('holding', flush=True)\n"
        "time.sleep(30)\n"))
    t0 = time.monotonic()
    app.close(wait=0.5)
    assert job.proc.poll() is not None and time.monotonic() - t0 < 6


def test_a_finished_job_keeps_its_last_picture_and_how_to_run_it_again(tmp_path):
    import sys

    app = App(tmp_path / "web", tmp_path / "data")
    app.live.write_bytes(b"\xff\xd8 a picture")
    job = Job("shared", [], "Copy Peter", cwd=tmp_path, command=[sys.executable, "-c", "print('done')"])
    app._keep_result(job, {"kind": "shared", "source": "3424", "paint": True, "junk": 1})
    (got,) = app.recent()
    assert got["title"] == "Copy Peter" and got["status"] == "finished" and got["picture"]
    assert got["again"] == {"kind": "shared", "source": "3424", "paint": True}
    app.live.unlink()


def test_a_stopped_character_run_carries_on_from_the_part_it_was_on(tmp_path, monkeypatch):
    import sys

    monkeypatch.setattr(cfg, "RUNS", tmp_path / "runs")
    app = App(tmp_path / "web", tmp_path / "data")
    job = Job("run", [], "Make Alex", cwd=tmp_path, command=[sys.executable, "-c", "import sys; sys.exit(1)"])
    run = cfg.RUNS / "x-alex"
    run.mkdir(parents=True)
    (run / "log.jsonl").write_text("\n".join(json.dumps(e) for e in (
        {"event": "category", "category": "hair"}, {"event": "category", "category": "eyes"}, {"event": "abort"})), encoding="utf-8")
    for _ in range(50):
        time.sleep(0.1)
        if job.status != "running":
            break
    assert job.status == "failed" and app.resume_point(job) == "eyes"


def test_a_stopped_copy_carries_on_only_while_on_the_face_parts(tmp_path, monkeypatch):
    import sys

    monkeypatch.setattr(cfg, "RUNS", tmp_path / "runs")
    app = App(tmp_path / "web", tmp_path / "data")
    run = cfg.RUNS / "x-shared-peter"
    run.mkdir(parents=True)
    (run / "log.jsonl").write_text("\n".join(json.dumps(e) for e in (
        {"event": "category", "category": "hair"}, {"event": "category", "category": "mouth"})), encoding="utf-8")

    def stopped(printed: str) -> Job:
        job = Job("shared", [], "Copy Peter", cwd=tmp_path, command=[sys.executable, "-c", f"print({printed!r}); raise SystemExit(1)"])
        for _ in range(50):
            time.sleep(0.1)
            if job.status != "running":
                break
        return job

    assert app.resume_point(stopped("Peter Griffin: spec in x")) == "mouth"
    assert app.resume_point(stopped("=== Face paint ===")) is None
    assert app.resume_point(stopped("The face is done. Next from the file: body, name")) is None
    assert app.resume_point(stopped("Next: the screens after the face (name from the page, the rest left as they come), then")) is None


def test_carrying_on_a_copy_passes_the_part(tmp_path, monkeypatch):
    import sys

    import tfb.jobs as J

    monkeypatch.setattr(J, "tfb_command", lambda args: [sys.executable, "-c", "pass"])
    app = App(tmp_path / "web", tmp_path / "data")
    job = app.start({"kind": "shared", "source": "3424", "from": "eyes"})
    assert job.args == ["shared", "3424", "--from", "eyes"] and job.title.endswith("(carrying on)")
    job.proc.wait()
    for _ in range(50):
        if job.status != "running":
            break
        time.sleep(0.1)
    with pytest.raises(ValueError):
        app.start({"kind": "shared", "source": "3424", "from": "eyes; rm"})


def test_fitting_a_copy_passes_the_flag(tmp_path, monkeypatch):
    import sys

    import tfb.jobs as J

    monkeypatch.setattr(J, "tfb_command", lambda args: [sys.executable, "-c", "pass"])
    app = App(tmp_path / "web", tmp_path / "data")
    job = app.start({"kind": "shared", "source": "3424", "fit": True, "paint": False})
    assert job.args == ["shared", "3424", "--no-paint", "--fit"]
    job.proc.wait()


def test_a_picture_copy_keeps_the_picture_and_its_landmarks(tmp_path, monkeypatch):
    import io
    import sys

    from PIL import Image

    import tfb.jobs as J

    monkeypatch.setattr(J, "tfb_command", lambda args: [sys.executable, "-c", "pass"])
    app = App(tmp_path / "web", tmp_path / "data")
    buf = io.BytesIO()
    Image.new("RGB", (40, 50), (200, 150, 120)).save(buf, "JPEG")
    got = app.upload_picture(buf.getvalue())
    assert (got["width"], got["height"]) == (40, 50)
    pic = tmp_path / "data" / "pictures" / f"{got['upload']}.png"
    assert pic.exists()
    job = app.start({"kind": "picture", "upload": got["upload"], "landmarks": [[10.5, 20], [30, 40]], "paint": True})
    lp = pic.with_suffix(".json")
    assert job.args == ["copy-picture", str(pic), "--landmarks", str(lp), "--paint"]
    assert json.loads(lp.read_text()) == [[10.5, 20], [30, 40]]
    job.proc.wait()
    for _ in range(50):  # the reader marks it finished just after the process ends
        if job.status != "running":
            break
        time.sleep(0.1)
    # the copy is named after the user's file, not the upload's random key (2 December)
    job = app.start({"kind": "picture", "upload": got["upload"], "name": "-Ann's Mii"})
    assert job.args == ["copy-picture", str(pic), "--name=-Ann's Mii"]
    job.proc.wait()
    with pytest.raises(ValueError):
        app.upload_picture(b"not a picture")
    with pytest.raises(ValueError):
        app.start({"kind": "picture", "upload": "../../etc/passwd"})
    with pytest.raises(ValueError):
        app.start({"kind": "picture", "upload": got["upload"], "landmarks": [["x", 1]]})
    # a face marked by hand (9 December): three points, passed on in their own file
    for _ in range(50):
        if job.status != "running":
            break
        time.sleep(0.1)
    job = app.start({"kind": "picture", "upload": got["upload"], "marks": [[12, 20], [28, 20.5], [20, 41]]})
    mp = pic.with_suffix(".marks.json")
    assert job.args == ["copy-picture", str(pic), "--marks", str(mp)]
    assert json.loads(mp.read_text()) == [[12, 20], [28, 20.5], [20, 41]]
    job.proc.wait()
    for _ in range(50):
        if job.status != "running":
            break
        time.sleep(0.1)
    for bad in ([[1, 2], [3, 4]], [[1, 2], [3, 4], ["x", 5]], "eyes"):
        with pytest.raises(ValueError):
            app.start({"kind": "picture", "upload": got["upload"], "marks": bad})
    # Again from Made on this computer keeps the face found or marked for the first run (10 December)
    for face, body in (("landmarks", {"landmarks": [[10.5, 20], [30, 40]]}), ("marks", {"marks": [[12, 20], [28, 20.5], [20, 41]]})):
        job = app.start({"kind": "picture", "upload": got["upload"], **body})
        job.proc.wait()
        rec = tmp_path / "data" / "results" / f"{job.id}.json"
        for _ in range(50):
            if rec.exists() and job.status != "running":
                break
            time.sleep(0.1)
        again = json.loads(rec.read_text())["again"]
        assert again["face"] == face and face not in again  # the file's name, not the points themselves
        fp = pic.with_suffix(".json" if face == "landmarks" else ".marks.json")
        job = app.start(again)
        assert job.args == ["copy-picture", str(pic), "--" + face, str(fp)]
        job.proc.wait()
        for _ in range(50):
            if job.status != "running":
                break
            time.sleep(0.1)
    pic.with_suffix(".marks.json").unlink()
    with pytest.raises(ValueError, match="face has gone"):
        app.start({"kind": "picture", "upload": got["upload"], "face": "marks"})


def test_hello_says_it_is_face_builder(server):
    url, _ = server
    code, body = call(f"{url}/api/hello")
    assert code == 200 and json.loads(body) == {"app": "face-builder"}


def test_two_quick_starts_make_one_job(tmp_path, monkeypatch):
    """Two clicks at once: one job starts, the other is told something is already running."""
    import sys

    monkeypatch.setattr(cfg, "SPECS", tmp_path / "specs")
    cfg.SPECS.mkdir()
    (cfg.SPECS / "a.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("tfb.app.Job", lambda *a, **k: Job("run", [], "t", cwd=tmp_path, command=[sys.executable, "-c", "import time; time.sleep(2)"]))
    app = App(tmp_path / "web", tmp_path / "data")
    results = []

    def go():
        try:
            results.append(app.start({"kind": "run", "file": "a.json"}))
        except RuntimeError as exc:
            results.append(exc)
    threads = [threading.Thread(target=go) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(isinstance(r, Job) for r in results) == 1
    app.job.stop()


def test_the_stop_file_stops_the_driver_once(tmp_path, monkeypatch):
    """Stop on any system: the driver refuses the next command once, then lets the button release through."""
    from tfb.sysbot import SysBot

    stop = tmp_path / "stop"
    monkeypatch.setenv("TFB_STOP", str(stop))
    bot = SysBot("192.0.2.1", dry_run=True)
    bot.click("A")
    stop.touch()
    with pytest.raises(KeyboardInterrupt):
        bot.click("A")
    bot.release_all()  # what the runner does next: goes through
    assert bot.sent[-1] != "click A"


def test_macos_keeping_the_app_off_the_network_is_named(tmp_path, monkeypatch):
    """A freshly built app got "[Errno 65] No route to host" for a Switch the terminal reached in 13 ms: macOS's
    local network permission, not the Switch (2 December). The window said "isn't answering. Is it on?"."""
    import ipaddress
    import sys

    from tfb import discover
    from tfb.sysbot import SysBotError

    monkeypatch.setattr(sys, "platform", "darwin")
    no_route = OSError(65, "No route to host")
    wrapped = SysBotError("Can't reach sys-botbase at 192.168.1.50:6000: [Errno 65] No route to host")
    assert discover.blocked(no_route) and discover.blocked(wrapped)
    assert not discover.blocked(TimeoutError("timed out")) and not discover.blocked(ConnectionRefusedError(61, "refused"))
    assert discover.network_blocked([no_route] * 9 + [TimeoutError()], 10)
    assert not discover.network_blocked([no_route] * 5 + [TimeoutError()] * 5, 10) and not discover.network_blocked([], 0)

    app = App(tmp_path / "web", tmp_path / "data")
    monkeypatch.setattr(cfg, "switch_host", lambda cli: "192.168.1.50")
    monkeypatch.setattr(App, "_bot", lambda self: (_ for _ in ()).throw(wrapped))
    st = app.switch_status()
    assert not st["ok"] and st["blocked"] and "Local Network" in st["message"]

    def find(port, networks=None, errors=None, skip=None):
        errors.extend([no_route] * 2)
        return []
    monkeypatch.setattr(discover, "local_networks", lambda: [ipaddress.ip_network("10.9.9.0/30")])
    monkeypatch.setattr(discover, "find", find)
    got = app.find_switch()
    assert got["found"] == [] and got["blocked"] and got["message"] == discover.LOCAL_NETWORK

    monkeypatch.setattr(sys, "platform", "win32")  # the same errno elsewhere is left as it was
    assert not discover.blocked(no_route)
    assert "isn't answering" in app.switch_status()["message"]


def test_a_big_picture_is_taken_and_a_bigger_file_is_refused_with_a_reason(tmp_path):
    """A detailed 1200 px picture is nearly 3 MB as PNG: it was refused, and the connection dropped (25 December)."""
    import io
    import os

    from PIL import Image

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), None)
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(App(tmp_path, tmp_path / "data"), port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def post(path, data):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data, {"X-TFB": "1"})
        return json.loads(urllib.request.urlopen(r).read())

    try:
        png = io.BytesIO()
        Image.frombytes("RGB", (1000, 1000), os.urandom(3_000_000)).save(png, "PNG")
        assert len(png.getvalue()) > 2_000_000
        assert post("/api/picture/upload", png.getvalue())["width"] == 1000
        with pytest.raises(urllib.error.HTTPError) as e:
            post("/api/shared/upload", b"x" * 5_000_000)
        assert e.value.code == 400 and "too big" in e.value.read().decode()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_wrong_address_is_explained(tmp_path):
    with pytest.raises(ValueError, match="192.168.1.20"):
        App(tmp_path, tmp_path / "data").set_host("my switch")


def test_saved_files_that_arent_characters_are_left_out_of_the_gallery(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "SPECS", tmp_path)
    monkeypatch.setattr(cfg, "EXAMPLES", tmp_path / "none")
    (tmp_path / "a.json").write_text("[]", encoding="utf-8")
    (tmp_path / "b.json").write_text('{"name": "Bea"}', encoding="utf-8")
    assert [s["name"] for s in App(tmp_path, tmp_path / "data").specs()] == ["Bea"]


@pytest.mark.parametrize("current, url, latest, newer", [
    ("1.0.2", "https://github.com/x/y/releases/tag/v1.0.3", "1.0.3", True),
    ("1.9.0", "https://github.com/x/y/releases/tag/v1.10.0", "1.10.0", True),  # by number, not by letter
    ("1.0.2", "https://github.com/x/y/releases/tag/v1.0.2", "1.0.2", False),
    ("1.1.0", "https://github.com/x/y/releases/tag/v1.0.2", "1.0.2", False),  # a build ahead of the release
    ("1.0.2", "https://github.com/x/y/releases", None, False),  # no release, or a Wi-Fi sign-in page
])
def test_a_newer_version_is_noticed(monkeypatch, current, url, latest, newer):
    import contextlib

    from tfb import update

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: contextlib.nullcontext(type("R", (), {"geturl": lambda s: url})()))
    got = update.check(current)
    assert (got["latest"], got["newer"], got["url"]) == (latest, newer, update.LATEST)


def test_the_version_check_offline_says_nothing_and_asks_again(tmp_path, monkeypatch):
    from tfb import update

    asked = []

    def gone(req, timeout):
        asked.append(req.full_url)
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", gone)
    app = App(tmp_path, tmp_path / "data")
    assert app.update()["newer"] is False and app.update()["latest"] is None
    assert asked == [update.LATEST] * 2
    monkeypatch.setattr(update, "latest", lambda: asked.append("ok") or "99.0.0")
    assert app.update()["newer"] and app.update()["newer"] and asked.count("ok") == 1  # an answer is kept


def test_every_file_gives_the_same_version():
    import re

    from tfb import __version__

    root = cfg.CONFIG.parent
    assert json.loads((root / "web/package.json").read_text(encoding="utf-8"))["version"] == __version__
    assert re.search(r'^version = "(.*)"', (root / "driver/pyproject.toml").read_text(encoding="utf-8"), re.M)[1] == __version__
    spec = (root / "driver/desktop/FaceBuilder.spec").read_text(encoding="utf-8")
    assert re.findall(r'"CFBundle(?:ShortVersionString|Version)": "(.*)"', spec) == [__version__] * 2


def test_the_apps_code_is_code_whatever_the_computer_calls_it(server, monkeypatch):
    # Windows' list of file types is anyone's to change; with .js as text/plain the window stayed empty
    import mimetypes

    url, app = server
    (app.web_dir / "a.js").write_text("1", encoding="utf-8")
    monkeypatch.setattr(mimetypes, "guess_type", lambda *_: ("text/plain", None))
    with urllib.request.urlopen(f"{url}/a.js", timeout=5) as r:
        assert r.headers["Content-Type"] == "text/javascript"


def test_a_port_in_use_is_left_alone(tmp_path):
    from tfb.app import make_server

    first, _ = make_server(0, tmp_path)
    port = first.server_address[1]
    second, _ = make_server(port, tmp_path)
    try:
        assert second.server_address[1] != port
    finally:
        first.server_close()
        second.server_close()


def test_opening_the_app_again_shows_the_window_already_open(server):
    url, app = server
    assert call(f"{url}/api/show", "POST", {})[0] == 403
    code, body = call(f"{url}/api/show", "POST", {}, {"X-TFB": "1"})
    assert code == 200 and json.loads(body) == {"shown": False}  # tfb app, in a browser: there's no window to show
    seen = []
    app.show = lambda: seen.append(1)
    code, body = call(f"{url}/api/show", "POST", {}, {"X-TFB": "1"})
    assert json.loads(body) == {"shown": True} and seen == [1]


def test_windows_searches_every_network_the_pc_is_on(monkeypatch):
    # with a VPN on, the route goes through the VPN's address, and the Switch isn't on that network
    import os
    import socket
    import subprocess

    from tfb import discover

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    monkeypatch.setattr(socket.socket, "getsockname", lambda s: ("10.8.0.2", 1))
    monkeypatch.setattr(socket, "gethostbyname_ex", lambda h: (h, [], ["10.8.0.2", "192.168.7.31", "169.254.3.3"]))
    monkeypatch.setattr(os, "name", "nt")
    got = [str(n) for n in discover.local_networks()]
    monkeypatch.undo()
    assert got == ["10.8.0.0/24", "192.168.7.0/24"]
