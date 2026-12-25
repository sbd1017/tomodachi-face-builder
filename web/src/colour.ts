// Colour maths: sRGB <-> CIELAB (D65), CIEDE2000, robust averaging, white balance.

export type RGB = [number, number, number]; // 0-255
export type Lab = [number, number, number];

const WHITE: [number, number, number] = [0.95047, 1.0, 1.08883];

export function hexToRgb(hex: string): RGB {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) throw new Error(`Not a hex colour: ${hex}`);
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function rgbToHex([r, g, b]: RGB): string {
  const c = (v: number) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, "0");
  return `#${c(r)}${c(g)}${c(b)}`;
}

export function toLinear(c: number): number {
  const v = c / 255;
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
}

function fromLinear(v: number): number {
  const c = v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055;
  return c * 255;
}

export function rgbToXyz([r, g, b]: RGB): [number, number, number] {
  const R = toLinear(r), G = toLinear(g), B = toLinear(b);
  return [
    R * 0.4124564 + G * 0.3575761 + B * 0.1804375,
    R * 0.2126729 + G * 0.7151522 + B * 0.072175,
    R * 0.0193339 + G * 0.119192 + B * 0.9503041,
  ];
}

export function xyzToRgb([x, y, z]: [number, number, number]): RGB {
  const R = x * 3.2404542 + y * -1.5371385 + z * -0.4985314;
  const G = x * -0.969266 + y * 1.8760108 + z * 0.041556;
  const B = x * 0.0556434 + y * -0.2040259 + z * 1.0572252;
  return [fromLinear(R), fromLinear(G), fromLinear(B)];
}

const EPS = 216 / 24389;
const KAPPA = 24389 / 27;

export function xyzToLab([x, y, z]: [number, number, number]): Lab {
  const f = (t: number) => (t > EPS ? Math.cbrt(t) : (KAPPA * t + 16) / 116);
  const fx = f(x / WHITE[0]), fy = f(y / WHITE[1]), fz = f(z / WHITE[2]);
  return [116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)];
}

export function labToXyz([L, a, b]: Lab): [number, number, number] {
  const fy = (L + 16) / 116, fx = fy + a / 500, fz = fy - b / 200;
  const inv = (t: number) => (t ** 3 > EPS ? t ** 3 : (116 * t - 16) / KAPPA);
  return [inv(fx) * WHITE[0], (L > KAPPA * EPS ? fy ** 3 : L / KAPPA) * WHITE[1], inv(fz) * WHITE[2]];
}

export const rgbToLab = (rgb: RGB): Lab => xyzToLab(rgbToXyz(rgb));
export const labToRgb = (lab: Lab): RGB => xyzToRgb(labToXyz(lab));
export const hexToLab = (hex: string): Lab => rgbToLab(hexToRgb(hex));
export const labToHex = (lab: Lab): string => rgbToHex(labToRgb(lab));

/** CIEDE2000 colour difference (Sharma, Wu & Dalal 2005), kL = kC = kH = 1. */
export function deltaE2000(lab1: Lab, lab2: Lab): number {
  const [L1, a1, b1] = lab1;
  const [L2, a2, b2] = lab2;
  const rad = Math.PI / 180;
  const C1 = Math.hypot(a1, b1), C2 = Math.hypot(a2, b2);
  const Cbar = (C1 + C2) / 2;
  const G = 0.5 * (1 - Math.sqrt(Cbar ** 7 / (Cbar ** 7 + 25 ** 7)));
  const a1p = (1 + G) * a1, a2p = (1 + G) * a2;
  const C1p = Math.hypot(a1p, b1), C2p = Math.hypot(a2p, b2);
  const hp = (a: number, b: number) => {
    if (a === 0 && b === 0) return 0;
    const h = Math.atan2(b, a) / rad;
    return h >= 0 ? h : h + 360;
  };
  const h1p = hp(a1p, b1), h2p = hp(a2p, b2);
  const dLp = L2 - L1;
  const dCp = C2p - C1p;
  let dhp = 0;
  if (C1p * C2p !== 0) {
    dhp = h2p - h1p;
    if (dhp > 180) dhp -= 360;
    else if (dhp < -180) dhp += 360;
  }
  const dHp = 2 * Math.sqrt(C1p * C2p) * Math.sin((dhp / 2) * rad);
  const Lbarp = (L1 + L2) / 2;
  const Cbarp = (C1p + C2p) / 2;
  let hbarp = h1p + h2p;
  if (C1p * C2p !== 0) {
    if (Math.abs(h1p - h2p) <= 180) hbarp = (h1p + h2p) / 2;
    else hbarp = h1p + h2p < 360 ? (h1p + h2p + 360) / 2 : (h1p + h2p - 360) / 2;
  }
  const T =
    1 -
    0.17 * Math.cos((hbarp - 30) * rad) +
    0.24 * Math.cos(2 * hbarp * rad) +
    0.32 * Math.cos((3 * hbarp + 6) * rad) -
    0.2 * Math.cos((4 * hbarp - 63) * rad);
  const dTheta = 30 * Math.exp(-(((hbarp - 275) / 25) ** 2));
  const Rc = 2 * Math.sqrt(Cbarp ** 7 / (Cbarp ** 7 + 25 ** 7));
  const Sl = 1 + (0.015 * (Lbarp - 50) ** 2) / Math.sqrt(20 + (Lbarp - 50) ** 2);
  const Sc = 1 + 0.045 * Cbarp;
  const Sh = 1 + 0.015 * Cbarp * T;
  const Rt = -Math.sin(2 * dTheta * rad) * Rc;
  return Math.sqrt(
    (dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh),
  );
}

