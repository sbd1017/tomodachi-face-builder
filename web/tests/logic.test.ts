import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { load } from "js-yaml";
import { describe, expect, it } from "vitest";
import { hexToLab, rgbToLab } from "../src/colour";
import { describe as describeShape, exaggerate, molePlacement, sliderSuggestions, withExpression, type MappingConfig } from "../src/mapping";
import { colourLabel, deltaELabel, nearest, nearestFromPhoto, nearestHairFromPhoto, pickerValues, resolvePalette, toneChoices, type Palette, type PaletteConfig } from "../src/palette";
import { backSolve, typeFor, type PersonalityConfig } from "../src/personality";
import { BROWS, computeProportions, FACE_OVAL, imageMeasures, LM, type Point } from "../src/proportions";
import { QUIZ, quizToSliders, voicePositions } from "../src/quiz";
import { cleanSpec, emptySpec, guideText, setSchema, validate, type Spec } from "../src/spec";
import { ANIMALS, resolveLayerColour } from "../src/animals";
import { HEAD, alignment, easeAxis, fitFace, roundFlatTop, toAligned, toPhoto } from "../src/facefit";
import { blockPicture, hasTransparency, keepRegion, takeAway, liftWhites, paintMinutes, plainBackground, quadSize, reduceColours, warpQuad } from "../src/itemmaker";
import { easedExposure, unlikelyBeard, hatShare, HAT, hairSample, lightingBalance, skinColour, maskColour, pickPatches, tidyHairColour, faceCropBox, headTurn, largestFace, tileBoxes, padGeometry, fromPadded } from "../src/face";
import { hairCoherence, hairLook, hairlineHeight, matchCombo, matchHair, overlap, photoHair, sideExcess, type HairTable } from "../src/hairmatch";
import { cropSquare, DEFAULT_CROP, removeBackground } from "../src/paintimage";

const root = resolve(__dirname, "../..");
const yaml = <T>(p: string) => load(readFileSync(resolve(root, p), "utf8")) as T;
const json = <T>(p: string) => JSON.parse(readFileSync(resolve(root, p), "utf8")) as T;

const personalities = yaml<PersonalityConfig>("config/personalities.yaml");
const palettes = yaml<PaletteConfig>("config/palette.yaml");
const mapping = yaml<MappingConfig>("config/mapping.yaml");
setSchema(json("config/character.schema.json"));

describe("palette matching", () => {
  const pal: Palette = { entries: [
    { index: 0, hex: "#000000" }, { index: 1, hex: "#ff0000" }, { index: 2, hex: "#fe1010" }, { index: 3, hex: "#ffffff" },
  ] };
  it("returns the top 3 by CIEDE2000", () => {
    const m = nearest(hexToLab("#f00000"), pal, 3);
    expect(m.map((x) => x.index).slice(0, 2)).toEqual([1, 2]);
    expect(m).toHaveLength(3);
    expect(m[0].deltaE).toBeLessThan(m[1].deltaE);
  });
  it("handles empty palettes", () => {
    expect(nearest(hexToLab("#123456"), undefined)).toEqual([]);
  });
  it("finds an exact entry in the shipped palette", () => {
    const skin = palettes.palettes.skin;
    const m = nearest(hexToLab(skin.entries[3].hex), skin, 1)[0];
    expect(m.index).toBe(103);
    expect(m.deltaE).toBeCloseTo(0, 6);
  });
  it("adds the grid to skin (extends) and follows aliases to the grid", () => {
    const skin = resolvePalette(palettes, "skin")!;
    expect(skin.entries).toHaveLength(114);
    expect(nearest(hexToLab("#2982d4"), skin, 1)[0].index).toBe(56); // a blue only the grid has
    expect(nearest(hexToLab("#fcd8be"), skin, 1)[0].index).toBe(100);
    expect(resolvePalette(palettes, "hair")!.entries).toHaveLength(100);
    expect(resolvePalette(palettes, "no_such_slot")).toBeUndefined();
  });
  it("names colours the way the palette screen lays them out", () => {
    expect(colourLabel(0)).toBe("grid row 1, col 1");
    expect(colourLabel(56)).toBe("grid row 6, col 7");
    expect(colourLabel(101)).toBe("preset 2");
  });
  it("maps to picker steps", () => {
    expect(pickerValues("#ff0000", { hue: { min: 0, max: 99 }, saturation: { min: 0, max: 10 }, brightness: { min: 1, max: 11 } }))
      .toEqual({ hue: 0, saturation: 10, brightness: 11 });
    expect(pickerValues("#00ffff", { hue: { min: 0, max: 360 } })).toEqual({ hue: 180 });
  });
  it("labels ΔE", () => {
    expect(deltaELabel(1)).toBe("near-identical");
    expect(deltaELabel(12)).toBe("far off");
  });
});

// A synthetic, perfectly symmetric face in normalised coordinates.
function syntheticFace(overrides: Record<number, Point> = {}): Point[] {
  const pts: Point[] = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5 }));
  const set = (i: number, x: number, y: number) => (pts[i] = { x, y });
  set(LM.forehead, 0.5, 0.1); set(LM.chin, 0.5, 0.9);
  set(LM.leftCheek, 0.2, 0.5); set(LM.rightCheek, 0.8, 0.5);
  set(LM.jawLeft, 0.3, 0.75); set(LM.jawRight, 0.7, 0.75);
  set(LM.leftEyeOuter, 0.3, 0.4); set(LM.leftEyeInner, 0.42, 0.4);
  set(LM.rightEyeInner, 0.58, 0.4); set(LM.rightEyeOuter, 0.7, 0.4);
  set(LM.leftEyeTop, 0.36, 0.385); set(LM.leftEyeBottom, 0.36, 0.415);
  set(LM.rightEyeTop, 0.64, 0.385); set(LM.rightEyeBottom, 0.64, 0.415);
  set(LM.noseBridge, 0.5, 0.42); set(LM.noseBottom, 0.5, 0.6);
  set(LM.noseLeft, 0.45, 0.58); set(LM.noseRight, 0.55, 0.58);
  set(LM.mouthLeft, 0.38, 0.7); set(LM.mouthRight, 0.62, 0.7);
  set(LM.upperLip, 0.5, 0.695); set(LM.lowerLip, 0.5, 0.705);
  set(LM.upperLipTop, 0.5, 0.68); set(LM.lowerLipBottom, 0.5, 0.73);
  set(LM.leftBrowTop, 0.36, 0.33); set(LM.rightBrowTop, 0.64, 0.33);
  for (const [i, p] of Object.entries(overrides)) pts[+i] = p;
  return pts;
}

