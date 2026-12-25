// Which of the game's hair sets is closest to the hair in a photo, by outline.
//
// config/part_measures.json holds each set's measurements (tfb measure-parts): how far the hair
// starts and ends along rays from the middle of the Mii's head. The same rays are measured on the
// photo's hair mask, with the photo's face lined up on the Mii's: same midline, eye line, chin and
// face width.

import { LM, type Point } from "./proportions";

export interface HairSet {
  inner: number[];
  outer: number[];
  special: boolean; // buns, pigtails and so on, which an outline can't tell from something else
  curly: boolean;
  bold: boolean; // curly or spiky: big looks that match any big hair's outline
}

export interface HairTable {
  frame: { width: number; height: number; centre_x: number; centre_y: number; eye_y: number; chin_y: number; half_width: number };
  angles: number;
  max_radius: number;
  step: number;
  hair: Record<string, HairSet>;
  // Fringes and backs chosen separately, measured facing forwards. Missing without those pictures.
  fringe?: Record<string, HairPiece>;
  back?: Record<string, HairPiece>;
}

export interface HairPiece {
  inner: number[];
  outer: number[];
  plain: boolean; // tidy enough to pair up automatically
  long?: boolean; // a fringe that reaches down the sides without covering half the face
}

export interface PhotoHair {
  inner: number[];
  outer: number[];
  known: number[]; // how far along each ray the photo goes
  area: number; // hair area as a share of the Mii's head (0 = none)
  look?: "curly" | "smooth"; // from the hair's own texture (hairLook), when there's enough hair to tell
  turned?: boolean; // the head is turned, so the hairline's height can't be trusted
}

export interface HairMatch {
  option: number;
  score: number;
}

export type HairTexture = "any" | "straight" | "curly";

// Below this share of the head there's no hair to speak of: a bald head.
export const BALD_AREA = 0.04;
// Most hair isn't curly or spiky, and the game's sets of those are wide, so they fit any big hair's outline.
const BOLD_PENALTY = 0.12;
// Strands that don't line up are curls (hairCoherence), and strands that do are smooth hair. Between
// the two it could be either, so the outline decides as usual. Checked by eye on portraits with a lot
// of hair (see docs/making-characters.md).
const CURLY_BELOW = 0.58;
const SMOOTH_FROM = 0.63;
// How much hair a reading needs, in face half-widths squared, well inside the hair mask. A short cut's
// strip of hair is too thin to read, and smoothness needs more of it than curls: dark, short hair shows
// little texture of any kind.
const CURLY_AREA = 2;
const SMOOTH_AREA = 2.5;
// How much a hairline in the wrong place counts: a fringe on someone without one stands out.
const HAIRLINE_WEIGHT = 0.25;
// Likewise hair down the sides of the head where the photo has none, a small area that's easy to see:
// a bob on someone whose ears show. Checked by eye on 176 portraits (see docs/making-characters.md).
const SIDE_WEIGHT = 0.3;

