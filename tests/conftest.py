import io

import pytest
from PIL import Image

from tsc_label.domain.errors import RenderError, TransportError
from tsc_label.rendering import PillowRenderer
from tsc_label.rendering.text import load_font


class FakeTransport:
    """In-memory application.ports.Transport."""

    def __init__(self, model: str = "", fail: bool = False) -> None:
        self.model = model
        self.fail = fail
        self.sent: list[bytes] = []
        self.queries = 0

    def describe(self) -> str:
        return "fake-printer"

    def send(self, payload: bytes) -> None:
        if self.fail:
            raise TransportError("cannot send to fake-printer: offline")
        self.sent.append(payload)

    def query_model(self, timeout: float = 3.0) -> str:
        self.queries += 1
        return self.model


@pytest.fixture
def transport() -> FakeTransport:
    return FakeTransport()


@pytest.fixture
def renderer() -> PillowRenderer:
    return PillowRenderer()


@pytest.fixture
def font():
    """Skip text tests on machines without a Cyrillic TrueType font."""
    try:
        return load_font(20)
    except RenderError as exc:
        pytest.skip(str(exc))


def png_bytes(mode: str = "RGB", color="red", size=(60, 60)) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()
