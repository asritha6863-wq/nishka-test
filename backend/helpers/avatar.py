"""Avatar downscaling — keeps base64 profile pictures TINY.

pt.190 — A single 1.66MB base64 avatar on the `superadmin` user doc made every
unprojected `db.users.find_one` for that user take ~18s on the (throughput-
limited) Atlas cluster, which stalled login, /my-modules and effectively every
screen. Storing full-resolution photos inline is the root cause. These helpers
downscale any uploaded/existing avatar to a small JPEG (default 256px, q82 →
typically 15-45KB) so user docs stay small and reads stay fast.
"""
import base64
from io import BytesIO
from PIL import Image

DEFAULT_MAX_PX = 256
DEFAULT_QUALITY = 82


def downscale_avatar_bytes(contents: bytes, max_px: int = DEFAULT_MAX_PX, quality: int = DEFAULT_QUALITY) -> str:
    """Downscale raw image bytes to a compact JPEG data URI. Raises ValueError
    if the bytes are not a decodable image."""
    try:
        img = Image.open(BytesIO(contents))
        img.load()
    except Exception as e:
        raise ValueError(f"Not a valid image: {e}")

    # Flatten any transparency onto white so JPEG encoding is valid.
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        img = bg
    else:
        img = img.convert("RGB")

    img.thumbnail((max_px, max_px), Image.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{b64}"


def downscale_data_uri(data_uri: str, max_px: int = DEFAULT_MAX_PX, quality: int = DEFAULT_QUALITY) -> str:
    """Downscale an existing base64 data URI (or bare base64) avatar."""
    if not data_uri:
        return data_uri
    payload = data_uri.split(",", 1)[1] if data_uri.startswith("data:") and "," in data_uri else data_uri
    contents = base64.b64decode(payload)
    return downscale_avatar_bytes(contents, max_px=max_px, quality=quality)
