"""Text -> 1-bit label image with a TrueType font, so Cyrillic works."""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from tsc_label.domain.errors import RenderError
from tsc_label.domain.label import TextContent, mm_to_dots

# TrueType fonts with Cyrillic, tried in order (Windows, macOS, Linux)
FONTS_REGULAR = ("arial.ttf", "Arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf")
FONTS_BOLD = ("arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf")
TEXT_MARGIN_MM = 2  # blank border around the text block
MIN_FONT_DOTS = 8


@lru_cache(maxsize=None)
def _font_path(bold: bool) -> str:
    """Resolve the font file once: the name lookup walks the system font directories."""
    names = FONTS_BOLD if bold else FONTS_REGULAR
    for name in names:
        try:
            return ImageFont.truetype(name, MIN_FONT_DOTS).path
        except OSError:
            continue
    raise RenderError(f"no TrueType font found (tried {', '.join(names)})")


def load_font(size_dots: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(_font_path(bold), size_dots)


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Word-wrap to max_width dots; explicit newlines are kept."""
    lines = []
    for paragraph in text.splitlines() or [""]:
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}" if line else word
            if line and font.getlength(candidate) > max_width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines


def _layout(
    text: str, size_dots: int, bold: bool, max_width: int, max_height: int
) -> tuple[ImageFont.FreeTypeFont, list[str], int, bool]:
    font = load_font(size_dots, bold)
    lines = wrap_text(text, font, max_width)
    line_height = sum(font.getmetrics())
    fits = line_height * len(lines) <= max_height and all(
        font.getlength(line) <= max_width for line in lines
    )
    return font, lines, line_height, fits


def render_text(
    content: TextContent, dpi: int, dots: tuple[int, int]
) -> tuple[Image.Image, int, bool]:
    """Returns (mode-"1" image, font size in dots, whether the text fits)."""
    width_dots, height_dots = dots
    margin = mm_to_dots(TEXT_MARGIN_MM, dpi)
    max_width = max(8, width_dots - 2 * margin)
    max_height = max(8, height_dots - 2 * margin)

    if content.font_mm is None:
        lo, hi = MIN_FONT_DOTS, max(MIN_FONT_DOTS, max_height)
        while lo < hi:  # largest size that still fits
            mid = (lo + hi + 1) // 2
            if _layout(content.text, mid, content.bold, max_width, max_height)[3]:
                lo = mid
            else:
                hi = mid - 1
        size_dots = lo
    else:
        size_dots = max(MIN_FONT_DOTS, mm_to_dots(content.font_mm, dpi))
    font, lines, line_height, fits = _layout(
        content.text, size_dots, content.bold, max_width, max_height
    )

    # drawing on a mode-"1" image disables antialiasing: crisp thermal output
    bw = Image.new("1", (width_dots, height_dots), 1)
    draw = ImageDraw.Draw(bw)
    y = (height_dots - line_height * len(lines)) // 2
    for line in lines:
        free = width_dots - 2 * margin - font.getlength(line)
        x = margin + {"left": 0, "center": free / 2, "right": free}[content.align]
        draw.text((round(x), y), line, font=font, fill=0)
        y += line_height
    return bw, size_dots, fits
