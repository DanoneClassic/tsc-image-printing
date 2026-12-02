import pytest
from conftest import FakeTransport, png_bytes

from tsc_label.interfaces import cli
from tsc_label.transport import SerialTransport, TcpTransport, WindowsSpoolerTransport


@pytest.fixture
def printer(monkeypatch) -> FakeTransport:
    fake = FakeTransport(model="TE200")
    monkeypatch.setattr(cli, "make_transport", lambda args: fake)
    return fake


@pytest.fixture
def picture(tmp_path):
    path = tmp_path / "pic.png"
    path.write_bytes(png_bytes())
    return path


def test_prints_image_and_writes_artifacts(printer, picture, tmp_path, capsys):
    out = tmp_path / "out"
    cli.main([str(picture), "--out-dir", str(out), "--size", "58x40", "--copies", "2"])
    prn = out / "pic-58x40.prn"
    assert printer.sent == [prn.read_bytes()]
    assert (out / "preview-pic-58x40.png").read_bytes().startswith(b"\x89PNG")
    stdout = capsys.readouterr().out
    assert "PRINTER: TE200, 203 dpi" in stdout
    assert "VALIDATION PASSED" in stdout and "SENT:" in stdout


def test_dry_run_does_not_send(printer, picture, tmp_path, capsys):
    cli.main([str(picture), "--out-dir", str(tmp_path), "--dry-run", "--dpi", "203"])
    assert printer.sent == [] and printer.queries == 0
    assert "DRY-RUN" in capsys.readouterr().out


def test_text_label(printer, font, tmp_path, capsys):
    cli.main(["--text", r"Привет\nмир", "--out-dir", str(tmp_path), "--dry-run", "--dpi", "203"])
    assert (tmp_path / "text-40x40.prn").exists()
    assert "TEXT: font" in capsys.readouterr().out


def test_prn_is_sent_as_is(printer, tmp_path):
    prn = tmp_path / "ready.PRN"
    prn.write_bytes(b"RAW")
    cli.main([str(prn)])
    assert printer.sent == [b"RAW"] and printer.queries == 0


def test_check_reports_model(printer, capsys):
    cli.main(["--check"])
    assert "TE200" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv",
    [
        ["missing.png", "--dpi", "203"],
        ["missing.prn"],
        ["--text", "  ", "--dpi", "203"],
        ["--text", "a", "--font-size", "0", "--dpi", "203"],
        ["--text", "a", "--copies", "0"],
    ],
)
def test_user_errors_exit_with_message(printer, argv):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert str(exc.value.code).startswith("ERROR: ")


@pytest.mark.parametrize("argv", [[], ["a.png", "--text", "x"], ["a.png", "--size", "abc"]])
def test_usage_errors(printer, argv):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "argv,expected",
    [
        ([], TcpTransport("172.16.88.112", 9100)),
        (["--ip", "10.0.0.5", "--port", "9101"], TcpTransport("10.0.0.5", 9101)),
        (["--serial", "COM3", "--baud", "115200"], SerialTransport("COM3", 115200)),
        (["--windows-printer", "TSC TE200"], WindowsSpoolerTransport("TSC TE200")),
    ],
)
def test_transport_selection(argv, expected):
    assert cli.make_transport(cli.build_parser().parse_args(argv)) == expected
