"""One-time generator for the In-App Manual walkthrough GIFs (pt.216).

Builds animated, annotated "walkthrough" GIFs from the real manual
screenshots by spotlighting each step, drawing a numbered ①②③ marker and a
caption bar. Output: /app/backend/static/img/manual-vid-*.gif
Run: python /app/backend/scripts/gen_manual_gifs.py
"""
import os
from PIL import Image, ImageDraw, ImageFont

IMG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "img")
OUT_W = 900
PINK = (192, 67, 101)
GOLD = (255, 200, 40)
VEIL = (10, 12, 26)
VEIL_A = 158

_FONT_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
_FONT_REG = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"


def _font(path, size):
    return ImageFont.truetype(path, size)


def _wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _marker(draw, cx, cy, n, glow):
    r = 18
    if glow:
        draw.ellipse((cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6),
                     fill=None, outline=(255, 255, 255), width=2)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=PINK)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255), width=4)
    f = _font(_FONT_BOLD, 22)
    tw = draw.textlength(str(n), font=f)
    bb = f.getbbox(str(n))
    th = bb[3] - bb[1]
    draw.text((cx - tw / 2, cy - th / 2 - bb[1]), str(n), font=f, fill=(255, 255, 255))


def _caption_bar(img, text, step_no, total):
    W, H = img.size
    d = ImageDraw.Draw(img, "RGBA")
    f = _font(_FONT_BOLD, 21)
    pad = 18
    max_w = W - pad * 2 - 24
    lines = _wrap(d, text, f, max_w)
    lh = 27
    bar_h = len(lines) * lh + pad * 2
    y0 = H - bar_h - 14
    x0 = 14
    x1 = W - 14
    d.rounded_rectangle((x0, y0, x1, H - 14), radius=14, fill=(15, 17, 30, 232))
    d.rounded_rectangle((x0, y0, x0 + 6, H - 14), radius=3, fill=PINK + (255,))
    ty = y0 + pad
    for ln in lines:
        d.text((x0 + pad + 8, ty), ln, font=f, fill=(255, 255, 255))
        ty += lh
    # step counter top-right
    fc = _font(_FONT_BOLD, 15)
    cnt = "%d / %d" % (step_no, total)
    cw = d.textlength(cnt, font=fc)
    d.rounded_rectangle((x1 - cw - 26, y0 + 10, x1 - 10, y0 + 34), radius=10, fill=PINK + (255,))
    d.text((x1 - cw - 18, y0 + 13), cnt, font=fc, fill=(255, 255, 255))


def _intro_frame(base, title, subtitle):
    img = base.convert("RGBA")
    W, H = img.size
    veil = Image.new("RGBA", (W, H), VEIL + (190,))
    img = Image.alpha_composite(img, veil).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    ft = _font(_FONT_BOLD, 40)
    fs = _font(_FONT_REG, 22)
    tw = d.textlength(title, font=ft)
    d.text(((W - tw) / 2, H / 2 - 52), title, font=ft, fill=(255, 255, 255))
    sw = d.textlength(subtitle, font=fs)
    d.rounded_rectangle(((W - sw) / 2 - 16, H / 2 + 6, (W - sw) / 2 + sw + 16, H / 2 + 44),
                        radius=12, fill=PINK + (255,))
    d.text(((W - sw) / 2, H / 2 + 12), subtitle, font=fs, fill=(255, 255, 255))
    return img


def _step_frame(base, hi, marker, text, step_no, total, glow):
    W, H = base.size
    if hi:
        x0, y0, x1, y1 = [hi[0] * W, hi[1] * H, hi[2] * W, hi[3] * H]
        alpha = Image.new("L", (W, H), VEIL_A)
        ad = ImageDraw.Draw(alpha)
        ad.rounded_rectangle((x0, y0, x1, y1), radius=10, fill=0)
        veil = Image.new("RGBA", (W, H), VEIL + (255,))
        veil.putalpha(alpha)
        img = Image.alpha_composite(base.convert("RGBA"), veil).convert("RGB")
        d = ImageDraw.Draw(img)
        ring = GOLD if not glow else (255, 224, 120)
        d.rounded_rectangle((x0, y0, x1, y1), radius=10, outline=ring, width=3)
    else:
        img = base.convert("RGB")
        d = ImageDraw.Draw(img)
    if marker:
        mx, my = marker[1] * W, marker[2] * H
        _marker(d, mx, my, marker[0], glow)
    _caption_bar(img, text, step_no, total)
    return img


