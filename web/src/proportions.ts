// Face proportions from MediaPipe Face Landmarker points (478 landmarks, normalised x/y).
// Pure maths so it can be unit-tested without a browser.

import { rgbToLab } from "./colour";

export interface Point {
  x: number;
  y: number;
  z?: number;
}

// Landmark indices (MediaPipe canonical face mesh).
export const LM = {
  forehead: 10,
  chin: 152,
  leftCheek: 234, // subject's right side of the image
  rightCheek: 454,
  jawLeft: 172,
  jawRight: 397,
  leftEyeOuter: 33,
  leftEyeInner: 133,
  leftEyeTop: 159,
  leftEyeBottom: 145,
  rightEyeInner: 362,
  rightEyeOuter: 263,
  rightEyeTop: 386,
  rightEyeBottom: 374,
  leftIris: 468,
  rightIris: 473,
  noseBridge: 168,
  noseTip: 1,
  noseBottom: 2,
  noseLeft: 129,
  noseRight: 358,
  mouthLeft: 61,
  mouthRight: 291,
  upperLip: 13,
  lowerLip: 14,
  upperLipTop: 0,
  lowerLipBottom: 17,
  leftBrowTop: 105,
  rightBrowTop: 334,
  leftBrowInner: 107,
  rightBrowInner: 336,
  leftCheekPatch: 50,
  rightCheekPatch: 280,
} as const;

// Brow outlines, outer end to inner end: upper edge and the matching lower-edge points.
export const BROWS = {
  left: { upper: [70, 63, 105, 66, 107], lower: [46, 53, 52, 65, 55] },
  right: { upper: [300, 293, 334, 296, 336], lower: [276, 283, 282, 295, 285] },
} as const;

// The lips' outer and inner outlines, matching point for point.
const LIP_OUTER = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146] as const;
const LIP_INNER = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95] as const;

// The face outline, round from the top of the forehead.
export const FACE_OVAL = [
  10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150,
  136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109,
] as const;

/** Width of a closed outline along the horizontal line at y (0 if the line misses it). */
function widthAt(poly: Point[], y: number): number {
  let lo = Infinity, hi = -Infinity;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i], b = poly[(i + 1) % poly.length];
    if (a.y === b.y || (a.y - y) * (b.y - y) > 0) continue;
    const x = a.x + ((y - a.y) * (b.x - a.x)) / (b.y - a.y);
    lo = Math.min(lo, x);
    hi = Math.max(hi, x);
  }
  return hi > lo ? hi - lo : 0;
}

export interface Proportions {
  faceAspect: number; // width / height
  jawAngle: number; // degrees at the chin between the two jaw points; smaller = pointier
  jawWidthRatio: number; // jaw width / cheek width
  jawTaper: number; // outline width 85% and 95% of the way from the eyes to the chin / width at the eyes
  eyeSpacing: number; // inner-eye distance / face width
  eyeSize: number; // average eye width / face width
  eyeOpenness: number; // eye height / eye width
  eyeTilt: number; // degrees; positive = outer corners higher
  noseLength: number; // bridge->bottom / face height
  noseWidth: number; // nose width / face width
  mouthWidth: number; // mouth width / face width
  lipFullness: number; // upper + lower lip thickness (not the gap of an open mouth) / mouth width
  browHeight: number; // brow-to-eye gap / face height
  eyeHeight: number; // eye line position from top of face (0-1)
  mouthHeight: number; // mouth position from top (0-1)
  browTilt: number; // degrees; positive = outer ends higher than inner ends
  browArch: number; // how far the upper edge rises above the line between its ends / brow length
  browLength: number; // brow length / face width
  browGap: number; // distance between the inner ends / face width
  // From the image (NaN until imageMeasures fills them in):
  browThickness: number; // brow hair thickness / face height
  browContrast: number; // how much darker the brows are than the forehead, relative to its lightness
  browWeight: number; // thickness x contrast x 100: how heavy the brows look
  teeth: number; // lightness between the lips minus the lips' own (high = teeth showing)
  lipRed: number; // how much redder the lips are than the cheeks (high = lipstick)
  // Beard: how much darker than the upper cheeks (lightness) and how textured (x the cheeks' texture)
  // the jaw sides, chin and the strip above the upper lip are.
  beardJawDark: number;
  beardJawTexture: number;
  beardChinDark: number;
  beardMouthDark: number;
  // Hair is greyer than skin, and shadow isn't, so how much colour each patch loses helps tell them apart.
  beardBandDark: number; // the two halves of the strip above the upper lip, skipping the nostrils: darker than the cheeks
  beardBandChroma: number; // ... and how much less colourful
  beardBandSide: number; // ... and how much darker than the skin level with it, beyond the mouth's corners
  beardChinChroma: number;
  beardJawChroma: number;
  // Glasses: a frame is a thin line across the skin, so lightness profiles across the places a frame
  // goes (under each eye, the bridge, each temple) jump away from their running median.
  glassesPeak: number; // the median of the five profiles' biggest jumps
  glassesBridge: number; // the bridge's jump on its own: some frames only show there
  // Expression, from the landmarks:
  mouthGap: number; // gap between the lips / mouth width
  mouthLift: number; // how far the mouth corners sit above the lips' centre / mouth width (smile)
}

