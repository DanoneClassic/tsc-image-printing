"""Use cases: check the printer, build a label, send it."""

from __future__ import annotations

from dataclasses import dataclass, field

from tsc_label.application.ports import Renderer, Transport
from tsc_label.domain import tspl
from tsc_label.domain.errors import InvalidInput
from tsc_label.domain.label import (
    FALLBACK_DPI,
    SUPPORTED_DPI,
    Content,
    LabelSize,
    RenderedLabel,
    dpi_from_model,
)


@dataclass(frozen=True)
class LabelSpec:
    """How to print, independent of what is printed."""

    size: LabelSize = field(default_factory=LabelSize)
    copies: int = 1
    dpi: int | None = None  # None: ask the printer
    emulator: bool = False

    def __post_init__(self) -> None:
        if self.copies < 1:
            raise InvalidInput("copies must be >= 1")
        if self.dpi is not None and self.dpi not in SUPPORTED_DPI:
            raise InvalidInput(f"dpi must be one of {SUPPORTED_DPI}")


@dataclass(frozen=True)
class PrinterInfo:
    model: str  # '' when the printer did not answer
    dpi: int

    @property
    def answered(self) -> bool:
        return bool(self.model)


@dataclass(frozen=True)
class LabelJob:
    """A validated label, ready to send."""

    raw: bytes
    spec: LabelSpec
    dpi: int
    rendered: RenderedLabel
    checks: dict[str, bool]
    printer: PrinterInfo | None  # None when the DPI was given explicitly


class LabelService:
    def __init__(self, renderer: Renderer, transport: Transport) -> None:
        self._renderer = renderer
        self._transport = transport

    @property
    def destination(self) -> str:
        return self._transport.describe()

    def check_printer(self) -> PrinterInfo:
        model = self._transport.query_model()
        return PrinterInfo(model, dpi_from_model(model) if model else FALLBACK_DPI)

    def build(self, content: Content, spec: LabelSpec) -> LabelJob:
        printer = None if spec.dpi else self.check_printer()
        dpi = spec.dpi or printer.dpi
        rendered = self._renderer.render(content, dpi, spec.size)
        raw = tspl.build_prn(rendered.bitmap, spec.size, spec.copies, spec.emulator)
        checks = tspl.validate_prn(raw, dpi, spec.size, spec.copies, spec.emulator)
        return LabelJob(raw, spec, dpi, rendered, checks, printer)

    def preview_png(self, job: LabelJob) -> bytes:
        return self._renderer.to_png(job.rendered.bitmap)

    def send(self, raw: bytes) -> None:
        """Send a built label or a ready-made .prn as-is."""
        self._transport.send(raw)