describe("landmark proportions", () => {
  it("computes ratios from known geometry", () => {
    const p = computeProportions(syntheticFace());
    expect(p.faceAspect).toBeCloseTo(0.6 / 0.8, 6);
    expect(p.eyeSpacing).toBeCloseTo(0.16 / 0.6, 6);
    expect(p.eyeSize).toBeCloseTo(0.12 / 0.6, 6);
    expect(p.eyeOpenness).toBeCloseTo(0.03 / 0.12, 6);
    expect(p.eyeTilt).toBeCloseTo(0, 6);
    expect(p.noseLength).toBeCloseTo(0.18 / 0.8, 6);
    expect(p.noseWidth).toBeCloseTo(0.1 / 0.6, 6);
    expect(p.mouthWidth).toBeCloseTo(0.24 / 0.6, 6);
    expect(p.lipFullness).toBeCloseTo(0.04 / 0.24, 6);
    // An open mouth: the gap between the lips doesn't count as lip.
    const open = computeProportions(syntheticFace({ [LM.lowerLip]: { x: 0.5, y: 0.725 }, [LM.lowerLipBottom]: { x: 0.5, y: 0.75 } }));
    expect(open.lipFullness).toBeCloseTo(p.lipFullness, 6);
    expect(p.browHeight).toBeCloseTo(0.07 / 0.8, 6);
    expect(p.eyeHeight).toBeCloseTo(0.3 / 0.8, 6);
    expect(p.jawWidthRatio).toBeCloseTo(0.4 / 0.6, 6);
    // jaw angle at the chin: atan(0.2/0.15) each side
    expect(p.jawAngle).toBeCloseTo((2 * Math.atan(0.2 / 0.15) * 180) / Math.PI, 4);
  });
  it("measures upturned eyes as positive tilt, independent of head roll", () => {
    const up = syntheticFace({ [LM.leftEyeOuter]: { x: 0.3, y: 0.38 }, [LM.rightEyeOuter]: { x: 0.7, y: 0.38 } });
    const tilt = computeProportions(up).eyeTilt;
    expect(tilt).toBeCloseTo((Math.atan(0.02 / 0.12) * 180) / Math.PI, 4);
    // Rotate the whole face by 10°: tilt shouldn't change.
    const a = (10 * Math.PI) / 180;
    const rotated = up.map((p) => ({ x: 0.5 + (p.x - 0.5) * Math.cos(a) - (p.y - 0.5) * Math.sin(a), y: 0.5 + (p.x - 0.5) * Math.sin(a) + (p.y - 0.5) * Math.cos(a) }));
    expect(computeProportions(rotated).eyeTilt).toBeCloseTo(tilt, 4);
  });
  it("feeds the mapping tables", () => {
    const p = computeProportions(syntheticFace());
    const d = describeShape(p, mapping);
    expect(d.find((x) => x.feature === "face_shape")?.label).toBeTruthy();
    const s = sliderSuggestions(p, mapping, { "eyes.spacing": { range: [0, 12], default: 2 } });
    const spacing = s.find((x) => x.feature === "eyes" && x.slider === "spacing")!;
    expect(spacing.placeholderRange).toBe(false);
    expect(spacing.value).toBeGreaterThanOrEqual(0);
    expect(spacing.value).toBeLessThanOrEqual(12);
    // Without the game's range and default there is nothing to suggest.
    expect(s.find((x) => x.slider === "size" && x.feature === "nose")).toBeUndefined();
  });
  it("maps a face's difference from the average with the Mii's step sizes", () => {
    const p = computeProportions(syntheticFace());
    const cfg: MappingConfig = { gain: 2, sliders: {
      "eyes.spacing": { from: "eyeSpacing", mean: p.eyeSpacing - 0.026, unit_px: 259, step_px: 13.4 },
      "eyes.vertical": { from: "eyeHeight", mean: p.eyeHeight, unit_px: 309, step_px: 8.1, invert: true },
      "eyebrows.vertical": { from: "browHeight", mean: p.browHeight, unit_px: 309, step_px: 7, follow: "eyes.vertical" },
      "nose.size": { from: "noseWidth", mean: p.noseWidth / 1.165, step_rel: 0.165 },
    } };
    const game = { "eyes.spacing": { range: [0, 12] as [number, number], default: 2 }, "eyes.vertical": { range: [0, 18] as [number, number], default: 6 },
      "eyebrows.vertical": { range: [0, 15] as [number, number], default: 8 }, "nose.size": { range: [0, 8] as [number, number], default: 4 } };
    const v = (k: string, props = p) => sliderSuggestions(props, cfg, game).find((x) => `${x.feature}.${x.slider}` === k)?.value;
    expect(v("eyes.spacing")).toBe(2 + 1); // 0.026 wider x 259 px = 6.7 px = 0.5 step, x gain 2
    expect(v("eyes.vertical")).toBe(6);
    expect(v("nose.size")).toBe(4 + 2); // 16.5 % wider = one step, x gain 2
    // Eyes 0.02 of face height lower: eyes go down ~1.5 steps, and the brows come down with them.
    const lower = { ...p, eyeHeight: p.eyeHeight + 0.02 };
    expect(v("eyes.vertical", lower)).toBe(6 - 2);
    expect(v("eyebrows.vertical", lower)).toBe(8 - 2);
  });
  it("names the expression and corrects for it", () => {
    const p = { ...computeProportions(syntheticFace()), teeth: 40, mouthGap: 0.1, mouthLift: 0.1 };
    const smiling = withExpression(p, mapping);
    expect(smiling.expression).toBe("teeth");
    expect(smiling.props.mouthWidth).toBeCloseTo(p.mouthWidth - 0.12, 6);
    expect(Number.isNaN(smiling.props.lipFullness)).toBe(true);
    expect(describeShape(p, mapping).find((d) => d.feature === "mouth")?.label).toBe("smiling with teeth");
    expect(withExpression({ ...p, teeth: -20, mouthGap: 0.002, mouthLift: 0 }, mapping).expression).toBe("neutral");
  });
  it("doesn't enlarge a part that's already big", () => {
    const cfg: MappingConfig = {
      descriptors: { nose: { rules: [{ label: "wide", when: { noseWidth: [0.34, 9] } }, { label: "medium" }], options: { wide: 10, medium: 5 } } },
      sliders: { "nose.size": { from: "noseWidth", mean: 0.3095, step_rel: 0.165, part_steps: { 10: -2 } } },
    };
    const size = (noseWidth: number) => sliderSuggestions({ noseWidth } as Parameters<typeof sliderSuggestions>[0], cfg, { "nose.size": { range: [0, 8], default: 4 } })[0].value;
    expect(size(0.3095)).toBe(4); // the usual part
    expect(size(0.34)).toBe(3); // the wide part: 0.6 of a step up, then two down
  });

  it("puts a typical face on the game default and keeps others within reach of it", () => {
    const p = computeProportions(syntheticFace());
    const cfg: MappingConfig = { sliders: { "mouth.vertical": { from: "mouthHeight", in: [0.64, 0.76], invert: true } } };
    const at = (mouthHeight: number) =>
      sliderSuggestions({ ...p, mouthHeight }, cfg, { "mouth.vertical": { range: [0, 18], default: 5 } })[0].value;
    expect(at(0.70)).toBe(5); // middle of the human range -> default
    expect(at(0.64)).toBe(5 + 5); // high mouth -> up, by reach (18 / 4 = 4.5 -> 5)
    expect(at(0.76)).toBe(0); // low mouth -> down, clamped at the limit
    expect(at(0.73)).toBeLessThan(5);
  });
  it("exaggerates away from the middle", () => {
    expect(exaggerate(0.5, 1)).toBe(0.5);
    expect(exaggerate(0.7, 1)).toBeCloseTo(0.9, 6);
    expect(exaggerate(0.2, 1)).toBe(0);
    expect(exaggerate(0.7, 0)).toBe(0.7);
  });
});

describe("personality", () => {
  const all = (fn: (v: Record<string, number>) => void) => {
    for (let m = 1; m <= 8; m++) for (let s = 1; s <= 8; s++) for (let e = 1; e <= 8; e++) for (let t = 1; t <= 8; t++) fn({ movement: m, speech: s, energy: e, thinking: t, overall: 4 });
  };
  it("gives every combination exactly one type, and formula agrees with the rules", () => {
    const counts = new Map<string, number>();
    all((v) => {
      const t = typeFor(v, personalities)!;
      expect(t).toBeTruthy();
      const byRules = personalities.types.filter((x) => x.rules?.some((r) => Object.entries(r).every(([k, [lo, hi]]) => v[k] >= lo && v[k] <= hi)));
      expect(byRules.map((x) => x.id)).toEqual([t.id]);
      counts.set(t.id, (counts.get(t.id) ?? 0) + 1);
    });
    expect(counts.size).toBe(16);
  });
  it("matches every published example", () => {
    for (const t of personalities.types) {
      if (t.example_values) expect(typeFor({ overall: 4, ...t.example_values }, personalities)?.id).toBe(t.id);
    }
  });
  it("back-solves every type, staying close and leaving Overall alone", () => {
    const start = { movement: 4, speech: 4, energy: 4, thinking: 4, overall: 7 };
    for (const t of personalities.types) {
      const v = backSolve(t.id, personalities, start)!;
      expect(typeFor(v, personalities)?.id).toBe(t.id);
      expect(v.overall).toBe(7);
    }
    expect(backSolve("nope", personalities)).toBeNull();
  });
  it("returns the current values when they already fit", () => {
    const start = { movement: 2, speech: 1, energy: 7, thinking: 7, overall: 4 };
    const id = typeFor(start, personalities)!.id;
    expect(backSolve(id, personalities, start)).toEqual(start);
  });
  it("turns quiz answers into slider positions", () => {
    const none = quizToSliders([], personalities);
    expect(Object.values(none).every((v) => v >= 1 && v <= 8)).toBe(true);
    const fast = quizToSliders([2, undefined, undefined, undefined, undefined, 2, undefined, undefined, undefined, 2], personalities);
    expect(fast.movement).toBe(8);
    const slow = quizToSliders([0, undefined, undefined, undefined, undefined, 0, undefined, undefined, undefined, 0], personalities);
    expect(slow.movement).toBe(1);
    expect(QUIZ.length).toBeGreaterThanOrEqual(8);
    expect(QUIZ.length).toBeLessThanOrEqual(10);
    for (const q of QUIZ) for (const a of q.answers) for (const id of Object.keys(a.effects)) expect(personalities.sliders.map((s) => s.id)).toContain(id);
  });
  it("maps voice choices to 0..1 positions", () => {
    const v = voicePositions({ pitch: "deep", speed: "slow", energy: "calm" });
    expect(v.pitch).toBeLessThan(0.5);
    expect(v.depth).toBeGreaterThan(0.5);
    expect(v.speed).toBeLessThan(0.5);
  });
});

