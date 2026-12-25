// Tomodachi Face Builder web app: photo -> character spec.

import { ANIMALS, resolveLayerColour, type Slot } from "./animals";
import { applyWhiteBalance, hexToLab, labToHex, rgbToLab, sampleDisc, whiteBalanceFrom, type Lab, type WhiteBalance } from "./colour";
import {
  category, characterSchema, creator, featureCategories, gameSlider, hairTable, mapping, num, palettes, partLabels, personalities,
  type CreatorCategory,
} from "./config";
import { DEFAULT_CROP, cropSquare, removeBackground, type PaintCrop } from "./paintimage";
import { SEG, TURNED, HAT, hatShare, autoSamplePoints, detectFace, easedExposure, unlikelyBeard, faceCropBox, headTurn, eyeWhiteColour, eyeWhiteLightness, lightingBalance, maskColour, pickPatches, segmentPhoto, skinColour, tidyHairColour, hairSample } from "./face";
import { QUICK_PEN, renderItemTab } from "./itemmaker";
import { fitFace } from "./facefit";
import { BALD_AREA, LONG_AREA, closestBack, hairCoherence, hairLook, matchCombo, matchHair, photoHair, type HairCombo, type HairMatch, type HairTexture, type PhotoHair } from "./hairmatch";
import { describe as describeShape, molePlacement, sliderSuggestions, type DescriptorSuggestion, type SliderSuggestion } from "./mapping";
import { colourLabel, deltaELabel, nearest, nearestFromPhoto, nearestHairFromPhoto, pickerValues, resolvePalette, toneChoices, type ColourMatch, type Palette } from "./palette";
import { backSolve, defaults as personalityDefaults, typeFor } from "./personality";
import { LM, computeProportions, imageMeasures, PROPORTION_LABELS, type Point, type Proportions } from "./proportions";
import { QUIZ, quizToSliders, voicePositions, type VoiceChoice } from "./quiz";
import { cleanSpec, emptySpec, guideText, notACharacter, setSchema, validate, type Feature, type Spec } from "./spec";
import { checkForUpdate, updateSlot } from "./update";
import { download, listGallery, loadSpec, removeLocal, saveSpec, type GalleryItem } from "./storage";
import { h, clear, picked } from "./dom";
import { makeItemOnSwitch, renderSwitchTab } from "./switchpanel";

setSchema(characterSchema);

// ---------------------------------------------------------------- state

type Tab = "photo" | "features" | "personality" | "summary" | "item" | "switch";

interface Photo {
  name: string;
  img: HTMLImageElement;
  data: ImageData;
}

const PERSON_SLOTS = ["skin", "hair", "eyebrows", "eyes", "lips", "facial_hair"] as const;
const ANIMAL_SLOTS: Slot[] = ["fur_primary", "fur_secondary", "fur_markings", "nose", "eye_colour"];
const SLOT_LABELS: Record<string, string> = {
  skin: "Skin", hair: "Hair", eyebrows: "Eyebrows", eyes: "Eyes", lips: "Lips", facial_hair: "Facial hair",
  fur_primary: "Fur (main)", fur_secondary: "Fur (secondary)", fur_markings: "Markings", nose: "Nose", eye_colour: "Eye colour",
};
// Which creator categories each sampled colour drives.
const SLOT_TARGETS: Record<string, string[]> = {
  skin: ["skin"], hair: ["hair"], eyebrows: ["eyebrows"], eyes: ["eyes"], lips: ["mouth"], facial_hair: ["facial_hair", "facial_hair_b", "facial_hair_c"],
  fur_primary: ["skin", "hair"], fur_secondary: [], fur_markings: ["eyebrows"], nose: [], eye_colour: ["eyes"],
};

const OPTIONAL_PARTS = ["facial_hair", "facial_hair_b", "facial_hair_c", "glasses"];

const state = {
  paintCrop: { ...DEFAULT_CROP } as PaintCrop,
  tab: "photo" as Tab,
  spec: loadDraft() ?? emptySpec("person"),
  photos: [] as Photo[],
  active: 0,
  slot: "skin" as string,
  radius: 7,
  wb: null as WhiteBalance | null,
  autoWb: null as WhiteBalance | null, // from the eye whites; a white balance picked by hand replaces it
  wbPick: false,
  molePick: false,
  showLandmarks: false,
  landmarks: null as Point[] | null,
  landmarksPhoto: -1,
  props: null as Proportions | null,
  descriptors: [] as DescriptorSuggestion[],
  sliderSugs: [] as SliderSuggestion[],
  photoHair: null as PhotoHair | null,
  hairCombo: null as HairCombo | null,
  hairMatches: [] as HairMatch[],
  hairTexture: "any" as HairTexture,
  busy: "" as string,
  quiz: [] as (number | undefined)[],
  voice: { pitch: "mid", speed: "mid", energy: "mid" } as VoiceChoice,
  gallery: [] as GalleryItem[],
  faceError: "",
  photoTurned: false,
  photoHat: false, // a hat hides the hair (see hatShare)
  noBeard: false, // the photo's "beard" is something else (see unlikelyBeard): suggestions leave facial hair off
};

if (!state.spec.personality) state.spec.personality = { sliders: personalityDefaults(personalities) };

// ---------------------------------------------------------------- helpers

function loadDraft(): Spec | null {
  try {
    const raw = localStorage.getItem("tfb.draft");
    const spec = raw ? (JSON.parse(raw) as Spec) : null;
    return notACharacter(spec) ? null : spec;
  } catch {
    return null;
  }
}

function saveDraft(): void {
  try {
    localStorage.setItem("tfb.draft", JSON.stringify(state.spec));
  } catch {
    /* ignore */
  }
}

let toastTimer = 0;
function toast(msg: string): void {
  document.querySelector(".toast")?.remove();
  const el = h("div", { class: "toast" }, msg);
  document.body.append(el);
  clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => el.remove(), 2600);
}

const mode = () => state.spec.mode ?? "person";
const slots = (): string[] => (mode() === "animal" ? ANIMAL_SLOTS : [...PERSON_SLOTS]);
const label = (id: string) => category(id)?.label ?? id.replace(/_/g, " ");

function paletteFor(slot: string | undefined): Palette | undefined {
  return resolvePalette(palettes, slot);
}

function catPalette(cat: string): Palette | undefined {
  return paletteFor(category(cat)?.colour?.slot ?? cat);
}

/** Compact form for match buttons: P3 = preset 3, 4·7 = grid row 4, col 7 (the title has the full text). */
const shortLabel = (i: number) => (i >= 100 ? `P${i - 99}` : `${Math.floor(i / 10) + 1}·${(i % 10) + 1}`);

const pickerMode = () => palettes.meta?.mode === "picker";

function feature(cat: string): Feature {
  return (state.spec.features[cat] ??= {});
}

function setColour(cat: string, hex: string, match?: ColourMatch, source: Feature["source"] = "auto"): void {
  const f = feature(cat);
  if (f.source === "manual" && source !== "manual" && f.colour?.hex) return;
  f.colour = { hex };
  if (match) {
    f.colour.palette_index = match.index;
    f.colour.delta_e = Math.round(match.deltaE * 10) / 10;
  }
  if (pickerMode() && palettes.meta?.picker) f.colour.picker = pickerValues(hex, palettes.meta.picker);
  f.source = f.source === "manual" ? "manual" : source;
}

function setSample(slot: string, lab: Lab, info: { x?: number; y?: number; source: "auto" | "manual" | "preset" }): void {
  const hex = labToHex(lab);
  state.spec.samples ??= {};
  const prev = state.spec.samples[slot];
  if (info.source === "auto" && prev && prev.source === "manual") return; // don't overwrite your clicks
  state.spec.samples[slot] = {
    hex, lab: lab.map((v) => Math.round(v * 10) / 10) as [number, number, number],
    source: info.source, photo: state.active, x: info.x, y: info.y, radius: state.radius,
  };
  for (const cat of SLOT_TARGETS[slot] ?? []) {
    if (!category(cat) && cat !== "skin") continue;
    const match = slot === "hair" && cat === "hair" ? nearestHairFromPhoto(lab, catPalette(cat)) : nearestFromPhoto(lab, catPalette(cat), 1);
    setColour(cat, hex, match[0], info.source === "manual" ? "manual" : "auto");
  }
  saveDraft();
}

// ---------------------------------------------------------------- photos

async function addFiles(files: FileList | File[]): Promise<void> {
  for (const file of Array.from(files)) {
    if (!file.type.startsWith("image/")) continue;
    const url = URL.createObjectURL(file);
    const img = new Image();
    try {
      await new Promise<void>((resolve, reject) => {
        img.onload = () => resolve();
        img.onerror = () => reject(new Error("unreadable image"));
        img.src = url;
      });
    } catch {
      toast(`Couldn't open ${file.name} (HEIC? export it as JPEG or PNG)`);
      continue;
    }
    const c = document.createElement("canvas");
    c.width = img.naturalWidth;
    c.height = img.naturalHeight;
    const ctx = c.getContext("2d", { willReadFrequently: true })!;
    ctx.drawImage(img, 0, 0);
    state.photos.push({ name: file.name, img, data: ctx.getImageData(0, 0, c.width, c.height) });
  }
  if (state.photos.length) {
    state.active = Math.min(state.active, state.photos.length - 1);
    render();
    if (mode() !== "animal") void runFaceDetection();
  }
}

