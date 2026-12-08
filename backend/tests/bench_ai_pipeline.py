"""Opt-in lexical pipeline benchmark with committed transactions on an isolated QA scratch DB."""

import hashlib
import io
import json
import math
import os
import random
import statistics
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from time import perf_counter
from uuid import uuid4

import pytest
from docx import Document
from fastapi.security import HTTPAuthorizationCredentials
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.core.permissions import require_principal
from app.modules.ai.corpus import Corpus, Grant, require_qa
from app.modules.ai.extraction import extract
from app.modules.ai.lexical import REVISION, Indexed, signed_fingerprint
from app.modules.ai.parser import IsolatedParser
from app.modules.ai.postgres_lexical import QUERY
from app.modules.ai.worker import Worker
from app.modules.files import service
from scripts.evaluate_plagiarism import SEED, words
from tests.conftest import migration_config
from tests.test_ai_parser import DOCX, saved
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

REV = "vi-pdf100-docx-corpus-v1"
PDF = "application/pdf"
SCALES = (100, 1000, 10000)


@pytest.fixture
def db(engine, monkeypatch):
    # Establish the real QA identity before creating any scratch database.
    with Session(engine) as base:
        require_qa(base)
    name = "datn_ai_worker_test_" + uuid4().hex[:10]
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as admin:
        admin.exec_driver_sql(f"CREATE DATABASE {name} TEMPLATE template0")
    scratch = create_engine(engine.url.set(database=name), hide_parameters=True)
    monkeypatch.setenv("DATN_AI_WORKER_SCRATCH_DB", name)
    try:
        with scratch.begin() as connection:
            command.upgrade(migration_config(connection), "head")
        with Session(scratch, expire_on_commit=False) as session:
            yield session
    finally:
        scratch.dispose()
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as admin:
            admin.exec_driver_sql(f"DROP DATABASE {name}")


