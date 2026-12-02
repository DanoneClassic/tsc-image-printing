import io

from PIL import Image

from tsc_label.domain.label import (
    Bitmap,
    Content,
    ImageContent,
    LabelSize,
    RenderedLabel,
    TextContent,
)
from tsc_label.rendering.image import render_image
from tsc_label.rendering.text import render_text


def to_bitmap(img: Image.Image) -> Bitmap:
    # mode "1" bytes are packed 1bpp, MSB first, bit 0=black -- matches TSPL
    return Bitmap(img.width, img.height, img.tobytes())


def to_image(bitmap: Bitmap) -> Image.Image:
    return Image.frombytes("1", (bitmap.width, bitmap.height), bitmap.data)


class PillowRenderer:
    """Implements application.ports.Renderer."""

    def render(self, content: Content, dpi: int, size: LabelSize) -> RenderedLabel:
        dots = size.dots(dpi)
        if isinstance(content, TextContent):
            img, font_dots, fits = render_text(content, dpi, dots)
            return RenderedLabel(to_bitmap(img), font_dots=font_dots, fits=fits)
        if isinstance(content, ImageContent):
            img, method = render_image(content.data, dots, content.method)
            return RenderedLabel(to_bitmap(img), method=method)
        raise TypeError(f"unsupported content: {type(content).__name__}")

    def to_png(self, bitmap: Bitmap) -> bytes:
        buf = io.BytesIO()
        to_image(bitmap).save(buf, format="PNG")
        return buf.getvalue()
