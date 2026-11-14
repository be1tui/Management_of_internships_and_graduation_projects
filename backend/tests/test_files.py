"""Real MinIO/ClamAV integration. Only exact test-owned objects are removed."""

import hashlib
import io
from datetime import timedelta
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import jwt
import pytest
from dotenv import dotenv_values
from pypdf import PdfWriter
from pypdf.actions import JavaScript
from sqlalchemy import text

from app.core.config import get_settings
from app.core.security import now
from app.modules.files import scanner, storage
from tests.test_auth import login

BASE = "/api/v1/files"


def pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def archive(entries):
    output = io.BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as target:
        for name, content in entries.items():
            target.writestr(name, content)
    return output.getvalue()


def docx():
    return archive(
        {
            "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
            "word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
        }
    )


@pytest.fixture
def file_services(db, monkeypatch):
    values = dotenv_values(Path(__file__).resolve().parents[2] / "tests/.runtime/qa.env")
    assert values.get("POSTGRES_USER") == "datn_test", "Requires isolated Docker QA services"
    for key, value in {
        "STORAGE_ENDPOINT": "127.0.0.1:19000",
        "STORAGE_ACCESS_KEY": values["MINIO_ROOT_USER"],
        "STORAGE_SECRET_KEY": values["MINIO_ROOT_PASSWORD"],
        "STORAGE_BUCKET": "datn-file-tests",
        "STORAGE_SECURE": "false",
        "SCANNER_HOST": "127.0.0.1",
        "SCANNER_PORT": "13310",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    client = storage.client()
    bucket = get_settings().storage_bucket
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    assert scanner.command(b"PING") == "PONG"
    keys = set()
    actual_put = storage.put

    def tracked_put(key, content, mime):
        actual_put(key, content, mime)
        keys.add(key)

    # Spy on successful real writes; cleanup survives a failed DB transaction.
    monkeypatch.setattr(storage, "put", tracked_put)
    yield
    # The DB fixture rolls back afterwards; remove just this test's stored objects.
    for key in keys:
        client.remove_object(bucket, key)
    get_settings.cache_clear()


def upload(client, content=None, name="Hồ sơ.pdf", mime="application/pdf", category="CV"):
    return client.post(
        BASE + "/upload",
        files={"file": (name, pdf() if content is None else content, mime)},
        data={"category": category},
    )


def test_real_bytes_scan_private_download_and_owner_acl(client, db, create_user, file_services):
    owner = create_user()
    login(client, owner)
    content = pdf()
    response = upload(client, content)
    assert response.status_code == 201, response.text
    row = response.json()["data"]
    assert row["status"] == "READY" and row["scanned_at"]
    assert row["sha256"] == hashlib.sha256(content).hexdigest()
    assert row["size_bytes"] == len(content) and row["visibility"] == "PRIVATE"
    assert "object_key" not in row
    path = BASE + "/" + row["id"]
    assert client.get(path).json()["data"] == row
    assert client.get(BASE, params={"page_size": 1}).json()["meta"]["total"] == 1
    ticket = client.get(path + "/download").json()["data"]
    downloaded = client.get(ticket["url"])
    assert downloaded.status_code == 200 and downloaded.content == content
    assert downloaded.headers["cache-control"] == "no-store"
    assert downloaded.headers["content-security-policy"] == "sandbox"
    assert "filename*=UTF-8''" in downloaded.headers["content-disposition"]
    assert client.post(path + "/scan").json()["data"]["status"] == "READY"
    key = db.scalar(text("SELECT object_key FROM files WHERE id=:id"), {"id": row["id"]})
    import httpx

    assert httpx.get("http://127.0.0.1:19000/datn-file-tests/" + key).status_code == 403
    for role in ["STUDENT", "ADMIN"]:
        login(client, create_user(role))
        for suffix in ["", "/download"]:
            assert client.get(path + suffix).status_code == 404
        assert client.post(path + "/scan").status_code == 404
        assert client.get(BASE).json()["meta"]["total"] == 0
    login(client, owner)
    ticket = client.get(path + "/download").json()["data"]
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get(ticket["url"]).status_code == 401


def test_scanner_unavailable_fails_closed_then_real_retry(
    client, db, create_user, file_services, monkeypatch
):
    login(client, create_user())
    monkeypatch.setenv("SCANNER_PORT", "9")
    get_settings.cache_clear()
    response = upload(client)
    assert response.status_code == 201
    row = response.json()["data"]
    assert row["status"] == "FAILED" and row["scanned_at"] is None
    path = BASE + "/" + row["id"]
    assert client.get(path + "/download").status_code == 409
    monkeypatch.setenv("SCANNER_PORT", "13310")
    get_settings.cache_clear()
    retry = client.post(path + "/scan")
    assert retry.status_code == 200 and retry.json()["data"]["status"] == "READY", retry.text
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM audit_logs WHERE entity_id=:id AND action='FILE_SCAN_FINISHED'"
            ),
            {"id": row["id"]},
        )
        == 2
    )


