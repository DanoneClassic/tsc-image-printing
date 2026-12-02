"""Implementations of application.ports.Transport. Add a connection type: add a module here."""

from tsc_label.transport.serial_port import SerialTransport
from tsc_label.transport.tcp import TcpTransport
from tsc_label.transport.windows import WindowsSpoolerTransport, list_windows_printers

__all__ = ["SerialTransport", "TcpTransport", "WindowsSpoolerTransport", "list_windows_printers"]
