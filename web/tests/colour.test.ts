import { describe, expect, it } from "vitest";
import {
  applyWhiteBalance, deltaE2000, hexToLab, hexToRgb, labToHex, rgbToHex, rgbToHsv, rgbToLab, robustLabMean, sampleDisc,
  whiteBalanceFrom, type Lab,
} from "../src/colour";

// Sharma, Wu & Dalal (2005) CIEDE2000 test data: [Lab1, Lab2, ΔE00].
const SHARMA: [Lab, Lab, number][] = [
  [[50.0, 2.6772, -79.7751], [50.0, 0.0, -82.7485], 2.0425],
  [[50.0, 3.1571, -77.2803], [50.0, 0.0, -82.7485], 2.8615],
  [[50.0, 2.8361, -74.02], [50.0, 0.0, -82.7485], 3.4412],
  [[50.0, -1.3802, -84.2814], [50.0, 0.0, -82.7485], 1.0],
  [[50.0, -1.1848, -84.8006], [50.0, 0.0, -82.7485], 1.0],
  [[50.0, -0.9009, -85.5211], [50.0, 0.0, -82.7485], 1.0],
  [[50.0, 0.0, 0.0], [50.0, -1.0, 2.0], 2.3669],
  [[50.0, -1.0, 2.0], [50.0, 0.0, 0.0], 2.3669],
  [[50.0, 2.49, -0.001], [50.0, -2.49, 0.0009], 7.1792],
  [[50.0, 2.49, -0.001], [50.0, -2.49, 0.001], 7.1792],
  [[50.0, 2.49, -0.001], [50.0, -2.49, 0.0011], 7.2195],
  [[50.0, 2.49, -0.001], [50.0, -2.49, 0.0012], 7.2195],
  [[50.0, -0.001, 2.49], [50.0, 0.0009, -2.49], 4.8045],
  [[50.0, 2.5, 0.0], [50.0, 0.0, -2.5], 4.3065],
  [[50.0, 2.5, 0.0], [73.0, 25.0, -18.0], 27.1492],
  [[50.0, 2.5, 0.0], [61.0, -5.0, 29.0], 22.8977],
  [[50.0, 2.5, 0.0], [56.0, -27.0, -3.0], 31.903],
  [[50.0, 2.5, 0.0], [58.0, 24.0, 15.0], 19.4535],
  [[50.0, 2.5, 0.0], [50.0, 3.1736, 0.5854], 1.0],
  [[50.0, 2.5, 0.0], [50.0, 3.2972, 0.0], 1.0],
  [[50.0, 2.5, 0.0], [50.0, 1.8634, 0.5757], 1.0],
  [[50.0, 2.5, 0.0], [50.0, 3.2592, 0.335], 1.0],
  [[60.2574, -34.0099, 36.2677], [60.4626, -34.1751, 39.4387], 1.2644],
  [[63.0109, -31.0961, -5.8663], [62.8187, -29.7946, -4.0864], 1.263],
  [[61.2901, 3.7196, -5.3901], [61.4292, 2.248, -4.962], 1.8731],
  [[35.0831, -44.1164, 3.7933], [35.0232, -40.0716, 1.5901], 1.8645],
  [[22.7233, 20.0904, -46.694], [23.0331, 14.973, -42.5619], 2.0373],
  [[36.4612, 47.858, 18.3852], [36.2715, 50.5065, 21.2231], 1.4146],
  [[90.8027, -2.0831, 1.441], [91.1528, -1.6435, 0.0447], 1.4441],
  [[90.9257, -0.5406, -0.9208], [88.6381, -0.8985, -0.7239], 1.5381],
  [[6.7747, -0.2908, -2.4247], [5.8714, -0.0985, -2.2286], 0.6377],
  [[2.0776, 0.0795, -1.135], [0.9033, -0.0636, -0.5514], 0.9082],
];

describe("CIEDE2000", () => {
  it.each(SHARMA)("%j vs %j = %f", (a, b, expected) => {
    expect(deltaE2000(a, b)).toBeCloseTo(expected, 4);
  });
  it("is zero for identical colours and symmetric", () => {
    expect(deltaE2000([40, 10, -20], [40, 10, -20])).toBe(0);
    expect(deltaE2000([40, 10, -20], [60, -5, 12])).toBeCloseTo(deltaE2000([60, -5, 12], [40, 10, -20]), 10);
  });
});

describe("sRGB <-> Lab", () => {
  it("matches reference values (D65)", () => {
    const white = rgbToLab([255, 255, 255]);
    expect(white[0]).toBeCloseTo(100, 2);
    expect(Math.abs(white[1])).toBeLessThan(0.01);
    expect(Math.abs(white[2])).toBeLessThan(0.01);
    expect(rgbToLab([0, 0, 0])).toEqual([0, 0, 0]);
    const red = rgbToLab([255, 0, 0]);
    expect(red[0]).toBeCloseTo(53.2408, 2);
    expect(red[1]).toBeCloseTo(80.0925, 1);
    expect(red[2]).toBeCloseTo(67.2032, 1);
    const grey = rgbToLab([119, 119, 119]);
    expect(grey[0]).toBeCloseTo(50.03, 1);
  });
  it("round-trips hex", () => {
    for (const hex of ["#000000", "#ffffff", "#e6b498", "#2f6fdf", "#7f7f7f", "#d4652a"]) {
      expect(labToHex(hexToLab(hex))).toBe(hex);
    }
  });
  it("parses and formats hex", () => {
    expect(hexToRgb("#0a0B0c")).toEqual([10, 11, 12]);
    expect(rgbToHex([300, -4, 15.6])).toBe("#ff0010");
    expect(() => hexToRgb("brown")).toThrow();
  });
  it("converts to HSV", () => {
    expect(rgbToHsv([255, 0, 0])).toEqual([0, 1, 1]);
    const [h, s, v] = rgbToHsv([0, 0, 255]);
    expect([h, s, v]).toEqual([240, 1, 1]);
  });
});

describe("robust sampling", () => {
  it("ignores highlights and shadows", () => {
    const skin = hexToLab("#e0a676");
    const samples: Lab[] = [...Array(20)].map(() => [skin[0] + (Math.random() - 0.5), skin[1], skin[2]] as Lab);
    samples.push([100, 0, 0], [100, 0, 0], [5, 0, 0], [10, 2, 2]); // specular + shadow
    const avg = robustLabMean(samples);
    expect(deltaE2000(avg, skin)).toBeLessThan(1);
  });
  it("samples a disc from image data", () => {
    const w = 20, h = 20;
    const data = new Uint8ClampedArray(w * h * 4);
    for (let i = 0; i < w * h; i++) data.set([200, 120, 80, 255], i * 4);
    data.set([255, 255, 255, 255], (10 * w + 10) * 4); // one highlight pixel at the centre
    const lab = sampleDisc(data, w, h, 10, 10, 4)!;
    expect(labToHex(lab)).toBe("#c87850");
    expect(sampleDisc(data, w, h, -50, -50, 2)).toBeNull();
  });
});

describe("white balance", () => {
  it("neutralises a colour cast", () => {
    const warmGrey: [number, number, number] = [200, 180, 150];
    const wb = whiteBalanceFrom(warmGrey);
    const fixed = applyWhiteBalance(warmGrey, wb);
    const lab = rgbToLab(fixed);
    expect(Math.hypot(lab[1], lab[2])).toBeLessThan(1);
  });
});