def build_gif(base_name, out_name, title, subtitle, steps):
    base = Image.open(os.path.join(IMG_DIR, base_name)).convert("RGB")
    W = OUT_W
    H = round(base.height * W / base.width)
    base = base.resize((W, H), Image.LANCZOS)

    frames, durations = [], []
    frames.append(_intro_frame(base, title, subtitle))
    durations.append(1900)
    total = len(steps)
    for i, s in enumerate(steps, 1):
        frames.append(_step_frame(base, s.get("hi"), s.get("marker"), s["text"], i, total, False))
        durations.append(1500)
        frames.append(_step_frame(base, s.get("hi"), s.get("marker"), s["text"], i, total, True))
        durations.append(520)

    # shared adaptive palette across all frames (covers veil darks + bright UI)
    strip = Image.new("RGB", (W, H * len(frames)))
    for idx, fr in enumerate(frames):
        strip.paste(fr, (0, H * idx))
    pal = strip.quantize(colors=256, method=Image.MEDIANCUT, dither=Image.FLOYDSTEINBERG)
    pframes = [fr.quantize(palette=pal, dither=Image.FLOYDSTEINBERG) for fr in frames]

    out = os.path.join(IMG_DIR, out_name)
    pframes[0].save(out, save_all=True, append_images=pframes[1:], duration=durations,
                    loop=0, optimize=True, disposal=2)
    kb = os.path.getsize(out) / 1024
    print("WROTE %s  (%dx%d, %d frames, %.0f KB)" % (out_name, W, H, len(frames), kb))


GOLDRATE_STEPS = [
    {"hi": (0.615, 0.113, 0.705, 0.162), "marker": (1, 0.615, 0.113),
     "text": "Type this store's 24K rate and press Set. Leave it blank to use the default rate."},
    {"hi": (0.60, 0.145, 0.726, 0.188), "marker": (2, 0.60, 0.145),
     "text": "The effective rate shows here - 'store' when you override it, otherwise 'default'."},
    {"hi": (0.543, 0.106, 0.632, 0.165), "marker": (3, 0.543, 0.106),
     "text": "The AED melt value of that store's fine gold updates instantly at the new rate."},
    {"hi": (0.806, 0.106, 0.887, 0.162), "marker": (4, 0.806, 0.106),
     "text": "Send nudges the store to melt its scrap. Clear removes it once melted (with Undo)."},
]

RECLAIM_STEPS = [
    {"hi": (0.144, 0.498, 0.346, 0.602), "marker": (1, 0.144, 0.498),
     "text": "This is the day's Gross Profit - Gold plus Diamond, for the selected period."},
    {"hi": (0.20, 0.562, 0.302, 0.598), "marker": (2, 0.20, 0.562),
     "text": "A green 'Matches Excel' tick means it reconciles 1:1 with the raw Excel upload."},
    {"hi": (0.144, 0.498, 0.346, 0.602), "marker": (3, 0.346, 0.498),
     "text": "If it shows amber 'N rows capped - View GP exclusions', open it, review the flagged rows and reclaim any genuine barcode - the tick turns green once it all reconciles."},
]

UPLOAD_STEPS = [
    {"hi": (0.145, 0.148, 0.446, 0.246), "marker": (1, 0.145, 0.148),
     "text": "Upload the Gold sales file first - tap 'Upload Gold Excel'."},
    {"hi": (0.56, 0.148, 0.865, 0.246), "marker": (2, 0.56, 0.148),
     "text": "Then upload the Diamond & Stone file separately - the app combines the two."},
    {"hi": (0.145, 0.288, 0.62, 0.325), "marker": (3, 0.145, 0.288),
     "text": "The record count and 'Data till' date confirm exactly what's loaded."},
    {"hi": (0.155, 0.352, 0.66, 0.402), "marker": (4, 0.155, 0.352),
     "text": "Pick the date range and tap Load Data - you'll then be asked for the day's 24K rate."},
]

if __name__ == "__main__":
    build_gif("manual-value-scrap.png", "manual-vid-goldrate.gif",
              "Setting the daily 24K gold rate", "Stock Turn  >  Scrap & Dust", GOLDRATE_STEPS)
    build_gif("manual-sales-gp.png", "manual-vid-upload.gif",
              "Uploading the daily sales files", "Sales Analysis  >  Gold + Diamond", UPLOAD_STEPS)
    build_gif("manual-sales-gp.png", "manual-vid-reclaim.gif",
              "Reconciling Gross Profit with Excel", "Sales Analysis", RECLAIM_STEPS)
    print("DONE")
