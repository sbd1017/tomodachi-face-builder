// Character spec type, validation and the plain-text entry guide.

import Ajv2020 from "ajv/dist/2020";
import addFormats from "ajv-formats";
import { colourLabel } from "./palette";

export interface ColourValue {
  hex?: string;
  palette_index?: number;
  delta_e?: number;
  picker?: Record<string, number>;
}

export interface Sample {
  hex: string;
  lab?: [number, number, number];
  source?: "auto" | "manual" | "preset";
  photo?: number;
  x?: number;
  y?: number;
  radius?: number;
}

export interface Feature {
  option?: number;
  colour?: ColourValue;
  sliders?: Record<string, number>;
  source?: "auto" | "manual" | "preset";
  skip?: boolean;
  note?: string;
}

export interface PaintLayer {
  kind: string;
  tool?: string;
  colour?: ColourValue;
  description?: string;
  x?: number;
  y?: number;
  size?: number;
  rotation?: number;
}

export interface Spec {
  schema_version: 1;
  name: string;
  nickname?: string;
  subject_type: "person" | "animal";
  mode?: "person" | "caricature" | "animal";
  animal_preset?: string;
  created?: string;
  birthday?: { month: number; day: number };
  gender?: string;
  /** The screens after the face (see the schema). With a gender set, tfb run fills them in and asks before Add Mii. */
  profile?: { gender?: "male" | "female" | "non-binary"; [k: string]: unknown };
  samples?: Record<string, Sample>;
  features: Record<string, Feature>;
  // image: a 256x256 PNG data: URL that tfb paints by touch (colours: how many to reduce it to)
  face_paint?: { enabled?: boolean; layers?: PaintLayer[]; image?: string; colours?: number; smooth?: number; cover_head?: boolean; pen?: number };
  body?: { height?: number; build?: number };
  voice?: Record<string, number>;
  personality?: { sliders: Record<string, number>; type?: string; group?: string };
  signature_features?: string[];
  exaggeration?: number;
  notes?: string;
}

export function emptySpec(mode: Spec["mode"] = "person"): Spec {
  return {
    schema_version: 1,
    name: "",
    subject_type: mode === "animal" ? "animal" : "person",
    mode,
    features: {},
  };
}

let validator: ((data: unknown) => boolean) & { errors?: { instancePath: string; message?: string }[] | null };

export function setSchema(schema: Record<string, unknown>): void {
  const ajv = new Ajv2020({ allErrors: true, strict: false });
  addFormats(ajv);
  validator = ajv.compile(schema) as typeof validator;
}

export function validate(spec: unknown): string[] {
  if (!validator) throw new Error("setSchema() first");
  if (validator(spec)) return [];
  return (validator.errors ?? []).map((e) => `${e.instancePath || "(root)"} ${e.message ?? ""}`.trim());
}

/** Why this can't be opened as a character (null when it can). An item file opened as one left every tab blank, and
 *  blank again the next time, since what's open is kept as the draft. */
export function notACharacter(x: unknown): string | null {
  const obj = (v: unknown) => typeof v === "object" && v !== null && !Array.isArray(v);
  const objOr = (v: unknown) => v === undefined || v === null || obj(v); // a copied Mii with no birthday has null
  if (obj(x) && (x as { schema?: unknown }).schema === "tfb-item") return "That's an item file, not a character.";
  const s = x as Spec;
  if (!obj(x) || !obj(s.features) || !Object.values(s.features).every((f) => obj(f) && objOr(f.sliders) && objOr(f.colour))
    || !objOr(s.samples) || !Object.values(s.samples ?? {}).every(obj) || !objOr(s.voice) || !objOr(s.body) || !objOr(s.birthday) || !objOr(s.face_paint) || !objOr(s.profile)
    || !(s.personality === undefined || (obj(s.personality) && obj(s.personality.sliders)))
    || !(s.signature_features === undefined || Array.isArray(s.signature_features))
    || !(s.face_paint?.layers === undefined || Array.isArray(s.face_paint.layers))
    || !(s.name === undefined || typeof s.name === "string")) return "That file isn't a character.";
  return null;
}

