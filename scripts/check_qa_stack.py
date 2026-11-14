"""Real HTTP, DB/S3 persistence across restart, private bucket and SMTP probes.

Only datn-qa is used. Test markers are removed afterward; no production connections.
"""

import hashlib
import io
import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4

from app.db.schema_verification import verify_schema
from dotenv import dotenv_values
from minio import Minio
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
VALUES = dotenv_values(ROOT / "tests/.runtime/qa.env")
assert VALUES["POSTGRES_USER"] == "datn_test" and VALUES["POSTGRES_DB"] == "datn_tests"
COMPOSE = [
    "docker",
    "compose",
    "-p",
    "datn-qa",
    "--env-file",
    "tests/.runtime/qa.env",
    "-f",
    "compose.yaml",
    "-f",
    "compose.qa.yaml",
    "--profile",
    "dev",
]
url = URL.create(
    "postgresql+psycopg",
    username="datn_test",
    password=VALUES["POSTGRES_PASSWORD"],
    host="127.0.0.1",
    port=55433,
    database="datn_tests",
)
engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
storage = Minio(
    "127.0.0.1:19000",
    access_key=VALUES["MINIO_ROOT_USER"],
    secret_key=VALUES["MINIO_ROOT_PASSWORD"],
    secure=False,
)


def ready():
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                "http://127.0.0.1:18000/health/ready", timeout=3
            ) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(1)
    raise RuntimeError("QA API readiness timeout")


def clean_database():
    with engine.connect() as conn:
        snapshot = verify_schema(conn)
        for table, *_ in snapshot["tables"]:
            if table != "roles":
                assert conn.scalar(text("SELECT count(*) FROM public." + table)) == 0, (
                    table
                )
        assert conn.scalar(text("SELECT count(*) FROM roles")) == 8


def check_scanner():
    # Run inside the actual Linux API image against the internal scanner network.
    subprocess.run(
        [
            "docker",
            "exec",
            "datn-qa-api-1",
            "python",
            "-c",
            (
                "import io; from pypdf import PdfWriter; from app.modules.files.scanner import scan; "
                "writer=PdfWriter(); writer.add_blank_page(width=100,height=100); output=io.BytesIO(); writer.write(output); "
                "assert scan(output.getvalue())[0]=='READY'; print('PASS Linux API -> real ClamAV, fresh signatures')"
            ),
        ],
        check=True,
    )


ready()
clean_database()
check_scanner()
for path in ["/", "/training/import"]:
    with urllib.request.urlopen("http://127.0.0.1:13000" + path, timeout=5) as response:
        assert response.status == 200 and b'<div id="root">' in response.read()
try:
    urllib.request.urlopen("http://127.0.0.1:13000/api/v1/me", timeout=5)
    raise AssertionError("Unauthenticated request must be rejected")
except urllib.error.HTTPError as exc:
    assert exc.code == 401 and json.load(exc)["error"]["code"] == "UNAUTHORIZED"

marker = uuid4()
key = "qa-probes/" + marker.hex
body = b"QA persistence exact bytes\x00\xff"
try:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO faculties(id,code,name) VALUES (:id,:code,'QA isolated persistence marker')"
            ),
            {"id": marker, "code": "QA_" + marker.hex[:12]},
        )
    storage.put_object("datn-private", key, io.BytesIO(body), len(body))
    try:
        urllib.request.urlopen("http://127.0.0.1:19000/datn-private/" + key, timeout=5)
        raise AssertionError("QA bucket must remain private")
    except urllib.error.HTTPError as exc:
        assert exc.code in {403, 404}
    engine.dispose()
    subprocess.run(
        COMPOSE + ["restart", "db", "minio", "api", "web"], cwd=ROOT, check=True
    )
    ready()
    check_scanner()
    with engine.connect() as conn:
        assert (
            conn.scalar(text("SELECT name FROM faculties WHERE id=:id"), {"id": marker})
            == "QA isolated persistence marker"
        )
    obj = storage.get_object("datn-private", key)
    try:
        assert hashlib.sha256(obj.read()).digest() == hashlib.sha256(body).digest()
    finally:
        obj.close()
        obj.release_conn()
finally:
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM faculties WHERE id=:id AND name='QA isolated persistence marker'"
            ),
            {"id": marker},
        )
    storage.remove_object("datn-private", key)
clean_database()
subprocess.run(
    [
        "docker",
        "exec",
        "datn-qa-api-1",
        "python",
        "-c",
        "from app.core.config import get_settings; from app.core.mail import send_action_email; assert get_settings().smtp_host == 'mailpit'; send_action_email('qa@example.invalid','DATN QA SMTP probe','http://127.0.0.1:13000')",
    ],
    check=True,
)
with urllib.request.urlopen(
    "http://127.0.0.1:18025/api/v1/messages", timeout=5
) as response:
    messages = json.load(response)
    assert any(
        message["Subject"] == "DATN QA SMTP probe" for message in messages["messages"]
    )
print(
    "PASS: PG17 canonical schema, HTTP readiness, SPA fallback, same-origin API 401, DB/S3 restart persistence, private bucket, real SMTP→Mailpit; all DB/object markers cleaned"
)
token_marker = "qa_ticket_must_not_be_logged_" + uuid4().hex
try:
    urllib.request.urlopen(
        "http://127.0.0.1:13000/api/v1/files/"
        + str(uuid4())
        + "/content?ticket="
        + token_marker,
        timeout=5,
    )
    raise AssertionError("Invalid download ticket must be rejected")
except urllib.error.HTTPError as exc:
    assert exc.code == 401
for container in ["datn-qa-api-1", "datn-qa-web-1"]:
    logs = subprocess.run(
        ["docker", "logs", container], capture_output=True, check=True
    )
    assert token_marker.encode() not in logs.stdout + logs.stderr
print("PASS download ticket rejected and excluded from API/Nginx logs")
engine.dispose()
