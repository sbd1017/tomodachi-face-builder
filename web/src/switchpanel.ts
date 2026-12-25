// "On the Switch": run things on the console from the window (needs `tfb app`, not the dev server).
// Jobs are the same tfb commands as in a terminal; their questions come back here as buttons.

import { h, picked } from "./dom";
import { detectMiiFace } from "./face";
import { saveSpec, slug } from "./storage";
import type { Spec } from "./spec";

interface Option { key: string; label: string }
interface JobState {
  id: string; kind: string; title: string; status: "running" | "finished" | "failed" | "stopped";
  lines: string[]; next: number; problem?: string | null; resume?: string | null; body?: Record<string, unknown>; question: { text: string; raw: string; context: string; options: Option[] } | null;
}
interface SwitchState { host?: string | null; ok: boolean; busy?: boolean; message: string; warning?: string; version?: string; icons?: boolean; blocked?: boolean }
interface Recent { id: string; title: string; status: string; ended: number; picture: boolean; again: Record<string, unknown> }
interface Found { id: number; name: string; exact: boolean; likes?: number; user?: { name?: string } }

const COMMIT = new Set(["add", "done", "yes"]); // answers that put something on the island or finish it

let sw: SwitchState | null = null;
let noApi = false;
let job: JobState | null = null;
let lines: string[] = [];
let found: Found[] = [];
let searching = false;
let nothingFound = false;
let searches = 0;
let paint = true;
let fit = false;
let picturePaint = false;
let pictureMissing: string[] | null = null;
let timer = 0;

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const write = init?.method && init.method !== "GET";
  const res = await fetch(path, { ...init, headers: { ...(write ? { "X-TFB": "1" } : {}), ...(init?.headers ?? {}) } });
  if (res.status === 404 && path.startsWith("/api/switch")) noApi = true;
  const body = res.headers.get("Content-Type")?.includes("json") ? await res.json() : null;
  if (!res.ok) throw new Error((body as { error?: string } | null)?.error ?? `${res.status}`);
  return body as T;
}
const post = <T>(path: string, body: unknown) => api<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/** Save an item file where the app can reach it and start making it; false (with a message) if it can't. */
export async function makeItemOnSwitch(file: { name: string }, toast: (m: string) => void): Promise<boolean> {
  const name = `${slug(file.name) || "item"}.json`;
  try {
    const res = await fetch(`/api/items/${name}`, { method: "PUT", headers: { "Content-Type": "application/json", "X-TFB": "1" }, body: JSON.stringify(file) });
    if (res.status === 404 || res.status === 405) { toast("Open Face Builder with tfb app to make it on the Switch from here."); return false; }
    if (!res.ok) throw new Error((await res.json()).error ?? `${res.status}`);
    await post("/api/job", { kind: "item", file: name, name: file.name });
    return true;
  } catch (e) { toast((e as Error).message); return false; }
}

