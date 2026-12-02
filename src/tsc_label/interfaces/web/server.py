"""Local web GUI: pick a printer connection and an image (or type text), see the
exact 1-bit label preview, print.

    print-label-gui                      # opens http://127.0.0.1:8765 in the browser
    print-label-gui --port 9000 --no-browser

The UI is one static page served by the standard library, so it works the same
on Linux, macOS and Windows.
"""

from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import unquote

from tsc_label import __version__
from tsc_label.application.ports import Renderer
from tsc_label.application.service import LabelJob, LabelService
from tsc_label.config import GUI_HOST, GUI_PORT, PRINTER_IP, PRINTER_PORT
from tsc_label.domain.errors import LabelError
from tsc_label.domain.label import MM_PER_INCH
from tsc_label.interfaces.web import options
from tsc_label.rendering import PillowRenderer

log = logging.getLogger("tsc_label.gui")

MAX_BODY = 50 * 1024 * 1024  # upload size limit
# oversized bodies up to this size are read and discarded before the 413
DRAIN_LIMIT = 256 * 1024 * 1024

TEXT = "text/plain; charset=utf-8"
Response = tuple[int, bytes, str]


def load_page() -> str:
    page = files(__package__).joinpath("static/index.html").read_text(encoding="utf-8")
    return page.replace("__IP__", PRINTER_IP).replace("__PORT__", str(PRINTER_PORT))


def _text(status: int, message: str) -> Response:
    return status, message.encode(), TEXT


def describe_job(job: LabelJob) -> str:
    """The info line under the preview."""
    rendered, bitmap = job.rendered, job.rendered.bitmap
    if rendered.font_dots is not None:
        what = f"текст, шрифт {rendered.font_dots * MM_PER_INCH / job.dpi:.1f} мм"
        if not rendered.fits:
            what += ", ⚠ не помещается — уменьшите шрифт"
    else:
        what = str(rendered.method)
    parts = [
        f"{job.spec.size} мм",
        f"{job.dpi} dpi",
        f"{bitmap.width}x{bitmap.height} точек",
        what,
        f"{len(job.raw)} байт",
    ]
    if job.printer and not job.printer.answered:
        parts.append(f"⚠ принтер не ответил — принято {job.dpi} dpi")
    return ", ".join(parts)


class LabelController:
    """One method per endpoint: (body, filename, options) -> response. No HTTP details."""

    def __init__(self, renderer: Renderer) -> None:
        self._renderer = renderer

    def _service(self, o: dict) -> LabelService:
        return LabelService(self._renderer, options.make_transport(o))

    def check(self, body: bytes, filename: str, o: dict) -> Response:
        service = self._service(o)
        if o.get("conn") == "win":
            return _text(
                200, "Windows-очередь: запрос модели не поддерживается, задайте DPI вручную"
            )
        info = service.check_printer()
        if info.answered:
            return _text(200, f"Принтер ответил: {info.model}")
        return _text(
            400,
            f"Нет ответа от {service.destination} (эмулятор на ~!T не отвечает — это нормально)",
        )

    def preview(self, body: bytes, filename: str, o: dict) -> Response:
        service = self._service(o)
        if options.is_prn(o, filename):
            payload = {"png": "", "info": f"готовый .prn, {len(body)} байт"}
        else:
            job = service.build(options.make_content(body, o), options.make_spec(o))
            png = base64.b64encode(service.preview_png(job)).decode()
            payload = {"png": png, "info": describe_job(job)}
        return 200, json.dumps(payload).encode(), "application/json"

    def print(self, body: bytes, filename: str, o: dict) -> Response:
        service = self._service(o)
        if options.is_prn(o, filename):
            raw, info = body, f"готовый .prn, {len(body)} байт"
        else:
            job = service.build(options.make_content(body, o), options.make_spec(o))
            raw, info = job.raw, describe_job(job)
        service.send(raw)
        log.info("printed: %s", info)
        return _text(200, f"Отправлено: {len(raw)} байт → {service.destination}")


