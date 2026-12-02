from dataclasses import dataclass

from tsc_label.domain.errors import InvalidInput, TransportError


def _win32print():
    try:
        import win32print  # part of pywin32, Windows-only
    except ImportError as exc:
        raise TransportError("pywin32 not installed -- run: pip install pywin32") from exc
    return win32print


def list_windows_printers() -> list[str]:
    win32print = _win32print()
    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    return [p[2] for p in win32print.EnumPrinters(flags)]


@dataclass(frozen=True)
class WindowsSpoolerTransport:
    """Raw TSPL to a Windows print queue.

    The RAW datatype bypasses the driver's rendering so the printer receives the
    bytes verbatim -- the way to reach a USB TSC printer that has no COM port.
    """

    name: str

    def __post_init__(self) -> None:
        if not self.name:
            raise InvalidInput("Windows printer name is required")

    def describe(self) -> str:
        return f"Windows printer {self.name!r}"

    def send(self, payload: bytes) -> None:
        win32print = _win32print()
        try:
            handle = win32print.OpenPrinter(self.name)
        except Exception as exc:  # pywin32 raises pywintypes.error, not OSError
            raise TransportError(f"cannot open {self.describe()}: {exc}") from exc
        try:
            win32print.StartDocPrinter(handle, 1, ("print-label", None, "RAW"))
            win32print.StartPagePrinter(handle)
            win32print.WritePrinter(handle, payload)
            win32print.EndPagePrinter(handle)
            win32print.EndDocPrinter(handle)
        except Exception as exc:
            raise TransportError(f"cannot send to {self.describe()}: {exc}") from exc
        finally:
            win32print.ClosePrinter(handle)

    def query_model(self, timeout: float = 3.0) -> str:
        return ""  # the spooler is write-only (RAW); DPI must be given explicitly
