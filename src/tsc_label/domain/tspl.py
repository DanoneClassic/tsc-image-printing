"""TSPL2 assembly and validation. The single source of truth for the wire format.

The tsc-emulator (infra/emulators/tsc-emulator-*) deviates from real firmware:
it only recognizes BITMAP when the header line is terminated by CRLF, and it
treats 1-bits as black. Real printers must NOT get either tweak, so both are
opt-in via emulator=True -- the only place emulator differences live.
"""

from tsc_label.domain.errors import ValidationError
from tsc_label.domain.label import Bitmap, LabelSize

EMULATOR_EOL = b"\r\n"


# Header mirrors the production templates in prj-inmark/data/labels/*.tspl
def build_header(size: LabelSize) -> bytes:
    return (
        f"SIZE {size.width_mm} mm, {size.height_mm} mm\r\n"
        "GAP 2 mm,0 mm\r\n"
        "DIRECTION 1\r\n"
        "REFERENCE 0,0\r\n"
        "CLS\r\n"
    ).encode("ascii")


def footer(copies: int) -> bytes:
    return f"\r\nPRINT {copies},1\r\nEOP\r\n".encode("ascii")


def _bitmap_marker(width_bytes: int, height_dots: int, emulator: bool) -> bytes:
    marker = f"BITMAP 0,0,{width_bytes},{height_dots},0,".encode("ascii")
    return marker + EMULATOR_EOL if emulator else marker


def build_prn(bitmap: Bitmap, size: LabelSize, copies: int = 1, emulator: bool = False) -> bytes:
    data = bitmap.inverted().data if emulator else bitmap.data
    marker = _bitmap_marker(bitmap.width_bytes, bitmap.height, emulator)
    return build_header(size) + marker + data + footer(copies)


def check_prn(
    raw: bytes, dpi: int, size: LabelSize, copies: int = 1, emulator: bool = False
) -> dict[str, bool]:
    """Structural checks of an assembled label, independent of how it was built."""
    header = build_header(size)
    width_dots, height_dots = size.dots(dpi)
    width_bytes = width_dots // 8
    marker = _bitmap_marker(width_bytes, height_dots, emulator)
    tail = footer(copies)
    return {
        "header present": raw.startswith(header),
        "BITMAP marker present": marker in raw,
        "footer present": raw.endswith(tail),
        "data length exact": len(raw)
        == len(header) + len(marker) + width_bytes * height_dots + len(tail),
    }


def validate_prn(
    raw: bytes, dpi: int, size: LabelSize, copies: int = 1, emulator: bool = False
) -> dict[str, bool]:
    checks = check_prn(raw, dpi, size, copies, emulator)
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise ValidationError(f"TSPL validation failed: {', '.join(failed)}")
    return checks


def extract_bitmap(raw: bytes, dpi: int, size: LabelSize, emulator: bool = False) -> Bitmap:
    """Decode the BITMAP payload back (for round-trip checks)."""
    width_dots, height_dots = size.dots(dpi)
    width_bytes = width_dots // 8
    marker = _bitmap_marker(width_bytes, height_dots, emulator)
    start = raw.find(marker)
    if start < 0:
        raise ValidationError("BITMAP marker not found")
    start += len(marker)
    bitmap = Bitmap(width_dots, height_dots, raw[start : start + width_bytes * height_dots])
    return bitmap.inverted() if emulator else bitmap