export function photoHair(lm: Point[], labels: Uint8Array, maskW: number, maskH: number, hairClass: number, aspect: number, t: HairTable): PhotoHair {
  // Landmarks are normalised; work in units where one x unit and one y unit are the same length.
  const p = (i: number) => ({ x: lm[i].x * aspect, y: lm[i].y });
  const eyeL = { x: (p(LM.leftEyeOuter).x + p(LM.leftEyeInner).x) / 2, y: (p(LM.leftEyeOuter).y + p(LM.leftEyeInner).y) / 2 };
  const eyeR = { x: (p(LM.rightEyeOuter).x + p(LM.rightEyeInner).x) / 2, y: (p(LM.rightEyeOuter).y + p(LM.rightEyeInner).y) / 2 };
  const eye = { x: (eyeL.x + eyeR.x) / 2, y: (eyeL.y + eyeR.y) / 2 };
  const len = Math.hypot(eyeR.x - eyeL.x, eyeR.y - eyeL.y) || 1;
  const u = { x: (eyeR.x - eyeL.x) / len, y: (eyeR.y - eyeL.y) / len };
  const v = u.x >= 0 ? { x: -u.y, y: u.x } : { x: u.y, y: -u.x }; // points down the face
  const dot = (a: { x: number; y: number }, b: { x: number; y: number }) => a.x * b.x + a.y * b.y;
  const sub = (a: { x: number; y: number }, b: { x: number; y: number }) => ({ x: a.x - b.x, y: a.y - b.y });
  const chinDrop = dot(sub(p(LM.chin), eye), v);
  const cheekL = p(LM.leftCheek), cheekR = p(LM.rightCheek);
  const halfW = Math.abs(dot(sub(cheekR, cheekL), u)) / 2;
  const midline = dot(sub({ x: (cheekL.x + cheekR.x) / 2, y: (cheekL.y + cheekR.y) / 2 }, eye), u);
  const f = t.frame;
  const sx = halfW / f.half_width, sy = chinDrop / (f.chin_y - f.eye_y);

  const inner: number[] = [], outer: number[] = [], known: number[] = [];
  let area = 0;
  for (let a = 0; a < t.angles; a++) {
    const theta = (2 * Math.PI * a) / t.angles;
    let first = 0, last = 0, reach = t.max_radius;
    for (let r = 4; r < t.max_radius; r += t.step) {
      const fx = f.centre_x + r * Math.sin(theta), fy = f.centre_y - r * Math.cos(theta);
      const dx = (fx - f.centre_x) * sx + midline, dy = (fy - f.eye_y) * sy;
      const px = (eye.x + dx * u.x + dy * v.x) / aspect, py = eye.y + dx * u.y + dy * v.y;
      if (px < 0 || py < 0 || px >= 1 || py >= 1 || fx < 0 || fy < 0 || fx >= f.width || fy >= f.height) { reach = r; break; }
      if (labels[Math.floor(py * maskH) * maskW + Math.floor(px * maskW)] === hairClass) {
        if (!first) first = r;
        last = r + t.step;
        area += r * t.step;
      }
    }
    inner.push(first); outer.push(last); known.push(reach);
  }
  const head = (f.half_width * (f.chin_y - f.eye_y)) * Math.PI;
  return { inner, outer, known, area: (area * (2 * Math.PI)) / t.angles / head };
}

/** How much two sets of rays overlap: 0 to 1, comparing only as far as the photo goes. */
export function overlap(a: { inner: number[]; outer: number[]; known?: number[] }, b: { inner: number[]; outer: number[] }): number {
  let both = 0, either = 0;
  for (let i = 0; i < a.inner.length; i++) {
    const k = a.known?.[i] ?? Infinity;
    const ai = Math.min(a.inner[i], k), ao = Math.min(a.outer[i], k), bi = Math.min(b.inner[i], k), bo = Math.min(b.outer[i], k);
    const sa = ao * ao - ai * ai, sb = bo * bo - bi * bi;
    const lo = Math.max(ai, bi), hi = Math.min(ao, bo);
    const shared = hi > lo ? hi * hi - lo * lo : 0;
    both += shared;
    either += sa + sb - shared;
  }
  return either > 0 ? both / either : 0;
}

/** Below this share of the head hair is short, and the sets look more natural than a fringe and a back. */
export const LONG_AREA = 0.8;
/** A fringe and back has to beat the best set by this much: a set is one drawing, made to go together. */
const COMBO_GAIN = 0.03;
/**
 * A hairline nearer the middle of the head than this has real hair on the forehead. Above it, only a long fringe goes
 * with a long back: on the Switch, the short ones drew a band across foreheads that had none.
 */
const LOW_HAIRLINE = 70;

/** How far up the hairline sits at the top of the forehead, within 25 degrees of straight up. 0 if there's none. */
export function hairlineHeight(photo: { inner: number[] }): number {
  const n = photo.inner.length, reach = Math.floor((n * 25) / 360), v: number[] = [];
  for (let k = -reach; k <= reach; k++) {
    const x = photo.inner[(k + n) % n];
    if (x) v.push(x);
  }
  v.sort((a, b) => a - b);
  return v.length ? (v[Math.floor((v.length - 1) / 2)] + v[Math.ceil((v.length - 1) / 2)]) / 2 : 0;
}

export interface HairCombo {
  fringe: number;
  back: number;
  score: number;
}

/**
 * The closest plain fringe and back together, for long hair that isn't clearly curly, if it beats the
 * best set. Null otherwise. The game draws both, so their rays are the two laid together.
 */
