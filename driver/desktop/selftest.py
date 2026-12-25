"""Does the photo page work inside the Mac app's own window (WebKit, not Chrome)?
usage: selftest.py photo.jpg [--app "dist/Face Builder.app"]. Opens a window, adds the photo, reports what it found."""

import base64
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import webview  # noqa: E402

from tfb.app import make_server  # noqa: E402

photo = Path(sys.argv[1])
httpd, _ = make_server(0)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
window = webview.create_window("Face Builder self-test", f"http://127.0.0.1:{httpd.server_address[1]}/", width=1200, height=800)
data = base64.b64encode(photo.read_bytes()).decode()
result: dict = {}

ADD = """
(async () => {
  const bin = atob(%s); const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const file = new File([bytes], %s, { type: "image/jpeg" });
  const input = document.querySelector('input[type=file][accept="image/*"]');
  const dt = new DataTransfer(); dt.items.add(file); input.files = dt.files;
  input.dispatchEvent(new Event("change"));
  return "added";
})()
"""
READ = """
JSON.stringify({
  samples: [...document.querySelectorAll('button, div')].map(e => e.textContent).filter(t => /^(Skin|Hair|Eyebrows|Eyes|Lips)\\b/.test(t || '') && t.length < 60).slice(0, 8),
  errors: [...document.querySelectorAll('.errors, .toast')].map(e => e.textContent),
  webgl: !!document.createElement('canvas').getContext('webgl2'),
})
"""


def run(w) -> None:
    time.sleep(3)
    result["add"] = w.evaluate_js(ADD % (json.dumps(data), json.dumps(photo.name)))
    for _ in range(40):
        time.sleep(1)
        got = json.loads(w.evaluate_js(READ))
        if any("not sampled" not in s for s in got["samples"]):
            break
    result.update(got)
    w.destroy()


webview.start(run, window, private_mode=True)
httpd.shutdown()
print(json.dumps(result, indent=1))