const dist = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);
const mid = (a: Point, b: Point): Point => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

/** `aspect` = image width / height, so normalised x and y are comparable. */
export function computeProportions(points: Point[], aspect = 1): Proportions {
  const p = (i: number): Point => ({ x: points[i].x * aspect, y: points[i].y });
  const faceW = dist(p(LM.leftCheek), p(LM.rightCheek));
  const top = p(LM.forehead), chin = p(LM.chin);
  const faceH = dist(top, chin);

  const jl = p(LM.jawLeft), jr = p(LM.jawRight);
  const v1 = { x: jl.x - chin.x, y: jl.y - chin.y };
  const v2 = { x: jr.x - chin.x, y: jr.y - chin.y };
  const cos = (v1.x * v2.x + v1.y * v2.y) / (Math.hypot(v1.x, v1.y) * Math.hypot(v2.x, v2.y));
  const jawAngle = (Math.acos(Math.max(-1, Math.min(1, cos))) * 180) / Math.PI;

  const lw = dist(p(LM.leftEyeOuter), p(LM.leftEyeInner));
  const rw = dist(p(LM.rightEyeOuter), p(LM.rightEyeInner));
  const lh = dist(p(LM.leftEyeTop), p(LM.leftEyeBottom));
  const rh = dist(p(LM.rightEyeTop), p(LM.rightEyeBottom));

  // Tilt: undo head roll (line between inner corners), then measure how far each
  // outer corner sits above its inner corner. y grows downwards, hence inner - outer.
  const li = p(LM.leftEyeInner), ri = p(LM.rightEyeInner);
  const roll = Math.atan2(ri.y - li.y, ri.x - li.x);
  const unroll = (q: Point): Point => ({
    x: q.x * Math.cos(-roll) - q.y * Math.sin(-roll),
    y: q.x * Math.sin(-roll) + q.y * Math.cos(-roll),
  });
  const tiltOf = (inner: Point, outer: Point) => {
    const a = unroll(inner), b = unroll(outer);
    return (Math.atan2(a.y - b.y, Math.abs(b.x - a.x)) * 180) / Math.PI;
  };
  const eyeTilt = (tiltOf(li, p(LM.leftEyeOuter)) + tiltOf(ri, p(LM.rightEyeOuter))) / 2;

  const eyeLine = mid(mid(p(LM.leftEyeTop), p(LM.leftEyeBottom)), mid(p(LM.rightEyeTop), p(LM.rightEyeBottom)));
  const browLine = mid(p(LM.leftBrowTop), p(LM.rightBrowTop));
  const mouthMid = mid(p(LM.upperLip), p(LM.lowerLip));
  const mouthW = dist(p(LM.mouthLeft), p(LM.mouthRight));

  // Brows: tilt after undoing head roll, arch of the upper edge, length and the gap between them.
  const brow = (side: "left" | "right") => {
    const up = BROWS[side].upper.map((i) => unroll(p(i)));
    const outer = up[0], inner = up[up.length - 1];
    const len = Math.abs(inner.x - outer.x);
    const tilt = (Math.atan2(inner.y - outer.y, len) * 180) / Math.PI;
    let arch = 0;
    for (const q of up.slice(1, -1)) {
      const t = (q.x - outer.x) / (inner.x - outer.x);
      arch = Math.max(arch, outer.y + t * (inner.y - outer.y) - q.y);
    }
    return { tilt, arch: arch / len, len };
  };
  const bl = brow("left"), br = brow("right");

  // Jaw taper: how wide the face outline stays near the chin (low = pointed chin, high = square jaw).
  const oval = FACE_OVAL.map((i) => unroll(p(i)));
  const eyeY = (unroll(p(LM.leftEyeOuter)).y + unroll(p(LM.rightEyeOuter)).y) / 2;
  const chinY = unroll(chin).y;
  const eyeWidth = widthAt(oval, eyeY);
  const jawTaper = eyeWidth
    ? (widthAt(oval, eyeY + 0.85 * (chinY - eyeY)) + widthAt(oval, eyeY + 0.95 * (chinY - eyeY))) / 2 / eyeWidth
    : NaN;

  return {
    faceAspect: faceW / faceH,
    jawAngle,
    jawWidthRatio: dist(jl, jr) / faceW,
    jawTaper,
    eyeSpacing: dist(p(LM.leftEyeInner), p(LM.rightEyeInner)) / faceW,
    eyeSize: (lw + rw) / 2 / faceW,
    eyeOpenness: (lh + rh) / (lw + rw),
    eyeTilt,
    noseLength: dist(p(LM.noseBridge), p(LM.noseBottom)) / faceH,
    noseWidth: dist(p(LM.noseLeft), p(LM.noseRight)) / faceW,
    mouthWidth: mouthW / faceW,
    lipFullness: (dist(p(LM.upperLipTop), p(LM.upperLip)) + dist(p(LM.lowerLip), p(LM.lowerLipBottom))) / mouthW,
    browHeight: (eyeLine.y - browLine.y) / faceH,
    eyeHeight: (eyeLine.y - top.y) / faceH,
    mouthHeight: (mouthMid.y - top.y) / faceH,
    browTilt: (bl.tilt + br.tilt) / 2,
    browArch: (bl.arch + br.arch) / 2,
    browLength: (bl.len + br.len) / 2 / faceW,
    browGap: dist(p(BROWS.left.upper[4]), p(BROWS.right.upper[4])) / faceW,
    browThickness: NaN,
    browContrast: NaN,
    browWeight: NaN,
    teeth: NaN,
    lipRed: NaN,
    beardJawDark: NaN,
    beardJawTexture: NaN,
    beardChinDark: NaN,
    beardMouthDark: NaN,
    beardBandDark: NaN,
    beardBandChroma: NaN,
    beardBandSide: NaN,
    beardChinChroma: NaN,
    beardJawChroma: NaN,
    glassesPeak: NaN,
    glassesBridge: NaN,
    mouthGap: dist(p(LM.upperLip), p(LM.lowerLip)) / mouthW,
    mouthLift: (mouthMid.y - (p(LM.mouthLeft).y + p(LM.mouthRight).y) / 2) / mouthW,
  };
}

