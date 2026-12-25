// A photo fitted to the Mii's head for photo-realistic face paint: the face lined up on the head, the hair and
// ears kept, and anything too big for the canvas eased in rather than cut off flat.

import { keepRegion } from "./itemmaker";

/** Where a new Mii's head sits on the 256 x 256 paint canvas, measured on the console (face shape option 1). */
export const HEAD = { centreX: 127.5, halfWidth: 85, chinY: 237, size: 256 } as const;
/** Paint stops this far from the canvas edge when something has to be eased in. */
const EDGE = 2;
/** Hair is squeezed to at most this share of its size. Past that a straight cut looks better than a squashed head. */
const MOST_SQUEEZE = 0.45;

export interface Point2 { x: number; y: number }

/** Photo pixels to lined-up pixels: eyes level, cheek to cheek as wide as the head, chin on the head's chin. */
export interface Alignment { cos: number; sin: number; scale: number; mid: Point2; offsetY: number }

export function alignment(eyeL: Point2, eyeR: Point2, cheekL: Point2, cheekR: Point2, chin: Point2): Alignment {
  const angle = Math.atan2(eyeR.y - eyeL.y, eyeR.x - eyeL.x);
  const cos = Math.cos(angle), sin = Math.sin(angle);
  const width = Math.abs((cheekR.x - cheekL.x) * cos + (cheekR.y - cheekL.y) * sin) || 1;
  const scale = (HEAD.halfWidth * 2) / width;
  const mid = { x: (cheekL.x + cheekR.x) / 2, y: (cheekL.y + cheekR.y) / 2 };
  const chinDown = (-(chin.x - mid.x) * sin + (chin.y - mid.y) * cos) * scale;
  return { cos, sin, scale, mid, offsetY: HEAD.chinY - chinDown };
}

/** A photo pixel in lined-up coordinates, where the head has its canvas position. */
export function toAligned(a: Alignment, p: Point2): Point2 {
  const dx = p.x - a.mid.x, dy = p.y - a.mid.y;
  return { x: HEAD.centreX + (dx * a.cos + dy * a.sin) * a.scale, y: a.offsetY + (-dx * a.sin + dy * a.cos) * a.scale };
}

export function toPhoto(a: Alignment, p: Point2): Point2 {
  const u = (p.x - HEAD.centreX) / a.scale, v = (p.y - a.offsetY) / a.scale;
  return { x: a.mid.x + u * a.cos - v * a.sin, y: a.mid.y + u * a.sin + v * a.cos };
}

/** Canvas position to lined-up position along one axis: unchanged from `anchor` inwards, and from the edge to the anchor it reaches out to `far`. */
export function easeAxis(canvas: number, anchor: number, far: number, edge: number): number {
  const before = canvas < anchor === anchor > edge;
  if (!before || far === edge || (anchor > edge ? far > edge : far < edge)) return canvas;
  const span = (anchor - edge) / (anchor - far);
  const reach = span < MOST_SQUEEZE ? anchor - (anchor - edge) / MOST_SQUEEZE : far;
  return anchor - ((anchor - canvas) * (anchor - reach)) / (anchor - edge);
}

export interface Bounds { left: number; right: number; top: number }

/** How far the kept hair and face reach in lined-up coordinates. */
export function reach(keep: Uint8Array, maskW: number, maskH: number, a: Alignment, photoW: number, photoH: number): Bounds {
  let left = Infinity, right = -Infinity, top = Infinity;
  const stepX = photoW / maskW, stepY = photoH / maskH;
  for (let y = 0; y < maskH; y++) for (let x = 0; x < maskW; x++) {
    if (!keep[y * maskW + x]) continue;
    const q = toAligned(a, { x: (x + 0.5) * stepX, y: (y + 0.5) * stepY });
    if (q.y > HEAD.size) continue; // hair below the canvas doesn't say anything about its width here
    if (q.x < left) left = q.x;
    if (q.x > right) right = q.x;
    if (q.y < top) top = q.y;
  }
  return { left, right, top };
}

/** Hair the photo cut off leaves a straight line across the top. Round its corners off, as a head's would be. */
export function roundFlatTop(rgba: Uint8ClampedArray, n: number): void {
  const widthOf = (y: number) => {
    let l = -1, r = -1;
    for (let x = 0; x < n; x++) if (rgba[(y * n + x) * 4 + 3]) { if (l < 0) l = x; r = x; }
    return { l, r, w: l < 0 ? 0 : r - l + 1 };
  };
  let top = 0;
  while (top < n && !widthOf(top).w) top++;
  const low = Math.min(n - 1, top + 70), wide = widthOf(low);
  if (top >= n || !wide.w || widthOf(top).w < wide.w * 0.55) return; // already comes to a curve
  const cx = (wide.l + wide.r) / 2, rx = wide.w / 2 + 2, ry = low - top + 1;
  for (let y = top; y < low; y++) for (let x = 0; x < n; x++) {
    const dx = (x - cx) / rx, dy = (low - y) / ry;
    if (dx * dx + dy * dy > 1) rgba[(y * n + x) * 4 + 3] = 0;
  }
}

