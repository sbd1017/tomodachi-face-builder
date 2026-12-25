// Make your own item: a photo, cut out with a tap, as a file the driver paints in the Palette House.

import type { InteractiveSegmenterLegacy } from "@mediapipe/tasks-vision";
import { rgbToLab } from "./colour";
import { h } from "./dom";

const LOCAL_MODEL = `${import.meta.env.BASE_URL}models/magic_touch.tflite`;
const REMOTE_MODEL = "https://storage.googleapis.com/mediapipe-models/interactive_segmenter/magic_touch/float32/latest/magic_touch.tflite";
const WASM = `${import.meta.env.BASE_URL}mediapipe/wasm`;
const SIZE = 256;

const TASTES = ["Neutral", "Sweet", "Spicy", "Salty", "Sour", "Oily", "Awful"];
const TYPES: [string, string][] = [["none", "None"], ["vegetarian", "Vegetarian dish"], ["meat", "Meat dish"], ["fish", "Fish dish"], ["egg", "Egg dish"], ["rice", "Rice dish"], ["noodle", "Noodle dish"], ["bread", "Bread"], ["sweet treat", "Sweet treat"], ["fruit", "Fruit"], ["drink", "Drink"]];
const TEMPERATURES: [string, string][] = [["room", "Room temperature"], ["hot", "Hot"], ["cold", "Cold"]];
const SIZES = ["Tiny", "Small", "Medium", "Large"];
const KINDS: [string, string][] = [["food", "Food"], ["pet", "Pet"], ["treasure", "Toy or other thing"], ["music", "Album cover (the game adds the record)"]];
const CONTENTS = ["Not set", "Upbeat", "Emotional", "Full-on", "Educational", "Challenging", "Charming"];
const MUSIC_VIBES = ["Not set", "Elegant", "Intense", "Cool", "Dancy", "Chill", "8-Bit", "Lively", "Cheerful", "Poppy"];
const TREASURE_TRAITS = ["Not set", "Funny", "Mysterious", "Terrifying", "Unusual", "Puzzling", "Embarrassing"];
const VIBES = ["Not set", "Shiny", "Delightful", "Striking", "Suspicious", "Old-fashioned", "Unapproachable", "Energetic"];
const TRAITS = ["Not set", "Funny", "Mystical", "Fierce", "Unusual", "Fascinating", "Charming"];
const MOVEMENTS = ["Trotting", "Hopping", "Floating", "Crawling", "Gliding"];

/** The part of a mask holding the tapped point: connected pixels with the same value there. */
export function keepRegion(labels: ArrayLike<number>, width: number, height: number, x: number, y: number): Uint8Array {
  const out = new Uint8Array(width * height);
  const value = labels[y * width + x];
  const stack = [y * width + x];
  out[stack[0]] = 1;
  while (stack.length) {
    const i = stack.pop()!;
    const px = i % width, py = (i - px) / width;
    for (const j of [px > 0 ? i - 1 : -1, px < width - 1 ? i + 1 : -1, py > 0 ? i - width : -1, py < height - 1 ? i + width : -1]) {
      if (j >= 0 && !out[j] && labels[j] === value) {
        out[j] = 1;
        stack.push(j);
      }
    }
  }
  return out;
}

/** Take a region away from a cut-out: the region's pixels (a mask of rw x rh, scaled to the cut's size) become
 * see-through. Refused (nothing changed) when it would take away more than `most` of what's left: the tap was on the
 * thing itself, not on a stray bit. Returns how many pixels went and how many stay. */
export function takeAway(rgba: Uint8ClampedArray | Uint8Array, w: number, ht: number, region: ArrayLike<number>, rw: number, rh: number,
  most = 0.5): { removed: number; kept: number; refused: boolean } {
  const hit: number[] = [];
  let kept = 0;
  for (let y = 0; y < ht; y++) for (let x = 0; x < w; x++) {
    const i = y * w + x;
    if (rgba[i * 4 + 3] < 128) continue;
    kept++;
    if (region[Math.min(rh - 1, Math.floor(y * rh / ht)) * rw + Math.min(rw - 1, Math.floor(x * rw / w))]) hit.push(i);
  }
  if (!hit.length || hit.length > kept * most) return { removed: 0, kept, refused: hit.length > 0 };
  for (const i of hit) rgba[i * 4 + 3] = 0;
  return { removed: hit.length, kept: kept - hit.length, refused: false };
}

