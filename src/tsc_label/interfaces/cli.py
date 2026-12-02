"""Print an image or text on a TSC label printer (TSPL2 BITMAP).

Usage:
    print-label picture.jpg              # detect DPI -> build -> validate -> print 1 label
    print-label template.prn             # send a ready-made .prn file as-is
    print-label picture.jpg --dry-run    # build + validate + preview, do NOT print
    print-label picture.jpg --size 58x40 # custom label size in mm (default 40x40)
    print-label --text "Привет" --dry-run      # render text instead of an image
    print-label --text "Line 1\\nLine 2" --font-size 6 --bold --align left
    print-label picture.jpg --serial COM3      # print over a COM port instead of TCP
    print-label label.prn --serial /dev/ttyUSB0 --baud 115200
    print-label picture.jpg --windows-printer "TSC TE200" --dpi 203   # USB via Windows queue
    print-label --list-printers          # names for --windows-printer
    print-label --check                  # only query printer model / DPI

Accepts any Pillow-readable image: transparency is flattened onto white,
EXIF orientation is honored, CMYK/16-bit/palette modes are normalized.
Photos are dithered (Floyd-Steinberg) automatically; pure line art is
thresholded. Override with --method.

The built .prn and a PNG preview are written to --out-dir (default: current directory).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from tsc_label import __version__
from tsc_label.application.ports import Transport
from tsc_label.application.service import LabelService, LabelSpec, PrinterInfo
from tsc_label.config import DEFAULT_BAUD, PRINTER_IP, PRINTER_PORT
from tsc_label.domain.errors import InvalidInput, LabelError
from tsc_label.domain.label import (
    DITHER_METHODS,
    SUPPORTED_DPI,
    TEXT_ALIGNS,
    Content,
    ImageContent,
    LabelSize,
    TextContent,
)
from tsc_label.rendering import PillowRenderer
from tsc_label.transport import (
    SerialTransport,
    TcpTransport,
    WindowsSpoolerTransport,
    list_windows_printers,
)


def _size(text: str) -> LabelSize:
    try:
        return LabelSize.parse(text)
    except InvalidInput as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="print-label",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("target", nargs="?", help="image file or ready-made .prn")
    parser.add_argument("--check", action="store_true", help="query printer and exit")
    parser.add_argument("--dry-run", action="store_true", help="do not print")
    parser.add_argument(
        "--out-dir", type=Path, default=Path("."), help="where to write the .prn and preview"
    )

    label = parser.add_argument_group("label")
    label.add_argument(
        "--size",
        type=_size,
        default=LabelSize(),
        metavar="WxH",
        help="label size in mm, e.g. 40 or 58x40 (default 40x40)",
    )
    label.add_argument("--copies", type=int, default=1, help="labels to print")
    label.add_argument("--dpi", type=int, choices=SUPPORTED_DPI, help="skip detection")
    label.add_argument(
        "--emulator",
        action="store_true",
        help="tsc-emulator quirks (CRLF after BITMAP header, inverted bits); "
        "not for real printers",
    )

    image = parser.add_argument_group("image")
    image.add_argument("--method", choices=DITHER_METHODS, help="1-bit conversion (default auto)")
    mode = image.add_mutually_exclusive_group()
    mode.add_argument("--dither", action="store_true", help="same as --method floyd")
    mode.add_argument("--no-dither", action="store_true", help="same as --method threshold")

    text = parser.add_argument_group("text")
    text.add_argument("--text", help=r"print this text instead of an image (\n = new line)")
    text.add_argument(
        "--font-size", type=float, metavar="MM", help="text height in mm (default: auto-fit)"
    )
    text.add_argument("--align", choices=TEXT_ALIGNS, default="center", help="text alignment")
    text.add_argument("--bold", action="store_true", help="bold text")

    conn = parser.add_argument_group("connection (default: TCP)")
    conn.add_argument("--ip", default=PRINTER_IP, help="TCP printer IP")
    conn.add_argument("--port", type=int, default=PRINTER_PORT, help="TCP port")
    conn.add_argument(
        "--serial", metavar="PORT", help="COM/serial port, e.g. COM3 or /dev/ttyUSB0"
    )
    conn.add_argument(
        "--baud", type=int, default=DEFAULT_BAUD, help=f"serial baud rate (default {DEFAULT_BAUD})"
    )
    conn.add_argument(
        "--windows-printer", metavar="NAME", help="Windows print queue (USB printers)"
    )
    conn.add_argument(
        "--list-printers", action="store_true", help="list Windows print queues and exit"
    )
    return parser


def make_transport(args: argparse.Namespace) -> Transport:
    if args.windows_printer:
        return WindowsSpoolerTransport(args.windows_printer)
    if args.serial:
        return SerialTransport(args.serial, args.baud)
    return TcpTransport(args.ip, args.port)


def _read_file(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        raise InvalidInput(f"file not found: {path}") from None
    except OSError as exc:
        raise InvalidInput(f"cannot read {path}: {exc}") from exc


def _make_content(args: argparse.Namespace) -> Content:
    if args.text is not None:
        text = args.text.replace("\\n", "\n")
        return TextContent(text, args.font_size, args.align, args.bold)
    method = args.method or ("floyd" if args.dither else "threshold" if args.no_dither else "auto")
    return ImageContent(_read_file(Path(args.target)), method)


def _report_printer(info: PrinterInfo) -> None:
    if info.answered:
        print(f"PRINTER: {info.model}, {info.dpi} dpi")
    else:
        print(f"WARNING: printer did not answer ~!T, assuming {info.dpi} dpi")


def _list_printers() -> None:
    names = list_windows_printers()
    if not names:
        print("no Windows printers found")
        return
    print("Windows printers:")
    for name in names:
        print(f"  {name}")


def _send(service: LabelService, raw: bytes) -> None:
    service.send(raw)
    print(f"SENT: {len(raw)} bytes to {service.destination}")


def run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    if args.list_printers:
        _list_printers()
        return
    service = LabelService(PillowRenderer(), make_transport(args))
    if args.check:
        _report_printer(service.check_printer())
        return
    if args.text is not None and args.target:
        parser.error("give either a target file or --text, not both")
    if args.text is None and not args.target:
        parser.error("target image or .prn file is required (or use --text / --check)")

    target = Path(args.target or "text")
    if target.suffix.lower() == ".prn":
        raw = _read_file(target)
        if args.dry_run:
            print(f"DRY-RUN: would send {target} ({len(raw)} bytes)")
            return
        _send(service, raw)
        return

    spec = LabelSpec(args.size, args.copies, args.dpi, args.emulator)
    job = service.build(_make_content(args), spec)
    if job.printer:
        _report_printer(job.printer)
    rendered = job.rendered
    if rendered.font_dots is not None:
        print(f"TEXT: font {rendered.font_dots} dots")
    if not rendered.fits:
        print("WARNING: text does not fit the label and will be clipped")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    prn_path = args.out_dir / f"{target.stem}-{spec.size}.prn"
    preview_path = args.out_dir / f"preview-{target.stem}-{spec.size}.png"
    prn_path.write_bytes(job.raw)
    preview_path.write_bytes(service.preview_png(job))
    bitmap = rendered.bitmap
    print(f"BUILT: {prn_path} ({len(job.raw)} bytes)")
    print(
        f"BITMAP: {bitmap.width}x{bitmap.height} dots, "
        f"{'dithered' if rendered.dithered else 'threshold'}"
    )
    print(f"PREVIEW: {preview_path}")
    for name in job.checks:
        print(f"  [OK] {name}")
    print("VALIDATION PASSED")

    if args.dry_run:
        print("DRY-RUN: not sending to printer")
        return
    _send(service, job.raw)


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run(args, parser)
    except LabelError as exc:
        sys.exit(f"ERROR: {exc}")


if __name__ == "__main__":
    main()