export interface FaceFit {
  rgba: Uint8ClampedArray<ArrayBuffer>; // 256 x 256
  skin: [number, number, number]; // the face's typical colour, for the Mii's own skin
  hair: [number, number, number] | null; // the painted hair's typical colour, for the Mii's own hair behind it
}

export interface FaceFitInput {
  rgba: ArrayLike<number>; // the photo
  width: number;
  height: number;
  labels: Uint8Array; // segmentation, one class per mask pixel
  maskW: number;
  maskH: number;
  keepClasses: number[]; // hair, face skin, accessories
  faceClass: number;
  hairClass: number;
  eyeL: Point2; eyeR: Point2; cheekL: Point2; cheekR: Point2; chin: Point2; hairline: Point2; nose: Point2; // photo pixels
}

/** The photo's hair and face on the 256 x 256 canvas, transparent elsewhere. */
export function fitFace(f: FaceFitInput): FaceFit {
  const a = alignment(f.eyeL, f.eyeR, f.cheekL, f.cheekR, f.chin);
  const wanted = new Uint8Array(f.maskW * f.maskH);
  for (let i = 0; i < wanted.length; i++) wanted[i] = f.keepClasses.includes(f.labels[i]) ? 1 : 0;
  const nx = Math.min(f.maskW - 1, Math.floor((f.nose.x / f.width) * f.maskW)), ny = Math.min(f.maskH - 1, Math.floor((f.nose.y / f.height) * f.maskH));
  wanted[ny * f.maskW + nx] = 1;
  const region = keepRegion(wanted, f.maskW, f.maskH, nx, ny); // one person, not the others in the photo
  const keep = new Uint8Array(wanted.length);
  for (let i = 0; i < keep.length; i++) keep[i] = region[i] && wanted[i] ? 1 : 0;
  const b = reach(keep, f.maskW, f.maskH, a, f.width, f.height);
  const hairline = toAligned(a, f.hairline).y;
  const leftAnchor = HEAD.centreX - HEAD.halfWidth, rightAnchor = HEAD.centreX + HEAD.halfWidth, topAnchor = Math.max(hairline, EDGE + 20);
  const n = HEAD.size, rgba = new Uint8ClampedArray(n * n * 4);
  const sum = [0, 0, 0]; let count = 0;
  const hairSum = [0, 0, 0]; let hairCount = 0;
  for (let cy = 0; cy < n; cy++) {
    const ay = easeAxis(cy, topAnchor, b.top, EDGE);
    for (let cx = 0; cx < n; cx++) {
      const ax = cx < leftAnchor ? easeAxis(cx, leftAnchor, b.left, EDGE) : easeAxis(cx, rightAnchor, b.right, n - 1 - EDGE);
      const p = toPhoto(a, { x: ax, y: ay });
      const mx = Math.floor((p.x / f.width) * f.maskW), my = Math.floor((p.y / f.height) * f.maskH);
      if (mx < 0 || my < 0 || mx >= f.maskW || my >= f.maskH || !keep[my * f.maskW + mx]) continue;
      const sx = Math.min(f.width - 1, Math.max(0, p.x)), sy = Math.min(f.height - 1, Math.max(0, p.y));
      const x0 = Math.floor(sx), y0 = Math.floor(sy), x1 = Math.min(f.width - 1, x0 + 1), y1 = Math.min(f.height - 1, y0 + 1), tx = sx - x0, ty = sy - y0;
      const at = (n * cy + cx) * 4;
      for (let c = 0; c < 3; c++) {
        const top = f.rgba[(y0 * f.width + x0) * 4 + c] * (1 - tx) + f.rgba[(y0 * f.width + x1) * 4 + c] * tx;
        const bot = f.rgba[(y1 * f.width + x0) * 4 + c] * (1 - tx) + f.rgba[(y1 * f.width + x1) * 4 + c] * tx;
        rgba[at + c] = top * (1 - ty) + bot * ty;
      }
      rgba[at + 3] = 255;
      if (f.labels[my * f.maskW + mx] === f.faceClass) {
        sum[0] += rgba[at]; sum[1] += rgba[at + 1]; sum[2] += rgba[at + 2]; count++;
      } else if (f.labels[my * f.maskW + mx] === f.hairClass) {
        hairSum[0] += rgba[at]; hairSum[1] += rgba[at + 1]; hairSum[2] += rgba[at + 2]; hairCount++;
      }
    }
  }
  roundFlatTop(rgba, n);
  return {
    rgba,
    skin: count ? [sum[0] / count, sum[1] / count, sum[2] / count] : [230, 190, 160],
    hair: hairCount ? [hairSum[0] / hairCount, hairSum[1] / hairCount, hairSum[2] / hairCount] : null,
  };
}
