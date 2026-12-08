"""Private Unix socket between the QA worker and its offline parser sidecar."""

import os
import socket
import struct
import subprocess
import sys
from pathlib import Path

from pydantic import ValidationError

from app.modules.ai.document import ParsedDocument, ParserError
from app.modules.ai.parser import QAParserSettings
from app.modules.files.validation import MIMES, RULES

SOCKET = "/run/datn-ai/parser.sock"
IN_HEADER = struct.Struct("!BQ")
OUT_HEADER = struct.Struct("!BI")
OUTPUT_LIMIT = 48 * 1024**2


class SocketParser:
    def parse(self, content: bytes, mime_type: str) -> ParsedDocument:
        import hashlib

        settings = QAParserSettings()
        settings.require_checksum(hashlib.sha256(content).hexdigest())
        mime = {MIMES[".pdf"]: 0, MIMES[".docx"]: 1}.get(mime_type)
        if mime is None:
            raise ParserError("UNSUPPORTED_MIME")
        if not 0 < len(content) <= RULES["REPORT"][1]:
            raise ParserError("FILE_SIZE")
        try:
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(40)
                client.connect(SOCKET)
                with client.makefile("rb") as stream:
                    client.sendall(
                        IN_HEADER.pack(
                            mime + 2 * settings.ai_exclude_quoted_citations, len(content)
                        )
                    )
                    client.sendall(content)
                    header = stream.read(OUT_HEADER.size)
                    if len(header) != OUT_HEADER.size:
                        raise ParserError("PARSER_UNAVAILABLE")
                    code, size = OUT_HEADER.unpack(header)
                    if size > OUTPUT_LIMIT:
                        raise ParserError("OUTPUT_LIMIT")
                    data = stream.read(size)
                    if len(data) != size:
                        raise ParserError("PARSER_UNAVAILABLE")
        except OSError as exc:
            raise ParserError("PARSER_UNAVAILABLE") from exc
        if code:
            value = data.decode("ascii", errors="ignore")
            if not value.isascii() or not value.replace("_", "").isalpha() or not value.isupper():
                value = "PARSER_FAILED"
            raise ParserError(value[:64])
        try:
            return ParsedDocument.model_validate_json(data)
        except ValidationError:
            raise ParserError("INVALID_PARSER_OUTPUT") from None


def handle(client):
    client.settimeout(5)
    with client.makefile("rb") as stream:
        bits, size = IN_HEADER.unpack(stream.read(IN_HEADER.size))
        if bits > 3 or not 0 < size <= RULES["REPORT"][1]:
            return
        data = stream.read(size)
        if len(data) != size:
            return
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "app.modules.ai.parser_child",
                ".docx" if bits & 1 else ".pdf",
                "exclude" if bits & 2 else "keep",
            ],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=35,
            check=False,
        )
        if result.returncode == 0:
            code, output = 0, result.stdout
        elif result.returncode == 2 and len(result.stdout) <= 64:
            code, output = 1, result.stdout
        else:
            code, output = 1, b"PARSER_RESOURCE_LIMIT"
    except subprocess.TimeoutExpired:
        code, output = 1, b"PARSER_TIMEOUT"
    if len(output) > OUTPUT_LIMIT:
        code, output = 1, b"OUTPUT_LIMIT"
    client.settimeout(5)
    client.sendall(OUT_HEADER.pack(code, len(output)))
    client.sendall(output)


def main():
    from app.modules.ai.parser_child import verify_isolation

    verify_isolation()
    path = Path(SOCKET)
    if path.is_socket():
        path.unlink()
    os.umask(0o077)
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(SOCKET)
        server.listen(1)
        while True:
            client, _ = server.accept()
            with client:
                try:
                    handle(client)
                except (OSError, struct.error):
                    continue


if __name__ == "__main__":
    main()