export function matchCombo(photo: PhotoHair, t: HairTable, bestSet: number, texture: HairTexture = "any"): HairCombo | null {
  if (!t.fringe || !t.back || photo.area < LONG_AREA || texture === "curly" || (texture === "any" && photo.look === "curly")) return null;
  let best: HairCombo | null = null;
  const openForehead = photo.turned || hairlineHeight(photo) >= LOW_HAIRLINE;
  for (const [f, fringe] of Object.entries(t.fringe)) {
    if (!fringe.plain || (openForehead && !fringe.long)) continue;
    for (const [b, back] of Object.entries(t.back)) {
      if (!back.plain) continue;
      const inner = fringe.inner.map((x, i) => (x && back.inner[i] ? Math.min(x, back.inner[i]) : x || back.inner[i]));
      const outer = fringe.outer.map((x, i) => Math.max(x, back.outer[i]));
      const score = overlap(photo, { inner, outer }) - HAIRLINE_WEIGHT * hairlineGap(photo, { inner }) - SIDE_WEIGHT * sideExcess(photo, { outer });
      if (!best || score > best.score) best = { fringe: Number(f), back: Number(b), score };
    }
  }
  return best && best.score >= bestSet + COMBO_GAIN ? best : null;
}

/** How far apart two hairlines are across the forehead, within 50 degrees of straight up: 1 = 100 px. */
export function hairlineGap(a: { inner: number[] }, b: { inner: number[] }): number {
  const n = a.inner.length, reach = Math.floor((n * 50) / 360);
  let sum = 0, count = 0;
  for (let k = -reach; k <= reach; k++) {
    const i = (k + n) % n;
    const x = a.inner[i], y = b.inner[i];
    sum += x && y ? Math.abs(x - y) : x || y ? 100 : 0;
    count++;
  }
  return sum / count / 100;
}

/** The closest of a few back pieces, to go behind a painted face so the head isn't bald from behind. */
export function closestBack(photo: PhotoHair, t: HairTable, options: number[]): number {
  let best = options[0], score = -Infinity;
  for (const o of options) {
    const back = t.back?.[String(o)];
    if (!back) continue;
    const s = overlap(photo, back) - SIDE_WEIGHT * sideExcess(photo, back);
    if (s > score) { score = s; best = o; }
  }
  return best;
}

/** How far a set's hair reaches past the photo's beside the face, from just above the eye line to the jaw: 1 = 100 px. */
export function sideExcess(photo: { outer: number[]; known?: number[] }, set: { outer: number[] }): number {
  const n = photo.outer.length;
  let sum = 0, count = 0;
  for (let i = 0; i < n; i++) {
    const deg = (i * 360) / n, away = Math.min(deg, 360 - deg);
    if (away < 80 || away > 135) continue;
    const k = photo.known?.[i] ?? Infinity;
    sum += Math.max(0, Math.min(set.outer[i], k) - Math.min(photo.outer[i], k));
    count++;
  }
  return count ? sum / count / 100 : 0;
}

/**
 * The closest hair sets, best first. With next to no hair, bald comes first, and any hair there is
 * (the sides of a balding head, say) still gets its closest sets after it.
 */
export function matchHair(photo: PhotoHair, t: HairTable, texture: HairTexture = "any", n = 5): HairMatch[] {
  if (photo.area === 0) return [{ option: 0, score: 1 }];
  const out: HairMatch[] = [];
  for (const [id, set] of Object.entries(t.hair)) {
    const option = Number(id);
    if (option === 0 || set.special) continue;
    if (texture === "straight" && set.curly) continue;
    if (texture === "curly" && !set.curly) continue;
    if (texture === "any" && photo.look === "smooth" && set.bold) continue;
    if (texture === "any" && photo.look === "curly" && !set.curly) continue;
    const penalty = texture === "any" && !photo.look && set.bold ? BOLD_PENALTY : 0;
    out.push({ option, score: overlap(photo, set) - penalty - HAIRLINE_WEIGHT * hairlineGap(photo, set) - SIDE_WEIGHT * sideExcess(photo, set) });
  }
  out.sort((a, b) => b.score - a.score);
  if (photo.area < BALD_AREA) return [{ option: 0, score: 1 }, ...out.slice(0, n - 1)];
  return out.slice(0, n);
}

/**
 * How well the hair's strands line up, from 0 (they run every way: curls) to 1 (all one way: sleek).
 * A structure tensor over the lightness inside the hair mask, well away from its edges, at sizes set by
 * the face rather than the photo. The result's `area` says how much hair it's based on, in face
 * half-widths squared. Null when there's almost none.
 */
