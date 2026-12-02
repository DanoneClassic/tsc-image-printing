import json
import logging
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest
from conftest import FakeTransport, png_bytes

from tsc_label.domain.errors import InvalidInput
from tsc_label.interfaces.web import options, server
from tsc_label.transport import SerialTransport, TcpTransport, WindowsSpoolerTransport

OPTS = {"mode": "text", "dpi": "203", "size": "40x40"}


# --- options ------------------------------------------------------------------


@pytest.mark.parametrize("raw,expected", [("", None), ("авто", None), ("6", 6.0), ("6,5 мм", 6.5)])
def test_parse_font_mm(raw, expected):
    assert options.parse_font_mm(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "0", "-3"])
def test_parse_font_mm_rejects(raw):
    with pytest.raises(InvalidInput):
        options.parse_font_mm(raw)


@pytest.mark.parametrize(
    "o,expected",
    [
        ({}, TcpTransport("172.16.88.112", 9100)),
        ({"conn": "tcp", "ip": "10.0.0.5", "port": 9101}, TcpTransport("10.0.0.5", 9101)),
        ({"conn": "serial", "serial": "COM3", "baud": 0}, SerialTransport("COM3", 9600)),
        ({"conn": "win", "win": "TSC"}, WindowsSpoolerTransport("TSC")),
    ],
)
def test_make_transport(o, expected):
    assert options.make_transport(o) == expected


@pytest.mark.parametrize("o", [{"conn": "serial"}, {"conn": "win"}, {"port": "abc"}])
def test_make_transport_rejects(o):
    with pytest.raises(InvalidInput):
        options.make_transport(o)


def test_make_spec_defaults_and_validation():
    spec = options.make_spec({})
    assert (str(spec.size), spec.copies, spec.dpi, spec.emulator) == ("40x40", 1, None, False)
    for bad in ({"dpi": "99999"}, {"dpi": "abc"}, {"size": "zzz"}, {"copies": "x"}):
        with pytest.raises(InvalidInput):
            options.make_spec(bad)


def test_make_content():
    assert options.make_content(b"Hi", {**OPTS, "align": "zzz"}).align == "center"
    assert options.make_content(b"img", {"dither": "on"}).method == "floyd"
    with pytest.raises(InvalidInput):
        options.make_content(b"  \n", OPTS)
    with pytest.raises(InvalidInput):
        options.parse_opts("not json")


# --- HTTP ---------------------------------------------------------------------


@pytest.fixture
def printer(monkeypatch) -> FakeTransport:
    fake = FakeTransport()
    monkeypatch.setattr(options, "make_transport", lambda o: fake)
    return fake


@pytest.fixture
def base(printer):
    srv = server.LabelServer(("127.0.0.1", 0))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def request(url, body=None, opts=None, filename="", headers=None):
    all_headers = {
        "X-Opts": urllib.parse.quote(json.dumps(opts or {})),
        "X-Filename": urllib.parse.quote(filename),
        **(headers or {}),
    }
    req = urllib.request.Request(
        url, data=body, method="GET" if body is None else "POST", headers=all_headers
    )
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_page_is_served_with_defaults(base):
    status, body = request(base + "/")
    page = body.decode()
    assert status == 200 and 'value="172.16.88.112"' in page and "__IP__" not in page
    # a dropped file must leave text mode, otherwise the preview ignores it
    assert "$('mode').value='image'" in page


def test_preview_image(base):
    status, body = request(base + "/preview", png_bytes(), {"dpi": "203"}, "дроп файл.png")
    payload = json.loads(body)
    assert status == 200 and payload["png"]
    assert "40x40 мм, 203 dpi, 320x320 точек" in payload["info"]


def test_preview_text(base, font):
    status, body = request(base + "/preview", "Привет".encode(), OPTS)
    assert status == 200 and "текст" in json.loads(body)["info"]


def test_preview_warns_when_text_does_not_fit(base, font):
    _, body = request(base + "/preview", b"Hello world", {**OPTS, "fsize": "30"})
    assert "не помещается" in json.loads(body)["info"]


def test_preview_warns_when_printer_is_silent(base):
    _, body = request(base + "/preview", png_bytes(), {})
    assert "принтер не ответил" in json.loads(body)["info"]


def test_text_mode_ignores_prn_filename(base, font):
    _, body = request(base + "/preview", b"Hi", OPTS, "x.prn")
    assert json.loads(body)["png"]


def test_print_sends_built_label(base, printer):
    status, body = request(base + "/print", png_bytes(), {"dpi": "203"}, "a.png")
    assert status == 200 and "fake-printer" in body.decode()
    assert len(printer.sent) == 1 and printer.sent[0].startswith(b"SIZE 40 mm")


def test_prn_passthrough(base, printer):
    _, body = request(base + "/preview", b"RAW", {"dpi": "203"}, "t.prn")
    assert json.loads(body)["png"] == ""
    request(base + "/print", b"RAW", {"dpi": "203"}, "t.prn")
    assert printer.sent == [b"RAW"]


def test_check(base, printer):
    assert request(base + "/check", b"")[0] == 400
    printer.model = "TE200"
    status, body = request(base + "/check", b"")
    assert status == 200 and "TE200" in body.decode()


def test_print_failure_is_reported(base, printer):
    printer.fail = True
    status, body = request(base + "/print", png_bytes(), {"dpi": "203"}, "a.png")
    assert status == 400 and "offline" in body.decode()


def test_empty_body_and_unknown_path(base):
    assert request(base + "/preview", b"")[0] == 400
    assert request(base + "/nope", b"x")[0] == 404
    assert request(base + "/nope")[0] == 404


@pytest.mark.parametrize(
    "headers",
    [{"Origin": "https://evil.example"}, {"Host": "evil.example"}],
)
def test_foreign_requests_are_rejected(base, printer, headers):
    status, _ = request(base + "/print", png_bytes(), {"dpi": "203"}, "a.png", headers)
    assert status == 403 and printer.sent == []


def test_same_origin_requests_are_allowed(base):
    status, _ = request(base + "/preview", png_bytes(), {"dpi": "203"}, "a.png", {"Origin": base})
    assert status == 200


def test_requests_are_logged(base, caplog):
    with caplog.at_level(logging.INFO, logger="tsc_label.gui"):
        request(base + "/preview", png_bytes(), {"dpi": "203"}, "a.png")
    assert any("/preview" in r.getMessage() and "a.png" in r.getMessage() for r in caplog.records)


def test_errors_are_logged_and_returned(base, caplog):
    with caplog.at_level(logging.INFO, logger="tsc_label.gui"):
        status, _ = request(base + "/preview", b"not an image", {"dpi": "203"}, "bad.png")
    assert status == 400
    assert any(r.levelno >= logging.WARNING for r in caplog.records)
