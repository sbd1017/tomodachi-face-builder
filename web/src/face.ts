// In-browser face detection (MediaPipe Face Landmarker) and automatic colour sample points.

import type { FaceLandmarker, ImageSegmenter } from "@mediapipe/tasks-vision";
import { applyWhiteBalance, rgbToLab, toLinear, type Lab, type RGB, type WhiteBalance } from "./colour";
import { LM, type Point } from "./proportions";

const LOCAL_MODEL = `${import.meta.env.BASE_URL}models/face_landmarker.task`;
const REMOTE_MODEL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
const WASM = `${import.meta.env.BASE_URL}mediapipe/wasm`;

let landmarker: Promise<FaceLandmarker> | null = null;

async function load(): Promise<FaceLandmarker> {
  const { FaceLandmarker, FilesetResolver } = await import("@mediapipe/tasks-vision");
  const files = await FilesetResolver.forVisionTasks(WASM);
  const make = (modelAssetPath: string) =>
    FaceLandmarker.createFromOptions(files, {
      baseOptions: { modelAssetPath, delegate: "GPU" },
      runningMode: "IMAGE",
      numFaces: 4,
    });
  try {
    return await make(LOCAL_MODEL);
  } catch {
    return await make(REMOTE_MODEL);
  }
}

// Multiclass selfie segmenter: labels every pixel as background, hair, body skin, face skin,
// clothes or other (accessories). Used to find the hair and any beard.
const LOCAL_SEGMENTER = `${import.meta.env.BASE_URL}models/selfie_multiclass_256x256.tflite`;
const REMOTE_SEGMENTER =
  "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite";
export const SEG = { background: 0, hair: 1, bodySkin: 2, faceSkin: 3, clothes: 4, other: 5 } as const;

export interface Segmentation {
  width: number;
  height: number;
  labels: Uint8Array; // one SEG class per pixel, row by row
}

let segmenter: Promise<ImageSegmenter> | null = null;

async function loadSegmenter(): Promise<ImageSegmenter> {
  const { ImageSegmenter, FilesetResolver } = await import("@mediapipe/tasks-vision");
  const files = await FilesetResolver.forVisionTasks(WASM);
  const make = (modelAssetPath: string) =>
    ImageSegmenter.createFromOptions(files, {
      baseOptions: { modelAssetPath, delegate: "CPU" },
      runningMode: "IMAGE",
      outputCategoryMask: true,
      outputConfidenceMasks: false,
    });
  try {
    return await make(LOCAL_SEGMENTER);
  } catch {
    return await make(REMOTE_SEGMENTER);
  }
}

/** Which part of the photo each pixel is (hair, face skin, ...), or null if the model can't load. */
export async function segmentPhoto(img: HTMLImageElement | HTMLCanvasElement): Promise<Segmentation | null> {
  segmenter ??= loadSegmenter();
  let seg: ImageSegmenter;
  try {
    seg = await segmenter;
  } catch {
    segmenter = null;
    return null;
  }
  const result = seg.segment(img);
  const mask = result.categoryMask;
  if (!mask) return null;
  const out = { width: mask.width, height: mask.height, labels: mask.getAsUint8Array().slice() };
  result.close();
  return out;
}

/**
 * The typical colour of one segmented class (hair): pixels well inside the mask (so edges mixed with
 * skin or background don't count), from the 65th to the 90th percentile by lightness. Hair shows its
 * colour where the light catches it: dark brown hair's middle reads as black.
 * `data` is the photo's RGBA pixels; the mask may be a different size. Null if too few pixels.
 */
