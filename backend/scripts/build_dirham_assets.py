"""Rebuild every Dirham-glyph asset from the ONE official source the user supplied.

Source (never edit, never redraw, never ask the user again):
    /app/backend/static/img/dirham_official.png   (backup: /app/memory/assets/dirham_official.png)

Derived (black glyph on transparent, trimmed to the ink — so "height" == glyph height):
    backend/static/img/dirham.png              portal + Expo web (full-res)
    backend/static/img/dirham_inline.png       PDFs (≤128 px, keeps ReportLab RAM low)
    frontend/assets/images/dirham.png
    frontend/assets/images/dirham-symbol.png

Run:  python3 /app/backend/scripts/build_dirham_assets.py
"""
import os
import shutil

from PIL import Image, ImageOps

ROOT = "/app"
SRC = os.path.join(ROOT, "backend/static/img/dirham_official.png")
BACKUP = os.path.join(ROOT, "memory/assets/dirham_official.png")
FULL = [os.path.join(ROOT, p) for p in ("backend/static/img/dirham.png", "frontend/assets/images/dirham.png", "frontend/assets/images/dirham-symbol.png")]
INLINE = os.path.join(ROOT, "backend/static/img/dirham_inline.png")
INLINE_H = 110


def glyph_from_source() -> Image.Image:
    im = Image.open(SRC).convert("RGBA")
    white = Image.new("RGBA", im.size, (255, 255, 255, 255))
    flat = Image.alpha_composite(white, im).convert("L")
    alpha = ImageOps.invert(flat)  # ink → opaque, paper → transparent
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.putalpha(alpha)
    return out.crop(alpha.getbbox())


def main() -> None:
    os.makedirs(os.path.dirname(BACKUP), exist_ok=True)
    if not os.path.exists(BACKUP):
        shutil.copyfile(SRC, BACKUP)
    g = glyph_from_source()
    for p in FULL:
        g.save(p, optimize=True)
    w = round(g.width * INLINE_H / g.height)
    g.resize((w, INLINE_H), Image.LANCZOS).save(INLINE, optimize=True)
    print("glyph", g.size, "aspect", round(g.width / g.height, 3), "inline", (w, INLINE_H))


if __name__ == "__main__":
    main()