/** The same photo cut down to a box, so a small face is measured like a portrait's. */
async function cropPhoto(photo: Photo, box: { x: number; y: number; w: number; h: number }): Promise<Photo> {
  const c = document.createElement("canvas");
  c.width = box.w;
  c.height = box.h;
  const ctx = c.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(photo.img, -box.x, -box.y);
  const img = new Image();
  await new Promise<void>((resolve, reject) => {
    img.onload = () => resolve();
    img.onerror = () => reject(new Error("couldn't crop the photo"));
    img.src = c.toDataURL("image/jpeg", 0.95);
  });
  return { name: photo.name, img, data: ctx.getImageData(0, 0, box.w, box.h) };
}

async function runFaceDetection(): Promise<void> {
  let photo = state.photos[state.active];
  if (!photo) return;
  state.busy = "Finding the face…";
  state.faceError = "";
  state.photoTurned = false;
  state.noBeard = false;
  state.photoHat = false;
  render();
  try {
    let lm = await detectFace(photo.img);
    const box = lm && faceCropBox(lm, photo.img.naturalWidth, photo.img.naturalHeight);
    if (box) {
      const cropped = await cropPhoto(photo, box);
      const again = await detectFace(cropped.img);
      if (again) {
        state.photos[state.active] = photo = cropped;
        lm = again;
      }
    }
    state.landmarks = lm;
    state.landmarksPhoto = state.active;
    if (!lm) {
      state.faceError = "No face found. Use a front-facing photo, or click to sample colours by hand.";
    } else {
      state.photoTurned = headTurn(lm, photo.img.naturalWidth / photo.img.naturalHeight) > TURNED;
      state.props = computeProportions(lm, photo.img.naturalWidth / photo.img.naturalHeight);
      const found: { browPoints?: { x: number; y: number }[]; moustachePoints?: { x: number; y: number }[]; chinPoints?: { x: number; y: number }[] } = {};
      Object.assign(state.props, imageMeasures(lm, photo.data.data, photo.data.width, photo.data.height, found));
      state.autoWb = lightingBalance(eyeWhiteColour(lm, photo.data.data, photo.data.width, photo.data.height));
      autoSample(photo, lm, found.browPoints);
      const eased = easedExposure(state.autoWb, state.spec.samples?.skin?.lab?.[0]);
      if (eased) {
        state.autoWb = eased;
        autoSample(photo, lm, found.browPoints);
      }
      await sampleHairFromMask(photo, lm);
      refreshShapeSuggestions(true);
      sampleFacialHair(photo, found);
      applyHairMatch();
      dropUnlikelyBeard();
      applyGlassesColour();
    }
  } catch (err) {
    state.faceError = `Face detection unavailable (${err instanceof Error ? err.message : err}). Click to sample by hand.`;
  }
  state.busy = "";
  render();
}

/** The gains colours are read through: yours if you picked a white balance, otherwise the eye whites' correction. */
const sampleWb = () => state.wb ?? state.autoWb ?? undefined;

function autoSample(photo: Photo, lm: Point[], browPoints?: { x: number; y: number }[]): void {
  const { width, height } = photo.data;
  for (const ap of autoSamplePoints(lm, width, height)) {
    // Brows: the centres of the dark runs imageMeasures found (the landmark outline often sits on skin).
    if (ap.slot === "eyebrows" && browPoints && browPoints.length >= 4) {
      ap.points = browPoints;
      ap.radius = Math.max(1, ap.radius * 0.6);
      ap.pick = "dark"; // sparse brows let skin into some patches
    }
    const labs = ap.points
      .map((p) => ({ p, lab: sampleDisc(photo.data.data, width, height, p.x, p.y, ap.radius, sampleWb()) }))
      .filter((x): x is { p: { x: number; y: number }; lab: Lab } => !!x.lab);
    if (!labs.length) continue;
    if (ap.slot === "skin") {
      const l = lm[LM.leftCheek].x * width, r = lm[LM.rightCheek].x * width;
      const skin = skinColour(labs, (l + r) / 2, Math.abs(r - l) * 0.08, eyeWhiteLightness(lm, photo.data.data, width, height, sampleWb()));
      setSample("skin", skin.lab, { x: Math.round(skin.at.p.x), y: Math.round(skin.at.p.y), source: "auto" });
      continue;
    }
    const chosen = pickPatches(labs, ap.pick);
    let lab: Lab = [0, 1, 2].map((i) => chosen.reduce((a, x) => a + x.lab[i], 0) / chosen.length) as Lab;
    if (ap.slot === "eyebrows") lab = visibleBrow(lab, state.spec.samples?.skin?.lab);
    setSample(ap.slot, lab, { x: Math.round(chosen[0].p.x), y: Math.round(chosen[0].p.y), source: "auto" });
  }
}

/** Sparse or pale brows sample nearly as skin, and a brow in the skin's colour disappears: keep it clearly darker. */
function visibleBrow(brow: Lab, skin?: [number, number, number]): Lab {
  if (!skin || brow[0] <= skin[0] - 15) return brow;
  return [Math.max(0, skin[0] - 25), brow[1] * 0.6, brow[2] * 0.6];
}

/** Hair colour from the segmenter's hair mask, and the hair's outline for matching the game's hair sets. */
async function sampleHairFromMask(photo: Photo, lm: Point[]): Promise<void> {
  state.photoHair = null;
  const seg = await segmentPhoto(photo.img).catch(() => null);
  if (!seg) return;
  const { width, height, data } = photo.data;
  state.photoHair = photoHair(lm, seg.labels, seg.width, seg.height, SEG.hair, width / height, hairTable);
  state.photoHat = hatShare(lm, seg.labels, seg.width, seg.height) >= HAT;
  state.photoHair.turned = state.photoTurned;
  const faceHalfWidth = (Math.abs(lm[LM.rightCheek].x - lm[LM.leftCheek].x) * width) / 2;
  state.photoHair.look = hairLook(hairCoherence(data, width, height, seg.labels, seg.width, seg.height, SEG.hair, faceHalfWidth));
  const hair = maskColour(data, width, height, seg, SEG.hair, sampleWb());
  if (!hair) return;
  setSample("hair", tidyHairColour(hairSample(hair.lab, hair.typical)), { x: hair.x, y: hair.y, source: "auto" });
  const brows = state.spec.samples?.eyebrows;
  if (brows?.source === "auto" && brows.lab) setSample("eyebrows", browsWithHair(brows.lab, hair.lab), { x: brows.x, y: brows.y, source: "auto" });
}

/** Thin brows sample paler than they are, mixed with skin. Under much darker hair, go halfway to the hair. */
function browsWithHair(brow: Lab, hair: Lab): Lab {
  if (hair[0] >= brow[0] - 12) return brow;
  return [(brow[0] + hair[0]) / 2, brow[1] * 0.7, brow[2] * 0.7];
}

/** Facial hair's own colour, from whichever patch the rules found it in: a grey beard under dark hair is common. */
function sampleFacialHair(photo: Photo, found: { moustachePoints?: { x: number; y: number }[]; chinPoints?: { x: number; y: number }[] }): void {
  const on = (feature: string) => (state.descriptors.find((d) => d.feature === feature)?.option ?? 0) > 0;
  const points = on("facial_hair_b") ? found.moustachePoints : on("facial_hair_c") ? found.chinPoints : undefined;
  if (!points?.length) {
    for (const part of OPTIONAL_PARTS.filter((x) => x.startsWith("facial_hair"))) delete feature(part).colour;
    return;
  }
  const { width, height, data } = photo.data;
  const labs = points.map((p) => sampleDisc(data, width, height, p.x, p.y, 1, sampleWb())).filter((x): x is Lab => !!x);
  if (!labs.length) return;
  // Hair is less colourful than the skin showing through it, so the least colourful third is the hair.
  const hairy = [...labs].sort((a, b) => Math.hypot(a[1], a[2]) - Math.hypot(b[1], b[2])).slice(0, Math.max(1, Math.ceil(labs.length / 3)));
  const sorted = hairy.sort((a, b) => a[0] - b[0]);
  // Facial hair paler than the skin is grey or white with some skin showing through it, so it loses its colour.
  const beard = sorted[Math.floor(sorted.length / 2)];
  const skinL = state.spec.samples?.skin?.lab?.[0];
  const pale = skinL !== undefined && beard[0] > skinL + 5;
  // Dark facial hair on dark skin vanishes unless it's clearly darker than the Mii's skin, which isn't the photo's.
  const shown = feature("skin").colour?.hex ? hexToLab(feature("skin").colour!.hex!)[0] : undefined;
  // Under grey or white hair, a moustache's colour is skin showing through it, not the hair's.
  const head = state.spec.samples?.hair?.lab;
  const greyHead = !!head && head[0] >= 40 && Math.hypot(head[1], head[2]) < 10;
  const tidied = greyHead ? ([beard[0], beard[1] * 0.3, beard[2] * 0.3] as Lab) : tidyHairColour(beard);
  const dark: Lab = shown !== undefined && tidied[0] > shown - 15 ? [Math.max(0, shown - 20), tidied[1] * 0.6, tidied[2] * 0.6] : tidied;
  setSample("facial_hair", pale ? [beard[0], beard[1] * 0.3, beard[2] * 0.3] : dark, { x: Math.round(points[0].x), y: Math.round(points[0].y), source: "auto" });
  // Only the parts actually there get the colour: the console can't colour a part that's set to none.
  for (const part of OPTIONAL_PARTS.filter((x) => x.startsWith("facial_hair"))) if (!feature(part).option) delete feature(part).colour;
}