export function maskColour(
  data: Uint8ClampedArray, width: number, height: number, seg: Segmentation, cls: number, wb?: WhiteBalance,
): { lab: Lab; typical: Lab; x: number; y: number; pixels: number } | null {
  const { width: mw, height: mh, labels } = seg;
  const inset = Math.max(1, Math.round(mw * 0.006));
  const step = Math.max(1, Math.round(Math.sqrt((mw * mh) / 60000)));
  const at = (x: number, y: number) => (x < 0 || y < 0 || x >= mw || y >= mh ? -1 : labels[y * mw + x]);
  const found: { lab: Lab; x: number; y: number }[] = [];
  for (let y = 0; y < mh; y += step)
    for (let x = 0; x < mw; x += step) {
      if (at(x, y) !== cls || at(x - inset, y) !== cls || at(x + inset, y) !== cls || at(x, y - inset) !== cls || at(x, y + inset) !== cls) continue;
      const px = Math.min(width - 1, Math.round((x * width) / mw)), py = Math.min(height - 1, Math.round((y * height) / mh));
      const o = (py * width + px) * 4;
      const rgb: [number, number, number] = [data[o], data[o + 1], data[o + 2]];
      found.push({ lab: rgbToLab(wb ? applyWhiteBalance(rgb, wb) : rgb), x: px, y: py });
    }
  if (found.length < 30) return null;
  found.sort((a, b) => a.lab[0] - b.lab[0]);
  const mid = found.slice(Math.floor(found.length * 0.65), Math.ceil(found.length * 0.9));
  const average = (list: typeof found) => [0, 1, 2].map((i) => list.reduce((a, f) => a + f.lab[i], 0) / list.length) as Lab;
  const centre = mid[Math.floor(mid.length / 2)];
  const typical = average(found.slice(Math.floor(found.length * 0.4), Math.ceil(found.length * 0.6)));
  return { lab: average(mid), typical, x: centre.x, y: centre.y, pixels: found.length * step * step };
}

/**
 * Which hair sample to use. The lit part is right for most hair, but on dark hair it can look grey, from shine or
 * from real grey mixed through. The two can't be told apart by these numbers, so when the lit part looks grey and
 * the typical part is dark, go halfway: dark hair stays dark, and a grey mix comes out charcoal rather than black.
 */
export function hairSample(lit: Lab, typical: Lab): Lab {
  if (lit[0] < 40 || Math.hypot(lit[1], lit[2]) >= 16 || typical[0] >= 36) return lit;
  return [(lit[0] + typical[0]) / 2, (lit[1] + typical[1]) / 2, (lit[2] + typical[2]) / 2];
}

/**
 * A hair sample to a colour the game can show. Black hair photographs as dark and nearly colourless, so
 * it becomes true black; brown hair is dark and colourful at the same lightness. Photos wash hair
 * out, so other colours get some strength back. Pale hair with little colour is grey or white, warmed by
 * the skin and the room, so it loses what it has rather than turning cream or olive; blonde and brown
 * start above that (52 portraits read by eye: grey mostly below 13, blonde mostly above 16).
 */
export function tidyHairColour([L, a, b]: Lab): Lab {
  const chroma = Math.hypot(a, b);
  if (L < 30 && (chroma < 9.5 || b < 3 || a < 0)) return [0, 0, 0]; // dark and greenish is a reflection, not a hair colour
  if (b < 0 && chroma < 35) return [L * 0.7, 4, 6]; // faintly blue or purple is coloured stage light on darker hair; dyed hair is far stronger
  const strength = L >= 40 ? 0.3 + Math.min(1, Math.max(0, (chroma - 10) / 6)) : 1.3;
  return [L, a * strength, b * strength];
}

/**
 * The eye whites' lightness: the brightest sixth of the pixels inside each eye outline. The whites
 * are about the same in everyone, so this says how strongly the face is lit. Null if an eye is too
 * small to read.
 */
export function eyeWhiteLightness(lm: { x: number; y: number }[], data: Uint8ClampedArray, width: number, height: number, wb?: WhiteBalance): number | null {
  const one = (outline: number[]): number | null => {
    const ls = eyePixels(lm, outline, data, width, height).map((rgb) => rgbToLab(wb ? applyWhiteBalance(rgb, wb) : rgb)[0]);
    if (ls.length < 5) return null;
    ls.sort((p, q) => q - p);
    const top = ls.slice(0, Math.max(2, Math.floor(ls.length / 6)));
    return top.reduce((p, q) => p + q, 0) / top.length;
  };
  const both = [one(EYE_OUTLINES[0]), one(EYE_OUTLINES[1])].filter((v): v is number => v !== null);
  return both.length ? both.reduce((p, q) => p + q, 0) / both.length : null;
}

