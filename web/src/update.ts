// "Get version 1.2.3" in the header when GitHub has a newer Face Builder than this one. It sits in the header's empty
// middle, so nothing on the page moves when the answer comes in.

import { h } from "./dom";

export interface Update { version: string; latest: string | null; newer: boolean; url: string }

const HIDDEN = "tfb.hiddenUpdate"; // the version whose notice was closed: the next one shows again

/** Whether to show the notice: there's a newer version, and it isn't the one that was closed. */
export function worthShowing(u: Update | null, hidden: string | null): boolean {
  return !!u?.newer && !!u.latest && u.latest !== hidden;
}

function hidden(): string | null {
  try { return localStorage.getItem(HIDDEN); } catch { return null; }
}

let update: Update | null = null;
const slot = h("div", { class: "grow update small" });

function draw(): void {
  slot.replaceChildren(...(worthShowing(update, hidden()) ? [
    h("a", { href: update!.url, target: "_blank", rel: "noopener", title: `This is version ${update!.version}. Opens the download page in your browser.` }, `Get version ${update!.latest}`),
    h("button", { class: "plain", "aria-label": "Hide this", title: "Hide until the next version", onclick: () => {
      try { localStorage.setItem(HIDDEN, update!.latest!); } catch { /* shows again next time */ }
      update = null;
      draw();
    } }, "\u00d7")] : []));
}

/** The header's middle, holding the notice when there is one. */
export function updateSlot(): HTMLElement { return slot; }

/** Ask once, as the app opens. Offline, or on the dev server, nothing is shown. */
export async function checkForUpdate(): Promise<void> {
  try {
    const res = await fetch("/api/update");
    if (!res.ok || !res.headers.get("Content-Type")?.includes("json")) return;
    update = (await res.json()) as Update;
  } catch { return; }
  draw();
}
