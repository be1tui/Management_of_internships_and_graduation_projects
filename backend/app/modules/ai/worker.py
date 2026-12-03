"""Phase 5 QA worker. Parsing/scanning/alignment are outside SQL transactions."""

import argparse
import json
import logging
import signal
from contextlib import contextmanager
from dataclasses import replace
from threading import Event, Thread
from time import monotonic
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import DomainError
from app.core.permissions import Principal
from app.db.revision import migration_heads
from app.db.session import get_engine
from app.modules.ai.corpus import Corpus
from app.modules.ai.document import ParserError
from app.modules.ai.jobs import Jobs, LeaseLost, profile_hash
from app.modules.ai.lexical import REVISION, Indexed
from app.modules.ai.llm_explanation import LlmEvidenceInput, analyze_evidence_with_llm
from app.modules.ai.ocr import SocketOcrClient, merge_ocr_into_document
from app.modules.ai.parser import QAParserSettings
from app.modules.ai.parser_socket import SOCKET, SocketParser
from app.modules.ai.postgres_lexical import check_batch, load_candidates, load_semantic_chunks
from app.modules.ai.semantic import SEMANTIC_REVISION, analyze_semantic
from app.modules.files import scanner, service
from app.modules.files.validation import MIMES, RULES

log = logging.getLogger("datn.ai.worker")
REFRESH_SECONDS = 10
ALLOWED_MIMES = {MIMES[".pdf"], MIMES[".docx"]}