function eyePixels(lm: { x: number; y: number }[], outline: number[], data: Uint8ClampedArray, width: number, height: number): RGB[] {
  const poly = outline.map((i) => ({ x: lm[i].x * width, y: lm[i].y * height }));
  const x0 = Math.max(0, Math.floor(Math.min(...poly.map((p) => p.x)))), x1 = Math.min(width - 1, Math.ceil(Math.max(...poly.map((p) => p.x))));
  const y0 = Math.max(0, Math.floor(Math.min(...poly.map((p) => p.y)))), y1 = Math.min(height - 1, Math.ceil(Math.max(...poly.map((p) => p.y))));
  const out: RGB[] = [];
  for (let y = y0; y <= y1; y++) {
    for (let x = x0; x <= x1; x++) {
      let inside = false;
      for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
        if (poly[i].y > y !== poly[j].y > y && x < ((poly[j].x - poly[i].x) * (y - poly[i].y)) / (poly[j].y - poly[i].y) + poly[i].x) inside = !inside;
      }
      if (!inside) continue;
      const o = (y * width + x) * 4;
      out.push([data[o], data[o + 1], data[o + 2]]);
    }
  }
  return out;
}

const luminance = ([r, g, b]: number[]) => 0.2126 * r + 0.7152 * g + 0.0722 * b;

/** The eye whites' colour in linear light: the brightest sixth of each eye, less the very brightest (catchlights). */
export function eyeWhiteColour(lm: { x: number; y: number }[], data: Uint8ClampedArray, width: number, height: number): [number, number, number] | null {
  const one = (outline: number[]) => {
    const px = eyePixels(lm, outline, data, width, height).map((rgb) => rgb.map(toLinear));
    if (px.length < 5) return null;
    px.sort((p, q) => luminance(q) - luminance(p));
    let top = px.slice(0, Math.max(2, Math.floor(px.length / 6)));
    if (top.length > 6) top = top.slice(Math.floor(top.length * 0.15));
    return [0, 1, 2].map((c) => top.reduce((a, p) => a + p[c], 0) / top.length);
  };
  const both = [one(EYE_OUTLINES[0]), one(EYE_OUTLINES[1])].filter((v): v is number[] => v !== null);
  if (!both.length) return null;
  return [0, 1, 2].map((c) => both.reduce((a, p) => a + p[c], 0) / both.length) as [number, number, number];
}

/**
 * Gains that even out a photo's lighting, from its eye whites. These are noisy, because lids and shadow get in, so
 * only photos whose whites are dimmer than lightness 62 are brought up, and only half of a colour cast comes off,
 * compared with the typical eye white of 176 portraits. Null when there's nothing to go on, such as dark glasses.
 */
export function lightingBalance(white: readonly number[] | null): WhiteBalance | null {
  if (!white || white[1] <= 0) return null;
  const Y = luminance([...white]);
  if (Y < 0.046) return null; // lightness under 25: not an eye white
  const exposure = Y < 0.304 ? Math.min(3, 0.304 / Y) : 1;
  const cast = (ratio: number, typical: number) => Math.min(1.6, Math.max(0.6, Math.sqrt(typical / ratio)));
  return [exposure * cast(white[0] / white[1], 1.43), exposure, exposure * cast(white[2] / white[1], 0.88)];
}
/**
 * Eye whites in shadow (under a spotlight, behind glasses) ask for far more exposure than the face needs, which
 * blows the skin out. If the correction lifts skin past what even pale skin reads in a portrait, take it back that far.
 */
