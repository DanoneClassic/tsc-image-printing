"""Any Pillow-readable image -> 1-bit label image."""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from tsc_label.domain.errors import RenderError
from tsc_label.rendering.dither import to_1bit


def normalize_image(img: Image.Image) -> Image.Image:
    """Any Pillow mode -> 8-bit grayscale, upright, transparency on white."""
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(white, rgba).convert("RGB")
    elif img.mode.startswith("I") or img.mode == "F":
        # 16/32-bit and float grayscale: naive convert('L') clips at 255
        img = img.convert("I").point(lambda v: v / 256, mode="L")
    elif img.mode not in ("L", "RGB"):
        img = img.convert("RGB")  # P without transparency, CMYK, YCbCr, ...
    return img if img.mode == "L" else img.convert("L")


def render_image(data: bytes, dots: tuple[int, int], method: str) -> tuple[Image.Image, str]:
    """Decode, fit into dots without distortion (white padding), convert to 1-bit."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()  # force decode now so errors surface here
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise RenderError(f"cannot decode image: {exc}") from exc
    gray = ImageOps.pad(normalize_image(img), dots, method=Image.Resampling.LANCZOS, color=255)
    return to_1bit(gray, method)