class Worker:
    def __init__(self, sessions, parser, worker_id=None):
        self.sessions = sessions
        self.parser = parser
        self.id = worker_id or uuid4()
        self.progress = "CLAIMED"

    def _event(self, event, job=None, **fields):
        entry = {"event": event, "worker_id": str(self.id), **fields}
        if job is not None:
            entry["job_id"] = str(job["id"])
        log.info("%s", json.dumps(entry))

    def _principal(self, job):
        return Principal(
            job["requested_by"], job["request_session_id"], job["request_authz_version"], []
        )

    def _file(self, db, job):
        policy = QAParserSettings()
        policy.require_checksum(job["checksum"])
        if job["config_hash"] != profile_hash():
            raise ParserError("CONFIG_CHANGED")
        corpus = Corpus(
            db,
            self._principal(job),
            job["id"],
            student_official=job["trigger_kind"] == "AUTO",
            check_session=False,
        )
        if job["job_type"] == "INDEX_DOCUMENT":
            document = corpus._source(job["document_id"])
            corpus._require_source(document, job["checksum"])
            file_id = document["seed_file_id"] or db.scalar(
                text("""
                SELECT file_id FROM ai.targets WHERE id=:target
            """),
                {"target": document["target_id"]},
            )
        else:
            target, _, _ = corpus._target(job["target_id"])
            if target["checksum"] != job["checksum"]:
                raise ParserError("FILE_INTEGRITY")
            file_id = target["file_id"]
        row = (
            db.execute(
                text("""
            SELECT id,owner_id,object_key,sha256,size_bytes,status,scanned_at,mime_type
            FROM public.files WHERE id=:id FOR SHARE
        """),
                {"id": file_id},
            )
            .mappings()
            .one()
        )
        if row["sha256"] != job["checksum"]:
            raise ParserError("FILE_INTEGRITY")
        if row["status"] != "READY" or not row["scanned_at"]:
            raise ParserError("FILE_NOT_READY")
        if row["mime_type"] not in ALLOWED_MIMES:
            raise ParserError("UNSUPPORTED_MIME")
        if not 0 < row["size_bytes"] <= RULES["REPORT"][1]:
            raise ParserError("FILE_SIZE")
        return corpus, row

    def _worker_state(self, db, state):
        db.execute(
            text("""
            INSERT INTO ai.worker_heartbeat(worker_id,state,heartbeat_at)
            VALUES (:id,:state,clock_timestamp()) ON CONFLICT (worker_id)
            DO UPDATE SET state=excluded.state,heartbeat_at=excluded.heartbeat_at
        """),
            {"id": self.id, "state": state},
        )

    def log_queue_metrics(self):
        with self.sessions.begin() as db:
            db.execute(
                text("""
                DELETE FROM ai.worker_heartbeat WHERE heartbeat_at<clock_timestamp()-interval '1 day'
            """)
            )
            metrics = (
                db.execute(
                    text("""
                SELECT
                   (SELECT count(*) FROM ai.jobs WHERE status='QUEUED') AS queue_depth,
                   (SELECT coalesce(extract(epoch FROM clock_timestamp()-min(created_at))::bigint,0)
                       FROM ai.jobs WHERE status='QUEUED') AS oldest_queued_seconds,
                   (SELECT count(*) FROM ai.documents WHERE index_status IN ('PENDING','INDEXING')) AS corpus_pending,
                   (SELECT count(*) FROM ai.documents WHERE index_status IN ('PARTIAL','FAILED')) AS corpus_unusable,
                   (SELECT count(*) FROM ai.similarity_reports r JOIN ai.corpus_snapshots snap
                       ON snap.id=r.snapshot_id JOIN ai.corpus_revisions a ON a.id=snap.active_scope_id
                       JOIN ai.corpus_revisions h ON h.id=snap.historical_scope_id
                       WHERE snap.expires_at<=clock_timestamp() OR a.revision<>snap.active_revision
                           OR h.revision<>snap.historical_revision) AS stale_reports
            """)
                )
                .mappings()
                .one()
            )
        try:
            from resource import RUSAGE_SELF, getrusage

            peak_rss_bytes = getrusage(RUSAGE_SELF).ru_maxrss * 1024
        except ImportError:
            peak_rss_bytes = None
        self._event("queue_health", peak_rss_bytes=peak_rss_bytes, **metrics)

    @contextmanager
    def _heartbeat(self, job):
        stop = Event()

        def refresh():
            while not stop.wait(REFRESH_SECONDS):
                try:
                    with self.sessions.begin() as db:
                        if not Jobs(db).heartbeat(job, self.progress):
                            return
                        self._worker_state(db, "BUSY")
                except OperationalError:
                    self._event("heartbeat_retry", job)

        thread = Thread(target=refresh, name="ai-heartbeat", daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()

    def _timed(self, job, stage, work, *, progress=None):
        self.progress = progress or stage
        started = monotonic()
        try:
            return work()
        finally:
            self._event(
                "stage", job, stage=stage, milliseconds=round((monotonic() - started) * 1000)
            )

    def _read(self, row):
        try:
            return service.checked_content(row)
        except DomainError as exc:
            raise ParserError(exc.code) from None
        except (OSError, RuntimeError) as exc:
            raise ParserError("STORAGE_UNAVAILABLE") from exc
        except Exception as exc:
            # The existing MinIO client also exposes transport/service exceptions.
            raise ParserError("STORAGE_UNAVAILABLE") from exc

    def _parse(self, job, row, content):
        try:
            verdict, _ = scanner.scan(content)
        except DomainError as exc:
            raise ParserError(exc.code) from None
        if verdict != "READY":
            raise ParserError("UNSAFE_FILE")
        with self.sessions.begin() as db:
            Jobs(db).fence(job)
            self._file(db, job)
        parsed = self.parser.parse(content, row["mime_type"])
        settings = QAParserSettings()
        if (
            settings.ai_ocr_enabled
            and row["mime_type"] == MIMES[".pdf"]
            and parsed.pages
        ):
            block_pages = {b.id: b.page for b in parsed.blocks if b.page is not None}
            page_tokens: dict[int, int] = {}
            for tok in parsed.tokens:
                pg = block_pages.get(tok.block)
                if pg is not None:
                    page_tokens[pg] = page_tokens.get(pg, 0) + 1
            ocr_targets = [
                p.page
                for p in parsed.pages
                if p.state == "unassessed"
                or (p.state == "mixed" and page_tokens.get(p.page, 0) < 40)
            ]
            if ocr_targets:
                try:
                    ocr_pages = SocketOcrClient().ocr_pdf_pages(content, ocr_targets)
                    if ocr_pages:
                        parsed = merge_ocr_into_document(
                            parsed,
                            ocr_pages,
                            exclude_quotes=settings.ai_exclude_quoted_citations,
                        )
                        self._event("ocr_applied", job, pages=len(ocr_pages))
                except Exception as exc:
                    self._event("ocr_skipped", job, reason=str(exc)[:120])
        return parsed

    def cleanup_revoked(self, limit: int = 10) -> int:
        """Delete document_chunks for revoked corpus sources queued in ai.cleanup_pending."""
        with self.sessions.begin() as db:
            doc_ids = db.scalars(
                text("""
                SELECT c.document_id FROM ai.cleanup_pending c
                JOIN ai.documents d ON d.id = c.document_id
                WHERE d.revoked_at IS NOT NULL AND d.index_status = 'REVOKED' AND NOT d.active
                ORDER BY c.created_at, c.document_id
                FOR UPDATE OF c SKIP LOCKED LIMIT :limit
            """),
                {"limit": limit},
            ).all()
            if not doc_ids:
                return 0
            deleted_chunks = 0
            for doc_id in doc_ids:
                res = db.execute(
                    text("DELETE FROM ai.document_chunks WHERE document_id = :id"),
                    {"id": doc_id},
                )
                deleted_chunks += res.rowcount or 0
                db.execute(
                    text("DELETE FROM ai.cleanup_pending WHERE document_id = :id"),
                    {"id": doc_id},
                )
        self._event("cleanup_completed", documents=len(doc_ids), chunks_deleted=deleted_chunks)
        return len(doc_ids)

    def run_once(self):
        self.cleanup_revoked()
        with self.sessions.begin() as db:
            jobs = Jobs(db)
            reaped = jobs.reap()
            job = jobs.claim(self.id)
            self._worker_state(db, "BUSY" if job else "IDLE")
        if reaped:
            self._event("reaped", count=reaped)
        if not job:
            return False
        self.progress = "CLAIMED"
        self._event("claimed", job, attempt=job["attempts"])
        with self._heartbeat(job):
            try:
                self._process(job)
            except LeaseLost:
                self._event("lease_lost", job)
            except ParserError as exc:
                self._failure(job, str(exc))
            except DomainError:
                self._failure(job, "AUTHORITY_REVOKED")
            except OperationalError:
                self._failure(job, "DATABASE_UNAVAILABLE")
            except Exception:
                self._failure(job, "UNEXPECTED_WORKER_ERROR")
        return True

    def _failure(self, job, code):
        from re import fullmatch

        if not fullmatch("[A-Z0-9_]{1,64}", code):
            code = "UNEXPECTED_WORKER_ERROR"
        try:
            with self.sessions.begin() as db:
                Jobs(db).fail(job, code)
            self._event("job_error", job, code=code)
        except LeaseLost:
            self._event("lease_lost", job)
        except OperationalError:
            # Another process will recover after the DB is reachable and the lease expires.
            self._event("finalize_unavailable", job)

    def _process(self, job):
        with self.sessions.begin() as db:
            Jobs(db).fence(job)
            _, row = self._file(db, job)
        content = self._timed(job, "READING", lambda: self._read(row))
        parsed = self._timed(job, "PARSING", lambda: self._parse(job, row, content))
        if job["job_type"] == "INDEX_DOCUMENT":
            self._timed(job, "FINALIZING", lambda: self._publish(job, parsed))
            self._event(
                "finished", job, state="SUCCEEDED" if parsed.status == "COMPLETE" else "PARTIAL"
            )
            return
        indexed = self._timed(job, "FINGERPRINTING", lambda: Indexed(parsed), progress="PARSING")
        batch = self._timed(job, "RETRIEVING", lambda: self._retrieve(job, indexed))
        result = self._timed(job, "ALIGNING", lambda: check_batch(batch))
        settings = QAParserSettings()
        semantic_result = None
        semantic_chunks: list[dict] = []
        if settings.ai_semantic_enabled and batch.ready and parsed.eligible_tokens > 0:
            semantic_chunks, sem_truncated = self._timed(
                job,
                "SEMANTIC_RETRIEVING",
                lambda: self._load_semantic_chunks(job, batch.snapshot_id),
                progress="RETRIEVING",
            )
            lexical_positions = {pos for m in result.matches for pos, _ in m.positions}
            semantic_result = self._timed(
                job,
                "SEMANTIC",
                lambda: analyze_semantic(
                    parsed,
                    semantic_chunks,
                    lexical_positions,
                    provider_name=settings.ai_semantic_provider,
                    local_threshold=settings.ai_semantic_threshold,
                    api_threshold=settings.ai_semantic_api_threshold,
                ),
                progress="ALIGNING",
            )
            if sem_truncated and "SEMANTIC_BUDGET" not in semantic_result.warnings:
                semantic_result = replace(
                    semantic_result, warnings=(*semantic_result.warnings, "SEMANTIC_BUDGET")
                )
        explanation_payload = None
        explanation_status = "NOT_ENABLED"
        if settings.ai_llm_explanation_enabled:
            blocks = {block.id: block.text for block in parsed.blocks}
            evidence_inputs = self._build_llm_inputs(
                parsed, blocks, result.matches, semantic_result, semantic_chunks
            )
            explanation_payload, explanation_status = self._timed(
                job,
                "EXPLAINING",
                lambda: analyze_evidence_with_llm(
                    evidence_inputs,
                    lexical_percent=result.score.lexical_percent,
                    semantic_only_percent=(
                        semantic_result.semantic_only_percent if semantic_result else None
                    ),
                    preferred_provider=settings.ai_llm_provider,
                    model_override=settings.ai_llm_model,
                ),
                progress="FINALIZING",
            )
        self._timed(
            job,
            "FINALIZING",
            lambda: self._report(
                job,
                parsed,
                batch.snapshot_id,
                result,
                semantic_result=semantic_result,
                explanation_payload=explanation_payload,
                explanation_status=explanation_status,
            ),
        )
        self._event("finished", job, state=result.status, coverage=parsed.coverage)

    def _publish(self, job, parsed):
        with self.sessions.begin() as db:
            jobs = Jobs(db)
            jobs.fence(job)
            corpus, _ = self._file(db, job)
            if not parsed.chunks or not parsed.eligible_tokens:
                corpus.fail_index(job["document_id"], partial=True)
                jobs.finish(job, "PARTIAL")
                return
            revision = corpus.stage(
                job["document_id"], job["checksum"], parsed, reserved_revision=job["index_revision"]
            )
            corpus.publish(job["document_id"], revision, job["checksum"])
            jobs.finish(job, "SUCCEEDED" if parsed.status == "COMPLETE" else "PARTIAL")

    def _retrieve(self, job, indexed):
        with self.sessions.begin() as db:
            Jobs(db).fence(job)
            corpus, _ = self._file(db, job)
            expiry = QAParserSettings().effective_expires_at
            snapshot = corpus.snapshot(job["target_id"], job["config_hash"], expiry)
            if job["trigger_kind"] == "RECONCILE" and not db.scalar(
                text("""
                SELECT EXISTS(SELECT 1 FROM ai.reconcile_items item
                  JOIN ai.corpus_snapshots snap ON snap.id=:snapshot
                  WHERE item.job_id=:job AND item.active_revision=snap.active_revision
                    AND item.historical_revision=snap.historical_revision)
            """),
                {"job": job["id"], "snapshot": snapshot},
            ):
                raise ParserError("SNAPSHOT_STALE")
            return load_candidates(corpus, job["target_id"], snapshot, indexed)

    def _load_semantic_chunks(self, job, snapshot_id):
        with self.sessions.begin() as db:
            Jobs(db).fence(job)
            corpus, _ = self._file(db, job)
            return load_semantic_chunks(corpus, job["target_id"], snapshot_id)

    @staticmethod
    def _build_llm_inputs(parsed, blocks, lexical_matches, semantic_result, semantic_chunks):
        chunk_text_by_doc: dict = {}
        for row in semantic_chunks:
            chunk_text_by_doc.setdefault(row["document_id"], []).append(
                (int(row["token_start"]), int(row["token_end"]), row.get("original_text") or "")
            )

        def source_excerpt_for(doc_id, span):
            for start, end, txt in chunk_text_by_doc.get(doc_id, ()):
                if min(span[1], end) > max(span[0], start):
                    return txt[:300]
            return ""

        def span_excerpt(start, end):
            block_id, lo, hi = parsed.original_spans(start, end)[0]
            return blocks[block_id][lo : min(hi, lo + 300)]

        all_pairs = []
        idx = 0
        for m in lexical_matches:
            start, end = m.target_intervals[0]
            score_val = 1.0 - m.edits / max(
                m.target_span[1] - m.target_span[0], m.source_span[1] - m.source_span[0]
            )
            all_pairs.append(
                (
                    1 if m.kind == "NEAR_EXACT" else 2,
                    -score_val,
                    LlmEvidenceInput(
                        evidence_index=idx,
                        match_type=m.kind,
                        alignment_score=score_val,
                        target_excerpt=span_excerpt(start, end),
                        source_excerpt=source_excerpt_for(m.document_id, m.source_span),
                    ),
                )
            )
            idx += 1
        if semantic_result:
            for sm in semantic_result.matches:
                all_pairs.append(
                    (
                        0,
                        -sm.score,
                        LlmEvidenceInput(
                            evidence_index=idx,
                            match_type="SEMANTIC",
                            alignment_score=sm.score,
                            target_excerpt=span_excerpt(*sm.target_span),
                            source_excerpt=sm.source_excerpt,
                        ),
                    )
                )
                idx += 1
        all_pairs.sort(key=lambda item: (item[0], item[1], item[2].evidence_index))
        return [item[2] for item in all_pairs[:5]]

    def _report(
        self,
        job,
        parsed,
        snapshot,
        result,
        *,
        semantic_result=None,
        explanation_payload=None,
        explanation_status="NOT_ENABLED",
    ):
        blocks = {block.id: block.text for block in parsed.blocks}

        def target_excerpt(intervals):
            start, end = intervals[0]
            block, lo, hi = parsed.original_spans(start, end)[0]
            return blocks[block][lo : min(hi, lo + 256)]

        llm_by_index = {
            item["evidence_index"]: item
            for item in (explanation_payload or {}).get("items", [])
        }

        with self.sessions.begin() as db:
            jobs = Jobs(db)
            jobs.fence(job)
            corpus, _ = self._file(db, job)
            corpus.member_ids(job["target_id"], snapshot)
            summary = result.score
            sem_tokens = None
            sem_percent = None
            if (
                semantic_result is not None
                and summary.lexical_percent is not None
                and summary.eligible > 0
                and semantic_result.semantic_only_tokens is not None
            ):
                max_extra = max(0, summary.eligible - summary.lexical_matched)
                sem_tokens = min(semantic_result.semantic_only_tokens, max_extra)
                sem_percent = round(100.0 * sem_tokens / summary.eligible, 4)

            combined_warnings = list(
                dict.fromkeys(
                    [
                        *parsed.warnings,
                        *result.warnings,
                        *(semantic_result.warnings if semantic_result else ()),
                    ]
                )
            )
            revisions = {
                "parser": parsed.parser_revision,
                "tokenizer": parsed.tokenizer_revision,
                "normalizer": parsed.normalization_revision,
                "chunker": parsed.chunk_revision,
                "exclusion": parsed.policy_revision,
                "algorithm": REVISION,
                "config_hash": job["config_hash"],
                "target_checksum": job["checksum"],
            }
            if semantic_result is not None:
                revisions["semantic"] = SEMANTIC_REVISION
            report_id = db.scalar(
                text("""
                INSERT INTO ai.similarity_reports(job_id,target_id,generation,snapshot_id,
                    eligible_tokens,excluded_tokens,matched_tokens,semantic_only_tokens,
                    lexical_percent,semantic_only_percent,
                    coverage,warnings,revisions,stage_statuses,explanation_payload)
                VALUES (:job,:target,:generation,:snapshot,:eligible,:excluded,:matched,:sem_tokens,
                    :percent,:sem_percent,
                    CAST(:coverage AS jsonb),CAST(:warnings AS jsonb),CAST(:revisions AS jsonb),
                    CAST(:stages AS jsonb),CAST(:explanation AS jsonb)) RETURNING id
            """),
                {
                    "job": job["id"],
                    "target": job["target_id"],
                    "generation": job["generation"],
                    "snapshot": snapshot,
                    "eligible": summary.eligible,
                    "excluded": parsed.coverage.get("excluded_tokens", 0),
                    "matched": summary.lexical_matched,
                    "sem_tokens": sem_tokens,
                    "percent": summary.lexical_percent,
                    "sem_percent": sem_percent,
                    "coverage": json.dumps(parsed.coverage),
                    "warnings": json.dumps(combined_warnings),
                    "revisions": json.dumps(revisions),
                    "stages": json.dumps(
                        {
                            "extraction": parsed.status,
                            "lexical": result.status,
                            "semantic": semantic_result.status if semantic_result else "NOT_ENABLED",
                            "explanation": explanation_status,
                        }
                    ),
                    "explanation": json.dumps(explanation_payload) if explanation_payload else None,
                },
            )
            matches = []
            match_idx = 0
            for m in result.matches:
                pos_data = {
                    "target_intervals": m.target_intervals,
                    "target_excerpt": target_excerpt(m.target_intervals),
                    "source_intervals": m.source_intervals,
                    "target_locations": [
                        span
                        for a, b in m.target_intervals
                        for span in parsed.original_spans(a, b)
                    ],
                }
                if llm_item := llm_by_index.get(match_idx):
                    pos_data["ai_classification"] = llm_item["classification"]
                    pos_data["ai_confidence"] = llm_item["confidence"]
                    pos_data["ai_explanation"] = llm_item["explanation"]
                matches.append(
                    {
                        "report": report_id,
                        "snapshot": snapshot,
                        "document": m.document_id,
                        "revision": m.index_revision,
                        "type": m.kind,
                        "score": 1
                        - m.edits
                        / max(m.target_span[1] - m.target_span[0], m.source_span[1] - m.source_span[0]),
                        "ta": m.target_span[0],
                        "tz": m.target_span[1],
                        "sa": m.source_span[0],
                        "sz": m.source_span[1],
                        "positions": json.dumps(pos_data),
                        "count": len(m.positions),
                    }
                )
                match_idx += 1

            if semantic_result and sem_percent is not None:
                for sm in semantic_result.matches:
                    pos_data = {
                        "target_intervals": [sm.target_span],
                        "target_excerpt": target_excerpt([sm.target_span]),
                        "source_intervals": [sm.source_span],
                        "target_locations": [
                            span for span in parsed.original_spans(*sm.target_span)
                        ],
                        "semantic_method": sm.method,
                    }
                    if llm_item := llm_by_index.get(match_idx):
                        pos_data["ai_classification"] = llm_item["classification"]
                        pos_data["ai_confidence"] = llm_item["confidence"]
                        pos_data["ai_explanation"] = llm_item["explanation"]
                    matches.append(
                        {
                            "report": report_id,
                            "snapshot": snapshot,
                            "document": sm.document_id,
                            "revision": sm.index_revision,
                            "type": "SEMANTIC",
                            "score": sm.score,
                            "ta": sm.target_span[0],
                            "tz": sm.target_span[1],
                            "sa": sm.source_span[0],
                            "sz": sm.source_span[1],
                            "positions": json.dumps(pos_data),
                            "count": max(1, min(sm.matched_tokens, sm.target_span[1] - sm.target_span[0])),
                        }
                    )
                    match_idx += 1

            if matches:
                db.execute(
                    text("""
                    INSERT INTO ai.similarity_matches(report_id,snapshot_id,document_id,index_revision,
                       match_type,alignment_score,target_span,source_span,positions,matched_tokens)
                    VALUES (:report,:snapshot,:document,:revision,:type,:score,
                       int4range(:ta,:tz),int4range(:sa,:sz),CAST(:positions AS jsonb),:count)
                    ON CONFLICT DO NOTHING
                """),
                    matches,
                )
            jobs.finish(job, result.status, useful=summary.lexical_percent is not None)
            return report_id


def check_health(engine):
    import socket

    with engine.connect() as connection:
        revisions = frozenset(
            connection.scalars(text("SELECT version_num FROM public.alembic_version"))
        )
        if revisions != migration_heads():
            return False
        if not QAParserSettings().ai_plagiarism_enabled:
            return True
        fresh = connection.scalar(
            text("""
            SELECT EXISTS(SELECT 1 FROM ai.worker_heartbeat WHERE state<>'STOPPING'
                AND heartbeat_at>clock_timestamp()-interval '30 seconds')
        """)
        )
    if not fresh:
        return False
    try:
        with socket.socket(socket.AF_UNIX) as probe:
            probe.settimeout(2)
            probe.connect(SOCKET)
    except OSError:
        return False
    return True


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--once", action="store_true")
    args.add_argument("--health", action="store_true")
    options = args.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    engine = get_engine()
    if options.health:
        return 0 if check_health(engine) else 1
    sessions = sessionmaker(engine)
    worker = Worker(sessions, SocketParser())
    stop = Event()

    def request_stop(*_):
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    next_metrics = monotonic()
    while not stop.is_set():
        try:
            worked = worker.run_once()
            if monotonic() >= next_metrics:
                worker.log_queue_metrics()
                next_metrics = monotonic() + 30
        except OperationalError:
            worker._event("database_unavailable")
            if options.once:
                return 1
            worked = False
        if options.once:
            break
        if not worked:
            stop.wait(2)
    try:
        with sessions.begin() as db:
            worker._worker_state(db, "STOPPING")
    except OperationalError:
        worker._event("database_unavailable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
