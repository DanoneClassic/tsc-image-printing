import pytest
from conftest import FakeTransport, png_bytes

from tsc_label.application.service import LabelService, LabelSpec
from tsc_label.domain import tspl
from tsc_label.domain.errors import InvalidInput, TransportError
from tsc_label.domain.label import ImageContent, LabelSize

IMAGE = ImageContent(png_bytes())


def test_explicit_dpi_does_not_touch_the_printer(renderer, transport):
    job = LabelService(renderer, transport).build(IMAGE, LabelSpec(dpi=300))
    assert job.dpi == 300 and job.printer is None and transport.queries == 0


def test_dpi_is_detected_from_the_model(renderer):
    transport = FakeTransport(model="TE310")
    job = LabelService(renderer, transport).build(IMAGE, LabelSpec())
    assert job.dpi == 300 and job.printer.answered and transport.queries == 1


def test_silent_printer_falls_back_to_203(renderer, transport):
    job = LabelService(renderer, transport).build(IMAGE, LabelSpec())
    assert job.dpi == 203 and not job.printer.answered


def test_built_job_is_valid_tspl(renderer, transport):
    spec = LabelSpec(LabelSize(58, 40), copies=2, dpi=203, emulator=True)
    job = LabelService(renderer, transport).build(IMAGE, spec)
    assert all(job.checks.values())
    assert tspl.extract_bitmap(job.raw, 203, spec.size, emulator=True) == job.rendered.bitmap


def test_send_delivers_bytes_as_is(renderer, transport):
    LabelService(renderer, transport).send(b"RAW")
    assert transport.sent == [b"RAW"]


def test_send_failure_propagates(renderer):
    with pytest.raises(TransportError):
        LabelService(renderer, FakeTransport(fail=True)).send(b"RAW")


@pytest.mark.parametrize("kwargs", [{"copies": 0}, {"dpi": 100}, {"dpi": 100000}])
def test_spec_validation(kwargs):
    with pytest.raises(InvalidInput):
        LabelSpec(**kwargs)