export function renderSwitchTab(spec: () => Spec, valid: () => boolean, toast: (m: string) => void): HTMLElement {
  const statusEl = h("div", { class: "sw-status" });
  const setupEl = h("div", { class: "stack" });
  const helpEl = h("div", { class: "stack" });
  const hostIn = h("input", { type: "text", placeholder: "192.168.1.20", style: "width:150px" }) as HTMLInputElement;
  const screen = h("img", { class: "sw-screen", alt: "What the Switch shows", hidden: true }) as HTMLImageElement;
  const noScreen = h("div", { class: "sw-screen sw-blank small muted" }, "The Switch's screen shows here once it's connected.");
  let loading = false;
  let shown = false;
  const jobEl = h("div", { class: "stack" });
  const logEl = h("pre", { class: "sw-log" });
  const results = h("div", { class: "sw-results" });
  const recentEl = h("div", { class: "sw-recent" });
  let lastStatus = "";
  const root = h("div", { class: "grid2" });

  const busy = () => job?.status === "running";

  let guideOpen = false;
  function setupGuide(): HTMLElement {
    const d = h("details", { class: "small sw-guide", open: guideOpen },
      h("summary", {}, "Setting up sys-botbase (once)"),
      h("ol", { class: "muted sw-steps" },
        h("li", {}, "It runs on a Switch with Atmosphère custom firmware. Face Builder can't set that up for you."),
        h("li", {}, "Download the latest zip from ",
          h("a", { href: "https://github.com/olliz0r/sys-botbase/releases", target: "_blank", rel: "noopener" }, "sys-botbase's releases page"), "."),
        h("li", {}, "Copy what's inside the zip to the top of the Switch's SD card. That makes the folder atmosphere/contents/430000000000000B."),
        h("li", {}, "Copied from a Mac? In hekate choose Tools › Arch bit • RCM Touch • Pkg1/2 › Fix Archive Bit, and delete any files whose names start with ._ that appear."),
        h("li", {}, "Restart the Switch into Atmosphère (a full restart, not waking it). About 20 seconds later the HOME buttons on docked Joy-Con glow: sys-botbase is running."),
        h("li", {}, "The Switch's address is in System Settings › Internet. Reserving it in your router keeps it from changing.")));
    d.addEventListener("toggle", () => { guideOpen = (d as HTMLDetailsElement).open; });
    return d;
  }

  function drawStatus(): void {
    // Only the one-line status and its message sit above the Address row, the same two lines while looking as once
    // answered; the help for a Switch that isn't found goes below the buttons. With the help above, Find it for me
    // moved down several lines as the page opened, under a click on its way (11 December)
    statusEl.replaceChildren(
      noApi
        ? h("p", { class: "small muted", style: "margin:0" }, "Open Face Builder with ", h("code", {}, "tfb app"), " to run things on the Switch from here.")
        : h("div", { class: "stack" },
            h("div", { class: "row" }, h("span", { class: `dot ${!sw ? "" : sw.ok ? "on" : "off"}` }),
              sw ? h("strong", {}, sw.ok ? "Switch connected" : "Switch not found") : h("span", { class: "muted" }, "Looking for the Switch…"),
              h("span", { class: "muted small" }, sw?.host ? ` ${sw.host}` : "")),
            h("div", { class: "small muted" }, sw?.message || "\u00a0")));
    helpEl.replaceChildren(...(!sw || noApi ? [] : [
      sw.warning ? h("div", { class: "small", style: "color:var(--warn)" }, sw.warning) : null,
      !sw.ok && !sw.blocked ? h("ol", { class: "small muted sw-steps" },
        h("li", {}, "The Switch needs sys-botbase running (how to set it up is just below)."),
        h("li", {}, "Switch and computer on the same Wi-Fi, the game open."),
        h("li", {}, "Press Find it for me, or type the Switch's address.")) : null,
      !sw.ok && !sw.blocked ? setupGuide() : null].filter((x): x is HTMLElement => !!x)));
    helpEl.style.display = helpEl.childElementCount ? "" : "none";  // empty, it would still take a gap in the card
    setupEl.replaceChildren(...(sw && !noApi && sw.icons === false ? [
      h("div", { class: "small" }, h("strong", {}, "Once, before copying Miis that have no file: "),
        "picture the creator's parts on your own Switch, so it can read their Features pictures. About 45 minutes, with a new Mii open; nothing is saved, and it carries on from where it stopped."),
      h("button", { class: "small", disabled: busy(), onclick: () => void start({ kind: "icons" }) }, "Picture the parts")] : []));
    if (!hostIn.value && sw?.host) hostIn.value = sw.host;
  }

  function drawJob(): void {
    if (!job) {
      jobEl.replaceChildren(h("p", { class: "muted small", style: "margin:0" }, "Nothing running. Start something on the left."));
      logEl.textContent = "";
      return;
    }
    const q = job.question;
    const word = { running: "Working…", finished: "Finished", failed: "Stopped with a problem", stopped: "Stopped" }[job.status];
    jobEl.replaceChildren(...[
      h("div", { class: "row" }, h("strong", {}, job.title), h("div", { class: "grow" }), h("span", { class: `small ${job.status === "failed" ? "bad" : "muted"}` }, word)),
      q ? h("div", { class: "sw-question stack" },
            !q.text || /^\[!\]/.test(q.context) ? h("div", { class: "small" }, q.context.replace(/^\[!\]\s*/, "")) : null,
            q.text ? h("div", {}, q.text) : null,
            h("div", { class: "row" }, ...(q.options.length ? q.options : [{ key: "", label: "Continue" }]).map((o) =>
              h("button", { class: COMMIT.has(o.key) ? "primary" : "", onclick: () => void answer(o.key) }, o.label))))
        : null,
      job.problem ? h("div", { class: `small ${job.status === "failed" ? "bad" : "muted"}` }, job.problem) : null,
      job.resume && job.body ? h("button", { class: "primary", onclick: () => void start({ ...job!.body, from: job!.resume }) },
        `Carry on from ${job.resume.replace(/_/g, " ")}`) : null,
      busy() ? h("button", { class: "danger big", onclick: () => void stop() }, "Stop") : null].filter((x): x is HTMLElement => !!x));
    logEl.textContent = lines.slice(-14).join("\n");
    logEl.scrollTop = logEl.scrollHeight;
  }

  /** In a narrow window the job sits below everything else, so starting one looked like nothing happened. */
  function showJob(): void {
    const r = jobEl.getBoundingClientRect();
    if (r.height && (r.top < 0 || r.top > window.innerHeight - 80)) jobEl.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  // Issues on GitHub are public: the report comes with addresses and names taken out (tfb.report), and what was copied is
  // shown, so nobody pastes something they haven't seen.
  const reportEl = h("div", { class: "stack" });
  async function copyReport(): Promise<void> {
    const text = api<{ text: string }>("/api/report").then((r) => r.text);
    // handed over as a promise: Safari's engine (the Mac app's) only lets a click copy at once, not after a wait
    const copied = (async () => {
      try {
        await navigator.clipboard.write([new ClipboardItem({ "text/plain": text.then((t) => new Blob([t], { type: "text/plain" })) })]);
        return true;
      } catch { return false; }
    })();
    try {
      const box = h("textarea", { class: "sw-report", readonly: true, "aria-label": "The report", spellcheck: "false" }) as HTMLTextAreaElement;
      box.value = await text;
      const said = h("div", { class: "small" }, "");
      const issue = h("a", { href: "https://github.com/sbd1017/tomodachi-face-builder/issues/new", target: "_blank", rel: "noopener" }, "Open a new issue on GitHub");
      reportEl.replaceChildren(said, box, h("div", { class: "row small" }, issue, h("button", { class: "small", onclick: () => reportEl.replaceChildren() }, "Close")));
      let ok = await copied;
      if (!ok) { box.select(); ok = document.execCommand("copy"); }
      said.textContent = ok
        ? "Copied. Paste it into a new issue and say what you were doing. Issues are public: addresses and names are taken out, but have a look first."
        : "Select all of this and copy it, then paste it into a new issue and say what you were doing. Issues are public, so have a look first.";
      reportEl.scrollIntoView({ block: "nearest", behavior: "smooth" });
    } catch (e) { toast((e as Error).message); }
  }

  async function refreshRecent(): Promise<void> {
    let list: Recent[] = [];
    try { list = (await api<Recent[]>("/api/recent")) ?? []; } catch { /* dev server */ }
    recentEl.replaceChildren(...(list.length ? [h("h2", {}, "Made on this computer"), h("div", { class: "sw-recent-row" }, ...list.map((r) =>
      h("div", { class: "sw-recent-item" },
        r.picture ? h("img", { src: `/api/recent/${r.id}.jpg`, alt: r.title, loading: "lazy" }) : h("div", { class: "sw-blank small muted" }, "No picture"),
        h("div", { class: "small" }, r.title.replace(/^(Copy|Make) /, "")),
        h("div", { class: "small muted" }, new Date(r.ended * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }),
          r.status === "finished" ? "" : ` · ${r.status}`),
        h("button", { class: "small", disabled: busy(), onclick: () => void start(r.again) }, "Again"))))] : []));
  }

  async function refreshSwitch(): Promise<void> {
    try { sw = await api<SwitchState>("/api/switch"); } catch (e) { if (!noApi) sw = { ok: false, message: String((e as Error).message) }; }
    drawStatus();
  }

  async function findSwitch(btn: HTMLButtonElement): Promise<void> {
    btn.disabled = true; btn.textContent = "Looking…";
    try {
      const got = await post<SwitchState & { found: { host: string; version: string }[] }>("/api/switch/find", {});
      sw = got;
      if (got.found.length === 1) { hostIn.value = got.found[0].host; toast(`Found it at ${got.found[0].host}.`); }
      else if (!got.found.length) toast(got.blocked ? got.message : "No Switch with sys-botbase answered on this network. Is it on, with sys-botbase running?");
      else toast(`Several answered: ${got.found.map((f) => f.host).join(", ")}. Type the one you want.`);
      drawStatus();
    } catch (e) { toast((e as Error).message); }
    btn.disabled = false; btn.textContent = "Find it for me";
  }

  async function poll(): Promise<void> {
    if (!document.contains(root)) {  // left the tab (or not shown yet)
      if (shown) { clearInterval(timer); timer = 0; }
      return;
    }
    shown = true;
    if (noApi) return;
    try {
      const st = await api<JobState | null>(`/api/job?since=${lines.length}`);
      if (st && st.id !== job?.id) {  // another job (an item, say, or one started elsewhere): its log from its first line
        const missed = lines.length > 0;
        lines = [];
        if (missed) { job = null; return; }  // these lines start where the last job's ended: ask again from the start
      }
      if (st) lines.push(...st.lines);
      const asks = !!st?.question && st.question.raw !== job?.question?.raw;
      const changed = JSON.stringify(st?.question) !== JSON.stringify(job?.question) || st?.status !== job?.status || (st?.lines.length ?? 0) > 0;
      job = st;
      if (changed) drawJob();
      if (asks) showJob();
      if (st && st.status !== "running" && lastStatus === "running") {
        void refreshRecent();
        // what's still to picture changed: without this the note kept "Still to take" until the page was reloaded
        if (st.kind === "copysetup") void api<{ missing: string[] }>("/api/picture/ready").then((r) => { pictureMissing = r.missing; drawPicNote(); }).catch(() => undefined);
      }
      lastStatus = st?.status ?? "";
    } catch { /* the app was closed */ }
    if (loading || !(sw?.ok || busy())) return;
    loading = true;
    const next = new Image();
    next.onload = () => { screen.src = next.src; screen.hidden = false; noScreen.hidden = true; loading = false; };
    next.onerror = () => {
      loading = false;
      // connected, but no picture yet: a job that's starting hasn't looked at the screen (it said "once it's connected")
      if (screen.hidden) noScreen.textContent = busy() ? "The Switch's screen shows here when the job first looks at it." : "The Switch's screen shows here once it's connected.";
    };
    next.src = `/api/screen?t=${Date.now()}`;
  }

  async function start(body: Record<string, unknown>): Promise<void> {
    try {
      lines = [];
      reportEl.replaceChildren(); // it was about the last job
      job = await post<JobState>("/api/job", body);
      lines.push(...job.lines);
      drawJob();
      showJob();
    } catch (e) { toast((e as Error).message); }
  }
  async function answer(key: string): Promise<void> {
    if (!job) return;
    try { await post("/api/job/answer", { id: job.id, answer: key }); job.question = null; drawJob(); } catch (e) { toast((e as Error).message); }
  }
  async function stop(): Promise<void> { try { await post("/api/job/stop", {}); } catch (e) { toast((e as Error).message); } }

  async function makeIt(): Promise<void> {
    const s = spec();
    const where = await saveSpec(s);
    if (!where.startsWith("specs/")) { toast("Couldn't save it where the driver can read it."); return; }
    await start({ kind: "run", file: `${slug(s.name)}.json`, name: s.name });
  }

  async function upload(file?: File): Promise<void> {
    if (!file) return;
    try {
      const res = await fetch("/api/shared/upload", { method: "POST", headers: { "X-TFB": "1" }, body: await file.arrayBuffer() });
      const got = await res.json();
      if (!res.ok) throw new Error(got.error ?? "That isn't a Mii file.");
      await start({ kind: "shared", upload: got.upload, name: got.name, paint, fit });
    } catch (e) { toast(`Couldn't use that file: ${(e as Error).message}`); }
  }

  /** A picture of a Mii: its face landmarks read here (they place the picture), the picture sent at most 1200 px. */
  async function copyPicture(file?: File): Promise<void> {
    if (!file) return;
    try {
      const img = new Image();
      img.src = URL.createObjectURL(file);
      await img.decode();
      const k = Math.min(1, 1200 / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(img.src);
      let landmarks: number[][] | null = null, read = false;
      try {
        const lm = await detectMiiFace(c);
        read = true;
        if (lm) landmarks = lm.map((p) => [Math.round(p.x * c.width * 10) / 10, Math.round(p.y * c.height * 10) / 10]);
      } catch { /* no face reader (offline): the copy starts where a face usually sits */ }
      const blob = await new Promise<Blob>((ok, bad) => c.toBlob((b) => (b ? ok(b) : bad(new Error("Couldn't read the picture."))), "image/png"));
      const res = await fetch("/api/picture/upload", { method: "POST", headers: { "X-TFB": "1" }, body: blob });
      const got = await res.json();
      if (!res.ok) throw new Error(got.error ?? "That isn't a picture.");
      const body = { kind: "picture", upload: got.upload, landmarks, paint: picturePaint, name: file.name.replace(/\.[^.]+$/, "") };
      // a whole game screen (16:9) rather than a face: 1 of 73 shared Mii pictures is that wide, and an upload of the
      // game's profile screen took 40 minutes and painted its text onto a bare face (2026-11-28)
      if (c.width / c.height > 1.6) { heldPicture = { body, why: "wide" }; drawPicNote(); return; }
      // no face found (a mask, a helmet, drawn-on eyes): the copy guesses where the face sits, and on the shared
      // pictures with a known placement those copies ended a median 42 px out against 8 where the face was found
      // (docs/copy-from-a-picture.md, 8-9 December)
      if (read && !landmarks) { heldPicture = { body, why: "noface", pic: c }; drawPicNote(); return; }
      await start(body);
    } catch (e) { toast(`Couldn't use that picture: ${(e as Error).message}`); }
  }
  let heldPicture: { body: Record<string, unknown>; why: "wide" | "noface"; pic?: HTMLCanvasElement } | null = null;
  // the face marked by hand where no face was found (9 December): each eye's middle, then the chin, in picture px.
  // Three clicks place the picture a median 12 px off (simulated on each picture's own eye height, 10 December),
  // where the copier without them ends a median 26 px off
  let marking: [number, number][] | null = null;
  const MARK_STEPS = ["the middle of the left eye (as you look at it)", "the middle of the right eye", "the bottom of the chin, where it meets the neck"];
  const picMark = h("div", { class: "stack" });
  const drawMarking = (): void => {
    const pic = heldPicture?.pic;
    if (!marking || !pic) { picMark.replaceChildren(); return; }
    const marks = marking;
    const k = Math.min(1, 320 / pic.width, 320 / pic.height);
    const view = h("canvas", { width: Math.round(pic.width * k), height: Math.round(pic.height * k), style: "cursor:crosshair;border-radius:8px;max-width:100%;align-self:flex-start" }) as HTMLCanvasElement;
    const ctx = view.getContext("2d")!;
    ctx.drawImage(pic, 0, 0, view.width, view.height);
    for (const [x, y] of marks) {
      ctx.beginPath();
      ctx.arc(x * k, y * k, 5, 0, 2 * Math.PI);
      ctx.fillStyle = "#ff2bd6";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#fff";
      ctx.stroke();
    }
    view.onclick = (e: MouseEvent) => {
      if (marks.length >= 3) return;
      const r = view.getBoundingClientRect();
      marks.push([Math.round(((e.clientX - r.left) * pic.width / r.width) * 10) / 10, Math.round(((e.clientY - r.top) * pic.height / r.height) * 10) / 10]);
      drawMarking();
    };
    const done = marks.length === 3;
    picMark.replaceChildren(
      h("p", { class: "small", style: "margin:0" }, done ? "Marked. Copy with these, or start again." : `Click ${MARK_STEPS[marks.length]}.`),
      view,
      h("div", { class: "row" },
        ...(done ? [h("button", { class: "small", disabled: busy(), onclick: () => {
          const body = { ...heldPicture!.body, marks };
          heldPicture = null; marking = null; drawPicNote(); void start(body);
        } }, "Copy with these marks")] : []),
        ...(marks.length ? [h("button", { class: "small", onclick: () => { marking = []; drawMarking(); } }, "Start again")] : []),
        h("button", { class: "small", onclick: () => { marking = null; drawPicNote(); } }, "Back")));
  };

  async function search(words: string): Promise<void> {
    const mine = ++searches; // a slow earlier search mustn't answer for this one
    searching = true; nothingFound = false; drawResults();
    let got: Found[] = [], problem = "";
    try { got = await api<Found[]>(`/api/shared/search?q=${encodeURIComponent(words)}`); } catch (e) { problem = (e as Error).message; }
    if (mine !== searches) return;
    found = got; nothingFound = !problem && !got.length;
    if (problem) toast(problem);
    searching = false; drawResults();
  }
  function drawResults(): void {
    results.replaceChildren(...(searching ? [h("span", { class: "muted small" }, "Searching TomodachiShare…")]
      : nothingFound ? [h("span", { class: "muted small" }, "Nothing found.")]
      : found.map((m) => h("div", { class: "sw-found" },
          h("img", { src: `/api/shared/image/${m.id}`, alt: "", loading: "lazy" }),
          h("div", { class: "grow" }, h("strong", {}, m.name), h("div", { class: "small muted" }, m.exact ? "Exact copy (has its file)" : "Close copy (picture only)", m.user?.name ? ` · by ${m.user.name}` : "")),
          h("button", { class: "small", disabled: busy(), onclick: () => void start({ kind: "shared", source: String(m.id), name: m.name, paint, fit }) }, "Copy")))));
  }

  const linkIn = h("input", { type: "text", placeholder: "TomodachiShare link or number", style: "flex:1;min-width:200px" }) as HTMLInputElement;
  const findIn = h("input", { type: "text", placeholder: "Search, e.g. pirate", style: "flex:1;min-width:200px" }) as HTMLInputElement;
  const fileIn = h("input", { type: "file", accept: ".ltd", hidden: true, onchange: (e: Event) => void upload(picked(e)) });
  const picIn = h("input", { type: "file", accept: "image/*", hidden: true, onchange: (e: Event) => void copyPicture(picked(e)) });
  const picNote = h("p", { class: "small muted", style: "margin:0" });
  const picSetup = h("span", {});
  const drawPicNote = () => {
    if (heldPicture) {
      const { body, why } = heldPicture;
      picNote.textContent = why === "wide"
        ? "That looks like a whole screen rather than a Mii's face. Crop it to the head and shoulders first: the copy compares every part with the picture, and anything else in it gets in the way."
        : "No face found in that picture (a mask, a helmet or drawn-on eyes can hide it). Mark the eyes and chin and the copy starts from there; otherwise it has to guess where the face sits and may come out less alike.";
      picSetup.replaceChildren(...(marking ? [] : [
        ...(why === "noface" ? [h("button", { class: "small", onclick: () => { marking = []; drawPicNote(); } }, "Mark the face")] : []),
        h("button", { class: "small", disabled: busy(), onclick: () => { heldPicture = null; marking = null; drawPicNote(); void start(body); } }, "Copy it anyway"),
        h("button", { class: "small", onclick: () => { heldPicture = null; marking = null; drawPicNote(); } }, "Cancel")]));
      drawMarking();
      return;
    }
    drawMarking();
    picSetup.replaceChildren(...(pictureMissing?.length
      ? [h("button", { class: "small", disabled: busy(), onclick: () => void start({ kind: "copysetup" }) }, "Picture the parts for it")] : []));
    picNote.textContent = pictureMissing === null ? ""
      : pictureMissing.length ? `First it needs the parts pictured on this console ("Picture the parts for it", on a new Mii): under 4 hours the first time, and it carries on from where it stopped. Still to take: ${pictureMissing.join(", ")}.`
      : "An hour to an hour and a half, trying parts one by one. Check the brows and eyes afterwards: ones half under hair can come out a wrong shape or size.";
  };
  if (pictureMissing === null) void api<{ missing: string[] }>("/api/picture/ready").then((r) => { pictureMissing = r.missing; drawPicNote(); }).catch(() => undefined);
  drawPicNote();
  const s = spec();

  root.append(
    h("div", { class: "stack" },
      h("div", { class: "card stack" }, h("h2", {}, "Switch"), statusEl,
        h("div", { class: "row" }, h("span", { class: "small muted" }, "Address"), hostIn,
          h("button", { class: "small", onclick: async () => { try { sw = await post<SwitchState>("/api/switch", { host: hostIn.value }); drawStatus(); } catch (e) { toast((e as Error).message); } } }, "Save"),
          h("button", { class: "small", onclick: () => void refreshSwitch() }, "Check again"),
          h("button", { class: "small", onclick: (e: Event) => void findSwitch(e.target as HTMLButtonElement) }, "Find it for me")),
        helpEl, setupEl),
      h("div", { class: "card stack" }, h("h2", {}, "Make this character"),
        h("div", {}, h("strong", {}, s.name || "Unnamed"), h("span", { class: "muted small" }, ` · ${s.subject_type ?? ""}`)),
        h("p", { class: "small muted", style: "margin:0" }, "Open a new Mii in the creator first (Add a Mii › From scratch). It stops and asks before I'm done!"),
        h("button", { class: "primary", disabled: !valid(), onclick: () => void makeIt() }, valid() ? "Make it on the Switch" : "Finish the character first (Summary tab)")),
      h("div", { class: "card stack" }, h("h2", {}, "Copy a Mii someone shared"),
        h("p", { class: "small muted", style: "margin:0" }, "Open a new Mii in the creator first. With the Mii's file the copy is exact; it stops before Add Mii."),
        h("label", { class: "check small" }, h("input", { type: "checkbox", checked: paint, onchange: (e: Event) => { paint = (e.target as HTMLInputElement).checked; } }), "Include its face paint (slower)"),
        h("label", { class: "check small" }, h("input", { type: "checkbox", checked: fit, onchange: (e: Event) => { fit = (e.target as HTMLInputElement).checked; } }),
          "No file? Also fit sizes and positions to its picture (15 to 20 minutes more; skipped with face paint, still being tested)"),
        h("div", { class: "row" }, linkIn, h("button", { onclick: () => linkIn.value.trim() && void start({ kind: "shared", source: linkIn.value.trim(), paint, fit }) }, "Copy")),
        h("div", { class: "row" }, h("label", {}, h("span", { class: "linkish" }, "Or choose a .ltd file…"), fileIn)),
        h("form", { class: "row", onsubmit: (e: Event) => { e.preventDefault(); if (findIn.value.trim()) void search(findIn.value.trim()); } }, findIn, h("button", { type: "submit" }, "Search")),
        results),
      h("div", { class: "card stack" }, h("h2", {}, "Copy a Mii from a picture"),
        h("p", { class: "small muted", style: "margin:0" }, "No file? A screenshot of a Mii's face will do (cropped to the head and shoulders, facing forwards): it tries the parts on the console and keeps whichever look closest. Open a new Mii in the creator first; it stops before I'm done!."),
        h("label", { class: "check small" }, h("input", { type: "checkbox", checked: picturePaint, onchange: (e: Event) => { picturePaint = (e.target as HTMLInputElement).checked; } }),
          "Then paint the face where parts can't match it (painted faces, hats; about 20 minutes more)"),
        picNote,
        h("div", { class: "row" }, h("label", {}, h("span", { class: "linkish" }, "Choose a picture…"), picIn), picSetup), picMark)),
    h("div", { class: "stack sticky" },
      h("div", { class: "card stack" }, h("h2", {}, "On the Switch now"), screen, noScreen, jobEl, logEl,
        h("div", { class: "row" }, h("span", { class: "small muted grow" }, "Something wrong?"), h("button", { class: "small", onclick: () => void copyReport() }, "Copy report")), reportEl),
      h("div", { class: "card stack" }, recentEl)));

  drawStatus(); drawJob(); drawResults(); void refreshRecent();
  void refreshSwitch();
  if (timer) clearInterval(timer);
  timer = window.setInterval(() => void poll(), 1000);
  return root;
}