/** How long painting takes, from timings on the console: about a minute a colour, plus the pixels. */
/** Whether a picture already has see-through parts, so it's cut out already. */
export function hasTransparency(rgba: ArrayLike<number>): boolean {
  let clear = 0;
  for (let i = 3; i < rgba.length; i += 4) if (rgba[i] < 128) clear++;
  return clear > rgba.length / 4 / 100;
}

/** On a plain background (a product shot on white, say), the background: what's joined to the photo's edges and close to their colour.
 * Null when the edges aren't plain, so there's no telling what's background without the model. */
export function plainBackground(rgba: ArrayLike<number>, w: number, ht: number, tolerance = 26): Uint8Array | null {
  const edge: number[] = [];
  for (let x = 0; x < w; x++) edge.push(x, (ht - 1) * w + x);
  for (let y = 1; y < ht - 1; y++) edge.push(y * w, y * w + w - 1);
  const channel = (c: number) => edge.map((i) => rgba[i * 4 + c]).sort((a, b) => a - b)[edge.length >> 1];
  const base = [channel(0), channel(1), channel(2)];
  const near = (i: number) => Math.abs(rgba[i * 4] - base[0]) + Math.abs(rgba[i * 4 + 1] - base[1]) + Math.abs(rgba[i * 4 + 2] - base[2]) < tolerance;
  if (edge.filter(near).length < edge.length * 0.9) return null;
  const out = new Uint8Array(w * ht);
  const stack = edge.filter(near);
  for (const i of stack) out[i] = 1;
  while (stack.length) {
    const i = stack.pop()!;
    const px = i % w, py = (i - px) / w;
    for (const j of [px > 0 ? i - 1 : -1, px < w - 1 ? i + 1 : -1, py > 0 ? i - w : -1, py < ht - 1 ? i + w : -1]) {
      if (j >= 0 && !out[j] && near(j)) { out[j] = 1; stack.push(j); }
    }
  }
  return out;
}

/** Phone photos in shade come out blue. When the brightest part of a picture is a tinted near-white, lift it to white. Colourful or dark pictures are left alone. */
export function liftWhites(rgba: Uint8ClampedArray, target = 244, most = 1.4): void {
  const top = [0, 1, 2].map((c) => {
    const v: number[] = [];
    for (let i = 0; i < rgba.length; i += 4) if (rgba[i + 3] >= 128) v.push(rgba[i + c]);
    v.sort((a, b) => a - b);
    return v.length ? v[Math.floor(v.length * 0.97)] : 255;
  });
  const lo = Math.min(...top), hi = Math.max(...top);
  if (lo < 150 || hi - lo > 40 || (hi - lo < 6 && lo > 225)) return;
  const gain = top.map((t) => Math.min(most, target / t));
  for (let i = 0; i < rgba.length; i += 4) for (let c = 0; c < 3; c++) rgba[i + c] = rgba[i + c] * gain[c];
}

type Point = [number, number];

/** Width and height of the flat thing a quad of corners (top left, top right, bottom right, bottom left) shows, working back through the photo's
 * perspective (Zhang and He's whiteboard method). The sides as they look are misleading: a phone leaning away looks shorter than it is. */
