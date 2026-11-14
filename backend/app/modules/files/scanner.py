import socket
import struct
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.exceptions import DomainError


def command(value):
    settings = get_settings()
    with socket.create_connection(
        (settings.scanner_host, settings.scanner_port),
        timeout=min(settings.scanner_timeout_seconds, 5),
    ) as sock:
        sock.settimeout(settings.scanner_timeout_seconds)
        sock.sendall(b"z" + value + b"\0")
        return receive(sock)


def receive(sock):
    result = bytearray()
    while len(result) < 4096:
        chunk = sock.recv(4096 - len(result))
        if not chunk:
            break
        result.extend(chunk)
        if b"\0" in result:
            return bytes(result).split(b"\0", 1)[0].decode("utf-8", errors="strict")
    raise OSError("Invalid scanner response")


def scan(content):
    settings = get_settings()
    try:
        version = command(b"VERSION")
        if not version.startswith("ClamAV "):
            raise OSError("Invalid scanner version")
        signature_date = datetime.strptime(
            version.rsplit("/", 1)[1], "%a %b %d %H:%M:%S %Y"
        ).replace(tzinfo=UTC)
        age = datetime.now(UTC) - signature_date
        if not -timedelta(hours=1) <= age <= timedelta(hours=72):
            raise OSError("Scanner signatures are stale")
        with socket.create_connection(
            (settings.scanner_host, settings.scanner_port), timeout=5
        ) as sock:
            sock.settimeout(settings.scanner_timeout_seconds)
            sock.sendall(b"zINSTREAM\0")
            for offset in range(0, len(content), 65536):
                chunk = content[offset : offset + 65536]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            result = receive(sock)
        if result == "stream: OK":
            return "READY", version
        if result.startswith("stream: ") and result.endswith(" FOUND"):
            return "BLOCKED", version
        raise OSError("Scanner did not complete the scan")
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise DomainError(
            503, "SCANNER_UNAVAILABLE", "Chưa quét được file; file vẫn bị chặn tải xuống"
        ) from exc