describe("spec", () => {
  it("validates the example specs and their personality types", () => {
    for (const f of ["specs/examples/alex-example-person.json", "specs/examples/fox-example-animal.json"]) {
      const spec = json<Spec>(f);
      expect(validate(spec)).toEqual([]);
      expect(typeFor(spec.personality!.sliders, personalities)?.id).toBe(spec.personality!.type);
    }
  });
  it("rejects invalid specs", () => {
    const s = emptySpec("person");
    expect(validate(s).join(" ")).toMatch(/name|minLength|fewer/);
    s.name = "Test";
    expect(validate(s)).toEqual([]);
    expect(validate({ ...s, subject_type: "robot" })).not.toEqual([]);
    expect(validate({ ...s, features: { hair: { colour: { hex: "red" } } } })).not.toEqual([]);
  });
  it("cleans empty bits before saving", () => {
    const s = emptySpec("person");
    s.name = "X";
    s.features = { hair: { sliders: {}, source: "auto" }, eyes: { option: 3, colour: {} } };
    s.voice = {};
    const c = cleanSpec(s);
    expect(c.features).toEqual({ eyes: { option: 3 } });
    expect(c.voice).toBeUndefined();
    expect(validate(c)).toEqual([]);
  });
  it("writes a 1-based entry guide", () => {
    const spec = json<Spec>("specs/examples/fox-example-animal.json");
    const text = guideText(spec, { label: (c) => c, typeLabel: () => "Adventurer" });
    expect(text).toContain("face_shape: option 12");
    expect(text).toMatch(/colour (preset \d+|grid row \d+, col \d+) \/ #/); // palette screen positions, not swatch numbers
    expect(text).toContain("Face paint:");
    expect(text).toContain("-> Adventurer");
    expect(text).not.toContain("nose:"); // skipped feature
  });
});

describe("brows", () => {
  it("measures tilt, arch, length and gap from the outline", () => {
    const flat = computeProportions(syntheticFace());
    expect(flat.browTilt).toBeCloseTo(0, 6); // syntheticFace leaves the brow points level
    expect(flat.browThickness).toBeNaN(); // only measured from the image
    // Raise both outer ends: positive tilt.
    const up = computeProportions(syntheticFace({ 70: { x: 0.28, y: 0.3 }, 107: { x: 0.45, y: 0.34 }, 300: { x: 0.72, y: 0.3 }, 336: { x: 0.55, y: 0.34 } }));
    expect(up.browTilt).toBeGreaterThan(5);
  });
  it("reads brow thickness from the image", () => {
    const w = 200, h = 200;
    const data = new Uint8ClampedArray(w * h * 4).fill(220); // pale skin
    for (let y = 60; y < 66; y++) for (let x = 0; x < w; x++) { const o = (y * w + x) * 4; data[o] = data[o + 1] = data[o + 2] = 40; }
    const lm = syntheticFace();
    for (const side of [BROWS.left, BROWS.right]) {
      side.upper.forEach((i, k) => (lm[i] = { x: (side === BROWS.left ? 0.3 : 0.6) + k * 0.02, y: 0.3 }));
      side.lower.forEach((i, k) => (lm[i] = { x: (side === BROWS.left ? 0.3 : 0.6) + k * 0.02, y: 0.33 }));
    }
    const faceH = Math.hypot(lm[LM.forehead].x * w - lm[LM.chin].x * w, (lm[LM.forehead].y - lm[LM.chin].y) * h);
    expect(imageMeasures(lm, data, w, h).browThickness).toBeCloseTo(6 / faceH, 6);
  });
});

describe("mole placement", () => {
  const lm = syntheticFace(); // cheeks at x 0.2 / 0.8, eye line y 0.4, mouth y 0.7
  const at = (x: number, y: number) => molePlacement(lm, 1000, 1000, { x, y }, mapping.mole!, { horizontal: [0, 16], vertical: [0, 30] });
  it("puts the photo spot at the same place on the Mii's face", () => {
    expect(at(500, 400)).toEqual({ horizontal: 8, vertical: 19 }); // midline, on the eye line
    expect(at(800, 700)).toEqual({ horizontal: 16, vertical: 5 }); // right edge, mouth level (clamped)
    expect(at(650, 550).horizontal).toBeGreaterThan(8); // right of the nose
  });
});

describe("skin sampling", () => {
  it("takes the middle patch by lightness, skipping a shine and a shadow", () => {
    const shine = { id: "forehead", lab: [76, 12, 22] as [number, number, number] };
    const lit = { id: "cheek", lab: [62, 19, 24] as [number, number, number] };
    const shadow = { id: "other cheek", lab: [49, 17, 25] as [number, number, number] };
    expect(pickPatches([shine, lit, shadow], "median").map((p) => p.id)).toEqual(["cheek"]);
    expect(pickPatches([shine, lit, shadow, lit], "median")).toHaveLength(2);
    expect(pickPatches([shine, shadow], "median")).toHaveLength(2);
    expect(pickPatches([shine, lit, shadow], "all")).toHaveLength(3);
  });
});

describe("animal presets", () => {
  it("has the seven presets with resolvable colours", () => {
    expect(ANIMALS.map((a) => a.id)).toEqual(["cat", "dog", "fox", "rabbit", "bear", "panda", "tiger"]);
    for (const a of ANIMALS) {
      expect(a.layers.length).toBeGreaterThan(0);
      for (const l of a.layers) expect(resolveLayerColour(l, a.colours)).toMatch(/^#[0-9a-f]{6}$/i);
    }
  });
});

describe("face shape", () => {
  // A face outline as a superellipse: n = 2 is an ellipse, higher n is squarer.
  const outline = (n: number) => {
    const o: Record<number, Point> = {};
    FACE_OVAL.forEach((i, k) => {
      const t = (k / FACE_OVAL.length) * 2 * Math.PI, s = Math.sin(t), c = Math.cos(t);
      o[i] = { x: 0.5 + 0.3 * Math.sign(s) * Math.abs(s) ** (2 / n), y: 0.5 - 0.4 * Math.sign(c) * Math.abs(c) ** (2 / n) };
    });
    return o;
  };
  it("measures a square jaw as wider near the chin than a round one", () => {
    const round = computeProportions(syntheticFace(outline(2))).jawTaper;
    const square = computeProportions(syntheticFace(outline(6))).jawTaper;
    expect(round).toBeGreaterThan(0.2);
    expect(square).toBeGreaterThan(round + 0.15);
  });
});

describe("beards", () => {
  const w = 200, h = 200;
  const lm = syntheticFace({ 150: { x: 0.35, y: 0.8 }, 379: { x: 0.65, y: 0.8 }, 136: { x: 0.3, y: 0.75 }, 365: { x: 0.7, y: 0.75 } });
  const face = (lower: (x: number, y: number) => number) => {
    const data = new Uint8ClampedArray(w * h * 4).fill(255);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const v = y > 124 ? lower(x, y) : 200, o = (y * w + x) * 4;
      data[o] = data[o + 1] = data[o + 2] = v;
    }
    return imageMeasures(lm, data, w, h);
  };
  it("finds a rough, dark lower face and not a smooth one", () => {
    const smooth = face(() => 200);
    expect(smooth.beardJawTexture).toBeLessThan(1.75);
    expect(smooth.beardJawDark).toBeCloseTo(0, 6);
    const stubble = face((x, y) => ((x + y) % 2 ? 90 : 150));
    expect(stubble.beardJawTexture).toBeGreaterThan(1.75);
    expect(stubble.beardJawDark).toBeGreaterThan(20);
  });
});

describe("colours from the photo", () => {
  const skin = resolvePalette(palettes, "skin");
  it("matches skin to the presets and the listed grid colours, mapping the photo's lightness", () => {
    const allowed = new Set([...Array.from({ length: 14 }, (_, i) => 100 + i), ...skin!.photo!.also!]);
    const dark = nearestFromPhoto([40, 15, 25], skin, 3);
    expect(dark.every((m) => allowed.has(m.index))).toBe(true);
    expect(hexToLab(nearestFromPhoto([40, 15, 25], skin, 1)[0].hex)[0]).toBeLessThan(40);
    expect(nearestFromPhoto([78, 15, 18], skin, 1)[0].index).toBeLessThanOrEqual(103);
    // Without photo rules it's plain matching.
    expect(nearestFromPhoto(hexToLab("#7c6052"), { entries: skin!.entries }, 1)[0].index).toBeLessThan(100);
  });
  it("doesn't turn mid-brown skin vivid orange", () => {
    expect(nearestFromPhoto([54.5, 23.6, 21.8], skin, 1)[0].index).toBe(31);
    expect(nearestFromPhoto([60.6, 20.7, 23.8], skin, 1)[0].index).toBe(31);
  });
  it("takes a segmented class's lit colour, skipping its edges, shadows and highlights", () => {
    const w = 40, h = 40, data = new Uint8ClampedArray(w * h * 4);
    const labels = new Uint8Array(w * h);
    for (let i = 0; i < w * h; i++) {
      // 1 pixel in 20 is shine; about a third are in shadow; the rest show the hair's colour.
      const shine = i % 20 === 0, shadow = i % 3 === 0;
      data.set(shine ? [240, 230, 220, 255] : shadow ? [5, 4, 3, 255] : [50, 40, 30, 255], i * 4);
      labels[i] = i % w > 4 ? 1 : 0;
    }
    const hair = maskColour(data, w, h, { width: w, height: h, labels }, 1);
    const want = rgbToLab([50, 40, 30]);
    hair!.lab.forEach((v, i) => expect(v).toBeCloseTo(want[i], 1));
    expect(maskColour(data, w, h, { width: w, height: h, labels }, 3)).toBeNull();
  });
});

describe("face paint picture", () => {
  const photo = (w: number, h: number) => {
    const d = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const o = (y * w + x) * 4, inside = (x - w / 2) ** 2 + (y - h / 2) ** 2 < (h / 4) ** 2;
      d.set(inside ? [30, 30, 30, 255] : [250, 250, 250, 255], o); // a dark disc on white
    }
    return d;
  };
  it("crops a centred square at 256 and keeps the subject in the middle", () => {
    const out = cropSquare(photo(400, 200), 400, 200, DEFAULT_CROP, 256);
    expect(out.length).toBe(256 * 256 * 4);
    expect(out[(128 * 256 + 128) * 4]).toBeLessThan(60);
    expect(out[(5 * 256 + 5) * 4]).toBeGreaterThan(200);
    const zoomed = cropSquare(photo(400, 200), 400, 200, { ...DEFAULT_CROP, zoom: 4 }, 256);
    expect(zoomed[(5 * 256 + 5) * 4]).toBeLessThan(60); // zoomed into the disc
  });
  it("removes a plain background but not the subject", () => {
    const sq = cropSquare(photo(256, 256), 256, 256, DEFAULT_CROP, 256);
    const cut = removeBackground(sq, 256, 40);
    expect(cut[(2 * 256 + 2) * 4 + 3]).toBe(0);
    expect(cut[(128 * 256 + 128) * 4 + 3]).toBe(255);
    expect(removeBackground(sq, 256, 0)[(2 * 256 + 2) * 4 + 3]).toBe(255);
  });
});

