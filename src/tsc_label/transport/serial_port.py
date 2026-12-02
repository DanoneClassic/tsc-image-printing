from dataclasses import dataclass

from tsc_label.config import DEFAULT_BAUD
from tsc_label.domain.errors import InvalidInput, TransportError
from tsc_label.transport.tcp import MODEL_QUERY, SEND_TIMEOUT


@dataclass(frozen=True)
class SerialTransport:
    port: str  # e.g. "COM3" (Windows) or "/dev/ttyUSB0"
    baud: int = DEFAULT_BAUD

    def __post_init__(self) -> None:
        if not self.port:
            raise InvalidInput("serial port is required")
        if self.baud <= 0:
            raise InvalidInput("baud must be positive")

    def describe(self) -> str:
        return f"{self.port} @ {self.baud} baud"

    def _open(self, timeout: float):
        try:
            import serial  # imported lazily: TCP-only setups work without pyserial
        except ImportError as exc:
            raise TransportError("pyserial not installed -- run: pip install pyserial") from exc
        return serial.Serial(self.port, self.baud, timeout=timeout, write_timeout=timeout)

    def send(self, payload: bytes) -> None:
        try:
            with self._open(SEND_TIMEOUT) as ser:
                ser.write(payload)
                ser.flush()
        except (OSError, ValueError) as exc:  # SerialException is an OSError
            raise TransportError(f"cannot send to {self.describe()}: {exc}") from exc

    def query_model(self, timeout: float = 3.0) -> str:
        try:
            with self._open(timeout) as ser:
                ser.write(MODEL_QUERY)
                return ser.read(256).decode("ascii", errors="replace").strip()
        except (OSError, ValueError):
            return ""