def target_pdf(sources, rng):
    buffer = io.BytesIO()
    font = "DATN Fixture"
    pdfmetrics.registerFont(TTFont(font, os.environ["AI_EXPORT_FONT_PATH"]))
    pdf = Canvas(buffer, invariant=True, pageCompression=1)
    for i in range(100):
        source = sources[i * len(sources) // 100]
        tokens = words(rng, i % 4, 220) + source[20:70] + words(rng, i % 4, 230)
        block = pdf.beginText(30, 770)
        block.setFont(font, 9)
        block.setLeading(13)
        block.textLines([" ".join(tokens[j : j + 10]) for j in range(0, 500, 10)])
        pdf.drawText(block)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def words_docx(tokens):
    doc = Document()
    doc.add_paragraph(" ".join(tokens))
    return saved(doc)


def summary(samples):
    return {
        "p50": round(statistics.median(samples), 4),
        "p95": round(sorted(samples)[math.ceil(0.95 * len(samples)) - 1], 4),
        "max": round(max(samples), 4),
    }


def host_peak_bytes():
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class ProcessMemory(ctypes.Structure):
            _fields_ = [
                ("length", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("peak_working_set", ctypes.c_size_t),
                ("other", ctypes.c_size_t * 7),
            ]

        get_process = ctypes.windll.kernel32.GetCurrentProcess
        get_process.restype = wintypes.HANDLE
        get_memory = ctypes.windll.psapi.GetProcessMemoryInfo
        get_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD]
        memory = ProcessMemory()
        memory.length = ctypes.sizeof(memory)
        if get_memory(get_process(), ctypes.byref(memory), memory.length):
            return memory.peak_working_set
        return None
    import sys
    from resource import RUSAGE_SELF, getrusage

    return getrusage(RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def plan_for_sample(db, snapshot, hashes):
    lookup = [
        (chunk, signed_fingerprint(key))
        for chunk, keys in enumerate(hashes[:64])
        for key in {key for _, key in keys}
    ]
    query = text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + QUERY.text)
    result = db.scalar(
        query,
        {
            "id": snapshot,
            "lookup": json.dumps(lookup),
            "keys": sorted({key for _, key in lookup}),
            "limit": 51,
        },
    )[0]
    nodes = []

    def visit(node):
        nodes.append({"node": node["Node Type"], "index": node.get("Index Name")})
        for child in node.get("Plans", []):
            visit(child)

    visit(result["Plan"])
    return {
        "nodes": nodes,
        "planning_ms": result["Planning Time"],
        "execution_ms": result["Execution Time"],
    }


class ObservedWorker(Worker):
    """Record the real worker events without relying on pytest logger configuration."""

    def __init__(self, sessions, parser):
        super().__init__(sessions, parser)
        self.events = []

    def _event(self, event, job=None, **fields):
        self.events.append((perf_counter(), event, fields))
        super()._event(event, job, **fields)


def test_reference_pipeline(
    client,
    db,
    assigned_setup,  # noqa: F811
    create_user,
    monkeypatch,
    tmp_path,
):
    assert os.environ.get("DATN_AI_BENCHMARK_QA") == "1"
    count = int(os.environ.get("DATN_AI_BENCHMARK_SIZE", "1000"))
    assert count in SCALES
    repeats = int(os.environ.get("DATN_AI_BENCHMARK_WARM", "20"))
    assert 0 < repeats < 49
    rng = random.Random(SEED)  # Performance fixtures are separate from held-out labels.
    sources = [words(rng, i % 4, 72) for i in range(count)]
    target = target_pdf(sources, rng)
    documents = [
        (data, hashlib.sha256(data).hexdigest())
        for tokens in sources
        for data in (words_docx(tokens),)
    ]
    digest = hashlib.sha256(target).hexdigest()
    expiry = datetime.now(UTC) + timedelta(hours=2)
    monkeypatch.setenv("AI_PLAGIARISM_ENABLED", "true")
    monkeypatch.setenv("AI_AUTO_CHECK_ON_SUBMIT", "true")
    allowlist = tmp_path / "fixture-checksums.txt"
    allowlist.write_bytes(("\n".join([digest, *(h for _, h in documents)]) + "\n").encode("ascii"))
    monkeypatch.delenv("AI_PARSER_QA_CHECKSUMS", raising=False)
    monkeypatch.setenv("AI_PARSER_QA_CHECKSUMS_FILE", str(allowlist))
    monkeypatch.setenv("AI_PARSER_QA_EXPIRES_AT", expiry.isoformat())
    monkeypatch.setenv("AI_EXCLUDE_QUOTED_CITATIONS", "false")
    monkeypatch.setenv("AI_REQUIRE_REVIEW_BEFORE_VERIFY", "false")
    aid = assigned_setup["assignment_id"]
    faculty, offering = db.execute(
        text("""SELECT o.faculty_id,o.id FROM public.thesis_assignments a
            JOIN public.course_offerings o ON o.id=a.offering_id WHERE a.id=:id"""),
        {"id": aid},
    ).one()
    preparers = []
    for _ in range(6):
        token = login(client, create_user("FACULTY", faculty=faculty))
        preparers.append(
            require_principal(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)
        )
    grant = Grant("QA_PHASE8_BENCH", expiry)
    sessions = sessionmaker(db.get_bind())

    def prepare_source_shard(slot):
        actor = preparers[slot]
        with sessions() as session:
            repo = Corpus(session, actor, uuid4())
            for i in range(slot, count, len(preparers)):
                data, checksum = documents[i]
                file = service.upload(session, actor, f"nguon-{i}.docx", DOCX, data, "REPORT")
                assert file["status"] == "READY"
                parsed = extract(data, DOCX)
                source = repo.add_seed(faculty, offering, file["id"], grant)
                repo.publish(source, repo.stage(source, checksum, parsed), checksum)
                session.commit()

    index_start = perf_counter()
    db.rollback()
    with ThreadPoolExecutor(max_workers=len(preparers)) as pool:
        list(pool.map(prepare_source_shard, range(len(preparers))))
    documents.clear()
    prep_seconds = perf_counter() - index_start
    db.execute(text("ANALYZE ai.document_chunks"))
    db.execute(text("ANALYZE ai.snapshot_members"))
    db.commit()
    footprint = db.execute(
        text("""
        SELECT count(*),pg_total_relation_size('ai.document_chunks'),
            pg_indexes_size('ai.document_chunks') FROM ai.document_chunks
    """)
    ).one()
    assert footprint[0] >= count

    login(client, assigned_setup["student"])
    response = upload(
        client, content=target, name="tham-chieu-100-trang.pdf", mime=PDF, category="REPORT"
    )
    assert response.status_code == 201 and response.json()["data"]["status"] == "READY"
    file_id = response.json()["data"]["id"]
    worker = ObservedWorker(sessions, IsolatedParser())
    rows = []
    for _ in range(repeats + 1):
        worker.events.clear()
        start = perf_counter()
        response = client.post(
            f"{BASE}/assignments/{aid}/submissions", json={"report_file_id": file_id}
        )
        queued = perf_counter()
        assert response.status_code == 201, response.text
        job = response.json()["data"]["similarity"]["job_id"]
        assert worker.run_once()
        elapsed = perf_counter() - start
        row = (
            db.execute(
                text("""
            SELECT j.status,j.error_code,r.id,r.snapshot_id,r.coverage,r.eligible_tokens,
                   r.matched_tokens,r.warnings,s.eligible_count
            FROM ai.jobs j LEFT JOIN ai.similarity_reports r ON r.job_id=j.id
            LEFT JOIN ai.corpus_snapshots s ON s.id=r.snapshot_id WHERE j.id=:job
        """),
                {"job": job},
            )
            .mappings()
            .one()
        )
        claim = [stamp for stamp, name, _ in worker.events if name == "claimed"]
        assert claim, "Thiếu log claim trong lượt đo"
        stages = {
            fields["stage"]: fields["milliseconds"] / 1000
            for _, name, fields in worker.events
            if name == "stage"
        }
        rows.append(
            {
                "seconds": elapsed,
                "api_enqueue_seconds": queued - start,
                "dispatch_delay_seconds": max(0, claim[0] - queued),
                "stages_seconds": stages,
                "state": row["status"],
                "error": row["error_code"],
                "warnings": row["warnings"] or [],
            }
        )
    cold, *warm = rows
    report = {
        "fixture_revision": REV,
        "sha256": digest,
        "engine_revision": REVISION,
        "corpus_documents": count,
        "source_chunks": footprint[0],
        "index_bytes": footprint[2],
        "chunk_total_bytes": footprint[1],
        "corpus_prep_seconds": round(prep_seconds, 3),
        "warm_runs": len(warm),
        "concurrency": 1,
        "processing": "host Worker + real isolated Docker parser",
        "end_to_end_seconds": summary([item["seconds"] for item in warm]),
        "api_enqueue_seconds": summary([item["api_enqueue_seconds"] for item in warm]),
        "dispatch_delay_seconds": summary([item["dispatch_delay_seconds"] for item in warm]),
        "peak_host_process_bytes_including_fixture_setup": host_peak_bytes(),
        "cold_seconds": cold["seconds"],
        "cold_state": cold["state"],
        "warm_statuses": dict(Counter(item["state"] for item in warm)),
        "error_codes": dict(Counter(item["error"] for item in rows if item["error"])),
        "warnings": dict(Counter(warning for item in rows for warning in item["warnings"])),
        "stages_seconds": {
            stage: summary(
                [item["stages_seconds"][stage] for item in warm if stage in item["stages_seconds"]]
            )
            for stage in sorted({stage for item in warm for stage in item["stages_seconds"]})
        },
        "coverage": row["coverage"],
        "eligible_tokens": row["eligible_tokens"],
        "expected_exact_tokens": 5_000,
        "matched_tokens": row["matched_tokens"],
        "eligible_sources": row["eligible_count"],
    }
    if row["id"]:
        indexed = Indexed(extract(target, PDF))
        report["target_chunks"] = len(indexed.hashes)
        report["query_plan"] = plan_for_sample(db, row["snapshot_id"], indexed.hashes)
        login(client, assigned_setup["faculty"])
        start = perf_counter()
        export = client.get(
            f"/api/v1/ai/similarity-reports/{row['id']}/export", params={"format": "pdf"}
        )
        report["export"] = {
            "status": export.status_code,
            "seconds": round(perf_counter() - start, 4),
        }
    print("BENCHMARK_PIPELINE=" + json.dumps(report, ensure_ascii=False, sort_keys=True))