/**
 * The measures that need the pixels: brow thickness and contrast, and whether teeth show.
 *
 * Brows: in 9 columns along each brow (guided by the landmark outline, which sits too low and thin
 * to measure from directly), lightness is smoothed sideways so separate hairs merge, the forehead
 * above is the skin reference, and the dark run nearest the landmark band is the brow. Worked out on
 * 39 labelled portraits (2026-11-03); see config/mapping.yaml.
 */
export function imageMeasures(
  points: Point[], data: Uint8ClampedArray, width: number, height: number,
  found?: { browPoints?: { x: number; y: number }[]; moustachePoints?: { x: number; y: number }[]; chinPoints?: { x: number; y: number }[] }, // filled with the brow centres (photo pixels), for sampling their colour, and the moustache and chin patches
):
  Pick<Proportions, "browThickness" | "browContrast" | "browWeight" | "teeth" | "lipRed" | "beardJawDark" | "beardJawTexture" | "beardChinDark" | "beardMouthDark" | "beardBandDark" | "beardBandChroma" | "beardBandSide" | "beardChinChroma" | "beardJawChroma" | "glassesPeak" | "glassesBridge"> {
  // Work at about 700 px wide, as the measures were tuned: a virtual pixel averages a block of real ones.
  const scale = Math.min(1, 700 / width);
  const vw = Math.round(width * scale), vh = Math.round(height * scale);
  const block = Math.max(1, Math.round(1 / scale));
  const cache = new Map<number, [number, number, number]>();
  const lab = (x: number, y: number): [number, number, number] | null => {
    const xi = Math.round(x), yi = Math.round(y);
    if (xi < 0 || yi < 0 || xi >= vw || yi >= vh) return null;
    const key = yi * vw + xi;
    let v = cache.get(key);
    if (v === undefined) {
      let r = 0, g = 0, b = 0, n = 0;
      const x0 = Math.floor(xi / scale), y0 = Math.floor(yi / scale);
      for (let yy = y0; yy < Math.min(height, y0 + block); yy++)
        for (let xx = x0; xx < Math.min(width, x0 + block); xx++) {
          const o = (yy * width + xx) * 4; r += data[o]; g += data[o + 1]; b += data[o + 2]; n++;
        }
      v = n ? rgbToLab([r / n, g / n, b / n]) : [NaN, NaN, NaN];
      cache.set(key, v);
    }
    return v;
  };
  const L = (x: number, y: number) => lab(x, y)?.[0] ?? NaN;
  const px = (i: number) => ({ x: points[i].x * vw, y: points[i].y * vh });
  const median = (v: number[]) => { const s = v.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : NaN; };
  const along = (pts: { x: number; y: number }[], t: number) => {
    const n = pts.length - 1, i = Math.min(Math.floor(t * n), n - 1), f = t * n - i;
    return { x: pts[i].x + f * (pts[i + 1].x - pts[i].x), y: pts[i].y + f * (pts[i + 1].y - pts[i].y) };
  };

  const thick: number[] = [], contrast: number[] = [];
  const browPoints: { x: number; y: number }[] = [];
  for (const side of ["left", "right"] as const) {
    const up = BROWS[side].upper.map(px), lo = BROWS[side].lower.map(px);
    const span = Math.max(3, median(up.map((u, k) => lo[k].y - u.y)));
    const half = Math.max(2, Math.floor(span * 0.7));
    const smooth = (x: number, y: number) => {
      let s = 0, n = 0;
      for (let xx = Math.floor(x) - half; xx <= Math.floor(x) + half; xx++) { const v = L(xx, y); if (Number.isFinite(v)) { s += v; n++; } }
      return n ? s / n : NaN;
    };
    for (let k = 0; k < 9; k++) {
      const t = 0.1 + (0.8 * k) / 8;
      const u = along(up, t), d = along(lo, t);
      const x = (u.x + d.x) / 2;
      const y0 = Math.floor(u.y - 2.2 * span), y1 = Math.floor(d.y + 0.6 * span);
      const col: number[] = [];
      for (let y = y0; y <= y1; y++) col.push(smooth(x, y));
      const forehead = col.slice(0, Math.max(2, Math.floor(0.2 * col.length))).filter(Number.isFinite);
      if (!forehead.length) continue;
      const skin = median(forehead);
      const darkest = Math.min(...col.filter(Number.isFinite));
      if (skin - darkest < 6) { thick.push(0); contrast.push(0); continue; }
      const cut = skin - 0.5 * (skin - darkest);
      const dark = col.map((v) => v < cut);
      for (let i = 1; i < dark.length - 2; i++) if (!dark[i] && dark[i - 1] && (dark[i + 1] || dark[i + 2])) dark[i] = true;
      const runs: [number, number][] = [];
      let start = -1;
      dark.concat([false]).forEach((v, i) => {
        if (v && start < 0) start = i;
        if (!v && start >= 0) { runs.push([start, i - 1]); start = -1; }
      });
      if (!runs.length) { thick.push(0); contrast.push(0); continue; }
      const band = (u.y + d.y) / 2 - y0;
      const away = (r: [number, number]) => (r[0] <= band && band <= r[1] ? 0 : Math.min(Math.abs(r[0] - band), Math.abs(r[1] - band)));
      const [a, b] = runs.reduce((best, r) => (away(r) < away(best) ? r : best));
      thick.push(b - a + 1);
      browPoints.push({ x: x / scale, y: (y0 + (a + b) / 2) / scale });
      contrast.push((skin - median(col.slice(a, b + 1))) / Math.max(skin, 1));
    }
  }
  const faceH = Math.hypot(px(LM.forehead).x - px(LM.chin).x, px(LM.forehead).y - px(LM.chin).y);
  const browThickness = thick.length ? median(thick) / faceH : NaN;
  if (found) found.browPoints = browPoints;
  const browContrast = contrast.length ? median(contrast) : NaN;

  // Teeth: the lightness of a strip between the lips against the upper lip's.
  const mw = Math.hypot(px(LM.mouthLeft).x - px(LM.mouthRight).x, px(LM.mouthLeft).y - px(LM.mouthRight).y);
  const cx = (px(LM.upperLip).x + px(LM.lowerLip).x) / 2, cy = (px(LM.upperLip).y + px(LM.lowerLip).y) / 2;
  const inner: number[] = [];
  for (let dx = -0.2 * mw; dx < 0.2 * mw; dx += 2) for (const dy of [-1, 0, 1]) inner.push(L(cx + dx, cy + dy));
  const lip = L(px(LM.upperLipTop).x, (px(LM.upperLipTop).y + px(LM.upperLip).y) / 2);

  // Lipstick: the middle of the lips against the cheeks, on the red-green axis. It doesn't depend on
  // how bright the face is, but dark or plum lipstick on darker skin barely shows on it.
  const lipPts = LIP_OUTER.map((o, i) => ({ x: (px(o).x + px(LIP_INNER[i]).x) / 2, y: (px(o).y + px(LIP_INNER[i]).y) / 2 }));
  const rFace = 0.035 * Math.hypot(px(LM.leftCheek).x - px(LM.rightCheek).x, px(LM.leftCheek).y - px(LM.rightCheek).y);
  const cheekRed: number[] = [];
  for (const i of [50, 280, 205, 425]) {
    const reds: number[] = [];
    for (let dx = -rFace; dx <= rFace; dx += Math.max(1, rFace / 4)) for (let dy = -rFace; dy <= rFace; dy += Math.max(1, rFace / 4)) reds.push(lab(px(i).x + dx, px(i).y + dy)?.[1] ?? NaN);
    cheekRed.push(median(reds));
  }
  const lipRed = median(lipPts.map((q) => lab(q.x, q.y)?.[1] ?? NaN)) - median(cheekRed);

  // Beard: compare patches of the lower face with the upper cheeks, which a beard doesn't reach.
  // Stubble and beards are rougher than skin (texture); dense dark beards are much darker.
  const fw = Math.hypot(px(LM.leftCheek).x - px(LM.rightCheek).x, px(LM.leftCheek).y - px(LM.rightCheek).y);
  const disc = (c: { x: number; y: number }, r: number) => {
    const out: { x: number; y: number }[] = [];
    const st = Math.max(1, Math.floor(r / 8));
    for (let dx = -r; dx <= r; dx += st) for (let dy = -r; dy <= r; dy += st) if (dx * dx + dy * dy <= r * r) out.push({ x: c.x + dx, y: c.y + dy });
    return out;
  };
  const grid = (x0: number, x1: number, y0: number, y1: number, n = 12) => {
    const out: { x: number; y: number }[] = [];
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) out.push({ x: x0 + ((x1 - x0) * i) / (n - 1), y: y0 + ((y1 - y0) * j) / (n - 1) });
    return out;
  };
  const toward = (a: { x: number; y: number }, b: { x: number; y: number }) => ({ x: a.x * 0.75 + b.x * 0.25, y: a.y * 0.75 + b.y * 0.25 });
  const texture = (pts: { x: number; y: number }[]) => {
    const t: number[] = [];
    for (const q of pts) {
      const a = L(Math.floor(q.x), Math.floor(q.y)), r = L(Math.floor(q.x) + 1, Math.floor(q.y)), d = L(Math.floor(q.x), Math.floor(q.y) + 1);
      if (Number.isFinite(a) && Number.isFinite(r) && Number.isFinite(d)) t.push(Math.abs(a - r) + Math.abs(a - d));
    }
    return t.length ? t.reduce((x, y) => x + y, 0) / t.length : NaN;
  };
  const lightness = (pts: { x: number; y: number }[]) => median(pts.map((q) => L(Math.floor(q.x), Math.floor(q.y))));
  const pr = Math.max(1, Math.floor(fw * 0.04));
  const cheeks = [116, 345, 50, 280].flatMap((i) => disc(px(i), pr));
  const cheekL = lightness(cheeks), cheekTex = Math.max(texture(cheeks), 0.5);
  const mL = px(LM.mouthLeft), mR = px(LM.mouthRight), mx = (mL.x + mR.x) / 2;
  const noseY = px(LM.noseBottom).y, lipTopY = px(LM.upperLipTop).y, lipBottomY = px(LM.lowerLipBottom).y, chinP = px(LM.chin);
  const jaw = [[150, mL], [379, mR], [136, mL], [365, mR]].flatMap(([i, m]) => disc(toward(px(i as number), m as { x: number; y: number }), pr));
  const chinPts = grid(chinP.x - 0.35 * mw, chinP.x + 0.35 * mw, lipBottomY + 0.2 * (chinP.y - lipBottomY), chinP.y - 0.15 * (chinP.y - lipBottomY));
  const mouthPts = grid(mx - 0.35 * mw, mx + 0.35 * mw, noseY + 0.35 * (lipTopY - noseY), lipTopY - 0.1 * (lipTopY - noseY));
  const chroma = (pts: { x: number; y: number }[]) => median(pts.map((q) => { const c = lab(q.x, q.y); return c ? Math.hypot(c[1], c[2]) : NaN; }));
  const cheekC = chroma(cheeks);
  // Fitted by eye on 55 portraits, 2026-11-04: see docs/making-characters.md.
  const bandTop = noseY + 0.45 * (lipTopY - noseY), bandBottom = lipTopY - 0.08 * (lipTopY - noseY);
  const patch = (cx: number, half: number) => grid(cx - half, cx + half, bandTop, bandBottom, 9);
  const band = [...patch(mx - 0.27 * mw, 0.16 * mw), ...patch(mx + 0.27 * mw, 0.16 * mw)];
  const beside = [...patch(mx - 0.85 * mw, 0.12 * mw), ...patch(mx + 0.85 * mw, 0.12 * mw)];
  const chinY = lipBottomY + 0.55 * (chinP.y - lipBottomY), chinH = 0.25 * (chinP.y - lipBottomY);
  const chinPatch = grid(chinP.x - 0.3 * mw, chinP.x + 0.3 * mw, chinY - chinH, chinY + chinH, 9);
  if (found) {
    found.moustachePoints = band.map((q) => ({ x: q.x / scale, y: q.y / scale }));
    found.chinPoints = chinPatch.map((q) => ({ x: q.x / scale, y: q.y / scale }));
  }

  // Glasses. Each profile runs across where a frame would go, averaged sideways so it follows the
  // frame rather than single hairs.
  const profile = (a: { x: number; y: number }, b: { x: number; y: number }, across: number, n = 40) => {
    const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1, nx = -dy / len, ny = dx / len;
    const out: number[] = [];
    for (let i = 0; i < n; i++) {
      const t = i / (n - 1), vals: number[] = [];
      for (let j = 0; j < 7; j++) {
        const o = -across + (2 * across * j) / 6;
        const v = L(a.x + dx * t + nx * o, a.y + dy * t + ny * o);
        if (Number.isFinite(v)) vals.push(v);
      }
      out.push(vals.length ? vals.reduce((x, y) => x + y, 0) / vals.length : NaN);
    }
    return out;
  };
  const jump = (p: number[], k = 9) => {
    const fallback = median(p), q = p.map((v) => (Number.isFinite(v) ? v : fallback));
    let most = 0;
    q.forEach((v, i) => {
      const win: number[] = [];
      for (let j = i - k; j <= i + k; j++) win.push(q[Math.min(q.length - 1, Math.max(0, j))]);
      most = Math.max(most, Math.abs(median(win) - v));
    });
    return most;
  };
  const noseTop = px(LM.noseBridge), noseEnd = px(LM.noseTip);
  const downLen = Math.hypot(noseEnd.x - noseTop.x, noseEnd.y - noseTop.y) || 1;
  const down = { x: (noseEnd.x - noseTop.x) / downLen, y: (noseEnd.y - noseTop.y) / downLen };
  const along2 = (a: { x: number; y: number }, d: number) => ({ x: a.x + down.x * fw * d, y: a.y + down.y * fw * d });
  const between = (a: { x: number; y: number }, b: { x: number; y: number }, t: number) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
  const bridge = between(px(LM.leftEyeInner), px(LM.rightEyeInner), 0.5);
  const glassesBridge = jump(profile(along2(bridge, -0.12), along2(bridge, 0.12), fw * 0.03));
  const jumps = [
    glassesBridge,
    jump(profile(along2(px(LM.leftEyeBottom), 0.05), along2(px(LM.leftEyeBottom), 0.28), fw * 0.04)),
    jump(profile(along2(px(LM.rightEyeBottom), 0.05), along2(px(LM.rightEyeBottom), 0.28), fw * 0.04)),
    jump(profile(between(px(LM.leftEyeOuter), px(LM.leftCheek), 0.2), between(px(LM.leftEyeOuter), px(LM.leftCheek), 0.95), fw * 0.015)),
    jump(profile(between(px(LM.rightEyeOuter), px(LM.rightCheek), 0.2), between(px(LM.rightEyeOuter), px(LM.rightCheek), 0.95), fw * 0.015)),
  ].sort((a, b) => a - b);

  return {
    glassesPeak: jumps[2],
    glassesBridge,
    browThickness, browContrast, browWeight: browThickness * browContrast * 100, teeth: median(inner) - lip,
    lipRed,
    beardJawDark: cheekL - lightness(jaw),
    beardJawTexture: texture(jaw) / cheekTex,
    beardChinDark: cheekL - lightness(chinPts),
    beardMouthDark: cheekL - lightness(mouthPts),
    beardBandDark: cheekL - lightness(band),
    beardBandChroma: cheekC - chroma(band),
    beardBandSide: lightness(beside) - lightness(band),
    beardChinChroma: cheekC - chroma(chinPatch),
    beardJawChroma: cheekC - chroma(jaw),
  };
}