describe("hair colours from photos", () => {
  it("makes dark, colourless hair black and keeps dark brown hair brown", () => {
    expect(tidyHairColour([12, 3, 2])).toEqual([0, 0, 0]);
    expect(tidyHairColour([20, 2, -6])).toEqual([0, 0, 0]);
    expect(tidyHairColour([17, -11.6, 7.5])).toEqual([0, 0, 0]); // a green reflection in black hair
    expect(tidyHairColour([48, 15, -17])[2]).toBeGreaterThan(0); // purple stage light on brown hair
    expect(tidyHairColour([31, 29, -46])).toEqual([31, expect.closeTo(29 * 1.3), expect.closeTo(-46 * 1.3)]); // really dyed
    const brown = tidyHairColour([20, 7, 11]);
    expect(brown[0]).toBe(20);
    expect(brown[2]).toBeCloseTo(14.3, 5);
  });
  it("leaves grey hair grey", () => {
    const grey = tidyHairColour([60, 1, 2]);
    expect(Math.hypot(grey[1], grey[2])).toBeLessThan(4);
  });
  it("takes the warmth out of pale grey hair but keeps blonde colourful", () => {
    const warmGrey = tidyHairColour([70, 3, 8]);
    expect(Math.hypot(warmGrey[1], warmGrey[2])).toBeLessThan(3);
    const blonde = tidyHairColour([70, 5, 22]);
    expect(blonde[2]).toBeCloseTo(28.6, 5);
  });
});

describe("skin from a portrait", () => {
  const patch = (x: number, L: number, a = 15, b = 25) => ({ p: { x, y: 0 }, lab: [L, a, b] as [number, number, number] });
  const even = [patch(10, 60), patch(20, 62), patch(50, 61), patch(80, 60), patch(90, 62)];
  it("takes the middle patch when the light is even", () => {
    expect(skinColour(even, 50, 5).lab[0]).toBeCloseTo(61, 0);
  });
  it("leans to the lit side only as far as the shadow is deep", () => {
    const some = [patch(10, 70), patch(20, 72), patch(50, 60), patch(80, 40), patch(90, 42)];
    const deep = [patch(10, 80), patch(20, 82), patch(50, 60), patch(80, 20), patch(90, 22)];
    expect(skinColour(some, 50, 5).lab[0]).toBeGreaterThan(60);
    expect(skinColour(some, 50, 5).lab[0]).toBeLessThan(71);
    expect(skinColour(deep, 50, 5).lab[0]).toBeCloseTo(81, 0);
  });
  it("ignores shine, which is paler and less colourful than skin", () => {
    const shiny = [...even, patch(30, 90, 5, 8), patch(70, 92, 5, 8)];
    expect(skinColour(shiny, 50, 5).lab[0]).toBeLessThan(63);
  });
  it("darkens skin that sits well below bright eye whites, and only then", () => {
    expect(skinColour(even, 50, 5, 85).lab[0]).toBeCloseTo(61 - 12, 0);
    expect(skinColour(even, 50, 5, 70).lab[0]).toBeCloseTo(61, 0);
    expect(skinColour(even, 50, 5, null).lab[0]).toBeCloseTo(61, 0);
  });
});

