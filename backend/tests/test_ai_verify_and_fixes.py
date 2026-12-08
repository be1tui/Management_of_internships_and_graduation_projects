"""Unit tests for AI dev-mode fixes and verified-only corpus indexing."""

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from app.core.permissions import Principal
from app.modules.ai import operations
from app.modules.ai.document import Block, PageCoverage, ParsedDocument, ParserError
from app.modules.ai.normalization import prepare
from app.modules.ai.ocr import merge_ocr_into_document
from app.modules.ai.parser import DEV_EXPIRES_AT, QAParserSettings
from app.modules.ai.worker import Worker
from app.modules.files.validation import MIMES
from app.modules.theses import submission_service


class _FakeResult:
    def __init__(self, row=None):
        self._row = row

    def mappings(self):
        return self

    def one_or_none(self):
        return self._row

    def first(self):
        return self._row


class _FakeDb:
    def __init__(self, *, scalar_values=None, execute_rows=None):
        self._scalar_values = list(scalar_values or [])
        self._execute_rows = list(execute_rows or [])
        self.committed = False

    def scalar(self, *_args, **_kwargs):
        return self._scalar_values.pop(0) if self._scalar_values else None

    def execute(self, *_args, **_kwargs):
        row = self._execute_rows.pop(0) if self._execute_rows else None
        return _FakeResult(row)

    def begin_nested(self):
        return nullcontext()

    def commit(self):
        self.committed = True


def _faculty_principal(*, offering_id=None):
    return Principal(
        user_id=uuid4(),
        session_id=uuid4(),
        authz_version=1,
        roles=[{"role_code": "FACULTY", "faculty_id": None, "offering_id": offering_id}],
    )


def test_dev_expires_at_is_deterministic_and_auto_index_defaults_true(monkeypatch):
    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")
    monkeypatch.delenv("AI_PARSER_QA_EXPIRES_AT", raising=False)
    monkeypatch.delenv("AI_AUTO_INDEX_ON_VERIFY", raising=False)

    settings_a = QAParserSettings()
    settings_b = QAParserSettings()

    assert settings_a.ai_auto_index_on_verify is True
    assert settings_a.effective_expires_at == DEV_EXPIRES_AT
    assert settings_a.effective_expires_at == settings_b.effective_expires_at