export function easedExposure(wb: WhiteBalance | null | undefined, skinL: number | undefined, maxL = 82): WhiteBalance | null {
  if (!wb || skinL === undefined || skinL <= maxL || wb[1] <= 1) return null;
  const y = (l: number) => (l > 8 ? ((l + 16) / 116) ** 3 : l / 903.3);
  const k = Math.max(1 / wb[1], y(maxL) / y(skinL));
  return [wb[0] * k, wb[1] * k, wb[2] * k];
}
/**
 * A "beard" paler than the skin, under dark brows and hair that isn't grey, is nearly always something else: a
 * microphone held to the mouth (its black head reads as facial hair, its highlight as the colour), teeth, or a bright
 * stage. Of 342 photos, 6 got one: 5 had no beard (two of them microphones). The real one, a white beard under a bald
 * head, is kept, because with no hair there's nothing to compare it with.
 */
export function unlikelyBeard(beard: readonly number[] | undefined, skin: readonly number[] | undefined, brows: readonly number[] | undefined, head: readonly number[] | undefined, hasHair: boolean): boolean {
  if (!beard || !skin || !brows || !head || !hasHair) return false;
  const greyHead = head[0] >= 40 && Math.hypot(head[1], head[2]) < 10;
  return beard[0] >= skin[0] + 5 && brows[0] < 40 && !greyHead;
}
const EYE_OUTLINES = [
  [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246],
  [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398],
];

/**
 * A photo's skin colour from patches over the face. Three things push darker skin too light in
 * flash-lit portraits, so each is undone: shine (patches much less colourful than the rest are
 * dropped), a bright side (the lit side only counts in full when the other side is really in shadow,
 * a 50-point gap, and not at all below 10), and exposure (when the eye whites are clearly visible,
 * half of how far the skin sits below them comes off its lightness).
 */
export function skinColour<T extends { lab: Lab; p: { x: number; y: number } }>(patches: T[], midX: number, margin: number, eyeWhite: number | null = null): { lab: Lab; at: T } {
  const middle = (v: number[]) => {
    const s = [...v].sort((x, y) => x - y), m = (s.length - 1) / 2;
    return (s[Math.floor(m)] + s[Math.ceil(m)]) / 2;
  };
  const colourful = (q: T) => Math.hypot(q.lab[1], q.lab[2]);
  const minC = middle(patches.map(colourful)) - 3;
  const kept = patches.filter((q) => colourful(q) >= minC);
  const mean = (list: T[]): Lab => {
    const c = pickPatches(list, "median");
    return [0, 1, 2].map((i) => c.reduce((a, x) => a + x.lab[i], 0) / c.length) as Lab;
  };
  let lab = mean(kept);
  const left = kept.filter((q) => q.p.x < midX - margin), right = kept.filter((q) => q.p.x > midX + margin);
  if (left.length && right.length) {
    const gap = middle(left.map((q) => q.lab[0])) - middle(right.map((q) => q.lab[0]));
    const weight = Math.min(1, Math.max(0, (Math.abs(gap) - 10) / 40));
    const lit = mean(gap > 0 ? left : right);
    lab = lab.map((v, i) => v + (lit[i] - v) * weight) as Lab;
  }
  if (eyeWhite !== null && eyeWhite >= 75) lab = [lab[0] - 0.5 * Math.max(0, eyeWhite - lab[0]), lab[1], lab[2]];
  const at = pickPatches(kept, "median")[0];
  return { lab, at };
}

