"""QA tests for real queue transactions and the worker's MinIO/ClamAV/parser path."""

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.permissions import require_principal
from app.modules.ai.corpus import Grant
from app.modules.ai.document import ParserError
from app.modules.ai.jobs import Jobs, LeaseLost
from app.modules.ai.lexical import Indexed
from app.modules.ai.parser import IsolatedParser
from app.modules.ai.postgres_lexical import check_batch
from app.modules.ai.worker import Worker
from tests.test_ai_corpus import submitted  # noqa: F401
from tests.test_auth import login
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


def grant():
    return Grant("PHASE5_FIXTURE", datetime.now(UTC) + timedelta(minutes=10))


def status(db, job):
    return db.execute(
        text("SELECT status,attempts,error_code FROM ai.jobs WHERE id=:id"), {"id": job}
    ).one()


@pytest.mark.skipif(os.getenv("DATN_AI_PARSER_QA") != "1", reason="requires real parser image")
def test_worker_scans_indexes_checks_and_settles(db, client, submitted, assigned_setup):  # noqa: F811
    repo, version, seed_file, faculty, offering, checksum, _, _ = submitted
    worker = Worker(
        sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint"),
        IsolatedParser(),
    )
    queue = Jobs(db)
    actor = student_actor(client, db, assigned_setup)
    aid = UUID(assigned_setup["assignment_id"])
    file_id = db.scalar(
        text("SELECT report_file_id FROM public.thesis_submission_versions WHERE id=:id"),
        {"id": version},
    )
    set_deadline(db, offering)
    empty = queue.enqueue_precheck(actor, aid, file_id, "empty-corpus")
    assert worker.run_once()
    assert status(db, empty) == ("PARTIAL", 1, None)
    assert db.execute(
        text("""
        SELECT matched_tokens,lexical_percent FROM ai.similarity_reports WHERE job_id=:id
    """),
        {"id": empty},
    ).one() == (0, None)
    assert db.execute(text("SELECT reserved,charged FROM ai.precheck_quota")).one() == (0, 0)

    seed = repo.add_seed(faculty, offering, seed_file, grant())
    seed_job = queue.enqueue_index(repo.principal, seed, "seed")
    assert worker.run_once()
    assert status(db, seed_job) == ("SUCCEEDED", 1, None)

    source_grant = grant()
    own = repo.add_submission(version, source_grant)
    target = repo.submission_target(version, source_grant)
    index_job = queue.enqueue_index(repo.principal, own, "own-index")
    check = queue.enqueue_check(
        repo.principal, target, "official", trigger="AUTO", dependency=index_job
    )
    assert (
        queue.enqueue_check(
            repo.principal, target, "official", trigger="AUTO", dependency=index_job
        )
        == check
    )
    assert worker.run_once()
    assert status(db, index_job) == ("SUCCEEDED", 1, None)
    assert worker.run_once()
    assert status(db, check) == ("SUCCEEDED", 1, None)
    assert (
        db.scalar(
            text("""
        SELECT lexical_percent FROM ai.similarity_reports WHERE job_id=:id
    """),
            {"id": check},
        )
        == 100
    )
    assert db.scalar(text("SELECT count(*) FROM ai.similarity_matches")) == 1
    assert not worker.run_once()

    draft = queue.enqueue_precheck(actor, aid, file_id, "draft")
    assert queue.enqueue_precheck(actor, aid, file_id, "draft") == draft
    assert worker.run_once()
    assert status(db, draft) == ("SUCCEEDED", 1, None)
    assert db.execute(text("SELECT reserved,charged FROM ai.precheck_quota")).one() == (0, 1)
    assert (
        db.scalar(
            text("""
        SELECT count(*) FROM ai.documents d JOIN ai.targets t ON t.id=d.target_id
        WHERE t.target_type='DRAFT'
    """)
        )
        == 0
    )


def student_actor(client, db, setup):
    token = login(client, setup["student"])
    return require_principal(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)


def set_deadline(db, offering):
    db.execute(
        text("""
        UPDATE public.course_offerings SET thesis_submission_deadline=now()+interval '10 minutes'
        WHERE id=:id
    """),
        {"id": offering},
    )


