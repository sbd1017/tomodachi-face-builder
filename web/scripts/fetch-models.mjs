// Downloads the face models into public/models (the same on Mac, Windows and Linux; npm runs scripts through cmd.exe
// on Windows, which has no mkdir -p or curl -o). With --if-missing it does nothing when they're already there.
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const BASE = "https://storage.googleapis.com/mediapipe-models";
const MODELS = {
  "face_landmarker.task": `${BASE}/face_landmarker/face_landmarker/float16/1/face_landmarker.task`,
  "selfie_multiclass_256x256.tflite": `${BASE}/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite`,
  "magic_touch.tflite": `${BASE}/interactive_segmenter/magic_touch/float32/latest/magic_touch.tflite`,
};
const dir = join(import.meta.dirname, "..", "public", "models");
const ifMissing = process.argv.includes("--if-missing");

mkdirSync(dir, { recursive: true });
for (const [name, url] of Object.entries(MODELS)) {
  const out = join(dir, name);
  if (ifMissing && existsSync(out)) continue;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${name}: HTTP ${res.status}`);
  writeFileSync(out, Buffer.from(await res.arrayBuffer()));
  console.log(`${name}: ${(await import("node:fs")).statSync(out).size} bytes`);
}