describe("hair matching", () => {
  it("counts hair drawn beside the face where the photo has none, but not hair on top", () => {
    const n = 36, rays = (f: (deg: number) => number) => Array.from({ length: n }, (_, i) => f(i * 10));
    const beside = (deg: number) => { const away = Math.min(deg, 360 - deg); return away >= 80 && away <= 135; };
    const photo = { outer: rays((d) => (beside(d) ? 100 : 180)) };
    expect(sideExcess(photo, { outer: rays(() => 100) })).toBe(0);
    expect(sideExcess(photo, { outer: rays((d) => (beside(d) ? 100 : 300)) })).toBe(0);
    expect(sideExcess(photo, { outer: rays((d) => (beside(d) ? 200 : 100)) })).toBeCloseTo(1);
  });
  const table: HairTable = {
    frame: { width: 448, height: 560, centre_x: 214, centre_y: 340, eye_y: 348, chin_y: 498, half_width: 118 },
    angles: 4, max_radius: 340, step: 4,
    hair: {
      "0": { inner: [0, 0, 0, 0], outer: [0, 0, 0, 0], special: false, curly: false, bold: false },
      "1": { inner: [150, 0, 0, 0], outer: [200, 0, 0, 0], special: false, curly: false, bold: false },
      "2": { inner: [150, 130, 200, 130], outer: [220, 200, 300, 200], special: false, curly: false, bold: false },
      "3": { inner: [150, 130, 200, 130], outer: [220, 200, 300, 200], special: false, curly: true, bold: true },
      "4": { inner: [150, 130, 200, 130], outer: [220, 200, 300, 200], special: true, curly: false, bold: false },
    },
  };
  const longHair = { inner: [150, 130, 200, 130], outer: [220, 200, 300, 200], known: [340, 340, 340, 340], area: 1 };
  it("scores identical hair as 1 and separate hair as 0", () => {
    expect(overlap(longHair, table.hair["2"])).toBeCloseTo(1, 6);
    expect(overlap({ inner: [10, 0, 0, 0], outer: [20, 0, 0, 0] }, table.hair["1"])).toBe(0);
  });
  it("only compares as far as the photo goes", () => {
    const cropped = { inner: [150, 130, 200, 130], outer: [220, 200, 250, 200], known: [340, 340, 250, 340] };
    expect(overlap(cropped, table.hair["2"])).toBeCloseTo(1, 6);
  });
  it("prefers straight over curly on a tie, leaves out buns and the bald option", () => {
    const m = matchHair(longHair, table).map((x) => x.option);
    expect(m[0]).toBe(2);
    expect(m).not.toContain(4);
    expect(m).not.toContain(0);
  });
  it("can be told the hair's texture", () => {
    expect(matchHair(longHair, table, "curly").map((x) => x.option)).toEqual([3]);
    expect(matchHair(longHair, table, "straight").map((x) => x.option)).not.toContain(3);
  });
  it("gives no hair the bald option, and very little hair bald first", () => {
    expect(matchHair({ ...longHair, area: 0 }, table)).toEqual([{ option: 0, score: 1 }]);
    const thin = matchHair({ ...longHair, area: 0.02 }, table).map((x) => x.option);
    expect(thin[0]).toBe(0);
    expect(thin).toContain(2);
  });
  it("lines the photo's face up on the Mii's when measuring", () => {
    // A face filling the middle of a square photo, with hair in the top half of the mask only.
    const lm: Point[] = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5 }));
    for (const i of [33, 133]) lm[i] = { x: 0.4, y: 0.5 };
    for (const i of [263, 362]) lm[i] = { x: 0.6, y: 0.5 };
    lm[234] = { x: 0.3, y: 0.55 }; lm[454] = { x: 0.7, y: 0.55 }; lm[152] = { x: 0.5, y: 0.8 };
    const size = 100, labels = new Uint8Array(size * size);
    for (let y = 0; y < 30; y++) labels.fill(1, y * size, y * size + size);
    const ph = photoHair(lm, labels, size, size, 1, 1, table);
    // Eye line to chin is 0.3 of the photo and 150 px on the Mii. The hair's edge at y = 0.3 is 0.2 above
    // the eye line, so 100 px above it on the Mii: y 248, which is 92 px up from the head's middle.
    expect(ph.inner[0]).toBeGreaterThanOrEqual(90);
    expect(ph.inner[0]).toBeLessThanOrEqual(100);
    expect(ph.inner[2]).toBe(0); // no hair straight down
    expect(ph.area).toBeGreaterThan(0.1);
  });
});

describe("hair sample", () => {
  it("evens out a dim or tinted photo from its eye whites, part of the way", () => {
    const typical = [0.6, 0.42, 0.37];
    const same = lightingBalance(typical)!;
    expect(same[1]).toBe(1); // a well-lit white stays put
    expect(same[0]).toBeCloseTo(1, 1);
    expect(same[2]).toBeCloseTo(1, 1);
    const dim = lightingBalance(typical.map((v) => v * 0.31))!;
    expect(dim[1]).toBeGreaterThan(1.5); // about 2.2: back up to a white of lightness 62
    expect(dim[1]).toBeLessThanOrEqual(3);
    const warm = lightingBalance([0.6, 0.42, 0.18])!;
    expect(warm[2]).toBeGreaterThan(1.2); // less blue in the white, so blue comes up
    expect(warm[2]).toBeLessThan(0.88 / (0.18 / 0.42)); // but not all the way
    expect(lightingBalance(null)).toBeNull();
    expect(lightingBalance([0.01, 0.01, 0.01])).toBeNull(); // dark glasses, not a dim eye white
  });

  it("goes halfway when dark hair's lit part looks grey", () => {
    expect(hairSample([42, 4, 2], [24, 2, 0])).toEqual([33, 3, 1]);
  });
  it("keeps the lit part of real grey, and of brown or blonde hair", () => {
    expect(hairSample([67, 1, 4], [58, 1, 3])).toEqual([67, 1, 4]);
    expect(hairSample([45, 12, 25], [25, 10, 18])).toEqual([45, 12, 25]);
  });
});

describe("lipstick", () => {
  const cfg = yaml<MappingConfig>("config/mapping.yaml");
  const base = computeProportions(Array.from({ length: 478 }, (_, i) => ({ x: 0.3 + (i % 20) / 50, y: 0.2 + (i % 30) / 50 })));
  const mouth = (m: Record<string, number>) => describeShape({ ...base, teeth: 0, mouthGap: 0, mouthLift: 0, lipRed: 0, ...m }, cfg).find((d) => d.feature === "mouth")?.label;
  it("uses a part with coloured lips only when the lips are clearly redder than the cheeks", () => {
    expect(mouth({ lipRed: 20, teeth: 30, mouthGap: 0.1 })).toBe("lips and teeth");
    expect(mouth({ lipRed: 20, mouthLift: 0.04 })).toBe("lips smiling");
    expect(mouth({ lipRed: 20 })).toBe("lips");
    expect(mouth({ lipRed: 5, teeth: 30, mouthGap: 0.1 })).toBe("smiling with teeth");
  });
});

describe("facial hair rules", () => {
  const cfg = yaml<MappingConfig>("config/mapping.yaml");
  const base = computeProportions(Array.from({ length: 478 }, (_, i) => ({ x: 0.3 + (i % 20) / 50, y: 0.2 + (i % 30) / 50 })));
  const pick = (m: Record<string, number>) => {
    const out = describeShape({ ...base, beardBandDark: 0, beardBandChroma: 0, beardBandSide: 0, beardChinChroma: 0, beardJawChroma: 0, beardJawTexture: 1, mouthLift: 0.05, ...m }, cfg);
    return Object.fromEntries(out.filter((d) => d.feature.startsWith("facial_hair")).map((d) => [d.feature, d.label]));
  };
  it("sees nothing on a clean-shaven face", () => {
    expect(pick({})).toEqual({ facial_hair: "none", facial_hair_b: "none", facial_hair_c: "none" });
  });
  it("finds a moustache from colour loss, and not from a shadow that keeps its colour", () => {
    expect(pick({ beardBandDark: 22, beardBandChroma: 9, beardBandSide: 24 }).facial_hair_b).toBe("moustache");
    expect(pick({ beardBandDark: 28, beardBandChroma: -2, beardBandSide: 12 }).facial_hair_b).toBe("none");
  });
  it("ignores the dark folds of a big smile", () => {
    expect(pick({ beardBandDark: 36, beardBandChroma: 9.7, beardBandSide: 22, mouthLift: 0.2 }).facial_hair_b).toBe("none");
  });
  it("doesn't take rough skin or stray hair on the jaw for stubble", () => {
    expect(pick({ beardJawTexture: 3 }).facial_hair).toBe("none");
  });
  it("gives a beard both the beard and the moustache", () => {
    expect(pick({ beardJawTexture: 4, beardJawChroma: 10 })).toMatchObject({ facial_hair_c: "full beard", facial_hair_b: "moustache" });
  });
  it("gives a goatee the chin and the moustache", () => {
    expect(pick({ beardChinChroma: 17 })).toMatchObject({ facial_hair_c: "goatee", facial_hair_b: "moustache" });
  });
});

