"""Label geometry, the 1-bit bitmap and what can be put on a label."""

from __future__ import annotations

import re
from dataclasses import dataclass

from tsc_label.domain.errors import InvalidInput, ValidationError

MM_PER_INCH = 25.4
SUPPORTED_DPI = (203, 300)
FALLBACK_DPI = 203
MODELS_300DPI = ("300", "310", "345", "346")  # TE300/TE310, TTP-345/346M etc.
DEFAULT_LABEL_MM = 40
MAX_LABEL_MM = 1000  # sanity bound: keeps a typo from allocating a gigantic bitmap

DITHER_METHODS = ("auto", "floyd", "atkinson", "bayer", "threshold")
TEXT_ALIGNS = ("left", "center", "right")


def mm_to_dots(mm: float, dpi: int) -> int:
    return round(mm * dpi / MM_PER_INCH)


def label_dots(dpi: int, mm: int = DEFAULT_LABEL_MM) -> int:
    # nominal 203/300 dpi are really 203.2/299.7 (8 and 11.8 dots/mm), so
    # round, don't floor: 40 mm -> 320 dots @203, 472 @300
    dots = mm_to_dots(mm, dpi)
    return dots - dots % 8  # BITMAP width must be a whole number of bytes


def dpi_from_model(model: str) -> int:
    """Resolution implied by the printer's ~!T answer."""
    return 300 if any(m in model for m in MODELS_300DPI) else 203


@dataclass(frozen=True)
class LabelSize:
    width_mm: int = DEFAULT_LABEL_MM
    height_mm: int = DEFAULT_LABEL_MM

    def __post_init__(self) -> None:
        if self.width_mm <= 0 or self.height_mm <= 0:
            raise InvalidInput("label dimensions must be positive")
        if max(self.width_mm, self.height_mm) > MAX_LABEL_MM:
            raise InvalidInput(f"label dimensions must not exceed {MAX_LABEL_MM} mm")

    def __str__(self) -> str:
        return f"{self.width_mm}x{self.height_mm}"

    def dots(self, dpi: int) -> tuple[int, int]:
        return label_dots(dpi, self.width_mm), label_dots(dpi, self.height_mm)

    @classmethod
    def parse(cls, text: str) -> LabelSize:
        """'40' -> 40x40, '58x40' -> 58x40.

        Tolerant of common Russian-keyboard typos: Cyrillic 'х', '×', '*' and ','
        all work as the separator, and a trailing 'mm'/'мм' unit is ignored.
        """
        cleaned = text.lower().replace(" ", "").replace("мм", "").replace("mm", "")
        parts = [p for p in re.split(r"[xх×*,]", cleaned) if p]  # latin x, cyrillic х
        try:
            nums = [int(p) for p in parts]
        except ValueError:
            nums = []
        if len(nums) == 1:
            return cls(nums[0], nums[0])
        if len(nums) == 2:
            return cls(nums[0], nums[1])
        raise InvalidInput(f"invalid size {text!r}: use e.g. 40 or 58x40")


@dataclass(frozen=True)
class Bitmap:
    """Packed 1 bpp raster, MSB first, bit 0 = black -- exactly what TSPL BITMAP takes."""

    width: int
    height: int
    data: bytes

    def __post_init__(self) -> None:
        if self.width % 8:
            raise ValidationError(f"bitmap width {self.width} is not a multiple of 8")
        expected = self.width_bytes * self.height
        if len(self.data) != expected:
            raise ValidationError(f"bitmap size {len(self.data)} != {expected}")

    @property
    def width_bytes(self) -> int:
        return self.width // 8

    def inverted(self) -> Bitmap:
        return Bitmap(self.width, self.height, bytes(b ^ 0xFF for b in self.data))


@dataclass(frozen=True)
class ImageContent:
    """An encoded image file (anything the renderer can decode)."""

    data: bytes
    method: str = "auto"

    def __post_init__(self) -> None:
        if self.method not in DITHER_METHODS:
            raise InvalidInput(f"unknown method {self.method!r}, expected one of {DITHER_METHODS}")


@dataclass(frozen=True)
class TextContent:
    text: str
    font_mm: float | None = None  # None: largest font at which the wrapped text fits
    align: str = "center"
    bold: bool = False

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise InvalidInput("text must not be empty")
        if self.font_mm is not None and self.font_mm <= 0:
            raise InvalidInput("font size must be positive")
        if self.align not in TEXT_ALIGNS:
            raise InvalidInput(f"unknown align {self.align!r}, expected one of {TEXT_ALIGNS}")


Content = ImageContent | TextContent


@dataclass(frozen=True)
class RenderedLabel:
    """A label bitmap plus what the renderer decided along the way."""

    bitmap: Bitmap
    method: str | None = None  # image: the 1-bit conversion actually applied
    font_dots: int | None = None  # text: font size used
    fits: bool = True  # text: False when it is clipped

    @property
    def dithered(self) -> bool:
        return self.method not in (None, "threshold")