export async function detectFace(img: HTMLImageElement | HTMLCanvasElement): Promise<Point[] | null> {
  landmarker ??= load();
  let lm: FaceLandmarker;
  try {
    lm = await landmarker;
  } catch (err) {
    landmarker = null;
    throw err;
  }
  const best = (faces: { x: number; y: number; z: number }[][] | undefined) => largestFace(faces ?? []);
  const whole = best(lm.detect(img).faceLandmarks);
  if (whole) return whole.map((p) => ({ x: p.x, y: p.y, z: p.z }));
  // The detector misses small faces, as in a full-length snap, so look again through crops of the photo.
  const w = img instanceof HTMLImageElement ? img.naturalWidth : img.width, h = img instanceof HTMLImageElement ? img.naturalHeight : img.height;
  const c = document.createElement("canvas");
  for (const box of tileBoxes(w, h)) {
    c.width = box.w;
    c.height = box.h;
    c.getContext("2d")!.drawImage(img, -box.x, -box.y);
    const face = best(lm.detect(c).faceLandmarks);
    if (face) return face.map((p) => ({ x: (box.x + p.x * box.w) / w, y: (box.y + p.y * box.h) / h, z: p.z }));
  }
  return null;
}

/**
 * A picture of a Mii's face landmarks, looked for again round a border when the reader finds none. The reader misses
 * a face that fills the picture or runs off its edges: of 104 shared Mii pictures it found none on 27. Bordered in the
 * corner's colour (half the long side, then a quarter, then all of it; each at the usual confidence and then at 0.3,
 * the first face found winning) it finds 11 of those in Chrome on the GPU and 9 on the CPU, each time the face as far
 * as the true placement or the eye can tell (where it's known, 5 to 17 px off, where the copy started 11 to 18 px off).
 * Which tries find a face differs between the GPU and CPU and isn't steady from one setting to the next, so all six
 * are tried. Greying the picture found more, but false faces too (48332's 226 px off), so it isn't used. Photos of
 * people don't use any of this (docs/copy-from-a-picture.md, 8-9 December).
 */
export async function detectMiiFace(c: HTMLCanvasElement): Promise<Point[] | null> {
  const first = await detectFace(c);
  if (first || !landmarker) return first;
  const lm = await landmarker;
  const [r, gr, b] = c.getContext("2d")!.getImageData(0, 0, 1, 1).data;
  const p = document.createElement("canvas");
  let confidence = 0.5;
  try {
    for (const [share, conf] of PADDED_TRIES) {
      const g = padGeometry(c.width, c.height, share);
      p.width = g.w;
      p.height = g.h;
      const ctx = p.getContext("2d")!;
      ctx.fillStyle = `rgb(${r}, ${gr}, ${b})`;
      ctx.fillRect(0, 0, g.w, g.h);
      ctx.drawImage(c, g.pad, g.pad);
      if (conf !== confidence) {
        await lm.setOptions({ minFaceDetectionConfidence: conf });
        confidence = conf;
      }
      const face = largestFace(lm.detect(p).faceLandmarks ?? []);
      if (face) return face.map((q) => fromPadded(q, g, c.width, c.height));
    }
    return null;
  } finally {
    if (confidence !== 0.5) await lm.setOptions({ minFaceDetectionConfidence: 0.5 });
  }
}
/** detectMiiFace's tries in order: (border as a share of the long side, face detection confidence). */
export const PADDED_TRIES: readonly (readonly [number, number])[] = [[0.5, 0.5], [0.5, 0.3], [0.25, 0.5], [0.25, 0.3], [1, 0.5], [1, 0.3]];

/** A padded canvas for detectMiiFace: a share of the picture's long side of border all round. */
export function padGeometry(width: number, height: number, share = 0.5): { pad: number; w: number; h: number } {
  const pad = Math.floor(Math.max(width, height) * share);
  return { pad, w: width + 2 * pad, h: height + 2 * pad };
}

/** A landmark on the padded canvas (0-1 across it) back on the picture (0-1 across the picture). */
export function fromPadded(q: { x: number; y: number; z: number }, g: { pad: number; w: number; h: number }, width: number, height: number): { x: number; y: number; z: number } {
  return { x: (q.x * g.w - g.pad) / width, y: (q.y * g.h - g.pad) / height, z: q.z };
}