/** No facial hair when what was read as a beard is something in front of the mouth (see unlikelyBeard). */
function dropUnlikelyBeard(): void {
  const s = state.spec.samples;
  const hasHair = ["hair", "hair_fringe", "hair_back"].some((p) => (state.spec.features[p]?.option ?? 0) > 0);
  state.noBeard = unlikelyBeard(s?.facial_hair?.lab, s?.skin?.lab, s?.eyebrows?.lab, s?.hair?.lab, hasHair);
  if (!state.noBeard) return;
  for (const part of OPTIONAL_PARTS.filter((x) => x.startsWith("facial_hair"))) {
    const f = feature(part);
    if (f.source === "manual") continue;
    delete f.option;
    delete f.colour;
    delete f.source;
  }
  saveDraft();
}

/** A found frame's colour. A photo's frame is too thin to sample well, so it's black or dark grey by thickness. */
function applyGlassesColour(): void {
  const d = state.descriptors.find((x) => x.feature === "glasses");
  const f = feature("glasses");
  if (!d?.option || f.source === "manual") return;
  const hex = d.label === "thick frame" ? "#000000" : "#404040";
  setColour("glasses", hex, nearest(hexToLab(hex), catPalette("glasses"), 1)[0], "auto");
  saveDraft();
}

/** Sets the closest hair from the photo's outline, unless you've chosen hair by hand. */
function applyHairMatch(): void {
  if (!state.photoHair) return;
  state.hairMatches = matchHair(state.photoHair, hairTable, state.hairTexture);
  const best = state.hairMatches[0];
  state.hairCombo = best ? matchCombo(state.photoHair, hairTable, best.score, state.hairTexture) : null;
  const f = feature("hair");
  if (!best || f.source === "manual") return;
  if (state.hairCombo) chooseCombo(state.hairCombo, "auto");
  else chooseSet(best.option, "auto");
  saveDraft();
}

/** Hair as one set: the separate fringe and back go, because the last one chosen wins in the game. */
function chooseSet(option: number, source: Feature["source"]): void {
  const f = feature("hair");
  f.option = option;
  f.source = source;
  if (option === 0) delete f.colour; // a bald head has no hair colour to set
  for (const part of ["hair_fringe", "hair_back"]) delete state.spec.features[part];
}

/** Hair as a fringe and a back. The hair's colour stays on the hair feature, which then has no set. */
function chooseCombo(combo: HairCombo, source: Feature["source"]): void {
  const f = feature("hair");
  delete f.option;
  f.source = source;
  Object.assign(feature("hair_fringe"), { option: combo.fringe, source });
  Object.assign(feature("hair_back"), { option: combo.back, source });
}

function exaggerationMap(): Record<string, number> {
  if (mode() !== "caricature") return {};
  const amt = (state.spec.exaggeration ?? 50) / 100;
  return Object.fromEntries((state.spec.signature_features ?? []).map((f) => [f, amt]));
}

function refreshShapeSuggestions(apply: boolean): void {
  if (!state.props) return;
  state.descriptors = describeShape(state.props, mapping);
  const game: Record<string, ReturnType<typeof gameSlider>> = {};
  for (const key of Object.keys(mapping.sliders ?? {})) {
    const [f, s] = key.split(".");
    game[key] = gameSlider(f, s);
  }
  state.sliderSugs = sliderSuggestions(state.props, mapping, game, exaggerationMap());
  if (!apply) return;
  for (const d of state.descriptors) {
    const f = feature(d.feature);
    if (f.source === "manual") continue;
    // A new Mii starts with none of these, and setting "none" takes the console half a minute each.
    if ((d.option === 0 || (state.noBeard && d.feature.startsWith("facial_hair"))) && OPTIONAL_PARTS.includes(d.feature)) {
      delete f.option;
      delete f.colour;
      delete f.source;
      continue;
    }
    if (d.option !== null) f.option = d.option;
    f.source ??= "auto";
  }
  for (const s of state.sliderSugs) {
    const f = feature(s.feature);
    if (f.source === "manual" && f.sliders?.[s.slider] !== undefined) continue;
    f.sliders = { ...(f.sliders ?? {}), [s.slider]: s.value };
    f.source ??= "auto";
  }
  saveDraft();
}

// ---------------------------------------------------------------- canvas

let canvasEl: HTMLCanvasElement | null = null;

