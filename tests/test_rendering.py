import io

import pytest
from conftest import png_bytes
from PIL import Image

from tsc_label.domain.errors import RenderError
from tsc_label.domain.label import (
    DITHER_METHODS,
    TEXT_ALIGNS,
    ImageContent,
    LabelSize,
    TextContent,
)
from tsc_label.rendering.dither import DITHERERS
from tsc_label.rendering.renderer import to_image
from tsc_label.rendering.text import MIN_FONT_DOTS, wrap_text

SIZE = LabelSize(40, 40)


def black_pixels(img: Image.Image) -> int:
    return img.convert("L").tobytes().count(0)


def render_text(renderer, text, dpi=203, **style):
    rendered = renderer.render(TextContent(text, **style), dpi, SIZE)
    return to_image(rendered.bitmap), rendered


def test_every_domain_method_has_an_implementation():
    assert set(DITHER_METHODS) == set(DITHERERS) | {"auto"}


@pytest.mark.parametrize("method", DITHER_METHODS)
@pytest.mark.parametrize("dpi", [203, 300])
def test_image_fills_the_label(renderer, method, dpi):
    size = LabelSize(58, 40)
    rendered = renderer.render(ImageContent(png_bytes("L", 128), method), dpi, size)
    assert (rendered.bitmap.width, rendered.bitmap.height) == size.dots(dpi)
    assert rendered.method != "auto"


def test_auto_thresholds_line_art_and_dithers_photos(renderer):
    line_art = renderer.render(ImageContent(png_bytes("L", 255)), 203, SIZE)
    buf = io.BytesIO()
    Image.linear_gradient("L").save(buf, "PNG")
    photo = renderer.render(ImageContent(buf.getvalue()), 203, SIZE)
    assert (line_art.method, line_art.dithered) == ("threshold", False)
    assert (photo.method, photo.dithered) == ("floyd", True)


def test_transparency_becomes_white(renderer):
    rendered = renderer.render(ImageContent(png_bytes("RGBA", (0, 0, 0, 0))), 203, SIZE)
    assert black_pixels(to_image(rendered.bitmap)) == 0


def test_undecodable_image(renderer):
    with pytest.raises(RenderError):
        renderer.render(ImageContent(b"not an image"), 203, SIZE)


def test_png_preview_matches_bitmap(renderer):
    rendered = renderer.render(ImageContent(png_bytes("L", 0)), 203, SIZE)
    preview = Image.open(io.BytesIO(renderer.to_png(rendered.bitmap)))
    assert preview.size == (rendered.bitmap.width, rendered.bitmap.height)


def test_wrap_keeps_explicit_newlines(font):
    assert wrap_text("a\nb", font, 1000) == ["a", "b"]


def test_wrap_breaks_long_line_by_words(font):
    lines = wrap_text("word " * 20, font, 100)
    assert len(lines) > 1
    assert all(font.getlength(line) <= 100 or " " not in line for line in lines)


def test_text_is_drawn_and_cyrillic_not_blank(font, renderer):
    img, rendered = render_text(renderer, "Привет")
    assert rendered.fits and black_pixels(img) > 0


@pytest.mark.parametrize("align", TEXT_ALIGNS)
def test_align_moves_ink(font, renderer, align):
    img, _ = render_text(renderer, "Hi", font_mm=5, align=align)
    left, _, right, _ = Image.eval(img.convert("L"), lambda v: 255 - v).getbbox()
    mid = (left + right) / 2
    expected = {"left": img.width * 0.25, "center": img.width / 2, "right": img.width * 0.75}[align]
    assert abs(mid - expected) < img.width * 0.2
    assert (align == "left") == (left < img.width * 0.1)


def test_bold_has_more_ink(font, renderer):
    plain, _ = render_text(renderer, "Hello", font_mm=6)
    bold, _ = render_text(renderer, "Hello", font_mm=6, bold=True)
    assert black_pixels(bold) > black_pixels(plain)


def test_autofit_larger_for_short_text(font, renderer):
    _, short = render_text(renderer, "A")
    _, long = render_text(renderer, "A" * 40)
    assert short.font_dots > long.font_dots


def test_oversized_font_reports_not_fitting(font, renderer):
    _, rendered = render_text(renderer, "Hello world", font_mm=30)
    assert not rendered.fits


def test_font_has_minimum(font, renderer):
    _, rendered = render_text(renderer, "x", font_mm=0.1)
    assert rendered.font_dots == MIN_FONT_DOTS