class Handler(BaseHTTPRequestHandler):
    server: LabelServer

    def log_message(self, fmt: str, *args) -> None:  # route http.server's access log to logging
        log.debug(fmt, *args)

    def _send(self, status: int, body: bytes, ctype: str = TEXT) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _drain(self, length: int) -> None:
        """Read and discard an oversized body so the browser sees the 413, not a reset."""
        left = min(length, DRAIN_LIMIT)
        while left > 0:
            chunk = self.rfile.read(min(left, 1 << 20))
            if not chunk:
                break
            left -= len(chunk)
        if length > DRAIN_LIMIT:
            self.close_connection = True

    def _is_local_request(self) -> bool:
        """Only the page served by this very server may talk to it.

        Without this any website open in the browser could POST to 127.0.0.1 and
        print (cross-site request), or reach the server through DNS rebinding.
        """
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in allowed and (
            origin is None or origin.removeprefix("http://") in allowed
        )

    def do_GET(self) -> None:
        if not self._is_local_request():
            self._send(403, b"forbidden")
        elif self.path != "/":
            self._send(404, b"not found")
        else:
            self._send(200, self.server.page, "text/html; charset=utf-8")

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._drain(length)
                self._send(413, f"файл больше {MAX_BODY // 2**20} МБ".encode())
                return
            body = self.rfile.read(length)
            if not self._is_local_request():
                log.warning("%s: rejected foreign request, Origin=%r", self.path, self.headers.get("Origin"))
                self._send(403, b"forbidden")
                return
            self._send(*self._dispatch(body))
        except LabelError as exc:
            log.warning("%s: %s", self.path, exc)
            self._send(400, str(exc).encode())
        except Exception as exc:  # noqa: BLE001 - show any failure in the UI, keep serving
            log.exception("%s failed", self.path)
            self._send(500, f"{type(exc).__name__}: {exc}".encode())

    def _dispatch(self, body: bytes) -> Response:
        controller = self.server.controller
        routes = {
            "/check": controller.check,
            "/preview": controller.preview,
            "/print": controller.print,
        }
        action = routes.get(self.path)
        if action is None:
            return _text(404, "not found")
        filename = unquote(self.headers.get("X-Filename", ""))
        o = options.parse_opts(self.headers.get("X-Opts", "{}"))
        log.info(
            "%s %s mode=%s file=%r bytes=%d",
            self.command, self.path, o.get("mode", "image"), filename, len(body),
        )
        if not body and self.path != "/check":
            return _text(400, "введите текст" if options.is_text(o) else "выберите картинку")
        return action(body, filename, o)


class LabelServer(ThreadingHTTPServer):
    # SO_REUSEADDR on POSIX only: on Windows it would let a second process share a busy port
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def __init__(self, address: tuple[str, int], renderer: Renderer | None = None) -> None:
        super().__init__(address, Handler)
        self.controller = LabelController(renderer or PillowRenderer())
        self.page = load_page().encode()


def bind_server(port: int) -> LabelServer:
    """Try port..port+20, then an OS-assigned port."""
    for p in [*range(port, min(port + 21, 65536)), 0]:
        try:
            return LabelServer((GUI_HOST, p))
        except (OSError, OverflowError):
            continue
    raise OSError("не удалось занять ни один порт")


def open_browser(url: str) -> bool:
    try:
        if webbrowser.open(url):
            return True
    except Exception:  # noqa: BLE001
        pass
    if sys.platform.startswith("win"):
        try:
            os.startfile(url)  # type: ignore[attr-defined]  # noqa: S606
            return True
        except OSError:
            pass
    for cmd in (["xdg-open", url], ["gio", "open", url]):
        if shutil.which(cmd[0]):
            try:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except OSError:
                pass
    return False


def _open_or_hint(url: str) -> None:
    if not open_browser(url):
        print(f"Откройте в браузере: {url}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="print-label-gui", description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--port", type=int, default=GUI_PORT)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--debug", action="store_true", help="verbose log (every request, http access log)"
    )
    parser.add_argument("--log-file", metavar="PATH", help="also write the log to this file")
    args = parser.parse_args(argv)
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if args.log_file:
        handlers.append(logging.FileHandler(args.log_file, encoding="utf-8"))
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=handlers,
    )
    server = bind_server(args.port)
    url = f"http://{GUI_HOST}:{server.server_address[1]}"
    print(f"GUI: {url}  (Ctrl+C — выход)")
    log.info("server started on %s", url)
    if not args.no_browser:
        threading.Timer(0.5, _open_or_hint, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