def test_lease_timeout_fencing_and_dependency_failure(db, submitted):  # noqa: F811
    repo, version, _, _, _, _, _, _ = submitted
    queue = Jobs(db)
    source_grant = grant()
    source = repo.add_submission(version, source_grant)
    target = repo.submission_target(version, source_grant)
    index = queue.enqueue_index(repo.principal, source, "index")
    check = queue.enqueue_check(repo.principal, target, "check", dependency=index)
    first = queue.claim(uuid4())
    assert first["id"] == index
    assert queue.heartbeat(first, "PARSING")
    assert queue.claim(uuid4()) is None
    db.execute(
        text("""
        UPDATE ai.jobs SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=:id
    """),
        {"id": index},
    )
    assert queue.reap() == 1
    assert status(db, index) == ("QUEUED", 1, "LEASE_EXPIRED")
    assert not queue.heartbeat(first, "FINALIZING")
    with pytest.raises(LeaseLost):
        queue.finish(first, "SUCCEEDED")
    assert queue.claim(uuid4()) is None
    db.execute(text("UPDATE ai.jobs SET next_run_at=clock_timestamp() WHERE id=:id"), {"id": index})
    second = queue.claim(uuid4())
    assert second["lease_token"] != first["lease_token"]
    with pytest.raises(LeaseLost):
        queue.fail(first, "FILE_CONTENT")
    queue.fail(second, "FILE_CONTENT")
    assert queue.reap() == 1
    assert status(db, check) == ("FAILED", 0, "DEPENDENCY_FAILED")


def test_quota_replay_cancel_and_atomic_refund(db, client, submitted, assigned_setup):  # noqa: F811
    _, version, _, _, offering, _, _, _ = submitted
    actor = student_actor(client, db, assigned_setup)
    aid = UUID(assigned_setup["assignment_id"])
    file_id = db.scalar(
        text("SELECT report_file_id FROM public.thesis_submission_versions WHERE id=:id"),
        {"id": version},
    )
    set_deadline(db, offering)
    queue = Jobs(db)
    first = queue.enqueue_precheck(actor, aid, file_id, "one")
    second = queue.enqueue_precheck(actor, aid, file_id, "two")
    with pytest.raises(ParserError, match="QUOTA_EXHAUSTED"):
        queue.enqueue_precheck(actor, aid, file_id, "three")
    assert queue.enqueue_precheck(actor, aid, file_id, "one") == first
    current = queue.claim(uuid4())
    job_id = current["id"]
    with db.begin_nested() as savepoint:
        queue.fail(current, "FILE_CONTENT")
        assert db.execute(text("SELECT reserved,charged FROM ai.precheck_quota")).one() == (1, 0)
        savepoint.rollback()
    assert status(db, job_id)[0] == "RUNNING"
    assert db.execute(text("SELECT reserved,charged FROM ai.precheck_quota")).one() == (2, 0)
    assert queue.cancel(actor, first)
    assert not queue.cancel(actor, first)
    assert queue.cancel(actor, second)
    assert db.execute(text("SELECT reserved,charged FROM ai.precheck_quota")).one() == (0, 0)
    assert db.scalar(text("SELECT count(*) FROM ai.precheck_ledger WHERE state='RELEASED'")) == 2


