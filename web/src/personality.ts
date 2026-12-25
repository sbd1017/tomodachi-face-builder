// Personality: slider values -> type (from config/personalities.yaml), and back-solving.

export interface PSlider {
  id: string;
  label: string;
  low_label?: string;
  high_label?: string;
  min: number;
  max: number;
  scores?: number[]; // hidden score per notch (index = position - min)
  affects_type?: boolean;
}

export interface PFormula {
  bands: [number, number][];
  axes: { columns: string[]; rows: string[] };
  grid: string[][]; // grid[rowBand][columnBand] = type id
}

export interface PType {
  id: string;
  label: string;
  group: string;
  description?: string;
  rules?: Record<string, [number, number]>[];
  example_values?: Record<string, number>;
}

export interface PersonalityConfig {
  meta?: { confidence?: string; notes?: string };
  formula?: PFormula;
  sliders: PSlider[];
  groups: { id: string; label: string }[];
  types: PType[];
}

export type Values = Record<string, number>;

function ruleMatches(rule: Record<string, [number, number]>, values: Values): boolean {
  return Object.entries(rule).every(([k, [lo, hi]]) => values[k] !== undefined && values[k] >= lo && values[k] <= hi);
}

function score(s: PSlider, v: number): number {
  return s.scores ? s.scores[v - s.min] ?? v - s.min : v - s.min;
}

function viaFormula(values: Values, cfg: PersonalityConfig): PType | undefined {
  const f = cfg.formula;
  if (!f?.grid || !f.bands || !f.axes) return undefined;
  const total = (ids: string[]) =>
    ids.reduce((acc, id) => {
      const s = cfg.sliders.find((x) => x.id === id);
      return s && values[id] !== undefined ? acc + score(s, values[id]) : NaN;
    }, 0);
  const band = (t: number) => f.bands.findIndex(([lo, hi]) => t >= lo && t <= hi);
  const col = band(total(f.axes.columns)), row = band(total(f.axes.rows));
  if (col < 0 || row < 0) return undefined;
  const id = f.grid[row]?.[col];
  return cfg.types.find((t) => t.id === id);
}

/** Type for a set of slider values: the formula if present, else rules, else nearest published example. */
export function typeFor(values: Values, cfg: PersonalityConfig): PType | undefined {
  const byFormula = viaFormula(values, cfg);
  if (byFormula) return byFormula;
  const byRule = cfg.types.find((t) => t.rules?.some((r) => ruleMatches(r, values)));
  if (byRule) return byRule;
  let best: PType | undefined;
  let bestD = Infinity;
  for (const t of cfg.types) {
    if (!t.example_values) continue;
    const d = cfg.sliders.reduce((acc, s) => acc + ((values[s.id] ?? mid(s)) - (t.example_values![s.id] ?? mid(s))) ** 2, 0);
    if (d < bestD) {
      bestD = d;
      best = t;
    }
  }
  return best;
}

export function mid(s: PSlider): number {
  return Math.round((s.min + s.max) / 2);
}

export function defaults(cfg: PersonalityConfig): Values {
  return Object.fromEntries(cfg.sliders.map((s) => [s.id, mid(s)]));
}

export function clampValues(values: Values, cfg: PersonalityConfig): Values {
  const out: Values = {};
  for (const s of cfg.sliders) out[s.id] = Math.min(s.max, Math.max(s.min, Math.round(values[s.id] ?? mid(s))));
  return out;
}

/**
 * Slider values that give `targetId`, as close as possible to `current` (so the
 * quiz's character survives). Exhaustive search: sliders have few positions.
 */
export function backSolve(targetId: string, cfg: PersonalityConfig, current?: Values): Values | null {
  const start = clampValues(current ?? defaults(cfg), cfg);
  const target = cfg.types.find((t) => t.id === targetId);
  if (!target) return null;
  if (typeFor(start, cfg)?.id === targetId) return start;
  let best: Values | null = null;
  let bestD = Infinity;
  // Sliders that don't affect the type (Overall) keep their current value.
  const free = cfg.sliders.filter((s) => s.affects_type !== false);
  const ids = free.map((s) => s.id);
  const total = free.reduce((n, s) => n * (s.max - s.min + 1), 1);
  if (total > 2_000_000) return target.example_values ? clampValues({ ...start, ...target.example_values }, cfg) : null;
  const vals: Values = { ...start };
  const walk = (i: number) => {
    if (i === ids.length) {
      if (typeFor(vals, cfg)?.id !== targetId) return;
      const d = ids.reduce((acc, k) => acc + (vals[k] - start[k]) ** 2, 0);
      if (d < bestD) {
        bestD = d;
        best = { ...vals };
      }
      return;
    }
    const s = free[i];
    for (let v = s.min; v <= s.max; v++) {
      vals[s.id] = v;
      walk(i + 1);
    }
  };
  walk(0);
  return best ?? (target.example_values ? clampValues(target.example_values, cfg) : null);
}