def test_real_antivirus_blocks_eicar_zip(client, create_user, file_services):
    login(client, create_user())
    # Standard harmless antivirus test signature, never an executable malware sample.
    signature = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    response = upload(
        client,
        archive({"test.txt": signature}),
        "evidence.zip",
        "application/zip",
        "WEEKLY_EVIDENCE",
    )
    assert response.status_code == 201, response.text
    row = response.json()["data"]
    assert row["status"] == "BLOCKED" and row["scanned_at"], row
    path = BASE + "/" + row["id"]
    assert client.get(path + "/download").status_code == 409
    assert client.post(path + "/scan").status_code == 409


@pytest.mark.parametrize(
    "content,name,mime,category",
    [
        (b"%PDF-1.7\n%%EOF", "header.pdf", "application/pdf", "CV"),
        (b"not pdf", "resume.pdf", "application/pdf", "CV"),
        (pdf(), "resume.pdf", "image/png", "CV"),
        (pdf(), "resume.exe.pdf", "application/pdf", "CV"),
        (pdf(), "../resume.pdf", "application/pdf", "CV"),
        (b"", "resume.pdf", "application/pdf", "CV"),
        (archive({"../outside.txt": "x"}), "weekly.zip", "application/zip", "WEEKLY_EVIDENCE"),
        (archive({"bomb.txt": "x" * 200000}), "weekly.zip", "application/zip", "WEEKLY_EVIDENCE"),
        (
            archive({"x": "wordprocessingml.document.main+xml"}),
            "resume.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "CV",
        ),
    ],
)
def test_invalid_content_never_stored(client, db, create_user, content, name, mime, category):
    login(client, create_user())
    response = upload(client, content, name, mime, category)
    assert response.status_code == 422, response.text
    assert db.scalar(text("SELECT count(*) FROM files")) == 0


def test_docx_and_expired_tampered_tickets(client, create_user, file_services):
    login(client, create_user())
    response = upload(
        client,
        docx(),
        "CV.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert response.status_code == 201 and response.json()["data"]["status"] == "READY", (
        response.text
    )
    path = BASE + "/" + response.json()["data"]["id"]
    url = client.get(path + "/download").json()["data"]["url"]
    token = url.split("ticket=", 1)[1]
    settings = get_settings()
    claims = jwt.decode(
        token,
        settings.jwt_secret.get_secret_value(),
        algorithms=["HS256"],
        audience="datn-file-content",
    )
    claims["exp"] = now() - timedelta(seconds=1)
    expired = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    assert client.get(path + "/content", params={"ticket": expired}).status_code == 401
    assert client.get(path + "/content", params={"ticket": "bad" + token}).status_code == 401
    assert client.get(url).headers["content-disposition"].startswith("attachment;")


def test_storage_missing_and_checksum_mismatch_block_download(
    client, db, create_user, file_services
):
    login(client, create_user())
    for remove in [False, True]:
        row = upload(client).json()["data"]
        path = BASE + "/" + row["id"]
        ticket = client.get(path + "/download").json()["data"]["url"]
        key = db.scalar(text("SELECT object_key FROM files WHERE id=:id"), {"id": row["id"]})
        if remove:
            storage.remove(key)
        else:
            storage.put(key, b"changed", "application/pdf")
        assert client.get(ticket).status_code == 503
        assert client.get(path).json()["data"]["status"] == "FAILED"
        assert client.get(path + "/download").status_code == 409


def test_no_auth_or_json_metadata_upload(client):
    assert upload(client).status_code == 401
    assert client.post(
        BASE + "/upload", json={"name": "fake.pdf", "size_bytes": 1}
    ).status_code in {401, 422}


def test_encrypted_active_pdf_and_cv_limit_rejected(client, db, create_user):
    login(client, create_user())
    for active in [False, True]:
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        if active:
            writer.add_open_action(JavaScript("app.alert('test')"))
        else:
            writer.encrypt("test-only")
        output = io.BytesIO()
        writer.write(output)
        assert upload(client, output.getvalue()).status_code == 422
    assert upload(client, b"x" * (10 * 1024 * 1024 + 1)).status_code == 422
    assert db.scalar(text("SELECT count(*) FROM files")) == 0


def test_storage_unavailable_does_not_create_file_row(
    client, db, create_user, file_services, monkeypatch
):
    login(client, create_user())
    monkeypatch.setenv("STORAGE_ENDPOINT", "127.0.0.1:9")
    get_settings.cache_clear()
    assert upload(client).status_code == 503
    assert db.scalar(text("SELECT count(*) FROM files")) == 0
