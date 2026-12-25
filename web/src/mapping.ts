// Proportions -> creator suggestions, driven by config/mapping.yaml.

import { LM, type Point, type Proportions } from "./proportions";

export const TODO = "TODO(calibrate)";
export const isTodo = (v: unknown) => v === undefined || v === null || (typeof v === "string" && v.includes(TODO));

type Range = [number, number];

type When = Partial<Record<keyof Proportions, Range>> & { expression?: string };

/**
 * A slider either maps the population (mean) onto the game's default with measured step sizes:
 *   steps = gain * (value - mean) * unit_px / step_px        (positions and spacings)
 *   steps = gain * (value / mean - 1) / step_rel             (sizes and thicknesses)
 * or, older form, spreads a range `in` over `out` / `reach` steps.
 */
export interface SliderMap {
  from: keyof Proportions;
  invert?: boolean;
  mean?: number;
  unit_px?: number; // Mii screen pixels for one unit of the measure (face width or height)
  step_px?: number; // how far one step moves the part, in the same pixels
  step_rel?: number; // how much one step scales the part (0.16 = 16 %)
  gain?: number; // overrides the global gain
  follow?: string; // another slider whose move this one adds (brows go with the eyes)
  part_steps?: Record<number, number>; // extra steps for a part that's already bigger or smaller than the usual one
  in?: Range;
  out?: Range | string;
  reach?: number;
}

export interface MappingConfig {
  gain?: number;
  expression?: Record<string, { when: When; offsets?: Partial<Record<keyof Proportions, number>>; skip?: (keyof Proportions)[] }>;
  descriptors?: Record<string, { rules: { label: string; when?: When }[]; options?: Record<string, number | string> }>;
  sliders?: Record<string, SliderMap>;
  mole?: MoleMap;
}

const matches = (props: Proportions, when: When | undefined, expression?: string) =>
  Object.entries(when ?? {}).every(([k, range]) => {
    if (k === "expression") return range === expression;
    const v = props[k as keyof Proportions];
    return Array.isArray(range) && Number.isFinite(v) && v >= range[0] && v <= range[1];
  });

/** The photo's expression (first matching rule) and the measures corrected for it. */
export function withExpression(props: Proportions, cfg: MappingConfig): { expression: string; props: Proportions } {
  for (const [name, e] of Object.entries(cfg.expression ?? {})) {
    if (!matches(props, e.when)) continue;
    const adj = { ...props };
    for (const [k, off] of Object.entries(e.offsets ?? {})) adj[k as keyof Proportions] += off as number;
    for (const k of e.skip ?? []) adj[k] = NaN;
    return { expression: name, props: adj };
  }
  return { expression: "neutral", props };
}

export interface MoleMap {
  x0: number;
  x_step: number;
  y0: number;
  y_step: number;
  face: { centre_x: number; half_width: number; eye_y: number; mouth_y: number };
}

/**
 * Mole slider values for a point on the photo (pixels), placing it on the Mii at the same spot
 * relative to the face midline, eye line and mouth. `lm` are normalised landmarks.
 */
export function molePlacement(
  lm: Point[], width: number, height: number, point: { x: number; y: number }, map: MoleMap,
  ranges: { horizontal?: Range; vertical?: Range } = {},
): { horizontal: number; vertical: number } {
  const p = (i: number) => ({ x: lm[i].x * width, y: lm[i].y * height });
  const l = p(LM.leftCheek), r = p(LM.rightCheek);
  const centreX = (l.x + r.x) / 2, halfW = Math.abs(r.x - l.x) / 2;
  const eyeY = [LM.leftEyeOuter, LM.leftEyeInner, LM.rightEyeInner, LM.rightEyeOuter].reduce((a, i) => a + p(i).y, 0) / 4;
  const mouthY = (p(LM.upperLip).y + p(LM.lowerLip).y) / 2;
  const u = (point.x - centreX) / halfW; // -1 = left edge of the face as you look at it, +1 = right
  const w = (point.y - eyeY) / (mouthY - eyeY); // 0 = eye line, 1 = mouth
  const f = map.face;
  const sx = f.centre_x + u * f.half_width;
  const sy = f.eye_y + w * (f.mouth_y - f.eye_y);
  const clamp = (v: number, rg?: Range) => (rg ? Math.min(rg[1], Math.max(rg[0], v)) : Math.max(0, v));
  return {
    horizontal: clamp(Math.round((sx - map.x0) / map.x_step), ranges.horizontal),
    vertical: clamp(Math.round((map.y0 - sy) / map.y_step), ranges.vertical),
  };
}