describe("fringe and back together", () => {
  const known = [300, 300, 300, 300];
  const table = {
    frame: { width: 1, height: 1, centre_x: 0, centre_y: 0, eye_y: 0, chin_y: 1, half_width: 1 }, angles: 4, max_radius: 300, step: 4, hair: {},
    fringe: {
      "1": { inner: [100, 0, 0, 0], outer: [160, 0, 0, 0], plain: true, long: true },
      "2": { inner: [100, 100, 100, 100], outer: [160, 160, 160, 160], plain: false },
    },
    back: {
      "3": { inner: [130, 130, 130, 130], outer: [160, 160, 160, 160], plain: true },
      "4": { inner: [100, 100, 100, 100], outer: [160, 160, 160, 160], plain: false },
    },
  };
  const photo = { inner: [100, 130, 130, 130], outer: [160, 160, 160, 160], known, area: 1 };

  it("picks the plain pair for long hair when it beats the best set", () => {
    expect(matchCombo(photo, table, 0.2)).toMatchObject({ fringe: 1, back: 3 });
  });
  it("needs to beat the set by a margin", () => {
    expect(matchCombo(photo, table, 1)).toBeNull();
  });
  it("keeps short fringes for hair that's really on the forehead", () => {
    const short = { ...table, fringe: { "5": { inner: [100, 0, 0, 0], outer: [160, 0, 0, 0], plain: true, long: false } } };
    expect(matchCombo(photo, short, 0)).toBeNull();
    const low = { ...photo, inner: [60, 130, 130, 130] };
    expect(matchCombo(low, short, -1)).toMatchObject({ fringe: 5, back: 3 });
    expect(hairlineHeight(low)).toBe(60);
    expect(matchCombo({ ...low, turned: true }, short, -1)).toBeNull();
  });
  it("leaves short hair, curly hair and tables without the pieces to the sets", () => {
    expect(matchCombo({ ...photo, area: 0.3 }, table, 0)).toBeNull();
    expect(matchCombo({ ...photo, look: "curly" }, table, 0)).toBeNull();
    expect(matchCombo(photo, table, 0, "curly")).toBeNull();
    expect(matchCombo(photo, { ...table, fringe: undefined }, 0)).toBeNull();
  });
});

describe("hair texture", () => {
  // A picture with every pixel marked as hair, lit by `value(x, y)`.
  const picture = (value: (x: number, y: number) => number, w = 300, h = 300) => {
    const rgba = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const v = value(x, y), k = (y * w + x) * 4;
      rgba[k] = rgba[k + 1] = rgba[k + 2] = v;
      rgba[k + 3] = 255;
    }
    return { rgba, w, h, labels: new Uint8Array(w * h).fill(1) };
  };

  it("reads straight strands as lined up and curls as not", () => {
    const strands = picture((x) => 100 + 60 * Math.sin(x / 2));
    const curls = picture((x, y) => 100 + 60 * Math.sin(x / 6 + 2 * Math.sin(y / 9)) * Math.sin(y / 6 + 2 * Math.sin(x / 9)));
    const a = hairCoherence(strands.rgba, strands.w, strands.h, strands.labels, strands.w, strands.h, 1, 40)!;
    const b = hairCoherence(curls.rgba, curls.w, curls.h, curls.labels, curls.w, curls.h, 1, 40)!;
    expect(a.coherence).toBeGreaterThan(0.9);
    expect(b.coherence).toBeLessThan(0.63);
  });

  it("gives no reading without enough hair", () => {
    const none = picture(() => 100);
    none.labels.fill(0);
    expect(hairCoherence(none.rgba, none.w, none.h, none.labels, none.w, none.h, 1, 40)).toBeNull();
    expect(hairLook(null)).toBeUndefined();
    expect(hairLook({ coherence: 0.2, area: 1 })).toBeUndefined();
  });

  it("calls low coherence curly and high smooth", () => {
    expect(hairLook({ coherence: 0.5, area: 5 })).toBe("curly");
    expect(hairLook({ coherence: 0.6, area: 5 })).toBeUndefined();
    expect(hairLook({ coherence: 0.8, area: 5 })).toBe("smooth");
    expect(hairLook({ coherence: 0.8, area: 2.2 })).toBeUndefined();
  });

  it("keeps big curly sets away from smooth hair unless curly is asked for", () => {
    const ring = { inner: [10, 10, 10, 10], outer: [90, 90, 90, 90] };
    const table = {
      frame: { width: 1, height: 1, centre_x: 0, centre_y: 0, eye_y: 0, chin_y: 1, half_width: 1 }, angles: 4, max_radius: 100, step: 4,
      hair: {
        "1": { ...ring, special: false, curly: true, bold: true },
        "2": { inner: [10, 10, 10, 10], outer: [50, 50, 50, 50], special: false, curly: false, bold: false },
      },
    };
    const photo = { ...ring, known: [100, 100, 100, 100], area: 1 };
    expect(matchHair(photo, table)[0].option).toBe(1);
    expect(matchHair({ ...photo, look: "smooth" }, table)[0].option).toBe(2);
    expect(matchHair({ ...photo, look: "smooth" }, table, "curly")[0].option).toBe(1);
    expect(matchHair({ inner: [10, 10, 10, 10], outer: [50, 50, 50, 50], known: photo.known, area: 1, look: "curly" }, table).map((m) => m.option)).toEqual([1]);
  });
});

describe("fitting a face to the head", () => {
  const eyes = { eyeL: { x: 80, y: 100 }, eyeR: { x: 120, y: 100 } };
  const a = alignment(eyes.eyeL, eyes.eyeR, { x: 60, y: 110 }, { x: 140, y: 110 }, { x: 100, y: 170 });
  it("puts the cheeks and chin where the head's are, and goes both ways", () => {
    expect(toAligned(a, { x: 60, y: 110 }).x).toBeCloseTo(HEAD.centreX - HEAD.halfWidth);
    expect(toAligned(a, { x: 140, y: 110 }).x).toBeCloseTo(HEAD.centreX + HEAD.halfWidth);
    expect(toAligned(a, { x: 100, y: 170 }).y).toBeCloseTo(HEAD.chinY);
    const back = toPhoto(a, toAligned(a, { x: 33, y: 44 }));
    expect(back.x).toBeCloseTo(33);
    expect(back.y).toBeCloseTo(44);
  });
  it("levels a tilted face", () => {
    const tilted = alignment({ x: 0, y: 0 }, { x: 10, y: 10 }, { x: -10, y: -10 }, { x: 20, y: 20 }, { x: -20, y: 20 });
    const l = toAligned(tilted, { x: 0, y: 0 }), r = toAligned(tilted, { x: 10, y: 10 });
    expect(l.y).toBeCloseTo(r.y);
  });
  it("eases hair past the canvas edge in, and leaves it alone when it fits", () => {
    expect(easeAxis(100, 60, -30, 2)).toBe(100); // below the anchor: untouched
    expect(easeAxis(30, 60, 10, 2)).toBe(30); // it fits: untouched
    expect(easeAxis(60, 60, -30, 2)).toBeCloseTo(60);
    expect(easeAxis(2, 60, -30, 2)).toBeCloseTo(-30);
    expect(easeAxis(2, 60, -500, 2)).toBeGreaterThan(-500); // too far to squeeze: cut instead
    expect(easeAxis(253, 212, 300, 253)).toBeCloseTo(300);
    expect(easeAxis(230, 212, 240, 253)).toBe(230);
  });
  it("rounds off a top the photo cut flat, and leaves a curved one", () => {
    const n = 256, flat = new Uint8ClampedArray(n * n * 4);
    for (let y = 2; y < 200; y++) for (let x = 40; x < 216; x++) flat[(y * n + x) * 4 + 3] = 255;
    roundFlatTop(flat, n);
    expect(flat[(2 * n + 42) * 4 + 3]).toBe(0);
    expect(flat[(2 * n + 128) * 4 + 3]).toBe(255);
    expect(flat[(100 * n + 42) * 4 + 3]).toBe(255);
    const round = new Uint8ClampedArray(n * n * 4);
    for (let y = 2; y < 200; y++) for (let x = 40; x < 216; x++) if (((x - 128) / 90) ** 2 + ((y - 90) / 88) ** 2 <= 1) round[(y * n + x) * 4 + 3] = 255;
    const before = round.slice();
    roundFlatTop(round, n);
    expect(Array.from(round)).toEqual(Array.from(before));
  });
  it("keeps the face and hair, and only the person it found", () => {
    const w = 200, h = 240, rgba = new Uint8ClampedArray(w * h * 4).fill(255), labels = new Uint8Array(w * h);
    for (let y = 40; y < 170; y++) for (let x = 60; x < 140; x++) labels[y * w + x] = y < 70 ? 1 : 3;
    for (let y = 40; y < 170; y++) for (let x = 170; x < 190; x++) labels[y * w + x] = 3; // someone else
    const fit = fitFace({ rgba, width: w, height: h, labels, maskW: w, maskH: h, keepClasses: [1, 3, 5], faceClass: 3, hairClass: 1, ...eyes,
      cheekL: { x: 60, y: 110 }, cheekR: { x: 140, y: 110 }, chin: { x: 100, y: 170 }, hairline: { x: 100, y: 70 }, nose: { x: 100, y: 120 } });
    expect(fit.rgba[(128 * 256 + 128) * 4 + 3]).toBe(255);
    expect(fit.rgba[(128 * 256 + 250) * 4 + 3]).toBe(0);
    expect(fit.skin[0]).toBeCloseTo(255);
    expect(fit.hair![0]).toBeCloseTo(255);
  });
});

