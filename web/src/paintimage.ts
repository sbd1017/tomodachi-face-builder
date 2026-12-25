// The face-paint picture: a square crop of a photo at the paint canvas's 256x256, with an optional
// plain background removed. tfb reduces it to the editor's 9 colours and paints it by touch.
// Pure maths on RGBA arrays so it can be unit-tested without a browser.

export interface PaintCrop {
  zoom: number; // 1 = the photo's short side fills the square
  x: number; // centre of the square, 0-1 across the photo
  y: number; // and down
  key: number; // background removal: colour distance from the edge colour (0 = keep the background)
}

export const DEFAULT_CROP: PaintCrop = { zoom: 1, x: 0.5, y: 0.5, key: 0 };

/** The crop at size x size, each pixel the average of the photo pixels it covers. */
export function cropSquare(src: Uint8ClampedArray, width: number, height: number, crop: PaintCrop, size = 256): Uint8ClampedArray {
  const side = Math.min(width, height) / Math.max(1, crop.zoom);
  const x0 = crop.x * width - side / 2, y0 = crop.y * height - side / 2;
  const step = side / size;
  const out = new Uint8ClampedArray(size * size * 4);
  for (let ty = 0; ty < size; ty++) {
    for (let tx = 0; tx < size; tx++) {
      let r = 0, g = 0, b = 0, a = 0, n = 0;
      const sx0 = x0 + tx * step, sy0 = y0 + ty * step;
      const k = Math.max(1, Math.round(step));
      for (let j = 0; j < k; j++) {
        for (let i = 0; i < k; i++) {
          const sx = Math.floor(sx0 + (i + 0.5) * (step / k)), sy = Math.floor(sy0 + (j + 0.5) * (step / k));
          if (sx < 0 || sy < 0 || sx >= width || sy >= height) continue;
          const o = (sy * width + sx) * 4;
          r += src[o]; g += src[o + 1]; b += src[o + 2]; a += src[o + 3]; n++;
        }
      }
      const o = (ty * size + tx) * 4;
      if (n) { out[o] = r / n; out[o + 1] = g / n; out[o + 2] = b / n; out[o + 3] = a / (k * k); }
    }
  }
  return out;
}

/** Make the background transparent: flood from the edges through pixels within `tolerance` of the
 *  edge's typical colour. Works for plain backgrounds; anything else needs a cut-out PNG. */
export function removeBackground(rgba: Uint8ClampedArray, size: number, tolerance: number): Uint8ClampedArray {
  const out = new Uint8ClampedArray(rgba);
  if (tolerance <= 0) return out;
  const edge: number[][] = [];
  for (let i = 0; i < size; i++) for (const [x, y] of [[i, 0], [i, size - 1], [0, i], [size - 1, i]]) {
    const o = (y * size + x) * 4;
    if (rgba[o + 3] > 0) edge.push([rgba[o], rgba[o + 1], rgba[o + 2]]);
  }
  if (!edge.length) return out;
  const med = [0, 1, 2].map((c) => edge.map((p) => p[c]).sort((a, b) => a - b)[Math.floor(edge.length / 2)]);
  const near = (p: number) => Math.hypot(rgba[p] - med[0], rgba[p + 1] - med[1], rgba[p + 2] - med[2]) <= tolerance;
  const seen = new Uint8Array(size * size);
  const stack: number[] = [];
  for (let i = 0; i < size; i++) stack.push(i, (size - 1) * size + i, i * size, i * size + size - 1);
  while (stack.length) {
    const p = stack.pop()!;
    if (seen[p]) continue;
    seen[p] = 1;
    if (rgba[p * 4 + 3] > 0 && !near(p * 4)) continue;
    out[p * 4 + 3] = 0;
    const x = p % size, y = (p - x) / size;
    if (x > 0) stack.push(p - 1);
    if (x < size - 1) stack.push(p + 1);
    if (y > 0) stack.push(p - size);
    if (y < size - 1) stack.push(p + size);
  }
  return out;
}