export function quadSize(q: Point[], photoW = 0, photoH = 0, longest = 1024): [number, number] {
  const len = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const lookW = (len(q[0], q[1]) + len(q[3], q[2])) / 2, lookH = (len(q[0], q[3]) + len(q[1], q[2])) / 2;
  const area = lookW * lookH;
  const cross = (a: number[], b: number[]) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const dot = (a: number[], b: number[]) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const m = (p: Point) => [p[0] - photoW / 2, p[1] - photoH / 2, 1];
  const [m1, m2, m4, m3] = q.map(m);
  const k2 = dot(cross(m1, m4), m3) / dot(cross(m2, m4), m3), k3 = dot(cross(m1, m4), m2) / dot(cross(m3, m4), m2);
  const n2 = [k2 * m2[0] - m1[0], k2 * m2[1] - m1[1], k2 - 1], n3 = [k3 * m3[0] - m1[0], k3 * m3[1] - m1[1], k3 - 1];
  // The corners give the camera's focal length too, unless the thing only leans one way. Then assume a phone's lens.
  const typical = 0.8 * Math.max(photoW, photoH);
  let f2 = -(n2[0] * n3[0] + n2[1] * n3[1]) / (n2[2] * n3[2]);
  if (!(f2 > (typical / 2) ** 2 && f2 < (typical * 3) ** 2)) f2 = typical ** 2;
  let ratio = lookW / lookH;
  if (photoW) {
    const worked = Math.sqrt((n2[0] ** 2 / f2 + n2[1] ** 2 / f2 + n2[2] ** 2) / (n3[0] ** 2 / f2 + n3[1] ** 2 / f2 + n3[2] ** 2));
    if (worked > ratio / 1.8 && worked < ratio * 1.8) ratio = worked; // far beyond that, the corners don't fit a camera
  }
  const h0 = Math.sqrt(area / ratio), w0 = h0 * ratio, k = Math.min(1, longest / Math.max(w0, h0));
  return [Math.max(1, Math.round(w0 * k)), Math.max(1, Math.round(h0 * k))];
}

/** Straighten a quad of a picture to an upright dw x dh, so a thing photographed at an angle gets its real proportions back. */
export function warpQuad(src: ArrayLike<number>, sw: number, sh: number, q: Point[], dw: number, dh: number): Uint8ClampedArray<ArrayBuffer> {
  // The projective map from the unit square to the quad (Heckbert).
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = q;
  const dx1 = x1 - x2, dx2 = x3 - x2, sx = x0 - x1 + x2 - x3, dy1 = y1 - y2, dy2 = y3 - y2, sy = y0 - y1 + y2 - y3;
  const det = dx1 * dy2 - dx2 * dy1 || 1e-9;
  const g = (sx * dy2 - dx2 * sy) / det, hh = (dx1 * sy - sx * dy1) / det;
  const a = x1 - x0 + g * x1, b = x3 - x0 + hh * x3, d = y1 - y0 + g * y1, e = y3 - y0 + hh * y3;
  const out = new Uint8ClampedArray(dw * dh * 4);
  for (let v = 0; v < dh; v++) for (let u = 0; u < dw; u++) {
    const uu = (u + 0.5) / dw, vv = (v + 0.5) / dh, z = g * uu + hh * vv + 1;
    const x = Math.min(sw - 1.001, Math.max(0, (a * uu + b * vv + x0) / z - 0.5)), y = Math.min(sh - 1.001, Math.max(0, (d * uu + e * vv + y0) / z - 0.5));
    const ix = Math.floor(x), iy = Math.floor(y), fx = x - ix, fy = y - iy, o = (v * dw + u) * 4;
    for (let c = 0; c < 4; c++) {
      const at = (px: number, py: number) => src[(py * sw + px) * 4 + c];
      out[o + c] = (at(ix, iy) * (1 - fx) + at(ix + 1, iy) * fx) * (1 - fy) + (at(ix, iy + 1) * (1 - fx) + at(ix + 1, iy + 1) * fx) * fy;
    }
  }
  return out;
}

/** The bigger square pen: the game has 1, 3, 7... px, and 3 is the one that still looks like the photo. */
export const QUICK_PEN = 3;

export function paintMinutes(colours: number, pixels: number, pen = 1): number {
  const setting = colours / 4; // about 15 seconds a colour
  const drawing = pixels / (pen > 1 ? 18000 : 3000);
  return Math.max(5, Math.round((setting + drawing) / 5) * 5);
}

/** The picture as a bigger pen draws it: one colour per pen x pen block, each averaged from what it covers. Returns RGBA. */
export function blockPicture(rgba: ArrayLike<number>, size: number, pen: number): Uint8ClampedArray<ArrayBuffer> {
  const out = new Uint8ClampedArray(size * size * 4);
  const cells = Math.floor(size / pen);
  for (let cy = 0; cy < cells; cy++) {
    for (let cx = 0; cx < cells; cx++) {
      let r = 0, g = 0, b = 0, solid = 0;
      for (let y = cy * pen; y < (cy + 1) * pen; y++) {
        for (let x = cx * pen; x < (cx + 1) * pen; x++) {
          const i = (y * size + x) * 4;
          if (rgba[i + 3] < 128) continue;
          r += rgba[i]; g += rgba[i + 1]; b += rgba[i + 2]; solid++;
        }
      }
      if (solid * 2 < pen * pen) continue; // mostly see-through: left unpainted
      for (let y = cy * pen; y < (cy + 1) * pen; y++) {
        for (let x = cx * pen; x < (cx + 1) * pen; x++) {
          const i = (y * size + x) * 4;
          out[i] = r / solid; out[i + 1] = g / solid; out[i + 2] = b / solid; out[i + 3] = 255;
        }
      }
    }
  }
  return out;
}

