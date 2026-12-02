import socket
from dataclasses import dataclass

from tsc_label.config import PRINTER_IP, PRINTER_PORT
from tsc_label.domain.errors import TransportError

MODEL_QUERY = b"~!T\r\n"
SEND_TIMEOUT = 10.0


@dataclass(frozen=True)
class TcpTransport:
    ip: str = PRINTER_IP
    port: int = PRINTER_PORT

    def describe(self) -> str:
        return f"{self.ip}:{self.port}"

    def send(self, payload: bytes) -> None:
        try:
            with socket.create_connection((self.ip, self.port), timeout=SEND_TIMEOUT) as sock:
                sock.sendall(payload)
        except (OSError, OverflowError) as exc:  # OverflowError: port out of range
            raise TransportError(f"cannot send to {self.describe()}: {exc}") from exc

    def query_model(self, timeout: float = 3.0) -> str:
        try:
            with socket.create_connection((self.ip, self.port), timeout=timeout) as sock:
                sock.sendall(MODEL_QUERY)
                sock.settimeout(timeout)
                return sock.recv(256).decode("ascii", errors="replace").strip()
        except (OSError, OverflowError):
            return ""
