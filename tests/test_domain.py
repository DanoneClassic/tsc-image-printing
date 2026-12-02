import pytest

from tsc_label.domain import tspl
from tsc_label.domain.errors import InvalidInput, ValidationError
from tsc_label.domain.label import (
    Bitmap,
    ImageContent,
    LabelSize,
    TextContent,
    dpi_from_model,
    label_dots,
)


@pytest.mark.parametrize("dpi,mm,dots", [(203, 40, 320), (300, 40, 472), (203, 58, 464)])
def test_label_dots_rounds_to_whole_bytes(dpi, mm, dots):
    assert label_dots(dpi, mm) == dots


@pytest.mark.parametrize(
    "raw,expected",
    [("40", (40, 40)), ("58x40", (58, 40)), ("58х40 мм", (58, 40)), ("58 * 40mm", (58, 40))],
)
def test_size_parse(raw, expected):
    size = LabelSize.parse(raw)
    assert (size.width_mm, size.height_mm) == expected


@pytest.mark.parametrize("raw", ["", "abc", "1x2x3", "0", "-5x40", "99999"])
def test_size_parse_rejects(raw):
    with pytest.raises(InvalidInput):
        LabelSize.parse(raw)


@pytest.mark.parametrize("model,dpi", [("TE200", 203), ("TE310", 300), ("TTP-345", 300)])
def test_dpi_from_model(model, dpi):
    assert dpi_from_model(model) == dpi


def test_bitmap_rejects_wrong_length():
    with pytest.raises(ValidationError):
        Bitmap(16, 2, b"\x00")
    with pytest.raises(ValidationError):
        Bitmap(12, 1, b"\x00\x00")


def test_content_validation():
    with pytest.raises(InvalidInput):
        ImageContent(b"x", method="zzz")
    with pytest.raises(InvalidInput):
        TextContent("  \n")
    with pytest.raises(InvalidInput):
        TextContent("a", font_mm=0)
    with pytest.raises(InvalidInput):
        TextContent("a", align="zzz")


def blank(size: LabelSize, dpi: int) -> Bitmap:
    w, h = size.dots(dpi)
    return Bitmap(w, h, b"\xff" * (w // 8 * h))


def test_prn_wire_format():
    size = LabelSize(40, 40)
    raw = tspl.build_prn(blank(size, 203), size, copies=3)
    assert raw.startswith(
        b"SIZE 40 mm, 40 mm\r\nGAP 2 mm,0 mm\r\nDIRECTION 1\r\nREFERENCE 0,0\r\nCLS\r\n"
        b"BITMAP 0,0,40,320,0,\xff"
    )
    assert raw.endswith(b"\xff\r\nPRINT 3,1\r\nEOP\r\n")
    assert all(tspl.validate_prn(raw, 203, size, copies=3).values())


def test_emulator_quirks_are_opt_in():
    size = LabelSize(40, 40)
    raw = tspl.build_prn(blank(size, 203), size, emulator=True)
    assert b"BITMAP 0,0,40,320,0,\r\n\x00" in raw  # CRLF after the header, bits inverted
    tspl.validate_prn(raw, 203, size, emulator=True)
    with pytest.raises(ValidationError):
        tspl.validate_prn(raw, 203, size, emulator=False)


@pytest.mark.parametrize("emulator", [False, True])
def test_bitmap_round_trip(emulator):
    size = LabelSize(58, 40)
    w, h = size.dots(300)
    bitmap = Bitmap(w, h, bytes(i % 251 for i in range(w // 8 * h)))
    raw = tspl.build_prn(bitmap, size, emulator=emulator)
    assert tspl.extract_bitmap(raw, 300, size, emulator) == bitmap


def test_validate_reports_what_failed():
    size = LabelSize(40, 40)
    raw = tspl.build_prn(blank(size, 203), size)
    with pytest.raises(ValidationError, match="footer present"):
        tspl.validate_prn(raw, 203, size, copies=2)
    with pytest.raises(ValidationError, match="BITMAP marker"):
        tspl.validate_prn(raw, 300, size)