/** The picture in `colours` colours, as the painter will roughly reduce it. Transparent pixels stay. Returns RGBA. */
export function reduceColours(rgba: ArrayLike<number>, colours: number): Uint8ClampedArray<ArrayBuffer> {
  const px: number[] = [];
  for (let i = 0; i < rgba.length; i += 4) if (rgba[i + 3] >= 128) px.push(i);
  const out = new Uint8ClampedArray(rgba.length);
  out.set(rgba);
  if (!px.length) return out;
  const labs = px.map((i) => rgbToLab([rgba[i], rgba[i + 1], rgba[i + 2]]));
  const centres: number[][] = [[...labs[0]]];
  const near = labs.map((l) => dist(l, centres[0]));
  while (centres.length < Math.min(colours, labs.length)) {
    let far = 0;
    for (let i = 1; i < labs.length; i++) if (near[i] > near[far]) far = i;
    if (near[far] <= 0) break;
    centres.push([...labs[far]]);
    for (let i = 0; i < labs.length; i++) near[i] = Math.min(near[i], dist(labs[i], centres[centres.length - 1]));
  }
  const owner = new Int32Array(labs.length);
  for (let round = 0; round < 8; round++) {
    const sum = centres.map(() => [0, 0, 0, 0]);
    labs.forEach((l, i) => {
      let best = 0, bestD = Infinity;
      centres.forEach((c, k) => { const d = dist(l, c); if (d < bestD) { bestD = d; best = k; } });
      owner[i] = best;
      const s = sum[best];
      s[0] += l[0]; s[1] += l[1]; s[2] += l[2]; s[3]++;
    });
    sum.forEach((s, k) => { if (s[3]) centres[k] = [s[0] / s[3], s[1] / s[3], s[2] / s[3]]; });
  }
  const mean = centres.map(() => [0, 0, 0, 0]);
  px.forEach((i, n) => { const m = mean[owner[n]]; m[0] += rgba[i]; m[1] += rgba[i + 1]; m[2] += rgba[i + 2]; m[3]++; });
  px.forEach((i, n) => { const m = mean[owner[n]]; out[i] = m[0] / m[3]; out[i + 1] = m[1] / m[3]; out[i + 2] = m[2] / m[3]; });
  return out;
}

function dist(a: readonly number[], b: readonly number[]): number {
  return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2;
}

let segmenter: Promise<InteractiveSegmenterLegacy> | null = null;

async function loadSegmenter(): Promise<InteractiveSegmenterLegacy> {
  const { InteractiveSegmenterLegacy: Seg, FilesetResolver } = await import("@mediapipe/tasks-vision");
  const files = await FilesetResolver.forVisionTasks(WASM);
  const make = (modelAssetPath: string) => Seg.createFromOptions(files, { baseOptions: { modelAssetPath, delegate: "CPU" }, outputCategoryMask: true, outputConfidenceMasks: false });
  try {
    return await make(LOCAL_MODEL);
  } catch {
    return make(REMOTE_MODEL);
  }
}

interface ItemState {
  img: HTMLImageElement | null;
  picture: ImageData | null; // the cut-out, SIZE x SIZE
  pixels: number;
  busy: string;
  error: string;
  name: string;
  plural: boolean;
  taste: string;
  type: string;
  temperature: string;
  size: string;
  colours: number;
  quick: boolean;
  kind: string;
  trait: string;
  movement: string;
  sound: string;
  vibe: string;
  content: string;
  cut: HTMLCanvasElement | null; // the photo with its background see-through
  scale: number; // how much of the canvas it fills
  corners: Point[] | null; // while straightening: the corners tapped so far
  takingAway: boolean; // taps take a stray bit off the cut-out instead of cutting out afresh
}

