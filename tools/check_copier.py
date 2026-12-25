"""Does the package (driver/tfb/copier) answer exactly as the research scripts it was generated from?

On shared uploads with a Features picture (placed exactly by portbench.frame_of): hair shortlists, face shapes,
colours, every part's ranking, a slider fit per part, mouths, noses and blush by colour and the facial hair read, from both, compared.

    driver/.venv/bin/python tools/check_copier.py [how many uploads, default 12]
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "driver" / "calibration" / "scripts"
sys.path.insert(0, str(SRC)); sys.path.insert(0, str(ROOT / "driver"))

import hairpick as r_hairpick  # noqa: E402
import mouthnose as r_mn  # noqa: E402
import portbeard as r_beard  # noqa: E402
import portcheeks as r_cheeks  # noqa: E402
import porthair as r_hair  # noqa: E402
import portparts as r_parts  # noqa: E402
import portsliders as r_sliders  # noqa: E402
from portbench import frame_of  # noqa: E402

from tfb.copier import beard as p_beard, cheeks as p_cheeks, hair as p_hair, hairpick as p_hairpick, mouthnose as p_mn, parts as p_parts, sliders as p_sliders  # noqa: E402

BG = np.array([255, 196, 0.0])


def answers(H, HP, Q, PS, B, MN, CK, fr, va):
    out = {"candidates": HP.candidates(fr, va, BG, k=6), "faces": [s for _, s in H.face_ranked(fr, va)][:5],
           "colours": H.colours(fr, va, BG, H.hair_colour_mask(fr, va, BG))}
    for p in ("eyes", "eyebrows", "nose", "mouth"):
        rk = [o for _, o in Q.ranked(fr, p, va)]
        out[f"{p} ranked"] = rk[:10]
        out[f"{p} fit"] = PS.fit(fr, va, p, rk[0], out["faces"][0])
    for p in ("nose", "mouth"):
        out[f"{p} by colour"] = [t[:4] for t in MN.rank(fr, va, p, out["faces"][0], opts=list(range(1, 9)))]
    out["lines"] = HP.by_lines(fr, va, BG)[:2]
    out["cheeks"] = [t[:3] for t in CK.rank(fr, va, out["faces"][0], opts=(1, 4))]
    out["beard"] = B.read(fr, va, None, out["faces"][0])
    return out


def main(n: int) -> int:
    feats = sorted(glob.glob(str(SRC.parent / "practice" / "shared" / "ltd*" / "*_features.png")))
    step = max(1, len(feats) // n)
    bad = done = 0
    for f in feats[::step][:n]:
        fr, va = frame_of(f)
        if fr is None:
            continue
        a = answers(r_hair, r_hairpick, r_parts, r_sliders, r_beard, r_mn, r_cheeks, fr, va)
        b = answers(p_hair, p_hairpick, p_parts, p_sliders, p_beard, p_mn, p_cheeks, fr, va)
        diff = [k for k in a if repr(a[k]) != repr(b[k])]
        done += 1
        if diff:
            bad += 1
            print(os.path.basename(f), "DIFFERS:", {k: (a[k], b[k]) for k in diff})
        else:
            print(os.path.basename(f), "same")
    print(f"{done - bad} of {done} the same")
    return 1 if bad or not done else 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 12))
