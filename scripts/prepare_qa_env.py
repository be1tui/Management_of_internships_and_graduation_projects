"""Generate local QA-only secrets without logging or committing them."""

import secrets
from pathlib import Path

target = Path(__file__).resolve().parents[1] / "tests/.runtime/qa.env"
target.parent.mkdir(parents=True, exist_ok=True)
if not target.exists():
    values = {
        "POSTGRES_DB": "datn_tests",
        "POSTGRES_USER": "datn_test",
        "POSTGRES_PASSWORD": secrets.token_hex(24),
        "JWT_SECRET": secrets.token_hex(32),
        "MINIO_ROOT_USER": "qa_" + secrets.token_hex(8),
        "MINIO_ROOT_PASSWORD": secrets.token_hex(32),
        "WEB_ORIGIN": "http://127.0.0.1:13000",
        "COOKIE_SECURE": "false",
    }
    target.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
print("QA env ready in ignored tests/.runtime/qa.env; secrets not printed")