const item: ItemState = { img: null, picture: null, pixels: 0, busy: "", error: "", name: "", plural: false, taste: "neutral", type: "none", temperature: "room", size: "medium", colours: 48, quick: false, cut: null, scale: 1, corners: null, takingAway: false, kind: "food", trait: "not set", movement: "trotting", sound: "", vibe: "not set", content: "not set" };

function photoCanvas(img: HTMLImageElement, w = img.naturalWidth, ht = img.naturalHeight): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = ht;
  const cx = c.getContext("2d", { willReadFrequently: true })!;
  cx.imageSmoothingQuality = "high";
  cx.drawImage(img, 0, 0, w, ht);
  return c;
}

/** The cut-out, fitted on the canvas at its real shape: it's scaled, and never stretched. */
function fitPicture(): void {
  const full = item.cut;
  if (!full) return;
  const data = full.getContext("2d")!.getImageData(0, 0, full.width, full.height);
  let x0 = full.width, x1 = 0, y0 = full.height, y1 = 0;
  for (let y = 0; y < full.height; y++) for (let x = 0; x < full.width; x++) {
    if (data.data[(y * full.width + x) * 4 + 3] >= 128) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  }
  if (x1 < x0) return;
  const bw = x1 - x0 + 1, bh = y1 - y0 + 1, k = (SIZE - 8) * item.scale / Math.max(bw, bh);
  const c = document.createElement("canvas");
  c.width = c.height = SIZE;
  const cx = c.getContext("2d", { willReadFrequently: true })!;
  cx.imageSmoothingQuality = "high";
  if (item.kind === "music") cx.drawImage(full, x0, y0, bw, bh, 0, 0, SIZE, SIZE); // the canvas is the sleeve
  else cx.drawImage(full, x0, y0, bw, bh, (SIZE - bw * k) / 2, (SIZE - bh * k) / 2, bw * k, bh * k);
  item.picture = cx.getImageData(0, 0, SIZE, SIZE);
  liftWhites(item.picture.data);
  item.pixels = 0;
  for (let i = 3; i < item.picture.data.length; i += 4) if (item.picture.data[i] >= 128) item.pixels++;
}

function useCut(full: HTMLCanvasElement): void {
  item.cut = full;
  fitPicture();
}

/** A new photo: already see-through, on a plain background, or else the model's guess at what's in the middle. */
function startPhoto(img: HTMLImageElement, redraw: () => void): void {
  const k = Math.min(1, 1024 / Math.max(img.naturalWidth, img.naturalHeight));
  const full = photoCanvas(img, Math.round(img.naturalWidth * k), Math.round(img.naturalHeight * k));
  const fx = full.getContext("2d")!;
  const data = fx.getImageData(0, 0, full.width, full.height);
  if (hasTransparency(data.data)) {
    useCut(full);
    redraw();
    return;
  }
  const back = plainBackground(data.data, full.width, full.height);
  if (back) {
    for (let i = 0; i < back.length; i++) if (back[i]) data.data[i * 4 + 3] = 0;
    fx.putImageData(data, 0, 0);
    useCut(full);
    redraw();
    return;
  }
  void cutOutAt(0.5, 0.5, redraw);
}

/** The whole photo is the thing: a record sleeve, or a pack photographed flat. */
function useWholePhoto(): void {
  if (!item.img) return;
  const k = Math.min(1, 1024 / Math.max(item.img.naturalWidth, item.img.naturalHeight));
  useCut(photoCanvas(item.img, Math.round(item.img.naturalWidth * k), Math.round(item.img.naturalHeight * k)));
}

/** Four corners tapped: stand the thing upright, flat on, and carry on with that as the whole picture. */
function straighten(q: Point[], redraw: () => void): void {
  const img = item.img!;
  const src = photoCanvas(img);
  const [dw, dh] = quadSize(q, src.width, src.height);
  const out = warpQuad(src.getContext("2d")!.getImageData(0, 0, src.width, src.height).data, src.width, src.height, q, dw, dh);
  const c = document.createElement("canvas");
  c.width = dw;
  c.height = dh;
  c.getContext("2d")!.putImageData(new ImageData(out, dw, dh), 0, 0);
  const flat = new Image();
  flat.onload = () => {
    item.img = flat;
    item.corners = null;
    useCut(c);
    redraw();
  };
  flat.src = c.toDataURL("image/png");
}

