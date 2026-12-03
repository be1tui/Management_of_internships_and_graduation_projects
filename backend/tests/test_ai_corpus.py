"""Phase 3 integration with the isolated PostgreSQL/MinIO/ClamAV QA stack."""

import hashlib
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from docx import Document
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.core.permissions import require_principal
from app.db.revision import migration_heads
from app.db.schema_verification import verify_schema
from app.modules.ai.corpus import Corpus, Grant, require_qa
from app.modules.ai.document import ParserError
from app.modules.ai.extraction import extract
from app.modules.ai.lexical import Indexed
from app.modules.ai.postgres_lexical import check_batch, load_candidates
from scripts.backfill_ai_corpus import main, plan
from tests.conftest import migration_config
from tests.test_ai_parser import DOCX, allow, saved
from tests.test_auth import login
from tests.test_files import upload
from tests.test_thesis_proposals import BASE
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

pytestmark = pytest.mark.integration


@pytest.fixture
def submitted(client, db, assigned_setup, monkeypatch):  # noqa: F811
    monkeypatch.setenv("AI_AUTO_CHECK_ON_SUBMIT", "false")
    monkeypatch.setenv("AI_AUTO_INDEX_ON_VERIFY", "false")
    require_qa(db)
    docx = Document()
    docx.add_paragraph("Tài liệu tự tạo để kiểm phiên bản và kho.")
    data = saved(docx)
    allow(monkeypatch, data)
    digest = hashlib.sha256(data).hexdigest()
    aid = assigned_setup["assignment_id"]
    login(client, assigned_setup["student"])
    report = upload(client, content=data, name="fixture.docx", mime=DOCX, category="REPORT").json()[
        "data"
    ]
    result = client.post(
        f"{BASE}/assignments/{aid}/submissions", json={"report_file_id": report["id"]}
    )
    assert result.status_code == 201
    submission = result.json()["data"]
    token = login(client, assigned_setup["faculty"])
    principal = require_principal(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db
    )
    seed = upload(client, content=data, name="seed.docx", mime=DOCX, category="REPORT").json()[
        "data"
    ]
    faculty, offering = db.execute(
        text("""
        SELECT o.faculty_id,o.id FROM public.course_offerings o
        JOIN public.thesis_assignments a ON a.offering_id=o.id WHERE a.id=:id
    """),
        {"id": aid},
    ).one()
    return (
        Corpus(db, principal, uuid4()),
        UUID(submission["current_version_id"]),
        UUID(seed["id"]),
        faculty,
        offering,
        digest,
        UUID(submission["id"]),
        extract(data, DOCX),
    )


