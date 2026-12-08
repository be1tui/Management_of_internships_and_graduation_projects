"""Private stdin/stdout entry point of the process-isolated parser."""

import logging
import os
import signal
import sys
from pathlib import Path

from app.modules.ai.document import ParserError
from app.modules.ai.extraction import extract
from app.modules.files.validation import MIMES, RULES


def verify_isolation():
    # Refuse direct invocation on a host or a normally networked API container.
    if sys.platform != "linux" or os.geteuid() == 0:
        raise ParserError("ISOLATION_REQUIRED")
    try:
        memory = int(Path("/sys/fs/cgroup/memory.max").read_text().strip())
        networks = {p.name for p in Path("/sys/class/net").iterdir()}
        readonly = os.statvfs("/").f_flag & os.ST_RDONLY
        if memory > 512_000_000 or networks != {"lo"} or not readonly:
            raise ParserError("ISOLATION_REQUIRED")
    except (OSError, ValueError) as exc:
        raise ParserError("ISOLATION_REQUIRED") from exc


def main():
    # Fixed second deadline also terminates the container if its client disconnects.
    logging.disable(logging.CRITICAL)
    try:
        verify_isolation()
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
        signal.alarm(30)
        ext, quotes = sys.argv[1:]
        if ext not in {".pdf", ".docx"} or quotes not in {"keep", "exclude"}:
            raise ParserError("INVALID_REQUEST")
        data = sys.stdin.buffer.read(RULES["REPORT"][1] + 1)
        result = extract(data, MIMES[ext], quotes == "exclude")
        output = result.model_dump_json().encode()
        if len(output) > 48 * 1024**2:
            raise ParserError("OUTPUT_LIMIT")
        sys.stdout.buffer.write(output)
    except ParserError as exc:
        sys.stdout.write(str(exc))
        return 2
    except (MemoryError, RecursionError):
        sys.stdout.write("PARSER_RESOURCE_LIMIT")
        return 2
    except Exception:
        sys.stdout.write("INVALID_DOCUMENT")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