describe("making an item", () => {
  it("keeps only the region that was tapped", () => {
    const labels = [0, 1, 1, 0,
                    0, 1, 1, 0,
                    0, 0, 0, 0,
                    1, 1, 0, 1];
    const keep = keepRegion(labels, 4, 4, 1, 0);
    expect(Array.from(keep).reduce((a, b) => a + b, 0)).toBe(4);
    expect(keep[12]).toBe(0);
  });
  it("reduces colours and leaves see-through pixels alone", () => {
    const rgba = [255, 0, 0, 255, 250, 5, 0, 255, 0, 0, 255, 255, 9, 9, 9, 0];
    const out = reduceColours(rgba, 2);
    expect([out[0], out[1]]).toEqual([out[4], out[5]]);
    expect(out[8]).toBe(0);
    expect(out[10]).toBe(255);
    expect(Array.from(out.slice(12))).toEqual([9, 9, 9, 0]);
    expect(reduceColours([0, 0, 0, 0], 4)[3]).toBe(0);
  });
  it("estimates the painting time from console timings", () => {
    expect(paintMinutes(24, 42500)).toBe(20);
    expect(paintMinutes(24, 42500, 3)).toBe(10);
    expect(paintMinutes(8, 1000)).toBe(5);
  });
});

describe("exposure from the eye whites", () => {
  it("takes back only as much as keeps skin from blowing out", () => {
    expect(easedExposure([1.8, 1.8, 1.8], 75)).toBeNull();
    expect(easedExposure([1, 1, 1], 95)).toBeNull();
    expect(easedExposure(null, 95)).toBeNull();
    const eased = easedExposure([2, 2, 2], 95)!;
    expect(eased[1]).toBeLessThan(2);
    expect(eased[1]).toBeGreaterThanOrEqual(1);
    expect(easedExposure([1.05, 1.05, 1.05], 95)![1]).toBeCloseTo(1);
  });
});

describe("finding a face in an everyday photo", () => {
  const face = (x0: number, x1: number) => { const lm = Array.from({ length: 468 }, () => ({ x: (x0 + x1) / 2, y: 0.5 })); lm[234] = { x: x0, y: 0.5 }; lm[454] = { x: x1, y: 0.5 }; return lm; };
  it("takes the biggest face", () => {
    const small = face(0.1, 0.2), big = face(0.5, 0.9);
    expect(largestFace([small, big])).toBe(big);
    expect(largestFace([])).toBeNull();
  });
  it("measures how far the head is turned", () => {
    const lm = face(0.3, 0.7);
    lm[33] = { x: 0.4, y: 0.45 }; lm[263] = { x: 0.6, y: 0.45 };
    lm[1] = { x: 0.5, y: 0.55 };
    expect(headTurn(lm, 1)).toBeCloseTo(0);
    lm[1] = { x: 0.6, y: 0.55 };
    expect(headTurn(lm, 1)).toBeCloseTo(0.5);
  });
  it("leaves a portrait alone and crops in on a small face", () => {
    expect(faceCropBox(face(0.35, 0.65), 1000, 1000)).toBeNull();
    expect(faceCropBox(face(0.45, 0.55), 1000, 1000)).toEqual({ x: 300, y: 320, w: 400, h: 400 });
  });
  it("keeps the crop inside the photo", () => {
    const box = faceCropBox(face(0.01, 0.11), 1000, 1000)!;
    expect(box.x).toBe(0);
    expect(box.w).toBeLessThanOrEqual(400);
  });
  it("covers the whole photo with overlapping crops", () => {
    const tiles = tileBoxes(1000, 600);
    expect(tiles.every((t) => t.x >= 0 && t.y >= 0 && t.x + t.w <= 1000 && t.y + t.h <= 600)).toBe(true);
    expect(tiles.some((t) => t.x + t.w === 1000 && t.y + t.h === 600)).toBe(true);
    expect(tiles.some((t) => t.w === 333)).toBe(true);
  });
  it("maps a face found on the padded canvas back onto the picture", () => {
    const g = padGeometry(473, 500);
    expect(g).toEqual({ pad: 250, w: 973, h: 1000 });
    const back = fromPadded({ x: (250 + 236.5) / 973, y: (250 + 400) / 1000, z: 0.1 }, g, 473, 500);
    expect(back.x).toBeCloseTo(0.5, 9);
    expect(back.y).toBeCloseTo(0.8, 9);
    expect(back.z).toBe(0.1);
    expect(padGeometry(473, 500, 0.25)).toEqual({ pad: 125, w: 723, h: 750 });
  });
});

describe("skin tone choices", () => {
  it("offers the colours a photo can match to, lightest first", () => {
    const pal = { photo: { presets_only: true, also: [31] }, entries: [
      { index: 61, hex: "#8c4e3f" }, { index: 31, hex: "#d09b69" }, { index: 112, hex: "#622915", preset: 12 }, { index: 100, hex: "#fcd8be", preset: 0 },
    ] };
    expect(toneChoices(pal).map((m) => m.index)).toEqual([100, 31, 112]);
    expect(toneChoices(undefined)).toEqual([]);
  });
});

describe("skin from a photo", () => {
  const skin = { photo: { presets_only: true, also: [31, 61, 72], lightness: [-52.2, 1.9] as [number, number], chroma: 0.9, plain_distance: true, pink_lift: [0.8, 50] as [number, number] }, entries: [
    { index: 31, hex: "#d09b69" }, { index: 61, hex: "#8c4e3f" }, { index: 72, hex: "#f19973" }, { index: 102, hex: "#ffbda5", preset: 2 },
  ] };
  it("keeps a pale face light, even a flushed one, and doesn't send it to tan", () => {
    expect(nearestFromPhoto([55, 27, 20], skin, 1)[0].index).toBe(102);
    expect(nearestFromPhoto([66, 17, 24], skin, 1)[0].index).toBe(102);
    expect(nearestFromPhoto([63, 13, 14], skin, 1)[0].index).toBe(102);
  });
  it("still finds dark and light skin", () => {
    expect(nearestFromPhoto([42, 18, 20], skin, 1)[0].index).toBe(61);
    expect(nearestFromPhoto([72, 20, 22], skin, 1)[0].index).toBe(102);
  });
});

describe("blockPicture", () => {
  it("makes each block one averaged colour and leaves mostly see-through blocks unpainted", () => {
    const size = 7;
    const rgba = new Uint8ClampedArray(size * size * 4);
    const put = (x: number, y: number, r: number) => rgba.set([r, 0, 0, 255], (y * size + x) * 4);
    for (let y = 0; y < 3; y++) for (let x = 0; x < 3; x++) put(x, y, x === 0 ? 30 : 60);
    put(3, 0, 200); // one solid pixel of nine: unpainted
    const out = blockPicture(rgba, size, 3);
    expect(out[0]).toBe(50);
    expect(out[(2 * size + 2) * 4]).toBe(50);
    expect(out[3 * 4 + 3]).toBe(0);
    expect(out[(6 * size + 6) * 4 + 3]).toBe(0); // the leftover row and column stay empty
  });
});

function picture(w: number, ht: number, at: (x: number, y: number) => number[]): Uint8ClampedArray {
  const out = new Uint8ClampedArray(w * ht * 4);
  for (let y = 0; y < ht; y++) for (let x = 0; x < w; x++) out.set(at(x, y), (y * w + x) * 4);
  return out;
}

