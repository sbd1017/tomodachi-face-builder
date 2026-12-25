// Nearest-palette matching (CIEDE2000) and free-picker values.

import { deltaE2000, hexToLab, hexToRgb, rgbToHsv, type Lab } from "./colour";

export interface PaletteEntry {
  index: number;
  hex: string;
  name?: string;
  page?: number;
  preset?: number;
  row?: number;
  col?: number;
}

export interface Palette {
  calibrated?: boolean;
  placeholder?: boolean;
  source?: string;
  extends?: string; // another palette whose colours this slot can also use (skin: the grid)
  // How a colour sampled from a photo is matched (skin): only the presets, and the sample's
  // lightness stretched to undo the photo's exposure (L' = lightness[0] + lightness[1] x L) and its
  // colourfulness scaled by `chroma`. `pink_lift` [k, hue] adds k x (hue - the sample's hue) to the lightness of a sample pinker than that hue.
  photo?: { presets_only?: boolean; also?: number[]; plain_distance?: boolean; lightness?: [number, number]; chroma?: number; pink_lift?: [number, number] };
  entries: PaletteEntry[];
}

export interface PickerAxis {
  min: number;
  max: number;
}

export interface PaletteConfig {
  meta?: {
    mode?: string; // palette | picker | mixed
    picker?: Partial<Record<"hue" | "saturation" | "brightness", PickerAxis>>;
    note?: string;
  };
  palettes: Record<string, Palette>;
  aliases?: Record<string, string>;
}

export interface ColourMatch {
  index: number;
  hex: string;
  name?: string;
  deltaE: number;
}

const labCache = new Map<string, Lab>();
function labOf(hex: string): Lab {
  let lab = labCache.get(hex);
  if (!lab) {
    lab = hexToLab(hex);
    labCache.set(hex, lab);
  }
  return lab;
}

export function nearest(lab: Lab, palette: Palette | undefined, n = 3): ColourMatch[] {
  if (!palette?.entries?.length) return [];
  return palette.entries
    .map((e) => ({ index: e.index, hex: e.hex, name: e.name, deltaE: deltaE2000(lab, labOf(e.hex)) }))
    .sort((a, b) => a.deltaE - b.deltaE)
    .slice(0, n);
}

/** The colours a photo can be matched to: all of them, or only the presets and any `also` colours. */
function photoEntries(palette: Palette): Palette["entries"] {
  const rules = palette.photo;
  return rules?.presets_only ? palette.entries.filter((e) => e.preset !== undefined || rules.also?.includes(e.index)) : palette.entries;
}

/** The colours to offer as a quick choice, lightest first. A photo can't always settle a skin tone, but a person can. */
export function toneChoices(palette: Palette | undefined): ColourMatch[] {
  if (!palette) return [];
  return photoEntries(palette)
    .map((e) => ({ index: e.index, hex: e.hex, name: e.name, deltaE: 0 }))
    .sort((a, b) => labOf(b.hex)[0] - labOf(a.hex)[0]);
}

/** Matches for a colour sampled from a photo, using the palette's `photo` rules when it has them. */
export function nearestFromPhoto(lab: Lab, palette: Palette | undefined, n = 3): ColourMatch[] {
  const rules = palette?.photo;
  if (!palette || !rules) return nearest(lab, palette, n);
  const entries = photoEntries(palette);
  const [a, b] = rules.lightness ?? [0, 1];
  const c = rules.chroma ?? 1;
  const hue = (Math.atan2(lab[2], lab[1]) * 180) / Math.PI;
  const lift = rules.pink_lift ? rules.pink_lift[0] * Math.max(0, rules.pink_lift[1] - hue) : 0;
  const target: Lab = [Math.min(100, Math.max(0, a + b * (lab[0] + lift))), lab[1] * c, lab[2] * c];
  const list = nearest(target, { ...palette, entries }, entries.length);
  // Delta E 2000 forgives strong colours, so skin came out orange. Plain distance doesn't.
  if (rules.plain_distance) {
    const away = (hex: string) => { const l = labOf(hex); return Math.hypot(l[0] - target[0], l[1] - target[1], l[2] - target[2]); };
    list.sort((x, y) => away(x.hex) - away(y.hex));
  }
  return list.slice(0, n);
}

/**
 * Hair from a photo: the grid has no mid or light brown, so lit brown or dark blonde hair (lightness about 50) came out
 * taupe grey. A clearly coloured sample (chroma 15 or more) now takes the nearest colour that isn't grey. On 129
 * portraits labelled by eye this changed one, for the better; greying hair samples below that chroma.
 */
export function nearestHairFromPhoto(lab: Lab, palette: Palette | undefined, minChroma = 15): ColourMatch[] {
  const list = nearestFromPhoto(lab, palette, 1);
  const grey = (hex: string) => { const l = labOf(hex); return Math.hypot(l[1], l[2]) < 8; };
  if (!palette || !list.length || !grey(list[0].hex) || Math.hypot(lab[1], lab[2]) < minChroma) return list;
  return nearest(lab, { ...palette, entries: palette.entries.filter((e) => !grey(e.hex)) }, 1);
}

/** A slot's palette: its own (or the one it's an alias of), plus the colours of the palette it extends. */
export function resolvePalette(cfg: PaletteConfig, slot: string | undefined): Palette | undefined {
  if (!slot) return undefined;
  const p = cfg.palettes ?? {};
  const pal = p[slot] ?? (cfg.aliases?.[slot] ? p[cfg.aliases[slot]] : undefined);
  const base = pal?.extends ? p[pal.extends] : undefined;
  if (!pal || !base || base === pal) return pal;
  return { ...pal, entries: [...pal.entries, ...base.entries] };
}

/** Where a colour is on the game's palette screen: palette_index 100+ = the category's presets, 0-99 = the 10x10 grid. */
export function colourLabel(index: number): string {
  return index >= 100 ? `preset ${index - 99}` : `grid row ${Math.floor(index / 10) + 1}, col ${(index % 10) + 1}`;
}

/** Map a colour onto the free picker's own steps (hue/saturation/brightness ranges from palette.yaml). */
export function pickerValues(hex: string, picker: NonNullable<PaletteConfig["meta"]>["picker"]): Record<string, number> {
  const [h, s, v] = rgbToHsv(hexToRgb(hex));
  const out: Record<string, number> = {};
  const scale = (x: number, axis?: PickerAxis) => (axis ? Math.round(axis.min + x * (axis.max - axis.min)) : undefined);
  const hue = scale(h / 360, picker?.hue);
  const sat = scale(s, picker?.saturation);
  const bri = scale(v, picker?.brightness);
  if (hue !== undefined) out.hue = hue;
  if (sat !== undefined) out.saturation = sat;
  if (bri !== undefined) out.brightness = bri;
  return out;
}

/** Interpretation for humans: ΔE under ~2 is barely visible, over ~10 is a different colour. */
export function deltaELabel(dE: number): string {
  if (dE < 2) return "near-identical";
  if (dE < 5) return "close";
  if (dE < 10) return "noticeable";
  return "far off";
}