def test_stage_publish_snapshot_and_revoke(db, submitted):
    repo, version, seed_file, faculty, offering, checksum, _, parsed = submitted
    grant = Grant("QA_FIXTURE_PHASE3", datetime.now(UTC) + timedelta(minutes=10))
    target = repo.submission_target(version, grant)
    own_source = repo.add_submission(version, grant)
    seed = repo.add_seed(faculty, offering, seed_file, grant)
    first = repo.snapshot(target, "4" * 64, grant.expires_at)
    assert repo.member_ids(target, first) == ()
    assert (
        db.scalar(text("SELECT pending_count FROM ai.corpus_snapshots WHERE id=:id"), {"id": first})
        == 1
    )
    repo.publish(own_source, repo.stage(own_source, checksum, parsed), checksum)
    stage = repo.stage(seed, checksum, parsed)
    before = repo.snapshot(target, "4" * 64, grant.expires_at)
    assert repo.member_ids(target, before) == ()
    repo.publish(seed, stage, checksum)
    repo.publish(seed, stage, checksum)
    with pytest.raises(ParserError, match="SNAPSHOT_STALE"):
        repo.member_ids(target, before)
    after = repo.snapshot(target, "4" * 64, grant.expires_at)
    assert repo.member_ids(target, after) == (seed,)
    indexed = Indexed(parsed)
    batch = load_candidates(repo, target, after, indexed)
    result = check_batch(batch)
    assert result.score.lexical_percent == 100
    assert result.retrieved_sources == {seed}
    assert [(match.kind, match.target_span) for match in result.matches] == [
        ("EXACT", (0, parsed.eligible_tokens))
    ]
    stage_2 = repo.stage(seed, checksum, parsed)
    during = repo.snapshot(target, "4" * 64, grant.expires_at)
    assert repo.member_ids(target, during) == (seed,)
    assert (
        db.scalar(
            text("SELECT index_revision FROM ai.snapshot_members WHERE snapshot_id=:id"),
            {"id": during},
        )
        == stage
    )
    repo.publish(seed, stage_2, checksum)
    with pytest.raises(ParserError, match="SNAPSHOT_STALE"):
        repo.member_ids(target, during)
    last = repo.snapshot(target, "4" * 64, grant.expires_at)
    repo.revoke(seed)
    repo.revoke(seed)
    with pytest.raises(ParserError, match="SNAPSHOT_STALE"):
        repo.member_ids(target, last)
    with pytest.raises(ParserError, match="SNAPSHOT_STALE"):
        load_candidates(repo, target, last, indexed)
    fresh = repo.snapshot(target, "4" * 64, grant.expires_at)
    assert repo.member_ids(target, fresh) == ()
    assert (
        db.scalar(
            text("""
        SELECT count(*) FROM ai.audit_events WHERE object_id=:id AND action='SOURCE_REVOKED'
    """),
            {"id": seed},
        )
        == 1
    )
    assert (
        db.scalar(text("SELECT status FROM public.files WHERE id=:id"), {"id": seed_file})
        == "READY"
    )


def test_rollback_constraints_and_dry_run(client, db, submitted, monkeypatch):
    repo, version, seed_file, faculty, offering, _, submission, _ = submitted
    grant = Grant("QA_FIXTURE_PHASE3", datetime.now(UTC) + timedelta(minutes=10))
    with db.begin_nested() as nested:
        repo.add_seed(faculty, offering, seed_file, grant)
        nested.rollback()
    assert db.scalar(text("SELECT count(*) FROM ai.documents")) == 0
    assert db.scalar(text("SELECT count(*) FROM ai.audit_events")) == 0
    target = repo.submission_target(version, grant)
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text("UPDATE ai.targets SET checksum=:sha WHERE id=:id"),
            {"id": target, "sha": "5" * 64},
        )
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text("""
            INSERT INTO ai.targets(target_type,assignment_id,file_id,owner_id,faculty_id,offering_id,
                                   checksum,processing_basis,policy_revision,expires_at)
            SELECT 'DRAFT',assignment_id,:file,owner_id,faculty_id,offering_id,checksum,
                   processing_basis,policy_revision,expires_at FROM ai.targets WHERE id=:target
        """),
            {"file": seed_file, "target": target},
        )
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text("""
            INSERT INTO ai.precheck_quota(assignment_id,owner_id,reserved,charged)
            SELECT assignment_id,owner_id,2,1 FROM ai.targets WHERE id=:target
        """),
            {"target": target},
        )
    assert (
        client.patch(
            f"{BASE}/submissions/{submission}/verify",
            json={"decision": "VERIFIED", "reason": "Xác nhận fixture QA"},
        ).status_code
        == 200
    )
    assert plan(db, offering, 51, "backfill")["count"] == 1
    assert db.scalar(text("SELECT count(*) FROM ai.documents")) == 0
    assert main(["--offering-id", str(offering), "--dry-run"]) == 0
    monkeypatch.setenv(
        "TEST_DATABASE_URL", "postgresql+psycopg://datn_test@127.0.0.1:5432/datn_tests"
    )
    with pytest.raises(SystemExit, match="2"):
        main(["--offering-id", str(offering)])