/** Cut out what's at (x, y), 0 to 1 across and down the photo. */
async function cutOutAt(x: number, y: number, redraw: () => void): Promise<void> {
  if (!item.img) return;
  const img = item.img;
  item.busy = "Cutting it out…";
  item.error = "";
  redraw();
  try {
    segmenter ??= loadSegmenter();
    const seg = await segmenter;
    const { w, h: ht, labels } = await new Promise<{ w: number; h: number; labels: Uint8Array }>((resolve, reject) => {
      seg.segment(img, { keypoint: { x, y } }, (r) => {
        const mask = r.categoryMask;
        if (!mask) return reject(new Error("no mask"));
        resolve({ w: mask.width, h: mask.height, labels: mask.getAsUint8Array().slice() });
        r.close();
      });
    });
    const keep = keepRegion(labels, w, ht, Math.min(w - 1, Math.floor(x * w)), Math.min(ht - 1, Math.floor(y * ht)));
    const full = photoCanvas(img, w, ht);
    const fx = full.getContext("2d")!;
    const data = fx.getImageData(0, 0, w, ht);
    for (let i = 0; i < keep.length; i++) data.data[i * 4 + 3] = keep[i] ? 255 : 0;
    fx.putImageData(data, 0, 0);
    useCut(full);
  } catch (err) {
    item.error = `Couldn't cut it out (${err instanceof Error ? err.message : err}).`;
  }
  item.busy = "";
  redraw();
}

/** Take away the stray bit at (x, y), 0 to 1 across and down the photo: what the model finds there comes off the
 * cut-out (a corner of a second hot dog, a scrap of plate). */
async function takeAwayAt(x: number, y: number, redraw: () => void): Promise<void> {
  if (!item.img || !item.cut) return;
  const img = item.img;
  item.busy = "Taking it away…";
  item.error = "";
  redraw();
  try {
    segmenter ??= loadSegmenter();
    const seg = await segmenter;
    const { w, h: ht, labels } = await new Promise<{ w: number; h: number; labels: Uint8Array }>((resolve, reject) => {
      seg.segment(img, { keypoint: { x, y } }, (r) => {
        const mask = r.categoryMask;
        if (!mask) return reject(new Error("no mask"));
        resolve({ w: mask.width, h: mask.height, labels: mask.getAsUint8Array().slice() });
        r.close();
      });
    });
    const bit = keepRegion(labels, w, ht, Math.min(w - 1, Math.floor(x * w)), Math.min(ht - 1, Math.floor(y * ht)));
    const cx = item.cut.getContext("2d", { willReadFrequently: true })!;
    const data = cx.getImageData(0, 0, item.cut.width, item.cut.height);
    const got = takeAway(data.data, item.cut.width, item.cut.height, bit, w, ht);
    if (got.refused) item.error = "That would take most of it away. Tap just the stray bit.";
    else if (!got.removed) item.error = "Nothing of the cut-out is there to take away.";
    else {
      cx.putImageData(data, 0, 0);
      useCut(item.cut);
    }
  } catch (err) {
    item.error = `Couldn't take it away (${err instanceof Error ? err.message : err}).`;
  }
  item.busy = "";
  redraw();
}

function pictureCanvas(data: ImageData, colours?: number): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = c.height = SIZE;
  c.className = "item-picture";
  const source = item.quick ? blockPicture(data.data, SIZE, QUICK_PEN) : data.data;
  const shown = colours ? new ImageData(reduceColours(source, colours), SIZE, SIZE) : data;
  c.getContext("2d")!.putImageData(shown, 0, 0);
  return c;
}

function pictureUrl(data: ImageData): string {
  const c = document.createElement("canvas");
  c.width = c.height = SIZE;
  c.getContext("2d")!.putImageData(data, 0, 0);
  return c.toDataURL("image/png");
}

function choose(label: string, value: string, options: [string, string][], set: (v: string) => void): HTMLElement {
  return h("label", { class: "stack small" }, h("span", {}, label),
    h("select", { onchange: (e: Event) => set((e.target as HTMLSelectElement).value) },
      ...options.map(([v, text]) => h("option", { value: v, selected: v === value }, text))));
}