/** The biggest face across, when a photo has several: the one the photo is most likely of. */
export function largestFace<T extends { x: number; y: number }>(faces: T[][]): T[] | null {
  let best: T[] | null = null, size = -1;
  for (const f of faces) {
    const xs = f.map((p) => p.x);
    const s = Math.max(...xs) - Math.min(...xs);
    if (s > size) { best = f; size = s; }
  }
  return best;
}

/**
 * How far the head is turned: the nose tip's distance from the middle of the cheeks, in half face widths.
 * Official portraits are mostly under 0.4. Turned further, outlines and proportions no longer line up with a Mii's front view.
 */
export function headTurn(lm: { x: number; y: number }[], aspect: number): number {
  const p = (i: number) => ({ x: lm[i].x * aspect, y: lm[i].y });
  const a = p(33), b = p(263), left = p(234), right = p(454), nose = p(1);
  const len = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  const u = { x: (b.x - a.x) / len, y: (b.y - a.y) / len };
  const half = Math.abs((right.x - left.x) * u.x + (right.y - left.y) * u.y) / 2 || 1;
  return Math.abs((nose.x - (left.x + right.x) / 2) * u.x + (nose.y - (left.y + right.y) / 2) * u.y) / half;
}
export const TURNED = 0.45;

/**
 * How much of the band above the face (half a face high, the face's width) the segmenter calls an accessory rather
 * than hair, skin or background: a hat or cap. Over 380 photos the four with hats read 33% to 94%, and no other face
 * more than 26% (a flag behind the head); a headband was 17%.
 */
export function hatShare(lm: { x: number; y: number }[], labels: Uint8Array, segW: number, segH: number): number {
  const xs = lm.map((p) => p.x), ys = lm.map((p) => p.y);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), top = Math.min(...ys), h = Math.max(...ys) - top;
  const step = (x1 - x0) / 40;
  if (!(step > 0)) return 0;
  let other = 0, all = 0;
  for (let y = Math.max(0, top - h * 0.5); y < top; y += step) {
    for (let x = x0; x < x1; x += step) {
      const px = Math.min(segW - 1, Math.max(0, Math.floor(x * segW))), py = Math.min(segH - 1, Math.max(0, Math.floor(y * segH)));
      all++;
      if (labels[py * segW + px] === SEG.other) other++;
    }
  }
  return all ? other / all : 0;
}
export const HAT = 0.3;

export interface Box { x: number; y: number; w: number; h: number }

/** Overlapping square crops of a photo to search for a small face: half the long side, then a third. */
export function tileBoxes(width: number, height: number): Box[] {
  const out: Box[] = [], long = Math.max(width, height);
  for (const div of [2, 3]) {
    const side = Math.min(Math.round(long / div), width, height), step = Math.max(1, Math.round(side / 2));
    for (let y = 0; ; y += step) {
      const top = Math.min(y, height - side);
      for (let x = 0; ; x += step) {
        const left = Math.min(x, width - side);
        out.push({ x: left, y: top, w: side, h: side });
        if (left + side >= width) break;
      }
      if (top + side >= height) break;
    }
  }
  return out;
}

/** Faces narrower than this share of the photo's long side get cropped in on. Official portraits are usually about 0.24. */
const SMALL_FACE = 0.18;

/**
 * Where to crop a photo so a small face fills it as a portrait's does, or null if it already does. The hair mask
 * comes at a fixed size, so a small face in a big photo gets only a few pixels of hair.
 */
export function faceCropBox(lm: { x: number; y: number }[], width: number, height: number): Box | null {
  const a = lm[234], b = lm[454];
  if (!a || !b) return null;
  const faceW = Math.hypot((a.x - b.x) * width, (a.y - b.y) * height);
  if (!faceW || faceW / Math.max(width, height) >= SMALL_FACE) return null;
  const side = Math.round(faceW * 4), cx = ((a.x + b.x) / 2) * width, cy = ((a.y + b.y) / 2) * height;
  const x0 = Math.max(0, Math.round(cx - side / 2)), y0 = Math.max(0, Math.round(cy - side * 0.45));
  return { x: x0, y: y0, w: Math.min(side, width - x0), h: Math.min(side, height - y0) };
}

