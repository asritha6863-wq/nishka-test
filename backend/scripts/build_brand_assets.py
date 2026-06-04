"""
Brand asset builder for Nishka One link-preview branding.

Source emblem (LOCKED by user): /app/backend/static/img/nishka_emblem_src.jpg
  -> the berry-pink radiating "starburst/peacock" emblem on white.

Outputs (the SAME image set is written to the frontend public/ + dist/ so the
production Render build serves them, and a copy is written to the backend
static/img so the Admin Portal on api.nishkaone.nishkajewellery.com can use it):

  nishka-social.png   1024x1024  -> Open Graph / WhatsApp link-preview card
                                     (emblem + "Nishka One" + tagline)
  nishka-icon-512.png  512x512    -> apple-touch-icon / favicon (emblem on cream)
  favicon.ico          multi      -> browser tab icon
  nishka_emblem.png    trimmed    -> transparent-bg emblem (reusable)
"""
import os
import shutil
from PIL import Image, ImageDraw, ImageFont

BACKEND_IMG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "img")
FE_PUBLIC = "/app/frontend/public"
FE_DIST = "/app/frontend/dist"
SRC = os.path.join(BACKEND_IMG, "nishka_emblem_src.jpg")

BRAND_PINK = (192, 67, 101)   # #C04365
CREAM = (253, 245, 247)       # #FDF5F7
INK = (68, 56, 60)
SERIF_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"
SANS = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"


def trim_emblem():
    """Crop the emblem to its content; return a transparent-bg RGBA image."""
    im = Image.open(SRC).convert("RGB")
    px = im.load()
    w, h = im.size
    rgba = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out = rgba.load()
    min_x, min_y, max_x, max_y = w, h, 0, 0
    found = False
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > 235 and g > 235 and b > 235:
                out[x, y] = (0, 0, 0, 0)
            else:
                out[x, y] = (r, g, b, 255)
                found = True
                min_x, min_y = min(min_x, x), min(min_y, y)
                max_x, max_y = max(max_x, x), max(max_y, y)
    if not found:
        return rgba
    pad = 20
    box = (max(0, min_x - pad), max(0, min_y - pad), min(w, max_x + pad), min(h, max_y + pad))
    cropped = rgba.crop(box)
    cropped.save(os.path.join(BACKEND_IMG, "nishka_emblem.png"))
    return cropped


def build_social(emblem):
    """1024x1024 square link-preview card."""
    S = 1024
    card = Image.new("RGB", (S, S), CREAM)
    draw = ImageDraw.Draw(card)

    # Bottom brand accent bar
    draw.rectangle([(0, S - 16), (S, S)], fill=BRAND_PINK)

    # Emblem, centered, ~470px tall, upper portion
    target_h = 470
    ratio = target_h / emblem.height
    em = emblem.resize((int(emblem.width * ratio), target_h), Image.LANCZOS)
    em_x = (S - em.width) // 2
    em_y = 120
    card.paste(em, (em_x, em_y), em)

    f_title = ImageFont.truetype(SERIF_BOLD, 96)
    f_tag = ImageFont.truetype(SANS, 32)

    title_y = em_y + target_h + 60
    draw.text((S // 2, title_y), "Nishka One", font=f_title, fill=BRAND_PINK, anchor="ma")

    # divider
    div_y = title_y + 118
    draw.rectangle([(S // 2 - 45, div_y), (S // 2 + 45, div_y + 5)], fill=BRAND_PINK)

    ty = div_y + 34
    for line in ["Seamless Operations & Workforce", "Engine for Nishka Jewellery"]:
        draw.text((S // 2, ty), line, font=f_tag, fill=INK, anchor="ma")
        ty += 44

    out = os.path.join(BACKEND_IMG, "nishka-social.png")
    card.save(out)
    return out


def build_icon(emblem):
    """512x512 square icon: emblem centered on cream."""
    S = 512
    icon = Image.new("RGB", (S, S), CREAM)
    target_h = 380
    ratio = target_h / emblem.height
    em = emblem.resize((int(emblem.width * ratio), target_h), Image.LANCZOS)
    icon.paste(em, ((S - em.width) // 2, (S - em.height) // 2), em)
    out = os.path.join(BACKEND_IMG, "nishka-icon-512.png")
    icon.save(out)

    # favicon.ico from the same icon
    ico_path = os.path.join(BACKEND_IMG, "favicon.ico")
    icon.resize((256, 256), Image.LANCZOS).save(
        ico_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)]
    )
    return out, ico_path


def distribute(files):
    """Copy generated assets into frontend public/ and dist/ (build output)."""
    for f in files:
        name = os.path.basename(f)
        for dest_dir in (FE_PUBLIC, FE_DIST):
            if os.path.isdir(dest_dir):
                shutil.copyfile(f, os.path.join(dest_dir, name))


if __name__ == "__main__":
    emblem = trim_emblem()
    social = build_social(emblem)
    icon, ico = build_icon(emblem)
    distribute([social, icon, ico])
    print("Built + distributed:", [os.path.basename(p) for p in (social, icon, ico)])
    print("Backend img dir:", os.listdir(BACKEND_IMG))