function itemFile(): Record<string, unknown> & { name: string } {
  const about = item.kind === "pet"
    ? { trait: item.trait, movement: item.movement, sound: item.sound.trim() }
    : item.kind === "music"
      ? { content: item.content, vibe: item.vibe }
      : item.kind === "treasure"
      ? { trait: item.trait, vibe: item.vibe }
      : { taste: item.taste, type: item.type, temperature: item.temperature, size: item.size };
  return { schema: "tfb-item", kind: item.kind, name: item.name.trim(), plural: item.plural, ...about, colours: item.colours, smooth: 1, pen: item.quick ? QUICK_PEN : 1, image: pictureUrl(item.picture!) };
}

function save(): void {
  if (!item.picture) return;
  const file = itemFile();
  const a = h("a", { href: URL.createObjectURL(new Blob([JSON.stringify(file)], { type: "application/json" })), download: `${file.name.replace(/[^\w-]+/g, "_") || "item"}.json` }) as HTMLAnchorElement;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60_000); // the app's own window reads it only once you've said where to save it
}

export function renderItemTab(redraw: () => void, onSwitch?: (file: Record<string, unknown> & { name: string }) => void): HTMLElement {
  const input = h("input", { type: "file", accept: "image/*", "aria-label": "Photo of the thing to make", onchange: (e: Event) => {
    const file = (e.target as HTMLInputElement).files?.[0];
    if (!file) return;
    const img = new Image();
    img.onload = () => {
      item.img = img;
      item.picture = null;
      item.corners = null;
      item.takingAway = false;
      item.error = "";
      startPhoto(img, redraw);
    };
    img.onerror = () => { item.error = `Couldn't open ${file.name}. Try a JPEG or PNG.`; redraw(); };
    img.src = URL.createObjectURL(file);
  } });
  const photo = item.img
    ? h("div", { class: "stack" },
        h("img", { src: item.img.src, class: "item-photo", alt: "Your photo. Tap the thing to cut it out.", onclick: (e: MouseEvent) => {
          const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
          const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
          if (item.corners) {
            item.corners.push([x * item.img!.naturalWidth, y * item.img!.naturalHeight]);
            if (item.corners.length === 4) straighten(item.corners, redraw);
            else redraw();
            return;
          }
          void (item.takingAway ? takeAwayAt(x, y, redraw) : cutOutAt(x, y, redraw));
        } }),
        h("p", { class: "small muted", style: "margin:0" }, item.corners
          ? `Tap its ${["top left", "top right", "bottom right", "bottom left"][item.corners.length]} corner.`
          : item.busy || (item.takingAway ? "Tap a stray bit in the photo to take it off the cut-out."
            : "If it cut out the wrong thing, tap what you want in the photo.")),
        h("div", { class: "row" },
          h("button", { class: "small", onclick: () => { item.error = ""; useWholePhoto(); redraw(); } }, "Use the whole photo"),
          h("button", { class: "small", onclick: () => { item.corners = item.corners ? null : []; item.takingAway = false; redraw(); } }, item.corners ? "Cancel" : "Straighten it"),
          item.cut && !item.corners ? h("button", { class: item.takingAway ? "small primary" : "small", onclick: () => { item.takingAway = !item.takingAway; item.error = ""; redraw(); } },
            item.takingAway ? "Done taking away" : "Take a bit away") : null),
        h("p", { class: "small muted", style: "margin:0" }, "Taken at an angle? Straighten it to get its real shape back. It works on flat-fronted things like packs, phones and records."))
    : h("p", { class: "muted", style: "margin:0" }, "Works best with one thing in the photo, in good light.");
  const left = h("div", { class: "card stack" }, h("h2", {}, "1. Add a photo"), input, photo,
    item.error ? h("div", { class: "warnbox" }, item.error) : null);
  if (!item.picture) return h("div", { class: "grid2" }, left);

  const minutes = paintMinutes(item.colours, item.pixels, item.quick ? QUICK_PEN : 1);
  const right = h("div", { class: "stack item-form" },
    h("div", { class: "card stack" },
      h("h2", {}, "2. How it will look"),
      pictureCanvas(item.picture, item.colours),
      h("label", { class: "stack small" }, h("span", {}, `Detail: ${item.colours} colours, about ${minutes} minutes on the Switch`),
        h("input", { type: "range", min: 8, max: 48, step: 4, value: item.colours, "aria-label": "Detail", onchange: (e: Event) => { item.colours = Number((e.target as HTMLInputElement).value); redraw(); } })),
      h("label", { class: "check small" }, h("input", { type: "checkbox", checked: item.quick, onchange: (e: Event) => { item.quick = (e.target as HTMLInputElement).checked; redraw(); } }), h("span", {}, "Quick paint: about half the time, with a blockier picture")),
      choose("Size on the canvas", String(item.scale), [["1", "Fill it"], ["0.75", "Three quarters"], ["0.5", "Half: a small thing"]], (v) => { item.scale = Number(v); fitPicture(); redraw(); })),
    h("div", { class: "card stack" },
      h("h2", {}, "3. Describe it"),
      choose("What is it?", item.kind, KINDS, (v) => {
        item.kind = v; item.trait = "not set"; item.vibe = "not set";
        if (v === "music") { useWholePhoto(); item.scale = 1; fitPicture(); }
        redraw();
      }),
      h("label", { class: "stack small" }, h("span", {}, "Name"),
        h("input", { type: "text", maxlength: 20, value: item.name, placeholder: item.kind === "pet" ? "Rex" : item.kind === "music" ? "My Album" : item.kind === "treasure" ? "Toy Robot" : "Burger", onchange: (e: Event) => { item.name = (e.target as HTMLInputElement).value; redraw(); } })),
      h("label", { class: "check small" }, h("input", { type: "checkbox", checked: item.plural, onchange: (e: Event) => { item.plural = (e.target as HTMLInputElement).checked; } }), h("span", {}, "The name is plural, like Chips")),
      item.kind === "pet"
        ? h("div", { class: "item-fields" },
            choose("Trait", item.trait, TRAITS.map((t) => [t.toLowerCase(), t]), (v) => { item.trait = v; }),
            choose("Movement", item.movement, MOVEMENTS.map((t) => [t.toLowerCase(), t]), (v) => { item.movement = v; }),
            h("label", { class: "stack small" }, h("span", {}, "Sound it makes"),
              h("input", { type: "text", maxlength: 20, value: item.sound, placeholder: "meow", onchange: (e: Event) => { item.sound = (e.target as HTMLInputElement).value; } })))
        : item.kind === "music"
        ? h("div", { class: "item-fields" },
            choose("Content", item.content, CONTENTS.map((t) => [t.toLowerCase(), t]), (v) => { item.content = v; }),
            choose("Kind of music", item.vibe, MUSIC_VIBES.map((t) => [t.toLowerCase(), t]), (v) => { item.vibe = v; }))
        : item.kind === "treasure"
        ? h("div", { class: "item-fields" },
            choose("Trait", item.trait, TREASURE_TRAITS.map((t) => [t.toLowerCase(), t]), (v) => { item.trait = v; }),
            choose("Vibe", item.vibe, VIBES.map((t) => [t.toLowerCase(), t]), (v) => { item.vibe = v; }))
        : h("div", { class: "item-fields" },
            choose("Taste", item.taste, TASTES.map((t) => [t.toLowerCase(), t]), (v) => { item.taste = v; }),
            choose("Type", item.type, TYPES, (v) => { item.type = v; }),
            choose("Temperature", item.temperature, TEMPERATURES, (v) => { item.temperature = v; }),
            choose("Size", item.size, SIZES.map((t) => [t.toLowerCase(), t]), (v) => { item.size = v; })),
      h("div", { class: "row" },
        onSwitch ? h("button", { class: "primary", disabled: !item.name.trim() || !item.picture, onclick: () => onSwitch(itemFile()) }, "Make it on the Switch") : null,
        h("button", { class: onSwitch ? "" : "primary", disabled: !item.name.trim(), onclick: save }, "Save item file")),
      h("p", { class: "small muted", style: "margin:0" }, `In the game, open the Palette House: New creation, ${item.kind === "pet" ? "Treasures, Pets" : item.kind === "music" ? "Treasures, Music" : item.kind === "treasure" ? "Treasures, Anything" : "Food"}, Blank base. Then press Make it on the Switch (or run `, h("code", {}, "tfb item your-file.json"), " in a terminal). It asks before it finishes the item, and your game only keeps it when you save.")));
  return h("div", { class: "grid2" }, left, right);
}
