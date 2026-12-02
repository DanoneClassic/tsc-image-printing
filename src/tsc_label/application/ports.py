"""What the use cases need from the outside world. Implemented in rendering/ and transport/."""

from typing import Protocol

from tsc_label.domain.label import Bitmap, Content, LabelSize, RenderedLabel


class Renderer(Protocol):
    def render(self, content: Content, dpi: int, size: LabelSize) -> RenderedLabel:
        """Image or text -> 1-bit bitmap of exactly size.dots(dpi)."""

    def to_png(self, bitmap: Bitmap) -> bytes:
        """Encode the bitmap for a preview."""


class Transport(Protocol):
    def describe(self) -> str:
        """Human-readable destination, e.g. '172.16.88.112:9100'."""

    def send(self, payload: bytes) -> None:
        """Deliver raw TSPL. Raises TransportError."""

    def query_model(self, timeout: float = 3.0) -> str:
        """Printer's answer to ~!T, or '' when it is silent or cannot be asked."""
