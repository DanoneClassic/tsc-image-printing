"""Translate the page's X-Opts JSON into application objects.

Every field the page sends is read here and nowhere else; a new option is added
in opts() (static/index.html) and in this module.
"""

from __future__ import annotations

import json
from urllib.parse import unquote

from tsc_label.application.ports import Transport
from tsc_label.application.service import LabelSpec
from tsc_label.config import DEFAULT_BAUD, PRINTER_IP, PRINTER_PORT
from tsc_label.domain.errors import InvalidInput
from tsc_label.domain.label import (
    TEXT_ALIGNS,
    Content,
    ImageContent,
    LabelSize,
    TextContent,
)
from tsc_label.transport import SerialTransport, TcpTransport, WindowsSpoolerTransport

_LEGACY_METHODS = {"on": "floyd", "off": "threshold"}


def parse_opts(header: str) -> dict:
    try:
        opts = json.loads(unquote(header))
    except ValueError as exc:
        raise InvalidInput(f"некорректные параметры запроса: {exc}") from exc
    if not isinstance(opts, dict):
        raise InvalidInput("некорректные параметры запроса")
    return opts


def _int(value: object, name: str, default: int) -> int:
    try:
        return int(value or default)
    except (TypeError, ValueError):
        raise InvalidInput(f"{name}: нужно целое число, а не {value!r}") from None


def is_text(o: dict) -> bool:
    return o.get("mode") == "text"


def is_prn(o: dict, filename: str) -> bool:
    return not is_text(o) and filename.lower().endswith(".prn")


def make_transport(o: dict) -> Transport:
    conn = o.get("conn", "tcp")
    if conn == "serial":
        if not o.get("serial"):
            raise InvalidInput("укажите COM-порт")
        return SerialTransport(str(o["serial"]), _int(o.get("baud"), "baud", DEFAULT_BAUD))
    if conn == "win":
        if not o.get("win"):
            raise InvalidInput("укажите имя Windows-принтера")
        return WindowsSpoolerTransport(str(o["win"]))
    return TcpTransport(str(o.get("ip") or PRINTER_IP), _int(o.get("port"), "порт", PRINTER_PORT))


def make_spec(o: dict) -> LabelSpec:
    dpi_opt = o.get("dpi", "auto")
    return LabelSpec(
        size=LabelSize.parse(str(o.get("size") or "40")),
        copies=max(1, _int(o.get("copies"), "копий", 1)),
        dpi=None if dpi_opt == "auto" else _int(dpi_opt, "dpi", 0),
        emulator=bool(o.get("emu")),
    )


def parse_font_mm(text: str) -> float | None:
    """'' / 'авто' -> None (auto-fit); '6' or '6,5' -> mm."""
    cleaned = text.lower().replace("мм", "").replace("mm", "").replace(",", ".").strip()
    if cleaned in ("", "auto", "авто"):
        return None
    try:
        value = float(cleaned)
    except ValueError:
        raise InvalidInput(f"высота шрифта: число в мм или пусто, а не {text!r}") from None
    if value <= 0:
        raise InvalidInput("высота шрифта должна быть больше нуля")
    return value


def make_content(body: bytes, o: dict) -> Content:
    if is_text(o):
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            raise InvalidInput("текст должен быть в UTF-8") from None
        if not text.strip():
            raise InvalidInput("введите текст")
        align = o.get("align") if o.get("align") in TEXT_ALIGNS else "center"
        return TextContent(text, parse_font_mm(str(o.get("fsize") or "")), align, bool(o.get("bold")))
    method = str(o.get("dither") or "auto")
    return ImageContent(body, _LEGACY_METHODS.get(method, method))
