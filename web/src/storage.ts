// Character gallery: the specs/ folder (via the dev server's small API) plus a
// localStorage copy, so saving works even from a static build.

import type { Spec } from "./spec";

const LOCAL = "tfb.gallery";

export interface GalleryItem {
  file: string;
  name: string;
  subject_type?: string;
  where: "specs" | "browser" | "example";
  spec?: Spec;
}

export function slug(name: string): string {
  const plain = (name || "character").toLowerCase().normalize("NFKD");
  const base = plain.replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "character";
  // letters a file name can't keep (Japanese, Cyrillic...): without a mark of their own, every such name was
  // saved as character.json, each over the last
  if (!/[^\x00-\x7f]/.test(plain.replace(/[^\p{L}]/gu, ""))) return base;
  let n = 0x811c9dc5;
  for (const ch of plain) n = Math.imul(n ^ ch.codePointAt(0)!, 0x01000193) >>> 0;
  return `${base}-${n.toString(36)}`;
}

function readLocal(): Record<string, Spec> {
  try {
    return JSON.parse(localStorage.getItem(LOCAL) ?? "{}");
  } catch {
    return {};
  }
}

function writeLocal(all: Record<string, Spec>): void {
  try {
    localStorage.setItem(LOCAL, JSON.stringify(all));
  } catch {
    /* storage full or blocked */
  }
}

export async function listGallery(): Promise<GalleryItem[]> {
  const items: GalleryItem[] = [];
  try {
    const res = await fetch("/api/specs");
    if (res.ok) items.push(...((await res.json()) as GalleryItem[]));
  } catch {
    /* static build: no API */
  }
  for (const [file, spec] of Object.entries(readLocal())) {
    if (!items.some((i) => i.file === file)) items.push({ file, name: spec.name, subject_type: spec.subject_type, where: "browser", spec });
  }
  return items.sort((a, b) => a.name.localeCompare(b.name));
}

export async function loadSpec(item: GalleryItem): Promise<Spec> {
  if (item.spec) return item.spec;
  const res = await fetch(`/api/specs/${encodeURI(item.file)}`);
  if (!res.ok) throw new Error(`Couldn't load ${item.file}`);
  return (await res.json()) as Spec;
}

/** Save to specs/<slug>.json (dev server) and always keep a browser copy. Returns where it went. */
export async function saveSpec(spec: Spec): Promise<string> {
  const file = `${slug(spec.name)}.json`;
  const all = readLocal();
  all[file] = spec;
  writeLocal(all);
  try {
    const res = await fetch(`/api/specs/${file}`, { method: "PUT", headers: { "Content-Type": "application/json", "X-TFB": "1" }, body: JSON.stringify(spec, null, 2) });
    if (res.ok) return `specs/${file}`;
  } catch {
    /* fall through */
  }
  return `this browser (download the JSON to put it in specs/)`;
}

export function removeLocal(file: string): void {
  const all = readLocal();
  delete all[file];
  writeLocal(all);
}

export function download(spec: Spec): void {
  const blob = new Blob([JSON.stringify(spec, null, 2) + "\n"], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${slug(spec.name)}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
}