function drawCanvas(): void {
  const photo = state.photos[state.active];
  if (!canvasEl || !photo) return;
  const c = canvasEl;
  const maxW = 900;
  const scale = Math.min(1, maxW / photo.data.width);
  c.width = Math.round(photo.data.width * scale);
  c.height = Math.round(photo.data.height * scale);
  const ctx = c.getContext("2d")!;
  if (state.wb) {
    const tmp = document.createElement("canvas");
    tmp.width = photo.data.width;
    tmp.height = photo.data.height;
    const id = new ImageData(new Uint8ClampedArray(photo.data.data), photo.data.width, photo.data.height);
    const d = id.data;
    for (let i = 0; i < d.length; i += 4) {
      const [r, g, b] = applyWhiteBalance([d[i], d[i + 1], d[i + 2]], state.wb);
      d[i] = r; d[i + 1] = g; d[i + 2] = b;
    }
    tmp.getContext("2d")!.putImageData(id, 0, 0);
    ctx.drawImage(tmp, 0, 0, c.width, c.height);
  } else {
    ctx.drawImage(photo.img, 0, 0, c.width, c.height);
  }
  if (state.showLandmarks && state.landmarks && state.landmarksPhoto === state.active) {
    ctx.fillStyle = "rgba(120,200,255,.8)";
    for (const p of state.landmarks) ctx.fillRect(p.x * c.width - 1, p.y * c.height - 1, 2, 2);
  }
  for (const [slot, s] of Object.entries(state.spec.samples ?? {})) {
    if (s.photo !== state.active || s.x === undefined || s.y === undefined) continue;
    const x = s.x * scale, y = s.y * scale, r = Math.max(4, (s.radius ?? state.radius) * scale);
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#fff";
    ctx.beginPath(); ctx.arc(x, y, r + 1, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = slot === state.slot ? "#2f6fdf" : "#000";
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
    ctx.font = "12px -apple-system, sans-serif";
    ctx.fillStyle = "#fff";
    ctx.fillText(SLOT_LABELS[slot] ?? slot, x + r + 4, y + 4);
  }
}

function canvasClick(ev: MouseEvent): void {
  const photo = state.photos[state.active];
  if (!canvasEl || !photo) return;
  const rect = canvasEl.getBoundingClientRect();
  const x = ((ev.clientX - rect.left) / rect.width) * photo.data.width;
  const y = ((ev.clientY - rect.top) / rect.height) * photo.data.height;
  if (state.molePick) {
    state.molePick = false;
    if (state.landmarks && state.landmarksPhoto === state.active && mapping.mole) {
      const pos = molePlacement(state.landmarks, photo.data.width, photo.data.height, { x, y }, mapping.mole, {
        horizontal: gameSlider("mole", "horizontal")?.range, vertical: gameSlider("mole", "vertical")?.range,
      });
      const f = feature("mole");
      f.option = 1;
      f.sliders = { ...(f.sliders ?? {}), ...pos };
      f.source = "manual";
      saveDraft();
      toast(`Mole placed: horizontal ${pos.horizontal}, vertical ${pos.vertical}.`);
    }
    render();
    return;
  }
  if (state.wbPick) {
    const lab = sampleDisc(photo.data.data, photo.data.width, photo.data.height, x, y, Math.max(3, state.radius));
    if (lab) {
      const rgb = hexToRgbSafe(labToHex(lab));
      state.wb = whiteBalanceFrom(rgb);
      state.wbPick = false;
      toast("White balance set. Re-sample colours to use it.");
      if (state.landmarks && state.landmarksPhoto === state.active) autoSample(photo, state.landmarks);
    }
    render();
    return;
  }
  const lab = sampleDisc(photo.data.data, photo.data.width, photo.data.height, x, y, state.radius, sampleWb());
  if (!lab) return;
  setSample(state.slot, lab, { x: Math.round(x), y: Math.round(y), source: "manual" });
  // Move on to the next empty slot to keep clicking quick.
  const next = slots().find((s) => !state.spec.samples?.[s]);
  if (next) state.slot = next;
  render();
}

function hexToRgbSafe(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

// ---------------------------------------------------------------- header

function renderHeader(): HTMLElement {
  const tabs: [Tab, string][] = [["photo", "Photo & colours"], ["features", "Features"], ["personality", "Personality & voice"], ["summary", "Summary & save"], ["item", "Make an item"], ["switch", "On the Switch"]];
  return h("header", { class: "top" },
    h("div", { class: "inner" },
      h("h1", {}, "Face Builder"),
      h("nav", { class: "tabs" }, ...tabs.map(([id, text]) =>
        h("button", { class: state.tab === id ? "on" : "", onclick: () => { state.tab = id; render(); } }, text))),
      updateSlot(),
      h("div", { class: "seg" }, ...(["person", "caricature", "animal"] as const).map((m) =>
        h("button", { class: mode() === m ? "on" : "", onclick: () => setMode(m) }, m === "caricature" ? "Celebrity" : m[0].toUpperCase() + m.slice(1)))),
    ));
}

function setMode(m: "person" | "caricature" | "animal"): void {
  state.spec.mode = m;
  state.spec.subject_type = m === "animal" ? "animal" : "person";
  state.slot = slots()[0];
  if (m === "animal") {
    // Face landmarks are human-only; drop their suggestions.
    state.props = null;
    state.descriptors = [];
    state.photoHair = null;
    state.hairMatches = [];
    state.sliderSugs = [];
    state.landmarks = null;
  }
  if (m !== "caricature") {
    delete state.spec.signature_features;
    delete state.spec.exaggeration;
  } else state.spec.exaggeration ??= 50;
  saveDraft();
  render();
}

function detailsCard(): HTMLElement {
  const s = state.spec;
  const field = (lbl: string, el: HTMLElement) => h("label", { class: "stack small" }, h("div", { class: "muted" }, lbl), el);
  return h("div", { class: "card row" },
    field("Name", h("input", { type: "text", value: s.name, maxlength: 40, placeholder: "Required", onchange: (e: Event) => { s.name = (e.target as HTMLInputElement).value.trim(); saveDraft(); render(); } })),
    field("Nickname", h("input", { type: "text", value: s.nickname ?? "", maxlength: 40, onchange: (e: Event) => { s.nickname = (e.target as HTMLInputElement).value.trim(); saveDraft(); } })),
    field("Gender (in the game)", h("select", { onchange: (e: Event) => setGender((e.target as HTMLSelectElement).value) },
      ...([["", "Not set"], ["male", "Male"], ["female", "Female"], ["non-binary", "Non-binary"]] as const).map(([v, t]) =>
        h("option", { value: v, selected: (s.profile?.gender ?? "") === v }, t)))),
    field("Birthday (day / month)", h("div", { class: "row" },
      h("input", { type: "number", min: 1, max: 31, value: s.birthday?.day ?? "", onchange: (e: Event) => setBirthday("day", e) }),
      h("input", { type: "number", min: 1, max: 12, value: s.birthday?.month ?? "", onchange: (e: Event) => setBirthday("month", e) }))),
  );
}

/** Setting the game's gender also lets tfb run fill in the screens after the face (it asks before Add Mii). */
function setGender(v: string): void {
  const s = state.spec;
  if (v === "male" || v === "female" || v === "non-binary") {
    s.profile = { ...(s.profile ?? {}), gender: v };
    s.gender = v;
  } else {
    if (s.profile) delete s.profile.gender;
    if (s.profile && !Object.keys(s.profile).length) delete s.profile;
    delete s.gender;
  }
  saveDraft();
}

function setBirthday(part: "day" | "month", e: Event): void {
  const v = parseInt((e.target as HTMLInputElement).value, 10);
  const b = state.spec.birthday ?? { day: 1, month: 1 };
  if (Number.isFinite(v)) b[part] = v;
  state.spec.birthday = b;
  saveDraft();
}

// ---------------------------------------------------------------- photo tab

function renderPhotoTab(): HTMLElement {
  const photo = state.photos[state.active];
  const drop = h("div", { class: "drop" },
    h("div", {}, h("strong", {}, "Drop photos here"), " or ",
      h("label", { style: "color:var(--accent);cursor:pointer" }, "choose files",
        h("input", { type: "file", accept: "image/*", multiple: true, hidden: true, onchange: (e: Event) => addFiles((e.target as HTMLInputElement).files ?? []) }))),
    h("ul", { class: "tips", style: "text-align:left" },
      h("li", {}, "Front-facing, eyes level with the camera (a side view as a second photo helps)"),
      h("li", {}, "Even daylight, no strong shadows or coloured lights"),
      h("li", {}, "Neutral expression, hair visible, no filters or beauty mode"),
      mode() === "animal" ? h("li", {}, "Animals: a clear shot of the face and the main fur colours") : null));
  for (const evName of ["dragenter", "dragover"]) drop.addEventListener(evName, (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); void addFiles((e as DragEvent).dataTransfer?.files ?? []); });

  canvasEl = h("canvas", { onclick: canvasClick }) as HTMLCanvasElement;
  const left = h("div", { class: "stack" },
    detailsCard(),
    photo
      ? h("div", { class: "card stack" },
          h("div", { class: "photo-wrap" }, canvasEl),
          h("div", { class: "row small" },
            h("span", { class: "muted" }, state.molePick ? "Click the centre of the mole…" : state.wbPick ? "Click something that should be white or grey…" : `Click to sample ${SLOT_LABELS[state.slot] ?? state.slot}.`),
            h("div", { class: "grow" }),
            h("label", { class: "row" }, "Radius", h("input", { type: "range", min: 1, max: 30, value: state.radius, style: "width:110px", oninput: (e: Event) => { state.radius = +(e.target as HTMLInputElement).value; (e.target as HTMLElement).nextElementSibling!.textContent = `${state.radius}px`; } }), h("span", {}, `${state.radius}px`)),
            h("button", { class: "small", onclick: () => { state.wbPick = !state.wbPick; state.molePick = false; render(); } }, state.wbPick ? "Cancel" : "White balance"),
            mode() !== "animal" && state.landmarks && state.landmarksPhoto === state.active
              ? h("button", { class: "small", onclick: () => { state.molePick = !state.molePick; state.wbPick = false; render(); } }, state.molePick ? "Cancel" : "Place mole")
              : null,
            state.wb ? h("button", { class: "small", onclick: () => { state.wb = null; render(); } }, "Reset WB") : null,
            mode() !== "animal" ? h("button", { class: "small", onclick: () => void runFaceDetection() }, "Detect face") : null,
            mode() !== "animal" && state.landmarks ? h("label", { class: "check" }, h("input", { type: "checkbox", checked: state.showLandmarks, onchange: (e: Event) => { state.showLandmarks = (e.target as HTMLInputElement).checked; drawCanvas(); } }), "Landmarks") : null),
          state.busy ? h("div", { class: "muted small" }, state.busy) : null,
          state.faceError ? h("div", { class: "warnbox" }, state.faceError) : null,
          state.photoTurned ? h("div", { class: "warnbox" }, "The head is turned in this photo. A straight-on one will give closer hair and face shape.") : null,
          state.photoHat ? h("div", { class: "warnbox" }, "A hat hides the hair in this photo, so the hairstyle is a guess. Pick one by hand on Features, or use a photo without the hat.") : null,
          state.photos.length > 1 ? h("div", { class: "thumbs" }, ...state.photos.map((p, i) =>
            h("img", { src: p.img.src, class: i === state.active ? "on" : "", title: p.name, onclick: () => { state.active = i; render(); } }))) : null,
          drop)
      : drop);

  const right = h("div", { class: "stack sticky" },
    mode() === "animal" ? animalPresetCard() : null,
    h("div", { class: "card" },
      h("h2", {}, "Colour samples"),
      h("div", { class: "slots" }, ...slots().map(slotRow)),
      mode() === "animal" ? null : skinTones(),
      paletteNote()),
    state.props ? proportionsCard() : null);
  const grid = h("div", { class: "grid2" }, left, right);
  queueMicrotask(drawCanvas);
  return grid;
}

/** One tap to set the skin tone: a photo's colours can't always tell a flash-lit dark face from a pale one. */
function skinTones(): HTMLElement {
  const chosen = state.spec.features.skin?.colour?.palette_index;
  return h("div", { class: "tones-card" },
    h("div", { class: "small" }, "Skin tone. ", h("span", { class: "muted" }, "If it looks wrong, tap the closest.")),
    h("div", { class: "tones", role: "group", "aria-label": "Skin tone" }, ...toneChoices(catPalette("skin")).map((m) =>
      h("button", {
        class: `tone ${chosen === m.index ? "on" : ""}`,
        style: `background:${m.hex}`,
        title: colourLabel(m.index),
        "aria-label": `Skin tone, ${colourLabel(m.index)}`,
        "aria-pressed": chosen === m.index ? "true" : "false",
        onclick: () => { setColour("skin", m.hex, m, "manual"); saveDraft(); render(); },
      }))));
}

function paletteNote(): HTMLElement | null {
  const placeholder = Object.values(palettes.palettes ?? {}).some((p) => p.placeholder);
  return placeholder
    ? h("p", { class: "small muted", style: "margin:10px 0 0" }, "Swatch matches use placeholder colours until ", h("code", {}, "tfb calibrate"), " samples the game's real palette. Your sampled colour (left swatch) is exact.")
    : null;
}

function slotRow(slot: string): HTMLElement {
  const s = state.spec.samples?.[slot];
  const targetCat = (SLOT_TARGETS[slot] ?? [])[0];
  const pal = targetCat ? catPalette(targetCat) : paletteFor(slot === "nose" || slot === "fur_secondary" ? "face_paint" : slot);
  const matches = s ? nearestFromPhoto(hexToLab(s.hex), pal, 3) : [];
  const chosen = targetCat ? state.spec.features[targetCat]?.colour?.palette_index : undefined;
  return h("div", { class: `slot ${state.slot === slot ? "on" : ""}`, onclick: () => { state.slot = slot; state.wbPick = false; render(); } },
    h("span", { class: `sw ${s ? "" : "empty"}`, style: s ? `background:${s.hex}` : "" }),
    h("div", {},
      h("div", {}, SLOT_LABELS[slot] ?? slot, " ", s ? h("span", { class: `badge ${s.source === "auto" ? "auto" : ""}` }, s.source ?? "") : h("span", { class: "muted small" }, "not sampled")),
      s ? h("div", { class: "small muted" }, s.hex, targetCat ? ` → ${label(targetCat)}` : "") : null),
    h("div", { class: "matches" }, ...matches.map((m) =>
      h("button", {
        class: `match ${chosen === m.index ? "on" : ""}`,
        title: `${colourLabel(m.index)}: ΔE ${m.deltaE.toFixed(1)} (${deltaELabel(m.deltaE)})`,
        onclick: (e: Event) => {
          e.stopPropagation();
          if (s) for (const cat of SLOT_TARGETS[slot] ?? []) setColour(cat, s.hex, m, "manual");
          saveDraft(); render();
        },
      }, h("span", { class: "sw", style: `background:${m.hex}` }), shortLabel(m.index), h("span", {}, `ΔE ${m.deltaE.toFixed(1)}`)))));
}

function proportionsCard(): HTMLElement {
  const p = state.props!;
  return h("details", { class: "card" },
    h("summary", {}, h("strong", {}, "Measured proportions")),
    h("table", { class: "small", style: "width:100%;margin-top:8px" },
      ...Object.entries(PROPORTION_LABELS).map(([k, lbl]) =>
        h("tr", {}, h("td", { class: "muted" }, lbl), h("td", { style: "text-align:right" }, (p[k as keyof Proportions]).toFixed(k.includes("Angle") || k.includes("Tilt") ? 1 : 3))))));
}

function animalPresetCard(): HTMLElement {
  const preset = ANIMALS.find((a) => a.id === state.spec.animal_preset);
  return h("div", { class: "card stack" },
    h("h2", {}, "Animal preset"),
    h("div", { class: "row" }, ...ANIMALS.map((a) =>
      h("button", { class: preset?.id === a.id ? "primary" : "", onclick: () => applyAnimal(a.id) }, a.label))),
    preset ? h("ul", { class: "tips" }, ...preset.tips.map((t) => h("li", {}, t))) : h("p", { class: "muted small" }, "Pick the closest animal for starting colours and a face-paint plan. Then sample the real fur colours from the photo."),
  );
}

function applyAnimal(id: string): void {
  const a = ANIMALS.find((x) => x.id === id);
  if (!a) return;
  state.spec.animal_preset = id;
  for (const [slot, hex] of Object.entries(a.colours)) {
    if (state.spec.samples?.[slot]?.source === "manual") continue;
    setSample(slot, hexToLab(hex), { source: "preset" });
  }
  rebuildFacePaint();
  state.voice = { ...a.voice };
  applyVoice();
  saveDraft();
  render();
}

function sampleHex(slot: string): string | undefined {
  return state.spec.samples?.[slot]?.hex;
}

function rebuildFacePaint(): void {
  const a = ANIMALS.find((x) => x.id === state.spec.animal_preset);
  if (!a) return;
  const colours: Partial<Record<Slot, string>> = {};
  for (const s of ANIMAL_SLOTS) colours[s] = sampleHex(s) ?? a.colours[s];
  const pal = paletteFor("face_paint");
  state.spec.face_paint = {
    enabled: true,
    layers: a.layers.map((l) => {
      const hex = resolveLayerColour(l, colours);
      const m = nearest(hexToLab(hex), pal, 1)[0];
      return {
        kind: l.kind, tool: l.kind === "whiskers" || l.kind === "stripes" ? "pen" : "fill/shape",
        colour: { hex, ...(m ? { palette_index: m.index, delta_e: Math.round(m.deltaE * 10) / 10 } : {}) },
        description: l.description, x: l.x, y: l.y, size: l.size, ...(l.rotation !== undefined ? { rotation: l.rotation } : {}),
      };
    }),
  };
}

// ---------------------------------------------------------------- features tab

const GROUPS: [string, string][] = [["face", "Face"], ["hair", "Hair"], ["features", "Features"], ["extras", "Extras"], ["body", "Body"]];

function renderFeaturesTab(): HTMLElement {
  const photo = state.photos[state.active];
  const cats = featureCategories();
  const body = category("body");
  const left = h("div", { class: "stack sticky" },
    photo ? h("img", { src: photo.img.src, style: "width:100%;border-radius:10px;display:block" }) : h("div", { class: "card muted" }, "Add a photo on the first tab to compare side by side."),
    mode() === "caricature" ? caricatureCard() : null,
    mode() === "animal" ? facePaintCard() : null,
    paintPictureCard());
  const groups = GROUPS.map(([g, title]) => {
    const list = [...cats.filter((c) => (c.group ?? "features") === g), ...(g === "body" && body ? [body] : [])];
    if (!list.length) return null;
    return h("section", {}, h("h2", { class: "group-title" }, title), ...list.map(featureCard));
  });
  const ungrouped = cats.filter((c) => !GROUPS.some(([g]) => g === (c.group ?? "features")));
  return h("div", { class: "grid2", style: "grid-template-columns:minmax(260px,.8fr) minmax(0,1.4fr)" },
    left,
    h("div", {},
      creator.categories.length ? null : h("div", { class: "warnbox" }, "config/creator_options.yaml has no categories yet."),
      ...groups,
      ungrouped.length ? h("section", {}, h("h2", { class: "group-title" }, "Other"), ...ungrouped.map(featureCard)) : null));
}

function featureCard(c: CreatorCategory): HTMLElement {
  const isBody = c.id === "body";
  const f: Feature = isBody ? { sliders: { ...(state.spec.body ?? {}) } as Record<string, number> } : state.spec.features[c.id] ?? {};
  const count = num(c.option_count);
  const desc = state.descriptors.find((d) => d.feature === c.id);
  const pal = c.colour ? catPalette(c.id) : undefined;
  const colourMatches = f.colour?.hex ? (f.source === "manual" ? nearest : nearestFromPhoto)(hexToLab(f.colour.hex), pal, 3) : [];

  const optionInput = !isBody && c.id !== "face_paint" && c.option_count !== 0
    ? h("div", { class: "row" },
        h("span", { class: "muted small" }, "Option"),
        c.option_labels?.length
          ? h("select", { onchange: (e: Event) => setOption(c.id, (e.target as HTMLSelectElement).value) },
              h("option", { value: "" }, "Not chosen"),
              ...c.option_labels.map((l, i) => h("option", { value: i + 1, selected: f.option === i }, `${i + 1}. ${l}`)))
          : h("input", { type: "number", min: 1, max: count ?? 999, value: f.option !== undefined ? f.option + 1 : "", placeholder: "#", onchange: (e: Event) => setOption(c.id, (e.target as HTMLInputElement).value) }),
        h("span", { class: "muted small" }, count ? `of ${count}` : "count not calibrated"),
        f.option !== undefined ? h("button", { class: "small", onclick: () => { delete feature(c.id).option; saveDraft(); render(); } }, "Clear") : null)
    : null;

  const sliders = (c.sliders ?? []).map((s) => {
    const lo = num(s.min), hi = num(s.max);
    const val = isBody ? (state.spec.body as Record<string, number> | undefined)?.[s.id] : f.sliders?.[s.id];
    const sug = state.sliderSugs.find((x) => x.feature === c.id && x.slider === s.id);
    const set = (v: string) => {
      const n = parseInt(v, 10);
      if (isBody) {
        state.spec.body ??= {};
        if (Number.isFinite(n)) (state.spec.body as Record<string, number>)[s.id] = n;
        else delete (state.spec.body as Record<string, number>)[s.id];
      } else {
        const ff = feature(c.id);
        ff.sliders ??= {};
        if (Number.isFinite(n)) ff.sliders[s.id] = n;
        else delete ff.sliders[s.id];
        ff.source = "manual";
      }
      saveDraft();
    };
    const input = lo !== undefined && hi !== undefined
      ? h("input", { type: "range", min: lo, max: hi, value: val ?? num(s.default) ?? Math.round((lo + hi) / 2), oninput: (e: Event) => { const v = (e.target as HTMLInputElement).value; (e.target as HTMLElement).parentElement!.lastElementChild!.textContent = v; set(v); } })
      : h("input", { type: "number", value: val ?? "", placeholder: "presses", onchange: (e: Event) => set((e.target as HTMLInputElement).value) });
    return h("div", { class: "slider-row" },
      h("span", { class: "small" }, s.label ?? s.id, sug ? h("span", { class: "muted", title: `From ${PROPORTION_LABELS[sug.source]}` }, ` (suggest ${sug.value}${sug.placeholderRange ? "*" : ""})`) : null),
      input,
      h("span", { class: "small muted", style: "text-align:right" }, val !== undefined ? String(val) : "not set"));
  });

  const hairOptions = c.id === "hair" && state.hairMatches.length ? h("div", { class: "suggest" },
    h("div", {}, "Closest to the hair in the photo, by outline:"),
    h("div", { class: "row", style: "flex-wrap:wrap;margin-top:4px" },
      state.hairCombo ? h("button", { class: `small ${f.option === undefined ? "on" : ""}`, onclick: () => { chooseCombo(state.hairCombo!, "manual"); saveDraft(); render(); } },
        `Fringe ${state.hairCombo.fringe + 1} + back ${state.hairCombo.back + 1}: ${partLabels.hair_fringe?.[state.hairCombo.fringe]?.label ?? ""}`) : null,
      ...state.hairMatches.map((m) =>
      h("button", { class: `small ${f.option === m.option ? "on" : ""}`, title: partLabels.hair?.[m.option]?.label ?? "", onclick: () => { chooseSet(m.option, "manual"); saveDraft(); render(); } },
        `${m.option + 1}. ${partLabels.hair?.[m.option]?.label ?? "option"}`))),
    h("div", { class: "row small", style: "margin-top:4px" }, "This person's hair is ",
      h("select", { onchange: (e: Event) => { state.hairTexture = (e.target as HTMLSelectElement).value as HairTexture; delete feature("hair").source; applyHairMatch(); render(); } },
        ...([["any", "either"], ["straight", "straight or wavy"], ["curly", "curly"]] as const).map(([v, l]) => h("option", { value: v, selected: state.hairTexture === v }, l))))) : null;

  const suggestions = [
    hairOptions,
    desc ? h("div", { class: "suggest" }, "Suggested from the photo: ", h("strong", {}, desc.label), desc.option !== null ? ` (option ${desc.option + 1})` : h("span", { class: "muted" }, ": pick the closest option by eye")) : null,
  ];

  return h("div", { class: "feature" },
    h("div", { class: "row" },
      h("h3", {}, c.label ?? c.id),
      c.confidence && c.confidence !== "high" ? h("span", { class: "badge warn", title: "How sure the research is that this category exists as described" }, `${c.confidence} confidence`) : null,
      f.source ? h("span", { class: `badge ${f.source === "auto" ? "auto" : ""}` }, f.source) : null,
      h("div", { class: "grow" }),
      !isBody ? h("label", { class: "check small muted" }, h("input", { type: "checkbox", checked: !!f.skip, onchange: (e: Event) => { feature(c.id).skip = (e.target as HTMLInputElement).checked; saveDraft(); } }), "Skip in automation") : null),
    c.notes ? h("details", { class: "small muted" }, h("summary", {}, "Research notes"), c.notes) : null,
    optionInput,
    ...suggestions,
    c.colour ? h("div", { class: "row", style: "margin-top:8px" },
      h("span", { class: "muted small" }, "Colour"),
      h("span", { class: `sw ${f.colour?.hex ? "" : "empty"}`, style: f.colour?.hex ? `background:${f.colour.hex}` : "" }),
      h("input", { type: "color", value: f.colour?.hex ?? "#888888", onchange: (e: Event) => { const hex = (e.target as HTMLInputElement).value; setColour(c.id, hex, nearest(hexToLab(hex), pal, 1)[0], "manual"); saveDraft(); render(); } }),
      ...colourMatches.map((m) => h("button", { class: `match ${f.colour?.palette_index === m.index ? "on" : ""}`, title: colourLabel(m.index), onclick: () => { setColour(c.id, f.colour!.hex!, m, "manual"); saveDraft(); render(); } },
        h("span", { class: "sw", style: `background:${m.hex}` }), `${shortLabel(m.index)} ΔE ${m.deltaE.toFixed(1)}`)),
      f.colour?.picker ? h("span", { class: "small muted" }, Object.entries(f.colour.picker).map(([k, v]) => `${k} ${v}`).join(", ")) : null) : null,
    ...sliders,
    sliders.some(() => true) && state.sliderSugs.some((x) => x.feature === c.id && x.placeholderRange) ? h("div", { class: "small muted" }, "* slider range not calibrated yet; value is on a placeholder scale") : null,
    !isBody ? h("input", { type: "text", placeholder: "Note for hand fixes (optional)", value: f.note ?? "", style: "width:100%;margin-top:8px", onchange: (e: Event) => { const v = (e.target as HTMLInputElement).value.trim(); if (v) feature(c.id).note = v; else delete feature(c.id).note; saveDraft(); } }) : null,
  );
}

function setOption(cat: string, value: string, source: Feature["source"] = "manual"): void {
  const n = parseInt(value, 10);
  const f = feature(cat);
  if (Number.isFinite(n) && n >= 1) f.option = n - 1;
  else delete f.option;
  f.source = source;
  saveDraft();
  render();
}

function caricatureCard(): HTMLElement {
  const sig = state.spec.signature_features ?? [];
  const candidates = [...new Set(Object.keys(mapping.sliders ?? {}).map((k) => k.split(".")[0]))];
  return h("div", { class: "card stack" },
    h("h2", {}, "Signature features"),
    h("p", { class: "small muted", style: "margin:0" }, "Pick the 2–3 most recognisable traits. Their sliders are pushed further from average."),
    h("div", { class: "row" }, ...candidates.map((f) =>
      h("button", { class: sig.includes(f) ? "primary small" : "small", disabled: !sig.includes(f) && sig.length >= 3, onclick: () => toggleSignature(f) }, label(f)))),
    h("label", { class: "stack small" }, h("span", {}, `Exaggeration: ${state.spec.exaggeration ?? 50}%`),
      h("input", { type: "range", min: 0, max: 100, value: state.spec.exaggeration ?? 50, onchange: (e: Event) => { state.spec.exaggeration = +(e.target as HTMLInputElement).value; refreshShapeSuggestions(true); render(); } })),
    !state.props ? h("div", { class: "small muted" }, "Needs a detected face (Photo tab).") : null);
}

function toggleSignature(f: string): void {
  const sig = new Set(state.spec.signature_features ?? []);
  if (sig.has(f)) sig.delete(f);
  else if (sig.size < 3) sig.add(f);
  state.spec.signature_features = [...sig];
  for (const k of Object.keys(feature(f).sliders ?? {})) if (feature(f).source === "manual") delete feature(f).sliders![k];
  refreshShapeSuggestions(true);
  render();
}

function facePaintCard(): HTMLElement {
  const fp = state.spec.face_paint ?? { enabled: false, layers: [] };
  const layers = fp.layers ?? [];
  const preview = paintPreview();
  return h("div", { class: "card stack" },
    h("h2", {}, "Face paint plan"),
    h("p", { class: "small muted", style: "margin:0" }, "Painted by hand at the end of a run (the canvas is far easier by touch). Positions are fractions of the face."),
    h("div", { class: "stack" }, h("div", { style: "display:flex;justify-content:center" }, preview),
      h("div", {}, ...layers.map((l, i) =>
        h("div", { class: "layer" },
          h("span", { class: "sw", style: `background:${l.colour?.hex ?? "#888"}` }),
          h("div", { class: "small" }, h("strong", {}, l.kind.replace(/_/g, " ")), l.colour?.palette_index !== undefined ? h("span", { class: "muted" }, ` ${colourLabel(l.colour.palette_index)}`) : null, h("div", { class: "muted" }, l.description ?? "")),
          h("button", { class: "small", onclick: () => { layers.splice(i, 1); saveDraft(); render(); } }, "Remove"))))),
    h("div", { class: "row" },
      h("button", { class: "small", disabled: !state.spec.animal_preset, onclick: () => { rebuildFacePaint(); saveDraft(); render(); } }, "Rebuild from preset + samples"),
      h("button", { class: "small", onclick: () => { addLayer(); } }, "Add layer")));
}

/** The face-paint picture from the active photo and the crop settings, as a PNG data: URL. */
function paintPicture(): string | null {
  const photo = state.photos[state.active];
  if (!photo) return null;
  const size = 256;
  const cropped = removeBackground(cropSquare(photo.data.data, photo.data.width, photo.data.height, state.paintCrop, size), size, state.paintCrop.key);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const pixels = new ImageData(size, size);
  pixels.data.set(cropped);
  canvas.getContext("2d")!.putImageData(pixels, 0, 0);
  return canvas.toDataURL("image/png");
}

/** Parts that would draw over the painted face, so a photo-real face goes without them. */
const PHOTO_REAL_NONE = ["eyebrows", "eyes", "nose", "mouth", "ears", "glasses", "facial_hair", "facial_hair_b", "facial_hair_c"];
/** The head the canvas was measured on. */
const PHOTO_REAL_FACE_SHAPE = 1;
/** Hair pieces that leave the forehead clear, so the Mii has real hair from behind and the painted face still shows. */
const PHOTO_REAL_HAIR = { fringe: 0, backs: [2, 11, 16, 17], long: 33 }; // parts draw over paint, and sets have front strands, so long hair is a back piece too

/** The whole photo becomes the face: lined up on the head, with game hair behind it and nothing drawn over it. */
async function makePhotoReal(): Promise<void> {
  const photo = state.photos[state.active], lm = state.landmarks;
  if (!photo || !lm) return;
  state.busy = "Fitting the face to the head…";
  render();
  try {
    const seg = await segmentPhoto(photo.img);
    if (!seg) throw new Error("the hair model didn't load");
    const faceW = Math.abs(lm[LM.rightCheek].x - lm[LM.leftCheek].x) * photo.img.naturalWidth;
    const k = Math.min(1, 255 / faceW); // about 1.5 photo pixels per canvas pixel, so resampling doesn't lose detail or alias
    const w = Math.max(1, Math.round(photo.img.naturalWidth * k)), ht = Math.max(1, Math.round(photo.img.naturalHeight * k));
    const small = document.createElement("canvas");
    small.width = w;
    small.height = ht;
    const sx = small.getContext("2d", { willReadFrequently: true })!;
    sx.imageSmoothingQuality = "high";
    sx.drawImage(photo.img, 0, 0, w, ht);
    const at = (i: number) => ({ x: lm[i].x * w, y: lm[i].y * ht });
    const mid = (i: number, j: number) => ({ x: (at(i).x + at(j).x) / 2, y: (at(i).y + at(j).y) / 2 });
    const fit = fitFace({
      rgba: sx.getImageData(0, 0, w, ht).data, width: w, height: ht, labels: seg.labels, maskW: seg.width, maskH: seg.height,
      keepClasses: [SEG.hair, SEG.faceSkin, SEG.other], faceClass: SEG.faceSkin, hairClass: SEG.hair,
      eyeL: mid(LM.leftEyeOuter, LM.leftEyeInner), eyeR: mid(LM.rightEyeOuter, LM.rightEyeInner),
      cheekL: at(LM.leftCheek), cheekR: at(LM.rightCheek), chin: at(LM.chin), hairline: at(10), nose: at(LM.noseTip),
    });
    const out = document.createElement("canvas");
    out.width = out.height = 256;
    out.getContext("2d")!.putImageData(new ImageData(fit.rgba, 256, 256), 0, 0);
    state.spec.face_paint = { enabled: true, image: out.toDataURL("image/png"), colours: 32, smooth: 1, cover_head: false, pen: state.spec.face_paint?.pen ?? 1 };
    for (const id of PHOTO_REAL_NONE) state.spec.features[id] = { option: 0, source: "manual" };
    state.spec.features.face_shape = { option: PHOTO_REAL_FACE_SHAPE, source: "manual" };
    // The head only shows round the side of the paint, where a face would be in shadow. A shade too dark looks natural there, and a shade too light looks salmon.
    const [skinL, skinA, skinB] = rgbToLab(fit.skin);
    const skinMatch = nearest([skinL - 8, skinA, skinB], catPalette("skin"), 1)[0];
    if (skinMatch) {
      delete state.spec.features.skin;
      setColour("skin", skinMatch.hex, skinMatch, "manual");
    }
    // The hair behind the painted hair should read as the same hair, so it's the plain nearest colour, not the photo rules.
    const hairMatch = fit.hair ? nearest(rgbToLab(fit.hair), catPalette("hair"), 1)[0] : undefined;
    const colour = hairMatch ? { hex: hairMatch.hex, palette_index: hairMatch.index, delta_e: Math.round(hairMatch.deltaE * 10) / 10 } : state.spec.features.hair?.colour;
    const area = state.photoHair?.area ?? 0.3;
    delete state.spec.features.hair_fringe;
    delete state.spec.features.hair_back;
    if (area < BALD_AREA) state.spec.features.hair = { option: 0, source: "manual" };
    else {
      state.spec.features.hair = { colour, source: "manual" };
      state.spec.features.hair_fringe = { option: PHOTO_REAL_HAIR.fringe, source: "manual" };
      const back = area >= LONG_AREA ? PHOTO_REAL_HAIR.long : state.photoHair ? closestBack(state.photoHair, hairTable, PHOTO_REAL_HAIR.backs) : PHOTO_REAL_HAIR.backs[0];
      state.spec.features.hair_back = { option: back, source: "manual" };
    }
    saveDraft();
    toast("Photo-real face ready. Check it below.");
  } catch (err) {
    toast(`Couldn't fit the face (${err instanceof Error ? err.message : err}).`);
  }
  state.busy = "";
  render();
}

function paintPictureCard(): HTMLElement {
  const fp = state.spec.face_paint ?? {};
  const c = state.paintCrop;
  const update = () => {
    const url = paintPicture();
    if (!url) return;
    state.spec.face_paint = { ...(state.spec.face_paint ?? {}), enabled: true, image: url, colours: state.spec.face_paint?.colours ?? 9, smooth: 1 };
    saveDraft();
    render();
  };
  const slider = (label: string, key: keyof PaintCrop, min: number, max: number, step: number) =>
    h("label", { class: "row small" }, h("span", { style: "width:7em" }, label),
      h("input", { type: "range", min, max, step, value: c[key], onchange: (e: Event) => { c[key] = Number((e.target as HTMLInputElement).value); update(); } }));
  return h("div", { class: "card stack" },
    h("h2", {}, "Paint from a picture"),
    h("p", { class: "small muted", style: "margin:0" },
      "A square of the photo becomes the face paint, and tfb run paints it by touch (about 25 minutes for a detailed face). Put the face in the square, and remove a plain background so the rest stays unpainted."),
    mode() === "animal" ? null : h("button", { class: "primary", disabled: !state.landmarks || !!state.busy, onclick: () => void makePhotoReal() }, state.busy === "Fitting the face to the head…" ? state.busy : "Make a photo-real face"),
    mode() === "animal" ? null : h("p", { class: "small muted", style: "margin:0" }, "Paints the whole photo onto the Mii's head and replaces its eyes, nose, mouth and hair front. A painted mouth doesn't move when the Mii talks."),
    fp.image
      ? h("img", { src: fp.image, class: "paint-picture", style: "width:256px;height:256px;image-rendering:pixelated;align-self:center;background:repeating-conic-gradient(#ccc 0 25%,#eee 0 50%) 0 0/16px 16px" })
      : h("p", { class: "small muted" }, state.photos.length ? "Press Use this photo to start." : "Add a photo first."),
    slider("Zoom", "zoom", 1, 4, 0.05),
    slider("Across", "x", 0, 1, 0.01),
    slider("Down", "y", 0, 1, 0.01),
    slider("Background", "key", 0, 120, 2),
    h("label", { class: "row small" }, h("span", { style: "width:7em" }, "Colours"),
      h("input", { type: "number", min: 2, max: 48, value: fp.colours ?? 9, onchange: (e: Event) => {
        state.spec.face_paint = { ...(state.spec.face_paint ?? {}), colours: Math.min(48, Math.max(2, Number((e.target as HTMLInputElement).value) || 9)) };
        saveDraft(); render();
      } })),
    h("label", { class: "check small" }, h("input", { type: "checkbox", checked: (fp.pen ?? 1) > 1, onchange: (e: Event) => {
      state.spec.face_paint = { ...(state.spec.face_paint ?? {}), pen: (e.target as HTMLInputElement).checked ? QUICK_PEN : 1 };
      saveDraft(); render();
    } }), h("span", {}, "Quick paint: about half the time, with a blockier picture")),
    h("div", { class: "row" },
      h("button", { class: "small", disabled: !state.photos.length, onclick: update }, "Use this photo"),
      fp.image ? h("button", { class: "small", onclick: () => { delete state.spec.face_paint!.image; saveDraft(); render(); } }, "Remove picture") : null));
}

function addLayer(): void {
  const kind = prompt("Layer kind (muzzle_patch, stripes, spots, eye_mask, nose, whiskers, custom):", "spots");
  if (!kind) return;
  const description = prompt("Describe it (where, shape):", "") ?? "";
  const hex = sampleHex("fur_markings") ?? "#333333";
  state.spec.face_paint ??= { enabled: true, layers: [] };
  state.spec.face_paint.enabled = true;
  (state.spec.face_paint.layers ??= []).push({ kind, description, colour: { hex }, x: 0.5, y: 0.5, size: 0.2 });
  saveDraft();
  render();
}

function paintPreview(): SVGElement {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 100 112");
  svg.setAttribute("class", "paint-preview");
  const el = (tag: string, attrs: Record<string, string | number>) => {
    const e = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
    svg.append(e);
    return e;
  };
  el("ellipse", { cx: 50, cy: 58, rx: 44, ry: 50, fill: sampleHex("fur_primary") ?? state.spec.samples?.skin?.hex ?? "#e0b48a" });
  for (const l of state.spec.face_paint?.layers ?? []) {
    const cx = 6 + (l.x ?? 0.5) * 88, cy = 8 + (l.y ?? 0.5) * 100, r = Math.max(2, (l.size ?? 0.2) * 44);
    const fill = l.colour?.hex ?? "#888";
    if (l.kind === "whiskers" || l.kind === "stripes") {
      for (let i = -1; i <= 1; i++) el("line", { x1: cx - r, y1: cy + i * 4, x2: cx + r, y2: cy + i * 4 - 2, stroke: fill, "stroke-width": 1.4, "stroke-linecap": "round" });
    } else {
      el("ellipse", { cx, cy, rx: r, ry: r * 0.75, fill, transform: `rotate(${l.rotation ?? 0} ${cx} ${cy})` });
    }
  }
  el("circle", { cx: 34, cy: 48, r: 3.5, fill: sampleHex("eye_colour") ?? "#222" });
  el("circle", { cx: 66, cy: 48, r: 3.5, fill: sampleHex("eye_colour") ?? "#222" });
  return svg;
}

// ---------------------------------------------------------------- personality tab

function renderPersonalityTab(): HTMLElement {
  const p = state.spec.personality ?? { sliders: personalityDefaults(personalities) };
  state.spec.personality = p;
  const t = typeFor(p.sliders, personalities);
  p.type = t?.id;
  p.group = t?.group;
  const groupLabel = personalities.groups.find((g) => g.id === t?.group)?.label ?? t?.group ?? "";

  const quiz = h("div", { class: "card" },
    h("h2", {}, "Quick quiz"),
    ...QUIZ.map((q, i) => h("div", { class: "quiz-q" },
      h("div", { style: "margin-bottom:6px" }, `${i + 1}. ${q.q}`),
      h("div", { class: "seg" }, ...q.answers.map((a, j) =>
        h("button", { class: state.quiz[i] === j ? "on" : "", onclick: () => { state.quiz[i] = state.quiz[i] === j ? undefined : j; p.sliders = { ...p.sliders, ...quizToSliders(state.quiz, personalities) }; saveDraft(); render(); } }, a.text))))));

  const sliders = h("div", { class: "card stack" },
    h("h2", {}, "Sliders"),
    ...personalities.sliders.map((s) => h("div", {},
      h("div", { class: "row" }, h("strong", {}, s.label), s.affects_type === false ? h("span", { class: "muted small" }, "(doesn't change the type)") : null, h("div", { class: "grow" }), h("span", { class: "muted" }, `${p.sliders[s.id] ?? "–"} / ${s.max}`)),
      h("input", { type: "range", min: s.min, max: s.max, step: 1, value: p.sliders[s.id] ?? s.min, oninput: (e: Event) => { p.sliders[s.id] = +(e.target as HTMLInputElement).value; saveDraft(); render(); } }),
      h("div", { class: "ends" }, h("span", {}, s.low_label ?? ""), h("span", {}, s.high_label ?? "")))));

  const target = h("div", { class: "row" },
    h("span", { class: "small muted" }, "Target a personality:"),
    h("select", { onchange: (e: Event) => {
      const id = (e.target as HTMLSelectElement).value;
      if (!id) return;
      const solved = backSolve(id, personalities, p.sliders);
      if (solved) { p.sliders = solved; saveDraft(); render(); toast("Sliders moved to the nearest settings for that type."); }
    } },
      h("option", { value: "" }, "Choose…"),
      ...personalities.groups.map((g) => h("optgroup", { label: g.label }, ...personalities.types.filter((x) => x.group === g.id).map((x) => h("option", { value: x.id, selected: x.id === t?.id }, x.label))))));

  const typeCard = h("div", { class: "ptype stack" },
    h("div", { class: "muted small" }, groupLabel),
    h("div", { class: "name" }, t?.label ?? "Unknown"),
    t?.description ? h("div", { class: "small" }, t.description) : null,
    target);

  return h("div", { class: "grid2" },
    h("div", { class: "stack" }, typeCard, sliders, voiceCard()),
    quiz);
}

function voiceCard(): HTMLElement {
  const voice = category("voice");
  const seg = <K extends keyof VoiceChoice>(k: K, opts: VoiceChoice[K][]) =>
    h("div", { class: "seg" }, ...opts.map((o) => h("button", { class: state.voice[k] === o ? "on" : "", onclick: () => { state.voice[k] = o; applyVoice(); saveDraft(); render(); } }, String(o))));
  return h("div", { class: "card stack" },
    h("h2", {}, "Voice"),
    h("div", { class: "row" }, seg("pitch", ["high", "mid", "deep"]), seg("speed", ["fast", "mid", "slow"]), seg("energy", ["energetic", "mid", "calm"])),
    ...(voice?.sliders ?? []).map((s) => {
      const lo = num(s.min), hi = num(s.max);
      return h("div", { class: "slider-row" },
        h("span", { class: "small" }, s.label ?? s.id),
        h("input", { type: "number", value: state.spec.voice?.[s.id] ?? "", min: lo, max: hi, onchange: (e: Event) => { const n = parseInt((e.target as HTMLInputElement).value, 10); state.spec.voice ??= {}; if (Number.isFinite(n)) state.spec.voice[s.id] = n; else delete state.spec.voice[s.id]; saveDraft(); } }),
        h("span", { class: "small muted" }, lo !== undefined && hi !== undefined ? `${lo}–${hi}` : "range ?"));
    }),
    (voice?.sliders ?? []).some((s) => num(s.max) === undefined) ? h("div", { class: "small muted" }, "Voice slider ranges aren't calibrated yet, so the suggested numbers use a 0–10 scale. Set them by ear in the game if they look off.") : null);
}

function applyVoice(): void {
  const pos = voicePositions(state.voice);
  const voice = category("voice");
  state.spec.voice ??= {};
  for (const [id, t] of Object.entries(pos)) {
    const s = voice?.sliders?.find((x) => x.id === id);
    if (voice && !s) continue;
    const lo = num(s?.min) ?? 0, hi = num(s?.max) ?? 10;
    state.spec.voice[id] = Math.round(lo + t * (hi - lo));
  }
}

// ---------------------------------------------------------------- summary tab

function currentSpec(): Spec {
  return cleanSpec({ ...state.spec, created: state.spec.created ?? new Date().toISOString() });
}

function renderSummaryTab(): HTMLElement {
  const spec = currentSpec();
  const errors = validate(spec);
  const text = guideText(spec, {
    label,
    optionLabel: (cat, i) => category(cat)?.option_labels?.[i],
    typeLabel: (id) => personalities.types.find((t) => t.id === id)?.label,
  });
  const fileInput = h("input", { type: "file", accept: "application/json,.json", hidden: true, onchange: (e: Event) => void loadFile(picked(e)) });
  if (!state.gallery.length) void refreshGallery();
  return h("div", { class: "grid2" },
    h("div", { class: "stack" },
      h("div", { class: "card stack" },
        h("div", { class: "row" }, h("h2", { style: "margin:0" }, "Entry checklist"), h("div", { class: "grow" }),
          h("button", { class: "small", onclick: () => { void navigator.clipboard.writeText(text).then(() => toast("Copied")); } }, "Copy as text")),
        h("pre", { class: "guide" }, text)),
      h("div", { class: "card stack" },
        h("h2", {}, "Notes for hand fixes"),
        h("textarea", { placeholder: "Anything the automation should leave for you…", onchange: (e: Event) => { state.spec.notes = (e.target as HTMLTextAreaElement).value; saveDraft(); } }, state.spec.notes ?? ""))),
    h("div", { class: "stack sticky" },
      h("div", { class: "card stack" },
        h("h2", {}, "Save"),
        errors.length ? h("div", { class: "errors" }, h("strong", {}, "Not valid yet:"), h("ul", {}, ...errors.map((e) => h("li", {}, e)))) : h("div", { class: "ok small" }, "Valid character spec."),
        h("div", { class: "row" },
          h("button", { class: "primary", disabled: errors.length > 0, onclick: async () => { const where = await saveSpec(spec); toast(`Saved to ${where}`); void refreshGallery(); } }, "Save to specs/"),
          h("button", { disabled: errors.length > 0, onclick: () => download(spec) }, "Download JSON"),
          h("label", {}, h("span", { class: "muted", style: "cursor:pointer;text-decoration:underline" }, "Load JSON…"), fileInput),
          h("button", { onclick: newCharacter }, "New character")),
        h("div", { class: "row" }, h("button", { disabled: errors.length > 0, onclick: () => { state.tab = "switch"; render(); } }, "Make it on the Switch…"),
          h("span", { class: "small muted" }, "or in a terminal: ", h("code", {}, "tfb run specs/<file>.json")))),
      h("div", { class: "card stack" },
        h("h2", {}, "Gallery"),
        state.gallery.length
          ? h("div", { class: "gallery" }, ...state.gallery.map((g) => h("div", { class: "item" },
              h("div", {}, h("strong", {}, g.name), h("span", { class: "muted small" }, ` ${g.subject_type ?? ""} · ${g.where === "browser" ? "this browser" : g.where === "example" ? "example" : "specs/" + g.file}`)),
              h("div", { class: "row" },
                h("button", { class: "small", onclick: async () => {
                  try {
                    const spec = await loadSpec(g), why = notACharacter(spec);
                    if (why) { toast(why); return; }
                    state.spec = spec;
                    afterLoad();
                  } catch (e) { toast((e as Error).message); }
                } }, "Open"),
                g.where === "browser" ? h("button", { class: "small", onclick: () => { removeLocal(g.file); void refreshGallery(); } }, "Remove") : null))))
          : h("p", { class: "muted small", style: "margin:0" }, "No saved characters yet."))));
}

async function refreshGallery(): Promise<void> {
  state.gallery = await listGallery();
  if (state.tab === "summary") render();
}

async function loadFile(file?: File): Promise<void> {
  if (!file) return;
  try {
    const spec = JSON.parse(await file.text()) as Spec;
    const why = notACharacter(spec);
    if (why) { toast(why); return; }
    state.spec = spec;
    afterLoad();
    const errs = validate(spec);
    if (errs.length) toast(`Loaded with problems: ${errs[0]}`);
  } catch (err) {
    toast(`Couldn't read that file: ${err instanceof Error ? err.message : err}`);
  }
}

function afterLoad(): void {
  state.spec.personality ??= { sliders: personalityDefaults(personalities) };
  saveDraft();
  toast(`Opened ${state.spec.name}`);
  render();
}

function newCharacter(): void {
  if (!confirm("Start a new character? The current one stays in the gallery only if you saved it.")) return;
  state.spec = emptySpec(mode());
  state.spec.personality = { sliders: personalityDefaults(personalities) };
  state.photos = [];
  state.landmarks = null;
  state.props = null;
  state.descriptors = [];
  state.photoHair = null;
  state.hairMatches = [];
  state.sliderSugs = [];
  state.quiz = [];
  state.wb = null;
  state.autoWb = null;
  state.tab = "photo";
  saveDraft();
  render();
}

// ---------------------------------------------------------------- render

const app = document.getElementById("app")!;

function render(): void {
  const scroll = window.scrollY;
  clear(app);
  app.append(renderHeader());
  const main = h("main", {});
  if (state.tab === "item") main.append(renderItemTab(render, (file) => void makeItemOnSwitch(file, toast).then((ok) => { if (ok) { state.tab = "switch"; render(); } })));
  else if (state.tab === "photo") main.append(renderPhotoTab());
  else if (state.tab === "features") main.append(renderFeaturesTab());
  else if (state.tab === "personality") main.append(renderPersonalityTab());
  else if (state.tab === "switch") main.append(renderSwitchTab(currentSpec, () => validate(currentSpec()).length === 0, toast));
  else main.append(renderSummaryTab());
  app.append(main);
  window.scrollTo(0, scroll);
}

if (!state.spec.samples || !Object.keys(state.spec.samples).length) state.slot = slots()[0];
render();
void checkForUpdate();

// Development only: lets calibration scripts read what the app measured (never in a build).
if (import.meta.env.DEV) (window as unknown as { __tfb: typeof state }).__tfb = state;