def test_recheck_uses_effective_expires_at_in_dev_mode(monkeypatch):
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "true")
    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")
    monkeypatch.delenv("AI_PARSER_QA_EXPIRES_AT", raising=False)

    faculty_id = uuid4()
    offering_id = uuid4()
    version_id = uuid4()
    target_id = uuid4()
    job_id = uuid4()
    existing_expiry = datetime(2035, 1, 1, tzinfo=UTC)

    grants = []

    class FakeCorpus:
        def __init__(self, *_args, **_kwargs):
            pass

        def _lock(self, _faculty):
            pass

        def submission_target(self, _version_id, grant):
            grants.append(grant)
            return target_id

    class FakeJobs:
        def __init__(self, _db):
            pass

        def enqueue_check(self, _principal, _target, _key):
            return job_id

    monkeypatch.setattr(operations, "enabled", lambda _db: QAParserSettings())
    monkeypatch.setattr(operations, "version_scope", lambda _db, _vid: {"faculty_id": faculty_id, "offering_id": offering_id})
    monkeypatch.setattr(operations, "role_for", lambda *_args, **_kwargs: "FACULTY")
    monkeypatch.setattr(operations, "lock_actor", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(operations, "Corpus", FakeCorpus)
    monkeypatch.setattr(operations, "Jobs", FakeJobs)
    monkeypatch.setattr(operations, "audit", lambda *_args, **_kwargs: None)

    db = _FakeDb(scalar_values=[existing_expiry])
    result = operations.recheck(db, _faculty_principal(), [version_id], "Kiểm tra lại", "key-1")

    assert result == {"items": [{"version_id": version_id, "job_id": job_id}]}
    assert len(grants) == 1
    assert isinstance(grants[0].expires_at, datetime)
    assert grants[0].expires_at == existing_expiry

    # Without an existing target row, falls back to DEV_EXPIRES_AT instead of None.
    grants.clear()
    db_no_target = _FakeDb(scalar_values=[None])
    operations.recheck(db_no_target, _faculty_principal(), [version_id], "Kiểm tra lại", "key-2")
    assert grants[0].expires_at == DEV_EXPIRES_AT


def test_verify_enforces_ai_review_gate_in_dev_mode_and_indexes_only_verified(monkeypatch):
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "true")
    monkeypatch.setenv("AI_REQUIRE_REVIEW_BEFORE_VERIFY", "true")
    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")
    monkeypatch.setenv("AI_PARSER_QA_CHECKSUMS", "[]")

    submission_id = uuid4()
    assignment_id = uuid4()
    offering_id = uuid4()
    version_id = uuid4()
    report_id = uuid4()

    monkeypatch.setattr(submission_service, "lock_actor", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(submission_service, "require_qa", lambda _db: None)
    monkeypatch.setattr(submission_service, "faculty_scope", lambda _alias: "true")
    monkeypatch.setattr(
        submission_service,
        "get_thesis_submission",
        lambda _db, _principal, aid: {"assignment_id": str(aid), "status": "VERIFIED"},
    )

    gate_calls = []
    index_calls = []

    def fake_require_verify(_db, _principal, current_version, payload):
        gate_calls.append((current_version, payload.decision))
        return report_id

    def fake_maybe_index(_db, _principal, ver_id):
        index_calls.append(ver_id)
        return {"state": "QUEUED", "scope": "CORPUS_HISTORICAL"}

    monkeypatch.setattr(submission_service, "require_verify", fake_require_verify)
    monkeypatch.setattr(submission_service, "maybe_index_verified_submission", fake_maybe_index)

    sub_row = {
        "id": submission_id,
        "assignment_id": assignment_id,
        "offering_id": offering_id,
        "student_id": uuid4(),
        "status": "SUBMITTED",
        "current_version_id": version_id,
    }
    db_verify = _FakeDb(
        execute_rows=[sub_row, None, None],
        scalar_values=[True, "a" * 64],
    )
    verified = submission_service.verify_thesis_submission(
        db_verify,
        _faculty_principal(),
        submission_id,
        SimpleNamespace(decision="VERIFIED", reason="Đạt yêu cầu"),
    )
    assert gate_calls == [(version_id, "VERIFIED")]
    assert index_calls == [version_id]
    assert verified["corpus_index"] == {"state": "QUEUED", "scope": "CORPUS_HISTORICAL"}
    assert db_verify.committed is True

    # CHANGES_REQUESTED must neither trigger require_verify nor add to corpus.
    gate_calls.clear()
    index_calls.clear()
    db_changes = _FakeDb(execute_rows=[sub_row, None, None], scalar_values=[True])
    changed = submission_service.verify_thesis_submission(
        db_changes,
        _faculty_principal(),
        submission_id,
        SimpleNamespace(decision="CHANGES_REQUESTED", reason="Cần chỉnh sửa"),
    )
    assert gate_calls == []
    assert index_calls == []
    assert "corpus_index" not in changed
    assert db_changes.committed is True


def test_maybe_index_verified_submission_flags_and_eligibility(monkeypatch):
    version_id = uuid4()
    principal = _faculty_principal()

    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "false")
    assert operations.maybe_index_verified_submission(_FakeDb(), principal, version_id) is None

    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "true")
    monkeypatch.setenv("AI_AUTO_INDEX_ON_VERIFY", "false")
    assert operations.maybe_index_verified_submission(_FakeDb(), principal, version_id) is None

    monkeypatch.setenv("AI_AUTO_INDEX_ON_VERIFY", "true")
    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")
    monkeypatch.setattr(operations, "enabled", lambda _db: QAParserSettings())

    # Draft / unverified submission must be skipped.
    unverified_row = {
        "version_id": version_id,
        "submission_status": "SUBMITTED",
        "current_version_id": version_id,
        "faculty_id": uuid4(),
        "offering_id": uuid4(),
        "checksum": "b" * 64,
        "file_status": "READY",
        "scanned_at": datetime.now(UTC),
        "mime_type": MIMES[".docx"],
        "size_bytes": 1024,
    }
    assert operations.maybe_index_verified_submission(
        _FakeDb(execute_rows=[unverified_row]), principal, version_id
    ) == {"state": "SKIPPED"}

    # Stale (non-current) version must be skipped even if submission is VERIFIED.
    stale_row = {**unverified_row, "submission_status": "VERIFIED", "current_version_id": uuid4()}
    assert operations.maybe_index_verified_submission(
        _FakeDb(execute_rows=[stale_row]), principal, version_id
    ) == {"state": "SKIPPED"}