/** Drop empty bits so saved files stay tidy and schema-valid. */
export function cleanSpec(spec: Spec): Spec {
  const out: Spec = JSON.parse(JSON.stringify(spec));
  for (const [k, f] of Object.entries(out.features)) {
    if (f.sliders && !Object.keys(f.sliders).length) delete f.sliders;
    if (f.colour && !Object.keys(f.colour).length) delete f.colour;
    if (!Object.keys(f).filter((x) => x !== "source").length) delete out.features[k];
  }
  if (out.voice && !Object.keys(out.voice).length) delete out.voice;
  if (out.body && !Object.keys(out.body).length) delete out.body;
  if (out.nickname === "") delete out.nickname;
  if (out.notes === "") delete out.notes;
  if (out.gender === "") delete out.gender;
  if (out.signature_features && !out.signature_features.length) delete out.signature_features;
  if (out.face_paint && !out.face_paint.layers?.length && !out.face_paint.enabled && !out.face_paint.image) delete out.face_paint;
  return out;
}

export interface GuideContext {
  label: (category: string) => string;
  optionLabel?: (category: string, index: number) => string | undefined;
  typeLabel?: (typeId: string) => string | undefined;
}

/** Step-by-step text for entering the character by hand. Options are counted from 1. */
export function guideText(spec: Spec, ctx: GuideContext): string {
  const lines: string[] = [];
  lines.push(`${spec.name || "Unnamed"}${spec.nickname ? ` ("${spec.nickname}")` : ""} - ${spec.mode ?? spec.subject_type}`);
  if (spec.birthday) lines.push(`Birthday: ${spec.birthday.day}/${spec.birthday.month}`);
  if (spec.gender) lines.push(`Gender: ${spec.gender}`);
  lines.push("");
  let n = 1;
  for (const [cat, f] of Object.entries(spec.features)) {
    if (f.skip) continue;
    const bits: string[] = [];
    if (f.option !== undefined) {
      const lbl = ctx.optionLabel?.(cat, f.option);
      bits.push(`option ${f.option + 1}${lbl ? ` (${lbl})` : ""}`);
    }
    if (f.colour) {
      const c = f.colour;
      const parts = [];
      if (c.palette_index !== undefined) parts.push(colourLabel(c.palette_index));
      if (c.picker) parts.push(Object.entries(c.picker).map(([k, v]) => `${k} ${v}`).join(", "));
      if (c.hex) parts.push(c.hex);
      bits.push(`colour ${parts.join(" / ")}`);
    }
    for (const [k, v] of Object.entries(f.sliders ?? {})) bits.push(`${k} ${v}`);
    if (!bits.length) continue;
    lines.push(`${n++}. ${ctx.label(cat)}: ${bits.join("; ")}${f.note ? `  (${f.note})` : ""}`);
  }
  if (spec.face_paint?.image) {
    lines.push(`${n++}. Face paint: a picture in ${spec.face_paint.colours ?? 9} colours (tfb run paints it by touch)`);
  }
  if (spec.face_paint?.layers?.length) {
    lines.push(`${n++}. Face paint:`);
    spec.face_paint.layers.forEach((l, i) => {
      const where = l.x !== undefined && l.y !== undefined ? ` at ${Math.round(l.x * 100)}% across, ${Math.round(l.y * 100)}% down` : "";
      lines.push(`   ${String.fromCharCode(97 + i)}) ${l.kind}${l.colour?.hex ? ` ${l.colour.hex}` : ""}${where}${l.description ? ` - ${l.description}` : ""}`);
    });
  }
  if (spec.body && Object.keys(spec.body).length) {
    lines.push(`${n++}. Body: ${Object.entries(spec.body).map(([k, v]) => `${k} ${v}`).join(", ")}`);
  }
  if (spec.voice && Object.keys(spec.voice).length) {
    lines.push(`${n++}. Voice: ${Object.entries(spec.voice).map(([k, v]) => `${k} ${v}`).join(", ")}`);
  }
  if (spec.personality) {
    const t = spec.personality.type ? ctx.typeLabel?.(spec.personality.type) ?? spec.personality.type : "";
    lines.push(`${n++}. Personality: ${Object.entries(spec.personality.sliders).map(([k, v]) => `${k} ${v}`).join(", ")}${t ? ` -> ${t}` : ""}`);
  }
  if (spec.notes) {
    lines.push("");
    lines.push(`Notes: ${spec.notes}`);
  }
  return lines.join("\n");
}
