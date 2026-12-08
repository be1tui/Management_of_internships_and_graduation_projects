"""Opt-in tests against a real offline container, PostgreSQL, MinIO and ClamAV."""

import hashlib
import os
import subprocess
from uuid import UUID, uuid4

import pytest
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import sessionmaker

from app.core.permissions import require_principal
from app.modules.ai.document import ParserError
from app.modules.ai.parser import FileTarget, IsolatedParser, parse_student_report
from tests.test_ai_parser import DOCX, PDF, allow, pdf_document, word_document
from tests.test_auth import login
from tests.test_files import upload
from tests.test_thesis_submissions_review import (  # noqa: F401
    assigned_setup,
    assigned_setup_fixture,
    file_services,
    file_services_fixture,
    school,
    school_fixture,
    thesis_setup,
    thesis_setup_fixture,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("DATN_AI_PARSER_QA") != "1",
    reason="Requires built datn-ai-parser:phase2 and isolated QA",
)


def test_student_scanned_file_to_real_parser(client, db, assigned_setup, monkeypatch):  # noqa: F811
    data = word_document()
    allow(monkeypatch, data)
    student = assigned_setup["student"]
    token = login(client, student)
    actor = require_principal(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)
    response = upload(client, content=data, name="qa.docx", mime=DOCX, category="REPORT")
    assert response.status_code == 201
    row = response.json()["data"]
    assert row["status"] == "READY" and row["scanned_at"]
    target = FileTarget(
        file_id=row["id"], owner_id=actor.user_id, checksum=hashlib.sha256(data).hexdigest()
    )
    sessions = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")
    result = parse_student_report(sessions, actor, UUID(assigned_setup["assignment_id"]), target)
    assert result.tokens[0].normalized == "đồ" and result.eligible_tokens > 0
    with pytest.raises(ParserError, match="FILE_FORBIDDEN"):
        parse_student_report(sessions, actor, uuid4(), target)


def test_real_container_pdf_error_timeout_cleanup(monkeypatch):
    data = pdf_document()
    allow(monkeypatch, data)
    parser = IsolatedParser()
    assert parser.parse(data, PDF).coverage["blank_pages"] == 1
    with pytest.raises(ParserError, match="FILE_CONTENT"):
        parser.parse(data, DOCX)
    monkeypatch.setattr(parser, "timeout", 0.001)
    with pytest.raises(ParserError, match="PARSER_TIMEOUT"):
        parser.parse(data, PDF)
    remaining = subprocess.check_output(
        ["docker", "ps", "-aq", "--filter", "name=^/datn-phase2-qa-parser$"]
    )
    assert not remaining.strip()