def test_maybe_index_verified_submission_scopes_and_idempotency(monkeypatch):
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "true")
    monkeypatch.setenv("AI_AUTO_INDEX_ON_VERIFY", "true")
    monkeypatch.setenv("AI_ALLOW_ALL_DEV_FILES", "true")
    monkeypatch.delenv("AI_PARSER_QA_EXPIRES_AT", raising=False)
    monkeypatch.setattr(operations, "enabled", lambda _db: QAParserSettings())

    faculty_id = uuid4()
    offering_id = uuid4()
    version_id = uuid4()
    doc_id = uuid4()
    job_id = uuid4()

    valid_row = {
        "version_id": version_id,
        "submission_status": "VERIFIED",
        "current_version_id": version_id,
        "faculty_id": faculty_id,
        "offering_id": offering_id,
        "checksum": "c" * 64,
        "file_status": "READY",
        "scanned_at": datetime.now(UTC),
        "mime_type": MIMES[".pdf"],
        "size_bytes": 2048,
    }

    recorded = []

    class FakeCorpus:
        def __init__(self, *_args, **_kwargs):
            pass

        def add_submission(self, ver_id, grant, *, historical=False):
            recorded.append((ver_id, grant, historical))
            return doc_id

    class FakeJobs:
        def __init__(self, _db):
            pass

        def enqueue_index(self, _principal, _doc_id, key):
            recorded.append(("enqueue", _doc_id, key))
            return job_id

    monkeypatch.setattr(operations, "Corpus", FakeCorpus)
    monkeypatch.setattr(operations, "Jobs", FakeJobs)

    # Faculty-wide role -> CORPUS_HISTORICAL.
    res_hist = operations.maybe_index_verified_submission(
        _FakeDb(execute_rows=[valid_row], scalar_values=[None]),
        _faculty_principal(offering_id=None),
        version_id,
    )
    assert res_hist == {
        "state": "QUEUED",
        "document_id": doc_id,
        "index_job_id": job_id,
        "scope": "CORPUS_HISTORICAL",
    }
    assert recorded[0][0] == version_id
    assert recorded[0][1].evidence_ref == "VERIFIED_SUBMISSION"
    assert recorded[0][1].expires_at == DEV_EXPIRES_AT
    assert recorded[0][2] is True
    assert recorded[1] == ("enqueue", doc_id, f"verified:{version_id}")

    # Offering-scoped Faculty role -> ACTIVE_WITHIN_OFFERING.
    recorded.clear()
    res_active = operations.maybe_index_verified_submission(
        _FakeDb(execute_rows=[valid_row], scalar_values=[datetime.now(UTC) + timedelta(days=30)]),
        _faculty_principal(offering_id=offering_id),
        version_id,
    )
    assert res_active["scope"] == "ACTIVE_WITHIN_OFFERING"
    assert recorded[0][2] is False

    # Already indexed -> ALREADY_INDEXED instead of raising.
    class DuplicateCorpus:
        def __init__(self, *_args, **_kwargs):
            pass

        def add_submission(self, *_args, **_kwargs):
            raise ParserError("SOURCE_EXISTS")

    monkeypatch.setattr(operations, "Corpus", DuplicateCorpus)
    assert operations.maybe_index_verified_submission(
        _FakeDb(execute_rows=[valid_row], scalar_values=[None]),
        _faculty_principal(),
        version_id,
    ) == {"state": "ALREADY_INDEXED"}


def test_merge_ocr_on_mixed_page_deduplicates_existing_text():
    doc = prepare(
        ParsedDocument(
            parser_revision="pypdf-7.1.0-v1",
            status="PARTIAL",
            pages=[PageCoverage(page=1, state="mixed")],
            blocks=[Block(id="p1/b0", text="Trang 1", page=1)],
            warnings=["PAGE_MIXED:1"],
        )
    )
    merged = merge_ocr_into_document(
        doc,
        {
            1: [
                {"text": "Trang 1", "confidence": 0.99},
                {"text": "Nội dung ảnh chụp chèn thêm trong trang mixed", "confidence": 0.93},
            ]
        },
    )
    texts = [b.text for b in merged.blocks]
    assert texts.count("Trang 1") == 1
    assert "Nội dung ảnh chụp chèn thêm trong trang mixed" in texts
    assert merged.pages[0].state == "mixed"
    assert "OCR_APPLIED:1" in merged.warnings
    assert merged.coverage["ocr_avg_confidence_pct"] == 93


def test_worker_cleanup_revoked_deletes_chunks_and_queue_rows():
    doc_id = uuid4()
    statements = []

    class _CleanupScalars:
        def all(self):
            return [doc_id]

    class _CleanupResult:
        def __init__(self, rowcount=0):
            self.rowcount = rowcount

    class _CleanupDb:
        def scalars(self, stmt, params=None):
            statements.append((str(stmt), params))
            return _CleanupScalars()

        def execute(self, stmt, params=None):
            statements.append((str(stmt), params))
            return _CleanupResult(rowcount=12 if "document_chunks" in str(stmt) else 1)

    class _SessionFactory:
        def begin(self):
            return nullcontext(_CleanupDb())

    worker = Worker(_SessionFactory(), parser=None)
    cleaned = worker.cleanup_revoked()
    assert cleaned == 1
    assert any("DELETE FROM ai.document_chunks" in sql for sql, _ in statements)
    assert any("DELETE FROM ai.cleanup_pending" in sql for sql, _ in statements)