export interface AutoPoint {
  slot: string;
  points: { x: number; y: number }[]; // pixel coordinates
  radius: number;
  pick: "median" | "dark" | "all"; // median = the middle patch by lightness, skipping shine and shadow; dark = a quarter of the way from the darkest
}

/** Sample positions (in pixels) for skin, lips, eyes, eyebrows and hair. */
/** Which sampled patches to average: all of them, or (median) the middle one(s) by lightness. */
export function pickPatches<T extends { lab: [number, number, number] }>(patches: T[], pick: AutoPoint["pick"]): T[] {
  if (pick === "all" || patches.length < 3) return patches;
  const sorted = [...patches].sort((a, b) => a.lab[0] - b.lab[0]);
  if (pick === "dark") return [sorted[Math.floor((sorted.length - 1) * 0.25)]];
  const mid = (sorted.length - 1) / 2;
  return sorted.slice(Math.floor(mid), Math.ceil(mid) + 1);
}

// Forehead (151, 108, 337), cheekbones (50, 280), mid, outer and lower cheeks (205/425, 116/345,
// 207/427) and chin (199, 175).
const SKIN_PATCHES = [151, 108, 337, LM.leftCheekPatch, LM.rightCheekPatch, 205, 425, 116, 345, 207, 427, 199, 175];

export function autoSamplePoints(lm: Point[], width: number, height: number): AutoPoint[] {
  const px = (i: number) => ({ x: lm[i].x * width, y: lm[i].y * height });
  const faceW = Math.hypot(px(LM.leftCheek).x - px(LM.rightCheek).x, px(LM.leftCheek).y - px(LM.rightCheek).y);
  const faceH = Math.hypot(px(LM.forehead).x - px(LM.chin).x, px(LM.forehead).y - px(LM.chin).y);
  const r = Math.max(3, faceW * 0.035);
  const midpoint = (a: number, b: number) => ({ x: (px(a).x + px(b).x) / 2, y: (px(a).y + px(b).y) / 2 });
  const irisR = lm.length > LM.rightIris + 1
    ? Math.max(1.5, Math.hypot(px(469).x - px(471).x, px(469).y - px(471).y) / 2 * 0.55)
    : r * 0.4;
  const top = px(LM.forehead);
  const up = { x: (top.x - px(LM.chin).x) / faceH, y: (top.y - px(LM.chin).y) / faceH }; // unit vector towards the top of the head
  const hair = [-0.25, 0, 0.25].map((side) => ({
    x: top.x + up.x * faceH * 0.16 + side * faceW * 0.6 * -up.y,
    y: top.y + up.y * faceH * 0.16 + side * faceW * 0.6 * up.x,
  }));
  const pts: AutoPoint[] = [
    // Skin: patches spread over the forehead, cheeks and chin; the median skips shine and shade.
    { slot: "skin", points: SKIN_PATCHES.map(px), radius: r, pick: "median" },
    { slot: "lips", points: [midpoint(LM.upperLipTop, LM.upperLip), midpoint(LM.lowerLip, LM.lowerLipBottom)], radius: Math.max(2, r * 0.45), pick: "all" },
    // Brow centre = between the brow's upper (105/334) and lower (52/282) outline points.
    { slot: "eyebrows", points: [midpoint(LM.leftBrowTop, 52), midpoint(LM.rightBrowTop, 282)], radius: Math.max(2, r * 0.3), pick: "all" },
    { slot: "hair", points: hair.filter((p) => p.x >= 0 && p.y >= 0 && p.x < width && p.y < height), radius: r * 1.2, pick: "all" },
  ];
  if (lm.length > LM.rightIris) {
    pts.push({ slot: "eyes", points: [px(LM.leftIris), px(LM.rightIris)], radius: irisR, pick: "all" });
  }
  return pts.filter((p) => p.points.length);
}
