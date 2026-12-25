// Loads the shared YAML/JSON config from ../config at build time.

import { load as yamlLoad } from "js-yaml";
import creatorRaw from "../../config/creator_options.yaml?raw";
import personalitiesRaw from "../../config/personalities.yaml?raw";
import paletteRaw from "../../config/palette.yaml?raw";
import mappingRaw from "../../config/mapping.yaml?raw";
import schema from "../../config/character.schema.json";
import partMeasures from "../../config/part_measures.json";
import partLabelsRaw from "../../config/part_labels.yaml?raw";
import type { HairTable } from "./hairmatch";
import type { PaletteConfig } from "./palette";
import type { PersonalityConfig } from "./personality";
import type { MappingConfig } from "./mapping";

export interface CreatorSlider {
  id: string;
  label?: string;
  min?: number | string;
  max?: number | string;
  default?: number | string;
}

export interface CreatorCategory {
  id: string;
  label?: string;
  group?: string;
  confidence?: string;
  sources?: string[];
  option_count?: number | string;
  option_labels?: string[];
  colour?: { slot?: string; mode?: string; count?: number | string };
  sliders?: CreatorSlider[];
  tools?: string[];
  notes?: string;
}

export interface CreatorConfig {
  meta?: { colour_mode?: string; colour_mode_notes?: string; sources?: { id: string; url: string; title?: string }[] };
  categories: CreatorCategory[];
}

export const creator = (yamlLoad(creatorRaw) ?? { categories: [] }) as CreatorConfig;
export const personalities = yamlLoad(personalitiesRaw) as PersonalityConfig;
export const palettes = (yamlLoad(paletteRaw) ?? { palettes: {} }) as PaletteConfig;
export const mapping = (yamlLoad(mappingRaw) ?? {}) as MappingConfig;
export const characterSchema = schema as Record<string, unknown>;

export const num = (v: unknown): number | undefined => (typeof v === "number" && Number.isFinite(v) ? v : undefined);

export function category(id: string): CreatorCategory | undefined {
  return creator.categories.find((c) => c.id === id);
}

/** Game slider range for feature.slider when creator_options.yaml has real numbers. */
export function gameRange(feature: string, slider: string): [number, number] | undefined {
  const s = category(feature)?.sliders?.find((x) => x.id === slider);
  const lo = num(s?.min), hi = num(s?.max);
  return lo !== undefined && hi !== undefined ? [lo, hi] : undefined;
}

/** Game slider range and default for feature.slider, when creator_options.yaml has them. */
export function gameSlider(feature: string, slider: string): { range: [number, number]; default?: number } | undefined {
  const range = gameRange(feature, slider);
  if (!range) return undefined;
  const s = category(feature)?.sliders?.find((x) => x.id === slider);
  return { range, default: num(s?.default) };
}

/** Categories that are about the face and pick an option (not body/voice/personality). */
export function featureCategories(): CreatorCategory[] {
  return creator.categories.filter((c) => !["body", "voice", "personality"].includes(c.id));
}

export const hairTable = partMeasures as unknown as HairTable;
export const partLabels = yamlLoad(partLabelsRaw) as Record<string, Record<string, { label: string; tags?: string[] }>>;
