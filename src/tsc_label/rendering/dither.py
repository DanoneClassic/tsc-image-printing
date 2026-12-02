"""Grayscale -> 1-bit conversions. Add a method: write a function, register it in DITHERERS
(and list its name in domain.label.DITHER_METHODS)."""

from collections.abc import Callable

from PIL import Image, ImageChops

# Fraction of midtone pixels above which an image is treated as a photo
# (measured: line-art memes 0.03-0.04, color/shadowed art 0.05+, photos 0.3+)
MIDTONE_LO, MIDTONE_HI = 32, 224
MIDTONE_FRACTION = 0.05

_BAYER8 = (
    (0, 32, 8, 40, 2, 34, 10, 42),
    (48, 16, 56, 24, 50, 18, 58, 26),
    (12, 44, 4, 36, 14, 46, 6, 38),
    (60, 28, 52, 20, 62, 30, 54, 22),
    (3, 35, 11, 43, 1, 33, 9, 41),
    (51, 19, 59, 27, 49, 17, 57, 25),
    (15, 47, 7, 39, 13, 45, 5, 37),
    (63, 31, 55, 23, 61, 29, 53, 21),
)


def should_dither(gray: Image.Image) -> bool:
    hist = gray.histogram()
    midtones = sum(hist[MIDTONE_LO:MIDTONE_HI]) / sum(hist)
    return midtones > MIDTONE_FRACTION


def _threshold(gray: Image.Image) -> Image.Image:
    return gray.convert("1", dither=Image.Dither.NONE)


def _floyd(gray: Image.Image) -> Image.Image:
    return gray.convert("1", dither=Image.Dither.FLOYDSTEINBERG)


def _bayer(gray: Image.Image) -> Image.Image:
    """Ordered dithering with an 8x8 Bayer matrix (pure Pillow)."""
    w, h = gray.size
    tile = Image.new("L", (8, 8))
    tile.putdata([m * 4 + 2 for row in _BAYER8 for m in row])  # thresholds 2..254
    full = Image.new("L", (w, h))
    for y in range(0, h, 8):
        for x in range(0, w, 8):
            full.paste(tile, (x, y))
    diff = ImageChops.subtract(gray, full)  # >0 only where gray > threshold
    return _threshold(diff.point(lambda v: 255 if v > 0 else 0))


def _atkinson(gray: Image.Image) -> Image.Image:
    """Atkinson error diffusion (1/8 to 6 neighbours) in pure Python."""
    w, h = gray.size
    buf = bytearray(gray.tobytes())
    for y in range(h):
        row = y * w
        for x in range(w):
            old = buf[row + x]
            new = 255 if old >= 128 else 0
            buf[row + x] = new
            err = (old - new) // 8
            if not err:
                continue
            for dx, dy in ((1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (0, 2)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and ny < h:
                    i = ny * w + nx
                    buf[i] = min(255, max(0, buf[i] + err))
    return _threshold(Image.frombytes("L", (w, h), bytes(buf)))


DITHERERS: dict[str, Callable[[Image.Image], Image.Image]] = {
    "floyd": _floyd,
    "atkinson": _atkinson,
    "bayer": _bayer,
    "threshold": _threshold,
}


def to_1bit(gray: Image.Image, method: str) -> tuple[Image.Image, str]:
    """Returns the mode-"1" image and the method actually applied ('auto' resolved)."""
    if method == "auto":
        method = "floyd" if should_dither(gray) else "threshold"
    return DITHERERS[method](gray), method