describe("starting a photo", () => {
  it("finds a plain background, but not a hole inside the subject that happens to match it", () => {
    const px = picture(40, 40, (x, y) => {
      const inside = x >= 10 && x < 30 && y >= 10 && y < 30, hole = x >= 18 && x < 22 && y >= 18 && y < 22;
      return inside && !hole ? [20, 20, 30, 255] : [250, 250, 250, 255];
    });
    const back = plainBackground(px, 40, 40)!;
    expect(back[0]).toBe(1);
    expect(back[15 * 40 + 15]).toBe(0);
    expect(back[20 * 40 + 20]).toBe(0);
  });
  it("won't guess on a busy background", () => {
    expect(plainBackground(picture(40, 40, (x, y) => [(x * 37) % 255, (y * 91) % 255, ((x + y) * 13) % 255, 255]), 40, 40)).toBeNull();
  });
  it("knows a picture that's already cut out", () => {
    expect(hasTransparency(picture(20, 20, (x) => [9, 9, 9, x < 10 ? 0 : 255]))).toBe(true);
    expect(hasTransparency(picture(20, 20, () => [9, 9, 9, 255]))).toBe(false);
  });
  it("lifts a blue-tinted white, and leaves a colourful or dark picture alone", () => {
    const blue = picture(20, 20, () => [190, 205, 225, 255]);
    liftWhites(blue);
    expect(Math.abs(blue[0] - blue[2])).toBeLessThan(6);
    const burger = picture(20, 20, () => [230, 170, 90, 255]);
    liftWhites(burger);
    expect([burger[0], burger[1], burger[2]]).toEqual([230, 170, 90]);
    const dark = picture(20, 20, () => [30, 32, 36, 255]);
    liftWhites(dark);
    expect(dark[0]).toBe(30);
  });
});

describe("straightening", () => {
  it("takes the size from the sides of the quad", () => {
    expect(quadSize([[0, 0], [100, 0], [100, 209], [0, 209]])).toEqual([100, 209]);
    expect(quadSize([[0, 0], [2000, 0], [2000, 1000], [0, 1000]])).toEqual([1024, 512]);
  });
  it("works back to a thing's real shape through the camera's perspective", () => {
    // A 71.5 x 149.6 card leaning back 40 degrees, seen by a camera with a 1500 px focal length, in a 1600 x 1200 photo.
    const lean = (40 * Math.PI) / 180;
    const project = (x: number, y: number): [number, number] => {
      const py = y * Math.cos(lean), z = 400 + y * Math.sin(lean);
      return [800 + (1500 * (x + 25)) / z, 600 + (1500 * py) / z];
    };
    const q: [number, number][] = [project(-35.75, -74.8), project(35.75, -74.8), project(35.75, 74.8), project(-35.75, 74.8)];
    const [w, ht] = quadSize(q, 1600, 1200);
    expect(ht / w).toBeGreaterThan(149.6 / 71.5 * 0.93); // leaning one way, the lens is a guess
    expect(ht / w).toBeLessThan(149.6 / 71.5 * 1.07);
    // The same, turned as well, so it leans two ways.
    const turn = (30 * Math.PI) / 180;
    const both = (x: number, y: number): [number, number] => {
      const x2 = x * Math.cos(turn), z0 = x * Math.sin(turn), py = y * Math.cos(lean), z = 400 + z0 + y * Math.sin(lean);
      return [800 + (1500 * x2) / z, 600 + (1500 * py) / z];
    };
    const [w2, h2] = quadSize([both(-35.75, -74.8), both(35.75, -74.8), both(35.75, 74.8), both(-35.75, 74.8)], 1600, 1200);
    expect(h2 / w2).toBeGreaterThan(149.6 / 71.5 * 0.97);
    expect(h2 / w2).toBeLessThan(149.6 / 71.5 * 1.03);
  });
  it("copies a rectangle exactly, and stands a skewed one upright", () => {
    const src = picture(40, 40, (x, y) => [x * 6, y * 6, 0, 255]);
    const same = warpQuad(src, 40, 40, [[0, 0], [40, 0], [40, 40], [0, 40]], 40, 40);
    expect(same[(20 * 40 + 10) * 4]).toBe(60);
    expect(same[(20 * 40 + 10) * 4 + 1]).toBe(120);
    const skew = picture(60, 60, (x, y) => (x - 0.5 * y >= 10 && x - 0.5 * y < 30 ? [250, 0, 0, 255] : [0, 0, 250, 255]));
    const up = warpQuad(skew, 60, 60, [[10, 0], [30, 0], [50, 40], [30, 40]], 20, 40);
    let red = 0;
    for (let i = 0; i < up.length; i += 4) if (up[i] > 200) red++;
    expect(red).toBeGreaterThan(20 * 40 * 0.9);
  });
});

describe("unlikelyBeard", () => {
  const skin = [70, 14, 18];
  it("drops a white 'beard' under dark brows and brown hair (a microphone's highlight)", () => {
    expect(unlikelyBeard([93, 1, 4], skin, [30, 10, 12], [52, 9, 20], true)).toBe(true);
  });
  it("keeps a white beard under grey hair, on a bald head, or with pale brows", () => {
    expect(unlikelyBeard([93, 1, 4], skin, [30, 10, 12], [85, 1, 3], true)).toBe(false);
    expect(unlikelyBeard([75, 2, 5], skin, [2, 0, 0], [64, 30, 48], false)).toBe(false);
    expect(unlikelyBeard([90, 1, 4], skin, [60, 3, 8], [52, 9, 20], true)).toBe(false);
  });
  it("keeps a beard darker than the skin", () => {
    expect(unlikelyBeard([25, 3, 6], skin, [30, 10, 12], [20, 3, 5], true)).toBe(false);
  });
});

describe("nearestHairFromPhoto", () => {
  const hair = resolvePalette(palettes, "hair")!;
  it("gives lit brown hair a brown, not the taupe grey it is nearest to", () => {
    expect(nearestFromPhoto([52, 9, 20], hair, 1)[0].index).toBe(50);
    expect(nearestHairFromPhoto([52, 9, 20], hair)[0].index).toBe(82);
  });
  it("leaves greying hair, which samples less colourful, on a grey", () => {
    expect(nearestHairFromPhoto([40, 7, 11], hair)[0].index).toBe(50);
    expect(nearestHairFromPhoto([60, 4, 12], hair)[0].index).toBe(nearestFromPhoto([60, 4, 12], hair, 1)[0].index);
  });
});

describe("hatShare", () => {
  // a face from (0.4, 0.4) to (0.6, 0.7) on a 100x100 segmentation
  const lm = [{ x: 0.4, y: 0.4 }, { x: 0.6, y: 0.7 }];
  const labels = (fill: (x: number, y: number) => number) => {
    const out = new Uint8Array(100 * 100);
    for (let y = 0; y < 100; y++) for (let x = 0; x < 100; x++) out[y * 100 + x] = fill(x, y);
    return out;
  };
  it("finds a hat: accessory pixels just above the face", () => {
    expect(hatShare(lm, labels((_x, y) => (y >= 25 && y < 40 ? 5 : 0)), 100, 100)).toBeGreaterThan(HAT);
  });
  it("hair above the face is no hat", () => {
    expect(hatShare(lm, labels((_x, y) => (y >= 25 && y < 40 ? 1 : 0)), 100, 100)).toBe(0);
  });
});


describe("taking a stray bit off a cut-out", () => {
  // a 10 x 10 cut-out: the thing fills rows 0-7, a stray bit sits in rows 8-9 (2026-12-02: a hot dog kept a scrap
  // of the one behind it)
  const cut = () => {
    const rgba = new Uint8ClampedArray(10 * 10 * 4);
    for (let i = 0; i < 100; i++) rgba[i * 4 + 3] = 255;
    return rgba;
  };
  const rows = (from: number, to: number, w = 10, ht = 10) => {
    const m = new Uint8Array(w * ht);
    for (let y = Math.floor(from * ht / 10); y < Math.ceil(to * ht / 10); y++) for (let x = 0; x < w; x++) m[y * w + x] = 1;
    return m;
  };
  it("clears what the model found at the tap", () => {
    const rgba = cut();
    expect(takeAway(rgba, 10, 10, rows(8, 10), 10, 10)).toEqual({ removed: 20, kept: 80, refused: false });
    expect(rgba[85 * 4 + 3]).toBe(0);
    expect(rgba[5 * 4 + 3]).toBe(255);
  });
  it("scales a mask of another size to the cut-out", () => {
    const rgba = cut();
    expect(takeAway(rgba, 10, 10, rows(8, 10, 20, 20), 20, 20).removed).toBe(20);
  });
  it("refuses to take most of the thing away", () => {
    const rgba = cut();
    expect(takeAway(rgba, 10, 10, rows(0, 8), 10, 10)).toEqual({ removed: 0, kept: 100, refused: true });
    expect(rgba[5 * 4 + 3]).toBe(255);
  });
  it("leaves see-through parts alone", () => {
    const rgba = cut();
    for (let i = 80; i < 100; i++) rgba[i * 4 + 3] = 0;
    expect(takeAway(rgba, 10, 10, rows(8, 10), 10, 10)).toEqual({ removed: 0, kept: 80, refused: false });
  });
});
