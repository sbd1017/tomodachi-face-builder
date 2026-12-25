import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";
import fs from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "..");
const SPECS = path.join(ROOT, "specs");
const WASM = path.join(import.meta.dirname, "node_modules/@mediapipe/tasks-vision/wasm");
const SAFE = /^[a-z0-9][a-z0-9._-]{0,60}\.json$/i;

/** Tiny local API so the web app can list, read and write specs/ directly. */
function specsApi(): Plugin {
  const list = () => {
    const out: { file: string; name: string; subject_type?: string; where: string }[] = [];
    for (const [dir, where] of [[SPECS, "specs"], [path.join(SPECS, "examples"), "example"]] as const) {
      if (!fs.existsSync(dir)) continue;
      for (const f of fs.readdirSync(dir)) {
        if (!f.endsWith(".json")) continue;
        try {
          const spec = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
          out.push({ file: where === "example" ? `examples/${f}` : f, name: spec.name ?? f, subject_type: spec.subject_type, where });
        } catch {
          /* skip broken files */
        }
      }
    }
    return out;
  };
  return {
    name: "tfb-specs-api",
    configureServer(server) {
      server.middlewares.use("/api/specs", (req, res) => {
        const rel = decodeURIComponent((req.url ?? "/").replace(/^\/+/, "").split("?")[0]);
        const send = (code: number, body: unknown) => {
          res.statusCode = code;
          res.setHeader("Content-Type", "application/json");
          res.end(JSON.stringify(body));
        };
        if (!rel) return req.method === "GET" ? send(200, list()) : send(405, { error: "method" });
        const isExample = rel.startsWith("examples/");
        const name = isExample ? rel.slice("examples/".length) : rel;
        if (!SAFE.test(name)) return send(400, { error: "bad file name" });
        const file = path.join(isExample ? path.join(SPECS, "examples") : SPECS, name);
        if (req.method === "GET") {
          if (!fs.existsSync(file)) return send(404, { error: "not found" });
          res.setHeader("Content-Type", "application/json");
          return res.end(fs.readFileSync(file));
        }
        if (req.method === "PUT" && !isExample) {
          let body = "";
          req.on("data", (c) => (body += c));
          req.on("end", () => {
            try {
              const spec = JSON.parse(body);
              fs.mkdirSync(SPECS, { recursive: true });
              fs.writeFileSync(file, JSON.stringify(spec, null, 2) + "\n");
              send(200, { ok: true, file: `specs/${name}` });
            } catch (e) {
              send(400, { error: String(e) });
            }
          });
          return;
        }
        send(405, { error: "method" });
      });
    },
  };
}

/** Serve MediaPipe's wasm from node_modules in dev and copy it into the build. */
function mediapipeWasm(): Plugin {
  return {
    name: "tfb-mediapipe-wasm",
    configureServer(server) {
      server.middlewares.use("/mediapipe/wasm", (req, res, next) => {
        const f = path.join(WASM, path.basename((req.url ?? "").split("?")[0]));
        if (!fs.existsSync(f)) return next();
        res.setHeader("Content-Type", f.endsWith(".wasm") ? "application/wasm" : "text/javascript");
        res.end(fs.readFileSync(f));
      });
    },
    writeBundle(opts) {
      const out = path.join(opts.dir ?? "dist", "mediapipe/wasm");
      fs.mkdirSync(out, { recursive: true });
      for (const f of fs.readdirSync(WASM)) fs.copyFileSync(path.join(WASM, f), path.join(out, f));
    },
  };
}

export default defineConfig({
  plugins: [specsApi(), mediapipeWasm()],
  server: { port: 5173, fs: { allow: [ROOT] } },
  test: { include: ["tests/**/*.test.ts"] },
});