def test_skip_locked_and_restart_with_committed_jobs(engine, monkeypatch):
    """The first connection keeps its claim lock while a peer claims the next job."""
    from sqlalchemy import create_engine

    from alembic import command
    from tests.conftest import migration_config

    name = "datn_ai_worker_test_" + uuid4().hex[:10]
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as admin:
        admin.exec_driver_sql(f"CREATE DATABASE {name} TEMPLATE template0")
    monkeypatch.setenv("DATN_AI_WORKER_SCRATCH_DB", name)
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "true")
    scratch = create_engine(engine.url.set(database=name), hide_parameters=True)
    sessions = sessionmaker(scratch)
    try:
        with scratch.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            connection.execute(
                text("""
                WITH u AS (
                    INSERT INTO public.users(email,username) VALUES
                    ('worker-fixture@example.invalid','worker-fixture') RETURNING id
                ), sess AS (
                    INSERT INTO public.auth_sessions(user_id,refresh_token_hash,expires_at)
                    SELECT id,repeat('1',64),now()+interval '1 hour' FROM u RETURNING id
                ), f AS (
                    INSERT INTO public.faculties(code,name) VALUES ('WORKER_QA','Khoa fixture') RETURNING id
                ), scope AS (
                    INSERT INTO ai.corpus_revisions(scope,faculty_id)
                    SELECT 'CORPUS_HISTORICAL',id FROM f RETURNING id
                ), files AS (
                    INSERT INTO public.files(owner_id,object_key,sha256,mime_type,size_bytes,status,scanned_at)
                    SELECT id,'queue-fixture-'||n,repeat('2',64),'application/pdf',1,'READY',now()
                    FROM u CROSS JOIN generate_series(1,2) AS n RETURNING id
                ), docs AS (
                    INSERT INTO ai.documents(source_type,scope_id,seed_file_id,checksum,processing_basis,
                        policy_revision,evidence_ref,confidentiality,expires_at)
                    SELECT 'CORPUS_SEED',scope.id,files.id,repeat('2',64),'QA_FIXTURE',
                           'synthetic-qa-v1','QUEUE_FIXTURE','INTERNAL',now()+interval '1 hour'
                    FROM files CROSS JOIN scope RETURNING id
                ), revs AS (
                    INSERT INTO ai.document_index_revisions(document_id,index_revision)
                    SELECT id,1 FROM docs RETURNING document_id,index_revision
                )
                INSERT INTO ai.jobs(job_type,document_id,index_revision,trigger_kind,checksum,
                    config_hash,profile,requested_by,request_session_id,request_authz_version)
                SELECT 'INDEX_DOCUMENT',r.document_id,r.index_revision,'INDEX',repeat('2',64),
                       repeat('3',64),'LEXICAL_QA',u.id,sess.id,1
                FROM revs r CROSS JOIN u CROSS JOIN sess
            """)
            )
        with sessions.begin() as connection_one:
            first = Jobs(connection_one).claim(uuid4())
            with sessions.begin() as connection_two:
                connection_two.execute(text("SET LOCAL lock_timeout='1s'"))
                second = Jobs(connection_two).claim(uuid4())
                assert first["id"] != second["id"]
        with sessions.begin() as recovery:
            recovery.execute(
                text("""
                UPDATE ai.jobs SET lease_expires_at=clock_timestamp()-interval '1 ms' WHERE id=:id
            """),
                {"id": first["id"]},
            )
            assert Jobs(recovery).reap() == 1
            recovery.execute(
                text("""
                UPDATE ai.jobs SET next_run_at=clock_timestamp() WHERE id=:id
            """),
                {"id": first["id"]},
            )
        with sessions.begin() as restarted:
            claim = Jobs(restarted).claim(uuid4())
            assert claim["id"] == first["id"] and claim["lease_token"] != first["lease_token"]
            with pytest.raises(LeaseLost):
                Jobs(restarted).fence(first)
            Jobs(restarted).fail(claim, "FILE_CONTENT")
            Jobs(restarted).fail(second, "FILE_CONTENT")
    finally:
        scratch.dispose()


def test_report_rolls_back_and_revoke_blocks_old_snapshot(db, submitted):  # noqa: F811
    repo, version, seed_file, faculty, offering, checksum, _, parsed = submitted
    worker = Worker(
        sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint"),
        IsolatedParser(),
    )
    source = repo.add_seed(faculty, offering, seed_file, grant())
    repo.publish(source, repo.stage(source, checksum, parsed), checksum)
    target = repo.submission_target(version, grant())
    job_id = Jobs(db).enqueue_check(repo.principal, target, "atomic")
    claim = Jobs(db).claim(uuid4())
    batch = worker._retrieve(claim, Indexed(parsed))
    result = check_batch(batch)
    assert result.score.lexical_percent == 100
    with db.begin_nested() as savepoint:
        db.execute(text("SELECT 1"))  # Materialize the savepoint before the worker session joins.
        worker._report(claim, parsed, batch.snapshot_id, result)
        assert status(db, job_id)[0] == "SUCCEEDED"
        assert db.scalar(text("SELECT count(*) FROM ai.similarity_matches")) == 1
        savepoint.rollback()
    assert status(db, job_id)[0] == "RUNNING"
    assert db.scalar(text("SELECT count(*) FROM ai.similarity_reports")) == 0
    repo.revoke(source)
    with pytest.raises(ParserError, match="SNAPSHOT_STALE"):
        worker._report(claim, parsed, batch.snapshot_id, result)
    assert status(db, job_id)[0] == "RUNNING"
    assert db.scalar(text("SELECT count(*) FROM ai.similarity_reports")) == 0


def test_flag_and_dependency_deadline(db, submitted, monkeypatch):  # noqa: F811
    repo, version, _, _, _, _, _, _ = submitted
    source_grant = grant()
    source = repo.add_submission(version, source_grant)
    target = repo.submission_target(version, source_grant)
    queue = Jobs(db)
    index = queue.enqueue_index(repo.principal, source, "dependency")
    check = queue.enqueue_check(repo.principal, target, "check", dependency=index)
    running_index = queue.claim(uuid4())
    db.execute(
        text("""
        UPDATE ai.jobs SET dependency_deadline=clock_timestamp()-interval '1 ms' WHERE id=:id
    """),
        {"id": check},
    )
    queue.finish(running_index, "SUCCEEDED")
    assert queue.claim(uuid4()) is None
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "false")
    assert queue.claim(uuid4()) is None
    assert queue.reap() == 1
    assert status(db, check) == ("FAILED", 0, "DEPENDENCY_TIMEOUT")