/**
 * Robust average of many Lab samples: drop outliers (specular highlights, deep
 * shadows, stray hairs) by distance from the per-channel median, then take the
 * mean of what's left (a trimmed mean in Lab space).
 */
export function robustLabMean(samples: Lab[], keep = 0.6): Lab {
  if (samples.length === 0) throw new Error("No samples");
  if (samples.length < 4) return meanLab(samples);
  const med: Lab = [0, 1, 2].map((i) => median(samples.map((s) => s[i]))) as Lab;
  const scored = samples
    .map((s) => ({ s, d: Math.hypot(s[0] - med[0], s[1] - med[1], s[2] - med[2]) }))
    .sort((x, y) => x.d - y.d);
  const n = Math.max(3, Math.round(samples.length * keep));
  return meanLab(scored.slice(0, n).map((x) => x.s));
}

export function meanLab(samples: Lab[]): Lab {
  const sum = samples.reduce((acc, s) => [acc[0] + s[0], acc[1] + s[1], acc[2] + s[2]], [0, 0, 0]);
  return [sum[0] / samples.length, sum[1] / samples.length, sum[2] / samples.length];
}

export function median(values: number[]): number {
  const v = [...values].sort((a, b) => a - b);
  const mid = v.length >> 1;
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
}

/** Collect the pixels of a disc of `radius` around (cx, cy) from RGBA image data. */
export function discPixels(data: Uint8ClampedArray, width: number, height: number, cx: number, cy: number, radius: number): RGB[] {
  const out: RGB[] = [];
  const r2 = radius * radius;
  for (let y = Math.max(0, Math.floor(cy - radius)); y <= Math.min(height - 1, Math.ceil(cy + radius)); y++) {
    for (let x = Math.max(0, Math.floor(cx - radius)); x <= Math.min(width - 1, Math.ceil(cx + radius)); x++) {
      if ((x - cx) ** 2 + (y - cy) ** 2 > r2) continue;
      const i = (y * width + x) * 4;
      if (data[i + 3] < 128) continue;
      out.push([data[i], data[i + 1], data[i + 2]]);
    }
  }
  return out;
}

/** Sample a disc and return its robust Lab average (or null if nothing usable). */
export function sampleDisc(
  data: Uint8ClampedArray, width: number, height: number, cx: number, cy: number, radius: number, wb?: WhiteBalance,
): Lab | null {
  const px = discPixels(data, width, height, cx, cy, Math.max(0, radius));
  if (!px.length) return null;
  return robustLabMean(px.map((p) => rgbToLab(wb ? applyWhiteBalance(p, wb) : p)));
}

/** Per-channel gains in linear light that turn a reference "should be grey" colour neutral. */
export type WhiteBalance = [number, number, number];

export function whiteBalanceFrom(reference: RGB): WhiteBalance {
  const lin = reference.map(toLinear);
  const grey = (lin[0] + lin[1] + lin[2]) / 3;
  return lin.map((c) => (c > 1e-4 ? grey / c : 1)) as WhiteBalance;
}

export function applyWhiteBalance(rgb: RGB, wb: WhiteBalance): RGB {
  return rgb.map((c, i) => fromLinear(Math.min(1, toLinear(c) * wb[i]))) as RGB;
}

/** HSV with h in degrees 0-360, s and v in 0-1. */
export function rgbToHsv([r, g, b]: RGB): [number, number, number] {
  const R = r / 255, G = g / 255, B = b / 255;
  const max = Math.max(R, G, B), min = Math.min(R, G, B);
  const d = max - min;
  let h = 0;
  if (d) {
    if (max === R) h = 60 * (((G - B) / d) % 6);
    else if (max === G) h = 60 * ((B - R) / d + 2);
    else h = 60 * ((R - G) / d + 4);
  }
  if (h < 0) h += 360;
  return [h, max ? d / max : 0, max];
}

/** Lighten/darken in Lab (for face-paint shades derived from fur colours). */
export function shiftLightness(hex: string, dL: number): string {
  const [L, a, b] = hexToLab(hex);
  return labToHex([Math.min(100, Math.max(0, L + dL)), a, b]);
}
