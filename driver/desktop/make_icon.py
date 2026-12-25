"""Draws the app icon (our own design: a plain face on a dark tile) and writes icon.icns. usage: make_icon.py"""
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
S = 4096  # drawn large, then scaled down smoothly


def tile() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad, r = int(S * 0.09), int(S * 0.2)
    # macOS icon grid: a rounded square inset from the canvas, soft shadow under it
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((pad, pad + S * 0.012, S - pad, S - pad + S * 0.012), r, fill=(0, 0, 0, 110))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(S * 0.012)))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):  # deep blue-black, a little lighter at the top
        t = y / S
        gd.line([(0, y), (S, y)], fill=(int(38 - 16 * t), int(44 - 18 * t), int(62 - 24 * t), 255))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((pad, pad, S - pad, S - pad), r, fill=255)
    img.paste(grad, (0, 0), mask)
    # the face: a warm oval with two eyes and a smile
    cx, cy, fw, fh = S / 2, S * 0.53, S * 0.25, S * 0.29
    d.ellipse((cx - fw, cy - fh, cx + fw, cy + fh), fill=(246, 214, 178, 255))
    hair = Image.new("L", (S, S), 0)  # a fringe across the top of the head
    hd = ImageDraw.Draw(hair)
    hd.ellipse((cx - fw * 1.06, cy - fh * 1.08, cx + fw * 1.06, cy - fh * 0.12), fill=255)
    hd.ellipse((cx - fw * 1.35, cy - fh * 0.62, cx + fw * 0.45, cy + fh * 0.2), fill=0)
    face = Image.new("L", (S, S), 0)
    ImageDraw.Draw(face).ellipse((cx - fw * 1.06, cy - fh * 1.08, cx + fw * 1.06, cy + fh), fill=255)
    hair = Image.fromarray(__import__("numpy").minimum(__import__("numpy").array(hair), __import__("numpy").array(face)))
    img.paste(Image.new("RGBA", (S, S), (58, 40, 30, 255)), (0, 0), hair)
    ey, ex, er = cy + fh * 0.12, fw * 0.42, S * 0.022
    for sx in (-1, 1):
        d.ellipse((cx + sx * ex - er, ey - er * 1.3, cx + sx * ex + er, ey + er * 1.3), fill=(29, 28, 26, 255))
    d.arc((cx - fw * 0.36, cy + fh * 0.22, cx + fw * 0.36, cy + fh * 0.62), 20, 160, fill=(29, 28, 26, 255), width=int(S * 0.016))
    # a small blue spark: it's made by a tool
    sx, sy, k = S * 0.735, S * 0.27, S * 0.06
    d.polygon([(sx, sy - k), (sx + k * 0.22, sy - k * 0.22), (sx + k, sy), (sx + k * 0.22, sy + k * 0.22),
               (sx, sy + k), (sx - k * 0.22, sy + k * 0.22), (sx - k, sy), (sx - k * 0.22, sy - k * 0.22)], fill=(121, 166, 255, 255))
    return img


def main() -> None:
    big = tile()
    sets = HERE / "icon.iconset"
    shutil.rmtree(sets, ignore_errors=True)
    sets.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            px = size * scale
            big.resize((px, px), Image.LANCZOS).save(sets / f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png")
    big.resize((1024, 1024), Image.LANCZOS).save(HERE / "icon.png")
    subprocess.run(["iconutil", "-c", "icns", str(sets), "-o", str(HERE / "icon.icns")], check=True)
    shutil.rmtree(sets)
    print("icon.icns written")


if __name__ == "__main__":
    main()