export function hairCoherence(rgba: ArrayLike<number>, width: number, height: number, labels: Uint8Array, maskW: number, maskH: number, hairClass: number, faceHalfWidth: number): { coherence: number; area: number } | null {
  // Work at about 100 px per face half-width, averaging pixels down: fine detail above that is noise.
  const step = Math.max(1, Math.round(faceHalfWidth / 100));
  const w = Math.floor(width / step), h = Math.floor(height / step), hw = faceHalfWidth / step;
  if (w < 8 || h < 8 || hw < 8) return null;
  const L = new Float32Array(w * h), hair = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let sum = 0;
    for (let j = 0; j < step; j++) for (let i = 0; i < step; i++) {
      const k = ((y * step + j) * width + x * step + i) * 4;
      sum += 0.2126 * rgba[k] + 0.7152 * rgba[k + 1] + 0.0722 * rgba[k + 2];
    }
    L[y * w + x] = 116 * Math.cbrt(sum / (step * step) / 255) - 16; // close enough to Lab's L here
    const mx = Math.min(maskW - 1, Math.floor(((x + 0.5) / w) * maskW)), my = Math.min(maskH - 1, Math.floor(((y + 0.5) / h) * maskH));
    hair[y * w + x] = labels[my * maskW + mx] === hairClass ? 1 : 0;
  }
  const inner = erode(hair, w, h, Math.max(1, Math.floor(hw * 0.05)));
  const smooth = blur(L, w, h, hw * 0.025);
  const gx = new Float32Array(w * h), gy = new Float32Array(w * h);
  for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
    const k = y * w + x;
    gx[k] = smooth[k + 1] - smooth[k - 1];
    gy[k] = smooth[k + w] - smooth[k - w];
  }
  const s = hw * 0.12;
  const xx = blur(gx.map((v) => v * v), w, h, s), yy = blur(gy.map((v) => v * v), w, h, s);
  const xy = blur(gx.map((v, k) => v * gy[k]), w, h, s);
  const values: number[] = [];
  for (let k = 0; k < w * h; k++) if (inner[k]) values.push(Math.hypot(xx[k] - yy[k], 2 * xy[k]) / (xx[k] + yy[k] + 1e-3));
  if (values.length < 50) return null;
  values.sort((a, b) => a - b);
  return { coherence: values[Math.floor(values.length / 2)], area: values.length / (hw * hw) };
}

/** Curly or smooth from hairCoherence's reading, or nothing when it can't tell. */
export function hairLook(reading: { coherence: number; area: number } | null): "curly" | "smooth" | undefined {
  if (!reading) return undefined;
  if (reading.coherence < CURLY_BELOW && reading.area >= CURLY_AREA) return "curly";
  if (reading.coherence >= SMOOTH_FROM && reading.area >= SMOOTH_AREA) return "smooth";
  return undefined;
}

function erode(mask: Uint8Array, w: number, h: number, r: number): Uint8Array {
  const pass = (src: Uint8Array, along: number, across: number, stride: number, line: number) => {
    const out = new Uint8Array(src.length);
    for (let l = 0; l < across; l++) {
      let run = 0;
      for (let i = 0; i < along; i++) {
        run = src[l * line + i * stride] ? run + 1 : 0;
        if (run > 2 * r) out[l * line + (i - r) * stride] = 1;
      }
    }
    return out;
  };
  return pass(pass(mask, w, h, 1, w), h, w, w, 1);
}

function blur(src: Float32Array, w: number, h: number, sigma: number): Float32Array {
  const r = Math.max(1, Math.ceil(sigma * 3));
  const kernel = Array.from({ length: 2 * r + 1 }, (_, i) => Math.exp(-((i - r) ** 2) / (2 * sigma * sigma)));
  const total = kernel.reduce((a, b) => a + b, 0);
  const pass = (a: Float32Array, along: number, across: number, stride: number, line: number) => {
    const out = new Float32Array(a.length);
    for (let l = 0; l < across; l++) for (let i = 0; i < along; i++) {
      let sum = 0;
      for (let j = -r; j <= r; j++) sum += a[l * line + Math.min(along - 1, Math.max(0, i + j)) * stride] * kernel[j + r];
      out[l * line + i * stride] = sum / total;
    }
    return out;
  };
  return pass(pass(src, w, h, 1, w), h, w, w, 1);
}