export interface DescriptorSuggestion {
  feature: string;
  label: string;
  option: number | null; // null until mapping.yaml has a real index
}

/** A game slider as measured: its range and, when known, where Reset puts it. */
export interface GameSlider {
  range: Range;
  default?: number;
}

export interface SliderSuggestion {
  feature: string;
  slider: string;
  t: number; // 0..1 position (0.5 = typical)
  value: number;
  range: Range;
  placeholderRange: boolean;
  source: keyof Proportions;
}

export function describe(raw: Proportions, cfg: MappingConfig): DescriptorSuggestion[] {
  const { expression, props } = withExpression(raw, cfg);
  const out: DescriptorSuggestion[] = [];
  for (const [feature, d] of Object.entries(cfg.descriptors ?? {})) {
    const rule = d.rules.find((r) => matches(props, r.when, expression));
    if (!rule) continue;
    const opt = d.options?.[rule.label];
    out.push({ feature, label: rule.label, option: isTodo(opt) || typeof opt !== "number" ? null : opt });
  }
  return out;
}

/** Push a 0..1 position away from the middle: amount 0 = unchanged, 1 = doubled distance. */
export function exaggerate(t: number, amount: number): number {
  return Math.min(1, Math.max(0, 0.5 + (t - 0.5) * (1 + amount)));
}

export function sliderSuggestions(
  raw: Proportions,
  cfg: MappingConfig,
  game: Record<string, GameSlider | undefined> = {},
  exaggeration: Record<string, number> = {},
): SliderSuggestion[] {
  const { props } = withExpression(raw, cfg);
  const chosen = (feature: string) => describe(raw, cfg).find((d) => d.feature === feature)?.option;
  const out: SliderSuggestion[] = [];
  const moved: Record<string, number> = {}; // raw steps, for sliders that follow another
  for (const [key, s] of Object.entries(cfg.sliders ?? {})) {
    const [feature, slider] = key.split(".");
    const v = props[s.from];
    const amount = exaggeration[feature] ?? exaggeration[key] ?? 0;
    const g = game[key];
    if (s.mean !== undefined && g?.default !== undefined) {
      let steps = 0;
      if (v !== undefined && Number.isFinite(v)) {
        steps = s.step_rel ? (v / s.mean - 1) / s.step_rel : ((v - s.mean) * (s.unit_px ?? 1)) / (s.step_px ?? 1);
        steps *= (s.gain ?? cfg.gain ?? 1) * (1 + amount) * (s.invert ? -1 : 1);
        if (s.part_steps) steps += s.part_steps[chosen(feature) ?? -1] ?? 0;
      }
      const lead = s.follow ? cfg.sliders?.[s.follow] : undefined;
      if (lead && moved[s.follow!] !== undefined) steps += (moved[s.follow!] * (lead.step_px ?? 1)) / (s.step_px ?? 1);
      if (!(v !== undefined && Number.isFinite(v)) && !(lead && moved[s.follow!])) continue;
      moved[key] = steps;
      const value = Math.min(g.range[1], Math.max(g.range[0], Math.round(g.default + steps)));
      const t = g.range[1] > g.range[0] ? (value - g.range[0]) / (g.range[1] - g.range[0]) : 0.5;
      out.push({ feature, slider, t, value, range: g.range, placeholderRange: false, source: s.from });
      continue;
    }
    if (v === undefined || !Number.isFinite(v) || !s.in) continue;
    let t = (v - s.in[0]) / (s.in[1] - s.in[0]);
    t = Math.min(1, Math.max(0, t));
    if (s.invert) t = 1 - t;
    if (amount) t = exaggerate(t, amount);
    const range: Range = g?.range ?? (Array.isArray(s.out) ? s.out : [0, 10]);
    let value: number;
    if (g?.default !== undefined) {
      // A typical face (the middle of `in`) gets the game's default; the ends of `in` sit `reach`
      // steps either side of it, so ordinary faces never get pushed to the game's extremes.
      const reach = s.reach ?? Math.max(1, Math.round((range[1] - range[0]) / 4));
      value = Math.round(g.default + (t - 0.5) * 2 * reach);
    } else {
      value = Math.round(range[0] + t * (range[1] - range[0]));
    }
    value = Math.min(range[1], Math.max(range[0], value));
    out.push({ feature, slider, t, value, range, placeholderRange: !g, source: s.from });
  }
  return out;
}