export const PROPORTION_LABELS: Record<keyof Proportions, string> = {
  faceAspect: "Face width ÷ height",
  jawAngle: "Jaw angle (°)",
  jawWidthRatio: "Jaw width ÷ cheek width",
  jawTaper: "Chin width ÷ face width at the eyes",
  eyeSpacing: "Eye spacing",
  eyeSize: "Eye size",
  eyeOpenness: "Eye openness",
  eyeTilt: "Eye tilt (°)",
  noseLength: "Nose length",
  noseWidth: "Nose width",
  mouthWidth: "Mouth width",
  lipFullness: "Lip fullness",
  browHeight: "Brow height",
  eyeHeight: "Eye line from top",
  mouthHeight: "Mouth line from top",
  browTilt: "Brow tilt (°)",
  browArch: "Brow arch",
  browLength: "Brow length",
  browGap: "Gap between brows",
  browThickness: "Brow thickness",
  browContrast: "Brow contrast",
  browWeight: "Brow weight",
  beardJawDark: "Jaw darker than cheeks (lightness)",
  beardJawTexture: "Jaw texture ÷ cheek texture",
  beardChinDark: "Chin darker than cheeks (lightness)",
  beardMouthDark: "Above the lip darker than cheeks (lightness)",
  beardBandDark: "Moustache area darker than cheeks",
  beardBandChroma: "Moustache area less colourful than cheeks",
  beardBandSide: "Moustache area darker than the skin beside it",
  beardChinChroma: "Chin less colourful than cheeks",
  beardJawChroma: "Jaw less colourful than cheeks",
  glassesPeak: "Lines across the frame's places (glasses)",
  glassesBridge: "Line across the nose's bridge (glasses)",
  teeth: "Teeth showing",
  lipRed: "Lips redder than cheeks",
  mouthGap: "Lips apart",
  mouthLift: "Smile (corners up)",
};
