// Animal presets: default fur colours, a face-paint plan and creator tricks.
// Paint layers reference colour slots so they follow whatever you sample from the photo.

export type Slot = "fur_primary" | "fur_secondary" | "fur_markings" | "nose" | "eye_colour";

export interface PaintLayerPlan {
  kind: string;
  slot: Slot | "white" | "black" | "pink";
  description: string;
  x: number; // 0-1 across the face
  y: number; // 0-1 down the face
  size: number; // 0-1 of face width
  rotation?: number;
}

export interface AnimalPreset {
  id: string;
  label: string;
  colours: Partial<Record<Slot, string>>;
  layers: PaintLayerPlan[];
  tips: string[];
  personality_hint?: string;
  voice: { pitch: "high" | "mid" | "deep"; speed: "fast" | "mid" | "slow"; energy: "energetic" | "mid" | "calm" };
}

const FIXED: Record<string, string> = { white: "#f4f1ea", black: "#1d1b1a", pink: "#e8a3a8" };

export const ANIMALS: AnimalPreset[] = [
  {
    id: "cat",
    label: "Cat",
    colours: { fur_primary: "#d9a066", fur_secondary: "#f2e6d6", fur_markings: "#9c5a2c", nose: "#e58a8f", eye_colour: "#9bbf3b" },
    layers: [
      { kind: "muzzle_patch", slot: "fur_secondary", description: "Small pale muzzle under the nose", x: 0.5, y: 0.66, size: 0.32 },
      { kind: "nose", slot: "nose", description: "Pink triangle nose", x: 0.5, y: 0.6, size: 0.08 },
      { kind: "whiskers", slot: "black", description: "Three thin lines each side of the muzzle", x: 0.5, y: 0.66, size: 0.7 },
      { kind: "stripes", slot: "fur_markings", description: "Three short forehead stripes (tabby 'M')", x: 0.5, y: 0.2, size: 0.3 },
    ],
    tips: [
      "Ears: a hairstyle with two pointed tufts, or a cat-ear hat if the game offers one.",
      "Eyes: the most almond-shaped option, tilted up a step or two; colour from the eye sample.",
      "Mouth: the smallest 'w' or cat-like mouth.",
    ],
    voice: { pitch: "high", speed: "mid", energy: "calm" },
  },
  {
    id: "dog",
    label: "Dog",
    colours: { fur_primary: "#b97a45", fur_secondary: "#efe2cf", fur_markings: "#5e3b22", nose: "#262221", eye_colour: "#4a2f1d" },
    layers: [
      { kind: "muzzle_patch", slot: "fur_secondary", description: "Broad pale muzzle from nose to chin", x: 0.5, y: 0.7, size: 0.45 },
      { kind: "nose", slot: "nose", description: "Large dark rounded nose", x: 0.5, y: 0.6, size: 0.13 },
      { kind: "eye_mask", slot: "fur_markings", description: "Optional darker patch around one eye", x: 0.33, y: 0.42, size: 0.2 },
    ],
    tips: [
      "Ears: a hairstyle with floppy side bunches or long side hair in the fur colour.",
      "Eyes: round and slightly larger than default; widen the spacing a step.",
      "Mouth: an open happy mouth suits most dogs.",
    ],
    voice: { pitch: "mid", speed: "fast", energy: "energetic" },
  },
  {
    id: "fox",
    label: "Fox",
    colours: { fur_primary: "#d4652a", fur_secondary: "#f6efe4", fur_markings: "#2b211c", nose: "#1f1a18", eye_colour: "#b8861c" },
    layers: [
      { kind: "muzzle_patch", slot: "fur_secondary", description: "White cheeks and muzzle, pointed upwards towards the eyes on each side", x: 0.5, y: 0.68, size: 0.55 },
      { kind: "eye_mask", slot: "fur_markings", description: "Thin dark line from the inner eye down to the nose (tear marks)", x: 0.5, y: 0.5, size: 0.3 },
      { kind: "nose", slot: "nose", description: "Small black nose at the tip of the muzzle", x: 0.5, y: 0.6, size: 0.08 },
    ],
    tips: [
      "Ears: a spiky or two-tuft hairstyle in the main fur colour; tips dyed dark if the game has two-tone hair.",
      "Face shape: the most pointed chin option.",
      "Eyes: narrow and tilted up.",
    ],
    voice: { pitch: "mid", speed: "fast", energy: "mid" },
  },
  {
    id: "rabbit",
    label: "Rabbit",
    colours: { fur_primary: "#cdbca6", fur_secondary: "#f7f3ee", fur_markings: "#8a7764", nose: "#e9a1a6", eye_colour: "#3a2a22" },
    layers: [
      { kind: "muzzle_patch", slot: "fur_secondary", description: "Two round puffy cheek pads either side of the nose", x: 0.5, y: 0.66, size: 0.34 },
      { kind: "nose", slot: "nose", description: "Small pink 'Y' nose", x: 0.5, y: 0.6, size: 0.07 },
      { kind: "custom", slot: "white", description: "Two buck teeth under the nose", x: 0.5, y: 0.72, size: 0.06 },
    ],
    tips: [
      "Ears: tall upright bunches or a bunny-ear hat.",
      "Eyes: round, set wide.",
      "Mouth: the smallest mouth, moved up close to the nose.",
    ],
    voice: { pitch: "high", speed: "fast", energy: "energetic" },
  },
  {
    id: "bear",
    label: "Bear",
    colours: { fur_primary: "#6b4426", fur_secondary: "#b88a5c", fur_markings: "#3a2414", nose: "#1c1715", eye_colour: "#1c1715" },
    layers: [
      { kind: "muzzle_patch", slot: "fur_secondary", description: "Round lighter muzzle", x: 0.5, y: 0.68, size: 0.42 },
      { kind: "nose", slot: "nose", description: "Big rounded dark nose", x: 0.5, y: 0.62, size: 0.14 },
    ],
    tips: [
      "Ears: a hairstyle with two round buns on top, or a bear-ear hat.",
      "Face shape: the roundest, widest option.",
      "Eyes: small and round, set wide.",
    ],
    voice: { pitch: "deep", speed: "slow", energy: "calm" },
  },
  {
    id: "panda",
    label: "Panda",
    colours: { fur_primary: "#f3f1ec", fur_secondary: "#f3f1ec", fur_markings: "#1e1c1b", nose: "#1e1c1b", eye_colour: "#1e1c1b" },
    layers: [
      { kind: "eye_mask", slot: "fur_markings", description: "Large black teardrop patch around each eye, tilted down at the outer edge", x: 0.32, y: 0.45, size: 0.24, rotation: -20 },
      { kind: "eye_mask", slot: "fur_markings", description: "Mirror patch for the other eye", x: 0.68, y: 0.45, size: 0.24, rotation: 20 },
      { kind: "nose", slot: "nose", description: "Black oval nose", x: 0.5, y: 0.62, size: 0.11 },
    ],
    tips: [
      "Skin: the palest option. Hair: black round buns as ears.",
      "Eyes: small round eyes so the patches do the work.",
    ],
    voice: { pitch: "mid", speed: "slow", energy: "calm" },
  },
  {
    id: "tiger",
    label: "Tiger",
    colours: { fur_primary: "#e0832e", fur_secondary: "#f6eee2", fur_markings: "#1f1915", nose: "#d47a74", eye_colour: "#c9a227" },
    layers: [
      { kind: "muzzle_patch", slot: "fur_secondary", description: "White muzzle and cheek ruff", x: 0.5, y: 0.7, size: 0.5 },
      { kind: "stripes", slot: "fur_markings", description: "Three or four forehead stripes", x: 0.5, y: 0.2, size: 0.4 },
      { kind: "stripes", slot: "fur_markings", description: "Two curved cheek stripes each side", x: 0.5, y: 0.55, size: 0.9 },
      { kind: "nose", slot: "nose", description: "Pinkish broad nose", x: 0.5, y: 0.6, size: 0.1 },
    ],
    tips: [
      "Ears: small round tufts or ear hat.",
      "Eyes: narrow, tilted up, gold.",
      "Brows: bold, angled down towards the nose.",
    ],
    voice: { pitch: "deep", speed: "mid", energy: "energetic" },
  },
];

export function resolveLayerColour(layer: PaintLayerPlan, colours: Partial<Record<Slot, string>>): string {
  if (layer.slot in FIXED) return FIXED[layer.slot];
  return colours[layer.slot as Slot] ?? "#888888";
}
