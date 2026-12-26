"""tfb app: the whole tool in one window. Serves the web app and a small API on this Mac only
(127.0.0.1), and runs the same tfb commands as the terminal, with their questions as buttons.

Nothing is pressed on the Switch except by a job the user starts, and a job still stops and asks before
I'm done!, Add Mii or finishing an item, exactly as in the terminal."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import mimetypes
import os
import re
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import config as cfg
from .jobs import Job

# What the window's own files are. Python asks Windows for a file's type, and other programs change what it answers: with
# .js down as text/plain, the window refuses the app's code and stays empty.
TYPES = {".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json",
         ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon", ".wasm": "application/wasm"}

SAFE_SPEC = re.compile(r"^[a-z0-9][a-z0-9._-]{0,60}\.json$", re.I)
SAFE_ID = re.compile(r"^\d{1,12}$")


class App:
    def __init__(self, web_dir: Path, data_dir: Path) -> None:
        self.web_dir = web_dir
        self.data_dir = data_dir
        self.uploads = data_dir / "shared-files"
        self.pictures = data_dir / "pictures"
        self.items = data_dir / "items"
        self.results = data_dir / "results"
        self.live = Path(tempfile.gettempdir()) / f"tfb-live-{id(self)}.jpg"
        self.job: Job | None = None
        self.jobs: list[Job] = []
        self._switch_lock = threading.Lock()  # one connection to the Switch at a time
        self._start_lock = threading.Lock()  # one job at a time, however fast the clicks
        self._shot: tuple[float, bytes] | None = None
        self._seen: dict | None = None  # the Switch's last status while nothing ran, for a report
        self.show = None  # the desktop window's way of coming to the front, for a second start of the app
        self._update: dict | None = None  # GitHub's answer, asked for once each time the app is opened

    # -- the Switch ----------------------------------------------------------------

    def busy(self) -> bool:
        return self.job is not None and self.job.status == "running"

    def _bot(self):
        from .sysbot import SysBot

        host = cfg.switch_host(None)
        if not host:
            raise LookupError("No Switch address yet. Enter the one sys-botbase shows (Settings › Switch).")
        bot = SysBot(host, cfg.switch_port(None), timeout=4.0)
        bot.connect()
        return bot

    def icons_ready(self) -> bool:
        """Picture the parts has finished (a run that stopped part-way asks for it again, and carries on)."""
        from . import icons as I

        try:
            return I.ready(cfg.load_yaml(cfg.MENU_MAP), cfg.CALIBRATION / "icons")
        except (OSError, KeyError, ValueError):
            return False

    def switch_status(self) -> dict:
        out = self._status()
        if not out["busy"]:
            self._seen = out
        return out

    def report(self) -> str:
        """What to paste into a GitHub issue (tfb.report): the last job's log and the Switch as last seen."""
        from . import report as R

        job, body, spec = self.job, getattr(self.job, "body", {}), None
        if body.get("kind") == "run" and body.get("file"):
            try:
                spec = json.loads((cfg.SPECS / str(body["file"])).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return R.report(self._seen, job.state() if job else None, R.own_names(body, spec if isinstance(spec, dict) else None))

    def _status(self) -> dict:
        host = cfg.switch_host(None)
        out: dict = {"host": host, "port": cfg.switch_port(None), "busy": self.busy(), "icons": self.icons_ready()}
        if self.busy():
            return {**out, "ok": True, "message": "Working on the Switch."}
        if not host:
            return {**out, "ok": False, "message": "No Switch address yet."}
        from .sysbot import SysBotError

        with self._switch_lock:
            try:
                bot = self._bot()
            except (OSError, SysBotError) as exc:
                from .discover import LOCAL_NETWORK, blocked

                if blocked(exc):
                    return {**out, "ok": False, "blocked": True, "message": LOCAL_NETWORK}
                return {**out, "ok": False, "message": f"The Switch at {host} isn't answering. Is it on, with the game open? ({exc})"}
            try:
                ver, ms = bot.ping()
                out.update(ok=True, version=ver, ms=round(ms), message=f"Connected ({ms:.0f} ms).")
                try:
                    from . import game

                    worried: list[str] = []
                    meta = (cfg.load_yaml(cfg.MENU_MAP).get("meta") or {}) if cfg.MENU_MAP.exists() else {}
                    game.check(bot, meta.get("game") or {}, ask=lambda p: "go", out=worried.append)
                    if worried:
                        out["warning"] = " ".join(worried)
                except Exception as exc:  # noqa: BLE001 - a wrong game or anything else: say so, don't fail
                    out["warning"] = str(exc)
            except (OSError, SysBotError) as exc:
                out.update(ok=False, message=f"Connected to {host}, but sys-botbase didn't reply: {exc}")
            finally:
                bot.close()
        return out

    def screen(self) -> bytes | None:
        """What the Switch shows: the job's latest screenshot while one runs, else a fresh one."""
        if self.busy():
            try:
                return self.live.read_bytes()
            except OSError:
                return None
        if self._shot and time.monotonic() - self._shot[0] < 1.0:
            return self._shot[1]
        from .sysbot import SysBotError

        with self._switch_lock:
            try:
                bot = self._bot()
            except (OSError, SysBotError, LookupError):
                return None
            try:
                data = bot.screenshot_jpeg()
            except (OSError, SysBotError):
                return None
            finally:
                bot.close()
        self._shot = (time.monotonic(), data)
        return data

    def find_switch(self) -> dict:
        if self.busy():
            raise RuntimeError("Something is running on the Switch. Look for it once that's finished.")
        from . import discover

        errors: list = []
        with self._switch_lock:
            nets = discover.local_networks()
            found = discover.find(cfg.switch_port(None), networks=nets, errors=errors)
        if len(found) == 1:
            self.set_host(found[0]["host"])
        out = {"found": found, **self.switch_status()}
        if not found and discover.network_blocked(errors, sum(net.num_addresses - 2 for net in nets)):
            out.update(blocked=True, message=discover.LOCAL_NETWORK)
        return out

    def update(self) -> dict:
        """Whether there's a newer version (tfb.update). No answer isn't kept, so the next page load asks again."""
        from . import update

        if self._update is None:
            got = update.check()
            if got["latest"] is None:
                return got
            self._update = got
        return self._update

    def set_host(self, host: str) -> None:
        host = host.strip()
        try:
            ipaddress.ip_address(host)
        except ValueError:
            raise ValueError("That isn't a Switch's address. It looks like 192.168.1.20: on the Switch, System Settings › "
                             "Internet shows it.") from None
        env = cfg.ENV_FILE
        lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
        lines = [ln for ln in lines if not ln.strip().startswith("TFB_HOST=")] + [f"TFB_HOST={host}"]
        env.parent.mkdir(parents=True, exist_ok=True)
        env.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # -- jobs ----------------------------------------------------------------------

    def start(self, body: dict) -> Job:
        with self._start_lock:
            return self._start(body)

    def _start(self, body: dict) -> Job:
        if self.busy():
            raise RuntimeError("Something is already running on the Switch. Stop it first.")
        kind = body.get("kind")
        if kind == "shared":
            source = str(body.get("source") or "").strip()
            if body.get("upload"):
                f = self.uploads / f"{body['upload']}.ltd"
                if not re.fullmatch(r"[0-9a-f]{16}", str(body["upload"])) or not f.exists():
                    raise ValueError("That file has gone; add it again.")
                source = str(f)
            elif not SAFE_ID.match(source) and "tomodachishare.com/" not in source:
                raise ValueError("Paste a TomodachiShare link or a Mii's number.")
            args = ["shared", source] + ([] if body.get("paint", True) else ["--no-paint"]) + (["--fit"] if body.get("fit") else [])
            title = f"Copy {body.get('name') or source}"
            if body.get("from"):
                if not re.fullmatch(r"[a-z_]{2,40}", str(body["from"])):
                    raise ValueError("bad place to carry on from")
                args += ["--from", str(body["from"])]
                title += " (carrying on)"
        elif kind == "picture":
            key = str(body.get("upload") or "")
            f = self.pictures / f"{key}.png"
            if not re.fullmatch(r"[0-9a-f]{16}", key) or not f.exists():
                raise ValueError("That picture has gone; add it again.")
            args = ["copy-picture", str(f)]
            lm = body.get("landmarks")
            if lm is not None:
                ok = isinstance(lm, list) and 0 < len(lm) <= 1000 and all(
                    isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in lm)
                if not ok:
                    raise ValueError("bad face landmarks")
                lp = self.pictures / f"{key}.json"
                lp.write_text(json.dumps(lm), encoding="utf-8")
                args += ["--landmarks", str(lp)]
            mk = body.get("marks")
            if mk is not None:
                ok = isinstance(mk, list) and len(mk) == 3 and all(
                    isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in mk)
                if not ok:
                    raise ValueError("bad face marks")
                mp = self.pictures / f"{key}.marks.json"
                mp.write_text(json.dumps(mk), encoding="utf-8")
                args += ["--marks", str(mp)]
            if lm is None and mk is None and body.get("face") in ("landmarks", "marks"):
                # Again from Made on this computer: the face found or marked for the first run, kept beside the picture
                # (10 December; Again used to start without them, where the copy guesses where the face sits)
                fp = self.pictures / (f"{key}.json" if body["face"] == "landmarks" else f"{key}.marks.json")
                if not fp.exists():
                    raise ValueError("That picture's face has gone; choose the picture again.")
                args += ["--landmarks" if body["face"] == "landmarks" else "--marks", str(fp)]
            args += ["--paint"] if body.get("paint") else []
            if str(body.get("name") or "").strip():
                args.append("--name=" + str(body["name"]).strip()[:60])  # one argument, so a name starting with - isn't an option
            title = f"Copy {body.get('name') or 'a picture'} from its picture"
        elif kind == "item":
            name = str(body.get("file") or "")
            path = self.items / name
            if not SAFE_SPEC.match(name) or not path.exists():
                raise ValueError("Save the item first.")
            args, title = ["item", str(path)], f"Make {body.get('name') or name}"
        elif kind == "copysetup":
            args, title = ["copy-setup"], "Picture the parts for copying pictures (once)"
        elif kind == "icons":
            args, title = ["icons", "--panel"], "Picture the parts (once)"
        elif kind == "run":
            name = str(body.get("file") or "")
            path = cfg.SPECS / name
            if not SAFE_SPEC.match(name) or not path.exists():
                raise ValueError("Save the character first.")
            args, title = ["run", str(path)], f"Make {body.get('name') or name}"
            if body.get("from"):
                if not re.fullmatch(r"[a-z_]{2,40}", str(body["from"])):
                    raise ValueError("bad place to carry on from")
                args += ["--from", str(body["from"])]
                title += " (carrying on)"
        else:
            raise ValueError(f"Unknown job {kind!r}")
        try:
            self.live.unlink()
        except OSError:
            pass
        self.data_dir.mkdir(parents=True, exist_ok=True)  # jobs run here: inside the Mac app there's no driver/ folder
        job = Job(kind, args, title, cwd=self.data_dir, env={"TFB_LIVE": str(self.live), "TFB_ROOT": str(cfg.ROOT)})
        self.job = job
        job.body = body
        self.jobs = [job] + self.jobs[:9]
        job.keeper = threading.Thread(target=self._keep_result, args=(job, body), daemon=True)
        job.keeper.start()
        return job

    def close(self, wait: float = 10) -> None:
        """The window is closing: stop what's running as Stop does, and wait for it to let go of the buttons and be
        kept in Made on this computer. Without the wait the app ended first, and its fallback after 8 seconds with it."""
        job = self.job
        if job is None:
            return
        job.stop()
        try:
            job.proc.wait(wait)
        except subprocess.TimeoutExpired:
            job.proc.terminate()
            try:
                job.proc.wait(2)
            except subprocess.TimeoutExpired:
                pass
        keeper = getattr(job, "keeper", None)
        if keeper is not None:
            keeper.join(3)

    def _keep_result(self, job: Job, body: dict) -> None:
        """When a job ends, keep the Switch's last picture of it and how to run it again."""
        job.proc.wait()
        while job.ended is None:
            time.sleep(0.1)
        if job.kind == "icons":
            return
        try:
            self.results.mkdir(parents=True, exist_ok=True)
            if self.live.exists():
                (self.results / f"{job.id}.jpg").write_bytes(self.live.read_bytes())
            again = {k: v for k, v in body.items() if k in ("kind", "source", "upload", "file", "name", "paint", "fit", "face")}
            if body.get("kind") == "picture" and body.get("marks") is not None:
                again["face"] = "marks"
            elif body.get("kind") == "picture" and body.get("landmarks") is not None:
                again["face"] = "landmarks"
            part = self.results / f"{job.id}.part"  # whole or not there: the window lists these as they're written
            part.write_text(json.dumps(
                {"id": job.id, "title": job.title, "status": job.status, "ended": job.ended, "again": again}), encoding="utf-8")
            part.replace(self.results / f"{job.id}.json")
        except OSError:
            pass

    def resume_point(self, job: Job) -> str | None:
        """Where a character run or a copy that stopped badly got to: the last part its run log started. A copy that
        had reached its face paint or the screens after the face starts again instead."""
        if job.kind not in ("run", "shared") or job.status not in ("failed", "stopped"):
            return None
        if job.kind == "shared" and any("The face is done" in ln or "=== Face paint ===" in ln or "screens after the face" in ln
                                        for ln in job.lines):
            return None
        runs = [d for d in cfg.RUNS.glob("*") if d.is_dir() and d.stat().st_mtime >= job.started - 1] if cfg.RUNS.exists() else []
        for d in sorted(runs, key=lambda d: d.stat().st_mtime, reverse=True)[:1]:
            last = None
            try:
                for line in (d / "log.jsonl").read_text(encoding="utf-8").splitlines():
                    e = json.loads(line)
                    if e.get("event") == "category" and e.get("category") not in ("finish", "after", "notes"):
                        last = e["category"]
            except (OSError, ValueError):
                return None
            return None if job.kind == "shared" and last == "face_paint" else last
        return None

    def recent(self, n: int = 8) -> list[dict]:
        out = []
        for f in sorted(self.results.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)[:n] if self.results.exists() else []:
            try:
                r = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            r["picture"] = (self.results / f"{r['id']}.jpg").exists()
            out.append(r)
        return out

    def upload(self, data: bytes) -> dict:
        from . import shared as S

        mii = S.parse_ltd(data)  # raises if it isn't a Mii file
        key = hashlib.sha256(data).hexdigest()[:16]
        self.uploads.mkdir(parents=True, exist_ok=True)
        (self.uploads / f"{key}.ltd").write_bytes(data)
        return {"upload": key, "name": mii.name or "Shared Mii"}

    def upload_picture(self, data: bytes) -> dict:
        """A picture of a Mii to copy, kept as PNG (whatever it came as) under its hash."""
        import io

        from PIL import Image

        try:
            im = Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as exc:
            raise ValueError("That isn't a picture.") from exc
        key = hashlib.sha256(data).hexdigest()[:16]
        self.pictures.mkdir(parents=True, exist_ok=True)
        im.save(self.pictures / f"{key}.png")
        return {"upload": key, "width": im.width, "height": im.height}

    def picture_ready(self) -> dict:
        """What the picture copier still needs pictured on this console (nothing when it can copy)."""
        from .copier import data as D

        return {"missing": D.missing()}

    # -- specs (the same API the dev server has) ---------------------------------

    def specs(self) -> list[dict]:
        out = []
        for d, where in ((cfg.SPECS, "specs"), (cfg.EXAMPLES, "example")):
            if not d.exists():
                continue
            for f in sorted(d.glob("*.json")):
                try:
                    spec = json.loads(f.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not isinstance(spec, dict):
                    continue
                out.append({"file": f"examples/{f.name}" if where == "example" else f.name, "name": spec.get("name") or f.name,
                            "subject_type": spec.get("subject_type"), "where": where})
        return out

    def spec_path(self, rel: str) -> tuple[Path, bool]:
        example = rel.startswith("examples/")
        name = rel[len("examples/"):] if example else rel
        if not SAFE_SPEC.match(name):
            raise ValueError("bad file name")
        return (cfg.EXAMPLES if example else cfg.SPECS) / name, example


def make_handler(app: App, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "tfb"

        def log_message(self, fmt, *args) -> None:  # quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json")

        def _allowed(self, write: bool) -> bool:
            # Only pages this app served: another site can't send the header without CORS, which we never allow,
            # and a rebound DNS name won't match the Host check.
            if self.headers.get("Host") not in hosts:
                self.json(403, {"error": "wrong host"})
                return False
            if write and self.headers.get("X-TFB") != "1":
                self.json(403, {"error": "missing header"})
                return False
            return True

        def _body(self, limit: int = 2_000_000) -> bytes:
            n = int(self.headers.get("Content-Length") or 0)
            if n > limit:
                # read what's coming first: answering without reading it drops the connection, not the reason
                while n > 0 and (chunk := self.rfile.read(min(n, 1 << 20))):
                    n -= len(chunk)
                raise ValueError("That file is too big.")
            return self.rfile.read(n) if n else b""

        def do_GET(self) -> None:  # noqa: N802
            if not self._allowed(False):
                return
            u = urlparse(self.path)
            path, q = unquote(u.path), parse_qs(u.query)
            try:
                if path == "/api/hello":  # "is Face Builder already serving here?", without touching the Switch
                    return self.json(200, {"app": "face-builder"})
                if path == "/api/report":
                    return self.json(200, {"text": app.report()})
                if path == "/api/update":
                    return self.json(200, app.update())
                if path == "/api/switch":
                    return self.json(200, app.switch_status())
                if path == "/api/picture/ready":
                    return self.json(200, app.picture_ready())
                if path == "/api/screen":
                    data = app.screen()
                    return self._send(200, data, "image/jpeg") if data else self.json(503, {"error": "no picture"})
                if path == "/api/job":
                    job = app.job
                    since = int((q.get("since") or ["0"])[0])
                    st = job.state(since) if job else None
                    if st and job.kind in ("run", "shared") and st["status"] in ("failed", "stopped"):
                        st["resume"] = app.resume_point(job)
                        st["body"] = {k: v for k, v in getattr(job, "body", {}).items()
                                      if k in ("kind", "file", "name", "source", "upload", "paint", "fit")}
                    return self.json(200, st)
                if path == "/api/recent":
                    return self.json(200, app.recent())
                if path.startswith("/api/recent/"):
                    rid = path.rsplit("/", 1)[-1].removesuffix(".jpg")
                    f = app.results / f"{rid}.jpg"
                    if not re.fullmatch(r"[0-9a-f]{12}", rid) or not f.exists():
                        return self.json(404, {})
                    return self._send(200, f.read_bytes(), "image/jpeg", {"Cache-Control": "max-age=86400"})
                if path == "/api/shared/search":
                    from . import shared as S

                    words = (q.get("q") or [""])[0].strip()
                    try:
                        rows = S.search(words, limit=12) if words else []
                    except OSError:
                        return self.json(502, {"error": "TomodachiShare couldn't be reached. Check the internet connection and try again."})
                    keep = ("id", "name", "exact", "likes", "user")
                    return self.json(200, [{k: r.get(k) for k in keep} for r in rows])
                if path.startswith("/api/shared/image/"):
                    from . import shared as S

                    mii_id = path.rsplit("/", 1)[-1]
                    if not SAFE_ID.match(mii_id):
                        return self.json(400, {"error": "bad id"})
                    data = S.fetch_image(mii_id, "mii")
                    return self._send(200, data, "image/png", {"Cache-Control": "max-age=86400"}) if data else self.json(404, {})
                if path == "/api/specs" or path == "/api/specs/":
                    return self.json(200, app.specs())
                if path.startswith("/api/specs/"):
                    f, _ = app.spec_path(path[len("/api/specs/"):])
                    return self._send(200, f.read_bytes(), "application/json") if f.exists() else self.json(404, {"error": "not found"})
                if path.startswith("/api/"):
                    return self.json(404, {"error": "not found"})
                return self._static(path)
            except ValueError as exc:
                self.json(400, {"error": str(exc)})
            except OSError as exc:
                self.json(502, {"error": f"Couldn't reach it: {exc}"})

        def _static(self, path: str) -> None:
            root = app.web_dir.resolve()
            f = (root / path.lstrip("/")).resolve()
            if root not in f.parents and f != root:
                return self.json(403, {"error": "outside"})
            if f.is_dir() or not f.exists():
                f = root / "index.html"
            if not f.exists():
                return self._send(500, b"The web app isn't built: run npm run build in web/.", "text/plain")
            ctype = TYPES.get(f.suffix.lower()) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            self._send(200, f.read_bytes(), ctype, {"Cache-Control": "no-cache"})

        def do_PUT(self) -> None:  # noqa: N802
            if not self._allowed(True):
                return
            path = unquote(urlparse(self.path).path)
            try:
                if path.startswith("/api/items/"):
                    name = path[len("/api/items/"):]
                    if not SAFE_SPEC.match(name):
                        raise ValueError("bad file name")
                    item = json.loads(self._body(limit=40_000_000))
                    if not isinstance(item, dict) or item.get("schema") != "tfb-item":
                        raise ValueError("not an item file")
                    app.items.mkdir(parents=True, exist_ok=True)
                    (app.items / name).write_text(json.dumps(item), encoding="utf-8")
                    return self.json(200, {"ok": True, "file": name})
                if path.startswith("/api/specs/"):
                    f, example = app.spec_path(path[len("/api/specs/"):])
                    if example:
                        return self.json(405, {"error": "examples are read-only"})
                    spec = json.loads(self._body())
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                    return self.json(200, {"ok": True, "file": f"specs/{f.name}"})
                self.json(404, {"error": "not found"})
            except ValueError as exc:
                self.json(400, {"error": str(exc)})
            except OSError as exc:  # a full disk, say: without an answer the window only said it couldn't fetch
                self.json(500, {"error": f"Couldn't save it: {exc.strerror or exc}."})

        def do_POST(self) -> None:  # noqa: N802
            if not self._allowed(True):
                return
            path = unquote(urlparse(self.path).path)
            try:
                if path == "/api/shared/upload":
                    return self.json(200, app.upload(self._body()))
                if path == "/api/picture/upload":
                    return self.json(200, app.upload_picture(self._body(limit=40_000_000)))
                body = json.loads(self._body() or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("not a request")
                if path == "/api/show":  # Face Builder was opened again: bring this one's window forward instead
                    if app.show is None:
                        return self.json(200, {"shown": False})
                    app.show()
                    return self.json(200, {"shown": True})
                if path == "/api/switch/find":
                    return self.json(200, app.find_switch())
                if path == "/api/switch":
                    app.set_host(str(body.get("host") or ""))
                    return self.json(200, app.switch_status())
                if path == "/api/job":
                    return self.json(200, app.start(body).state())
                if path == "/api/job/answer":
                    job = app.job
                    ok = bool(job and job.id == body.get("id") and job.answer(str(body.get("answer") or "")))
                    return self.json(200 if ok else 409, {"ok": ok})
                if path == "/api/job/stop":
                    if app.job:
                        app.job.stop()
                    return self.json(200, {"ok": True})
                self.json(404, {"error": "not found"})
            except RuntimeError as exc:
                self.json(409, {"error": str(exc)})
            except ValueError as exc:
                self.json(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - say what went wrong rather than drop the connection
                self.json(500, {"error": f"{type(exc).__name__}: {exc}"})

    return Handler


class Server(ThreadingHTTPServer):
    # Python shares the port on every system so that a restart needn't wait. On Windows that lets two programs hold the
    # same one at once, and the window could open on the other program's page; there a restart never has to wait.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True  # a slow request never keeps the app open after its window closes


def make_server(port: int = 8780, web_dir: Path | None = None) -> tuple[ThreadingHTTPServer, App]:
    """The server on 127.0.0.1, on `port` if it's free, else any free port (0 = any)."""
    app = App(web_dir or cfg.ROOT / "web" / "dist", cfg.APP_DATA)
    try:
        httpd = Server(("127.0.0.1", port), None)
    except OSError:
        httpd = Server(("127.0.0.1", 0), None)
    httpd.RequestHandlerClass = make_handler(app, httpd.server_address[1])
    return httpd, app


def serve(port: int = 8780, open_browser: bool = True, web_dir: Path | None = None) -> None:
    httpd, app = make_server(port, web_dir)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"Face Builder is at {url} (this Mac only). Ctrl+C here to close it.", flush=True)
    if open_browser:
        import webbrowser

        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if app.job:
            app.job.stop()
        httpd.server_close()