def test_catalog_concurrent_upgrade_and_indexes(engine):
    # Alembic proxies are process globals. Deployment uses separate processes.
    def migrate(_):
        return subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            capture_output=True,
            timeout=30,
            check=True,
        ).returncode

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(migrate, range(2))) == [0, 0]
    with engine.connect() as conn:
        baseline = verify_schema(conn)
        assert len(baseline["tables"]) == 57 and len(baseline["indexes"]) == 250
        assert conn.scalar(text("SELECT version_num FROM public.alembic_version")) in migration_heads()
        assert conn.scalar(text("SELECT to_regclass('ai.chunk_fingerprint_lookup')")) is not None
        assert not conn.scalar(
            text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector')")
        )
        plan_lines = conn.scalars(
            text("""
            EXPLAIN (ANALYZE, BUFFERS) SELECT id FROM ai.documents
            WHERE active AND scope_id='8d5208f9-af7a-4e35-bc01-dd597e85510b' AND expires_at>now()
        """)
        ).all()
        assert any("Execution Time" in line for line in plan_lines)


def test_readiness_rejects_previous_revision(client, db, monkeypatch):
    monkeypatch.setattr("app.modules.health.router.check_storage", lambda: True)
    assert client.get("/health/ready").status_code == 200
    db.execute(text("UPDATE public.alembic_version SET version_num='0001_baseline'"))
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["error"]["details"]["schema"] is False


def test_upgrade_from_empty_schema_and_reject_destructive_downgrade(engine):
    scratch = create_engine(engine.url.set(database="datn_adopt"), hide_parameters=True)
    try:
        with scratch.connect() as conn, conn.begin() as transaction:
            assert conn.scalar(text("SELECT to_regclass('public.users')")) is None
            assert conn.scalar(text("SELECT to_regnamespace('ai')")) is None
            command.upgrade(migration_config(conn), "head")
            assert len(verify_schema(conn)["tables"]) == 57
            assert conn.scalar(text("SELECT to_regclass('ai.targets')")) is not None
            with pytest.raises(RuntimeError, match="Tắt API AI và giữ dữ liệu"):
                command.downgrade(migration_config(conn), "0001_baseline")
            transaction.rollback()
    finally:
        scratch.dispose()


def test_supersede_and_expire(client, db, assigned_setup, submitted):  # noqa: F811
    repo, version, seed_file, faculty, offering, checksum, _, parsed = submitted
    grant = Grant("QA_FIXTURE_PHASE3", datetime.now(UTC) + timedelta(minutes=10))
    old = repo.add_submission(version, grant)
    repo.publish(old, repo.stage(old, checksum, parsed), checksum)
    file_id = db.scalar(
        text("SELECT report_file_id FROM public.thesis_submission_versions WHERE id=:id"),
        {"id": version},
    )
    login(client, assigned_setup["student"])
    response = client.post(
        f"{BASE}/assignments/{assigned_setup['assignment_id']}/submissions",
        json={"report_file_id": str(file_id)},
    )
    assert response.status_code == 201
    new_version = UUID(response.json()["data"]["current_version_id"])
    current = repo.add_submission(new_version, grant)
    staged = repo.stage(current, checksum, parsed)
    assert db.scalar(text("SELECT id FROM ai.documents WHERE active")) == old
    repo.publish(current, staged, checksum)
    assert db.scalar(text("SELECT id FROM ai.documents WHERE active")) == current

    expiry = datetime.now(UTC) + timedelta(seconds=1)
    seed = repo.add_seed(faculty, offering, seed_file, Grant("QA_EXPIRY", expiry))
    repo.publish(seed, repo.stage(seed, checksum, parsed), checksum)
    target = repo.submission_target(version, grant)
    snapshot = repo.snapshot(target, "4" * 64, grant.expires_at)
    assert repo.member_ids(target, snapshot) == (seed,)
    db.execute(text("SELECT pg_sleep(1)"))
    with pytest.raises(ParserError, match="SNAPSHOT_STALE"):
        repo.member_ids(target, snapshot)
    assert plan(db, offering, 51, "expire")["count"] == 1
    repo.revoke(seed, expired=True)
    assert plan(db, offering, 51, "expire")["count"] == 0
    assert (
        db.scalar(text("SELECT status FROM public.files WHERE id=:id"), {"id": seed_file})
        == "READY"
    )
