"""pt.272 — regenerate square app icons from the Nishka emblem.
Run: python3 frontend/scripts/make-icons.py  (needs Pillow + numpy)
Outputs 1024x1024 icon.png / adaptive-icon.png and 512x512 favicon.png."""
import os
import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(__file__), "..", "assets", "images")
BRAND = (0xC0, 0x43, 0x65)


def emblem_alpha():
    im = Image.open(os.path.join(ROOT, "nishka_emblem_only.png")).convert("RGB")
    a = np.asarray(im).astype(np.float32)
    # emblem = everything that is not white; alpha from darkness so anti-aliased edges stay smooth
    alpha = np.clip((765 - a.sum(axis=2)) / 250.0, 0, 1)
    # ignore stray edge pixels: keep rows/cols with a meaningful amount of ink
    rows = np.where((alpha > 0.05).sum(axis=1) > 3)[0]
    cols = np.where((alpha > 0.05).sum(axis=0) > 3)[0]
    return alpha[rows.min():rows.max() + 1, cols.min():cols.max() + 1]


def place(alpha, size, scale, fg, bg):
    canvas = Image.new("RGBA", (size, size), bg)
    h, w = alpha.shape
    target = int(size * scale)
    k = target / max(h, w)
    nw, nh = max(1, int(w * k)), max(1, int(h * k))
    a_img = Image.fromarray((alpha * 255).astype(np.uint8)).resize((nw, nh), Image.LANCZOS)
    layer = Image.new("RGBA", (nw, nh), fg + (255,))
    layer.putalpha(a_img)
    canvas.alpha_composite(layer, ((size - nw) // 2, (size - nh) // 2))
    return canvas


if __name__ == "__main__":
    alpha = emblem_alpha()
    white = (255, 255, 255)
    # iOS / store icon: solid brand background, white emblem (no transparency allowed)
    place(alpha, 1024, 0.62, white, BRAND + (255,)).convert("RGB").save(os.path.join(ROOT, "icon.png"))
    # Android adaptive foreground: transparent, emblem inside the central safe zone (~66%)
    place(alpha, 1024, 0.50, white, (0, 0, 0, 0)).save(os.path.join(ROOT, "adaptive-icon.png"))
    # Web favicon
    place(alpha, 512, 0.66, white, BRAND + (255,)).convert("RGB").save(os.path.join(ROOT, "favicon.png"))
    print("icons written")
