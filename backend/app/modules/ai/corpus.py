"""Transactional repository for the fixture-only corpus.

Callers own the transaction. Keep parsing and object I/O outside it. Corpus
operations for a faculty take the same advisory lock before reading revisions.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from os import environ
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.permissions import Principal, lock_actor
from app.modules.ai.document import ParsedDocument, ParserError
from app.modules.ai.lexical import signed_fingerprint, winnow
from app.modules.ai.parser import QAParserSettings

ACTIVE = "ACTIVE_WITHIN_OFFERING"
HISTORY = "CORPUS_HISTORICAL"
QA_DATABASE = ("127.0.0.1", 55433, "datn_test", "datn_tests")


def require_qa(db: Session):
    url = db.get_bind().engine.url
    identity = (url.host, url.port, url.username, url.database)
    in_qa_container = environ.get("DATN_AI_WORKER_QA") == "1" and identity == (
        "db",
        5432,
        "datn_test",
        "datn_tests",
    )
    in_dev_app = (
        QAParserSettings().ai_allow_app_database
        and environ.get("DATN_AI_DEV_MODE") == "1"
        and identity in {("db", 5432, "datn", "datn"), ("127.0.0.1", 5433, "datn", "datn")}
    )
    scratch = environ.get("DATN_AI_WORKER_SCRATCH_DB", "")
    in_qa_scratch = bool(
        re.fullmatch(r"datn_ai_worker_test_[a-f0-9]{10}", scratch)
    ) and identity == ("127.0.0.1", 55433, "datn_test", scratch)
    if identity != QA_DATABASE and not (in_qa_container or in_qa_scratch or in_dev_app):
        raise ParserError("POLICY_BLOCKED")


@dataclass(frozen=True)
class Grant:
    evidence_ref: str
    expires_at: datetime
    policy_revision: str = "synthetic-qa-v1"


class Corpus:
    def __init__(
        self,
        db: Session,
        principal: Principal,
        request_id: UUID,
        *,
        student_official=False,
        check_session: bool = True,
    ):
        require_qa(db)
        self.db = db
        self.principal = principal
        self.request_id = request_id
        self.student_official = student_official
        self.check_session = check_session

    def _actor(self, faculty: UUID, offering: UUID | None):
        if not QAParserSettings().ai_plagiarism_enabled:
            raise ParserError("NOT_ENABLED")
        lock_actor(self.db, self.principal, check_session=self.check_session)
        if not self.principal.permits("FACULTY", faculty, offering):
            raise ParserError("FORBIDDEN")

    def _lock(self, faculty: UUID):
        self.db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,41770102))"),
            {"scope": f"datn-ai-corpus:{faculty}"},
        )

    def _scope(self, faculty: UUID, offering: UUID | None):
        return self.db.scalar(
            text("""
            INSERT INTO ai.corpus_revisions(scope,faculty_id,offering_id)
            VALUES (:scope,:faculty,:offering)
            ON CONFLICT (scope,faculty_id,offering_id) DO UPDATE SET scope=EXCLUDED.scope
            RETURNING id
        """),
            {"scope": ACTIVE if offering else HISTORY, "faculty": faculty, "offering": offering},
        )

    def _grant(self, checksum, grant):
        policy = QAParserSettings()
        policy.require_checksum(checksum)
        if (
            not grant.evidence_ref.strip()
            or grant.policy_revision != "synthetic-qa-v1"
            or policy.effective_expires_at is None
            or grant.expires_at > policy.effective_expires_at
            or grant.expires_at <= self.db.scalar(text("SELECT clock_timestamp()"))
        ):
            raise ParserError("POLICY_BLOCKED")

    def _audit(self, document, scope, action, reason):
        self.db.execute(
            text("""
            INSERT INTO ai.audit_events(actor_id,object_id,scope_id,action,reason_code,request_id)
            VALUES (:actor,:document,:scope,:action,:reason,:request)
        """),
            {
                "actor": self.principal.user_id,
                "document": document,
                "scope": scope,
                "action": action,
                "reason": reason,
                "request": self.request_id,
            },
        )

    def _bump(self, scope):
        self.db.execute(
            text("UPDATE ai.corpus_revisions SET revision=revision+1 WHERE id=:id"), {"id": scope}
        )

    def _submission(self, version_id):
        row = (
            self.db.execute(
                text("""
            SELECT s.assignment_id, v.report_file_id, f.owner_id, f.sha256 AS checksum,
                   o.faculty_id, o.id AS offering_id, s.status, s.current_version_id
            FROM public.thesis_submission_versions v
            JOIN public.thesis_submissions s ON s.id=v.submission_id
            JOIN public.thesis_assignments a ON a.id=s.assignment_id
            JOIN public.course_offerings o ON o.id=a.offering_id
            JOIN public.files f ON f.id=v.report_file_id
            WHERE v.id=:id
        """),
                {"id": version_id},
            )
            .mappings()
            .one_or_none()
        )
        if not row:
            raise ParserError("SOURCE_NOT_FOUND")
        return row

    def submission_target(self, version_id: UUID, grant: Grant):
        row = self._submission(version_id)
        self._actor(row["faculty_id"], row["offering_id"])
        self._grant(row["checksum"], grant)
        self._lock(row["faculty_id"])
        return self._submission_target(version_id, row, grant)

    def add_submission(self, version_id: UUID, grant: Grant, *, historical=False):
        row = self._submission(version_id)
        scope_offering = None if historical else row["offering_id"]
        self._actor(row["faculty_id"], scope_offering)
        self._grant(row["checksum"], grant)
        self._lock(row["faculty_id"])
        if row["current_version_id"] != version_id or (historical and row["status"] != "VERIFIED"):
            raise ParserError("SOURCE_NOT_ELIGIBLE")
        target = self._submission_target(version_id, row, grant)
        return self._add(
            self._scope(row["faculty_id"], scope_offering),
            row["checksum"],
            grant,
            target=target,
            assignment=row["assignment_id"],
        )

    def _submission_target(self, version_id, row, grant):
        target = self.db.scalar(
            text("""
            INSERT INTO ai.targets(target_type,assignment_id,submission_version_id,file_id,owner_id,
                                   faculty_id,offering_id,checksum,processing_basis,policy_revision,expires_at)
            VALUES ('SUBMISSION_VERSION',:assignment_id,:version,:report_file_id,:owner_id,
                    :faculty_id,:offering_id,:checksum,'QA_FIXTURE',:policy,:expiry)
            ON CONFLICT (submission_version_id) DO NOTHING RETURNING id
        """),
            {
                **row,
                "version": version_id,
                "policy": grant.policy_revision,
                "expiry": grant.expires_at,
            },
        )
        if target is None:
            target = self.db.scalar(
                text("""
                SELECT id FROM ai.targets WHERE submission_version_id=:version AND checksum=:checksum
                AND policy_revision=:policy AND expires_at >= :expiry
            """),
                {
                    "version": version_id,
                    "checksum": row["checksum"],
                    "policy": grant.policy_revision,
                    "expiry": grant.expires_at,
                },
            )
        if target is None:
            raise ParserError("TARGET_CONFLICT")
        return target

    def add_seed(self, faculty_id: UUID, offering_id: UUID | None, file_id: UUID, grant: Grant):
        self._actor(faculty_id, offering_id)
        self._lock(faculty_id)
        if offering_id is not None and not self.db.scalar(
            text("""
            SELECT 1 FROM public.course_offerings WHERE id=:id AND faculty_id=:faculty
        """),
            {"id": offering_id, "faculty": faculty_id},
        ):
            raise ParserError("SCOPE_NOT_FOUND")
        checksum = self.db.scalar(
            text("""
            SELECT sha256 FROM public.files WHERE id=:id AND owner_id=:owner
        """),
            {"id": file_id, "owner": self.principal.user_id},
        )
        if not checksum:
            raise ParserError("SOURCE_NOT_FOUND")
        self._grant(checksum, grant)
        return self._add(self._scope(faculty_id, offering_id), checksum, grant, seed=file_id)

    def _add(self, scope, checksum, grant, *, target=None, assignment=None, seed=None):
        document = self.db.scalar(
            text("""
            INSERT INTO ai.documents(source_type,target_id,seed_file_id,assignment_id,scope_id,checksum,
               processing_basis,policy_revision,evidence_ref,confidentiality,expires_at)
            VALUES (:kind,:target,:seed,:assignment,:scope,:checksum,'QA_FIXTURE',:policy,:evidence,'INTERNAL',:expiry)
            ON CONFLICT DO NOTHING RETURNING id
        """),
            {
                "kind": "CORPUS_SEED" if seed else "SUBMISSION_VERSION",
                "target": target,
                "seed": seed,
                "assignment": assignment,
                "scope": scope,
                "checksum": checksum,
                "policy": grant.policy_revision,
                "evidence": grant.evidence_ref,
                "expiry": grant.expires_at,
            },
        )
        if document is None:
            raise ParserError("SOURCE_EXISTS")
        self._bump(scope)
        self._audit(document, scope, "SOURCE_ADDED", "QA_FIXTURE")
        return document

    def _source(self, document_id):
        row = (
            self.db.execute(
                text("""
            SELECT s.faculty_id,s.offering_id FROM ai.documents d
            JOIN ai.corpus_revisions s ON s.id=d.scope_id WHERE d.id=:id
        """),
                {"id": document_id},
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise ParserError("SOURCE_NOT_FOUND")
        self._actor(row["faculty_id"], row["offering_id"])
        self._lock(row["faculty_id"])
        return (
            self.db.execute(
                text("""
            SELECT d.*,s.scope,s.faculty_id,t.submission_version_id,t.expires_at AS target_expiry,
                   f.status AS file_status,f.scanned_at,f.sha256 AS file_checksum,
                   sub.current_version_id,sub.status AS submission_status
            FROM ai.documents d JOIN ai.corpus_revisions s ON s.id=d.scope_id
            LEFT JOIN ai.targets t ON t.id=d.target_id
            JOIN public.files f ON f.id=coalesce(t.file_id,d.seed_file_id)
            LEFT JOIN public.thesis_submissions sub ON sub.assignment_id=d.assignment_id
            WHERE d.id=:id FOR UPDATE OF d FOR SHARE OF f
        """),
                {"id": document_id},
            )
            .mappings()
            .one()
        )

    def stage(
        self,
        document_id: UUID,
        checksum: str,
        parsed: ParsedDocument,
        *,
        reserved_revision: int | None = None,
    ) -> int:
        row = self._source(document_id)
        self._require_source(row, checksum)
        if row["staged_revision"] is not None:
            raise ParserError("INDEX_ALREADY_STAGED")
        if not parsed.chunks or not parsed.eligible_tokens:
            raise ParserError("INCOMPLETE_INDEX")
        revision = reserved_revision or self.db.scalar(
            text("""
            INSERT INTO ai.document_index_revisions(document_id,index_revision)
            SELECT :id,coalesce(max(index_revision),0)+1
            FROM ai.document_index_revisions WHERE document_id=:id RETURNING index_revision
        """),
            {"id": document_id},
        )
        if reserved_revision is not None and not self.db.scalar(
            text("""
            SELECT :rev=max(index_revision) FROM ai.document_index_revisions WHERE document_id=:id
        """),
            {"id": document_id, "rev": reserved_revision},
        ):
            raise ParserError("INDEX_OBSOLETE")
        blocks = {block.id: block for block in parsed.blocks}
        records = []
        for index, chunk in enumerate(parsed.chunks):
            if not 0 <= chunk.start < chunk.end <= len(parsed.tokens):
                raise ParserError("INVALID_CHUNK")
            tokens = parsed.tokens[chunk.start : chunk.end]
            block = blocks[chunk.block]
            start, end = tokens[0].start, tokens[-1].end
            if any(
                t.block != block.id or not 0 <= start <= t.start < t.end <= end <= len(block.text)
                for t in tokens
            ):
                raise ParserError("INVALID_CHUNK")
            normalized = tuple(t.normalized for t in tokens)
            unaccented = tuple(t.unaccented for t in tokens)
            fingerprints = sorted(
                {
                    signed_fingerprint(value)
                    for channel in (normalized, unaccented)
                    for value, _ in winnow(channel, 0, len(channel))
                }
            )
            records.append(
                {
                    "id": document_id,
                    "rev": revision,
                    "idx": index,
                    "block": block.id,
                    "page": block.page,
                    "first": chunk.start,
                    "last": chunk.end,
                    "start": start,
                    "end": end,
                    "original": block.text[start:end],
                    "normalized": " ".join(normalized),
                    "unaccented": " ".join(unaccented),
                    "fingerprints": fingerprints,
                    "mapping": json.dumps([[t.start, t.end] for t in tokens]),
                }
            )
        self.db.execute(
            text("""
            INSERT INTO ai.document_chunks(document_id,index_revision,chunk_index,block_id,page,
                     token_start,token_end,char_start,char_end,original_text,normalized_text,unaccented_text,
                     token_mapping,fingerprints)
            VALUES (:id,:rev,:idx,:block,:page,:first,:last,:start,:end,:original,:normalized,
                    :unaccented,CAST(:mapping AS jsonb),CAST(:fingerprints AS bigint[]))
        """),
            records,
        )
        self.db.execute(
            text("""
            UPDATE ai.documents SET staged_revision=:rev,
              index_status=CASE WHEN active THEN 'READY' ELSE 'INDEXING' END WHERE id=:id
        """),
            {"id": document_id, "rev": revision},
        )
        self._bump(row["scope_id"])
        return revision

    def _require_source(self, row, checksum):
        QAParserSettings().require_checksum(checksum)
        now = self.db.scalar(text("SELECT clock_timestamp()"))
        if (
            row["checksum"] != checksum
            or row["file_checksum"] != checksum
            or row["file_status"] != "READY"
            or row["scanned_at"] is None
            or row["revoked_at"] is not None
            or row["expires_at"] <= now
            or (row["target_expiry"] and row["target_expiry"] <= now)
            or (row["target_id"] and row["current_version_id"] != row["submission_version_id"])
            or (
                row["target_id"]
                and row["scope"] == HISTORY
                and row["submission_status"] != "VERIFIED"
            )
        ):
            raise ParserError("SOURCE_NOT_ELIGIBLE")

    def publish(self, document_id: UUID, revision: int, checksum: str):
        row = self._source(document_id)
        self._require_source(row, checksum)
        if row["active"] and row["published_revision"] == revision:
            return
        if row["staged_revision"] != revision or not self.db.scalar(
            text("""
            SELECT EXISTS(SELECT 1 FROM ai.document_chunks WHERE document_id=:id AND index_revision=:rev)
                AND :rev=(SELECT max(index_revision) FROM ai.document_index_revisions WHERE document_id=:id)
        """),
            {"id": document_id, "rev": revision},
        ):
            raise ParserError("INDEX_NOT_READY")
        if row["assignment_id"] is not None:
            self.db.execute(
                text("""
                UPDATE ai.documents SET active=false WHERE scope_id=:scope AND assignment_id=:assignment
                AND id<>:id AND active
            """),
                {"scope": row["scope_id"], "assignment": row["assignment_id"], "id": document_id},
            )
        self.db.execute(
            text("""
            UPDATE ai.documents SET active=true,index_status='READY',published_revision=:rev,
              staged_revision=NULL WHERE id=:id
        """),
            {"id": document_id, "rev": revision},
        )
        self._bump(row["scope_id"])
        self._audit(document_id, row["scope_id"], "SOURCE_PUBLISHED", "INDEX_READY")

    def fail_index(self, document_id: UUID, *, partial=False):
        row = self._source(document_id)
        if (
            row["staged_revision"] is None
            and row["index_status"] != "PENDING"
            and not row["active"]
        ):
            raise ParserError("INVALID_SOURCE_STATE")
        state = "PARTIAL" if partial else "FAILED"
        self.db.execute(
            text("""
            UPDATE ai.documents SET staged_revision=NULL,
                index_status=CASE WHEN active THEN 'READY' ELSE :state END WHERE id=:id
        """),
            {"id": document_id, "state": state},
        )
        self._bump(row["scope_id"])
        self._audit(document_id, row["scope_id"], "INDEX_FAILED", state)

    def revoke(self, document_id: UUID, *, expired=False):
        row = self._source(document_id)
        if row["revoked_at"] is not None:
            return
        if expired and row["expires_at"] > self.db.scalar(text("SELECT clock_timestamp()")):
            raise ParserError("SOURCE_NOT_EXPIRED")
        self.db.execute(
            text("""
            UPDATE ai.documents SET active=false,index_status='REVOKED',staged_revision=NULL,
                revoked_at=clock_timestamp()
            WHERE id=:id
        """),
            {"id": document_id},
        )
        self._bump(row["scope_id"])
        self._audit(
            document_id,
            row["scope_id"],
            "SOURCE_EXPIRED" if expired else "SOURCE_REVOKED",
            "RETENTION_EXPIRED" if expired else "FACULTY_REVOKED",
        )

    def _target(self, target_id):
        target = (
            self.db.execute(
                text("""
            SELECT t.*, f.status AS file_status, f.scanned_at, f.sha256 AS file_checksum
            FROM ai.targets t JOIN public.files f ON f.id=t.file_id WHERE t.id=:id
        """),
                {"id": target_id},
            )
            .mappings()
            .one_or_none()
        )
        if target is None:
            raise ParserError("TARGET_NOT_FOUND")
        if target["target_type"] == "DRAFT" or (
            self.student_official and self.principal.user_id == target["owner_id"]
        ):
            lock_actor(self.db, self.principal)
            allowed = (
                self.principal.user_id == target["owner_id"]
                and self.principal.permits("STUDENT", target["faculty_id"], target["offering_id"])
                and self.db.scalar(
                    text("""
                SELECT EXISTS (
                    SELECT 1 FROM public.thesis_assignments a
                    JOIN public.course_enrollments e ON (e.id,e.offering_id)=(a.enrollment_id,a.offering_id)
                    JOIN public.course_offerings o ON o.id=a.offering_id
                    WHERE a.id=:id AND a.status='ACTIVE' AND e.student_id=:owner
                       AND o.id=:offering AND o.faculty_id=:faculty)
            """),
                    {
                        "id": target["assignment_id"],
                        "owner": target["owner_id"],
                        "offering": target["offering_id"],
                        "faculty": target["faculty_id"],
                    },
                )
            )
            if not allowed:
                raise ParserError("FORBIDDEN")
        else:
            self._actor(target["faculty_id"], target["offering_id"])
        self._lock(target["faculty_id"])
        policy = QAParserSettings()
        policy.require_checksum(target["checksum"])
        now = self.db.scalar(text("SELECT clock_timestamp()"))
        if (
            target["expires_at"] <= now
            or target["file_status"] != "READY"
            or target["scanned_at"] is None
            or target["file_checksum"] != target["checksum"]
        ):
            raise ParserError("TARGET_NOT_ELIGIBLE")
        return target, policy, now

    def snapshot(self, target_id: UUID, config_hash: str, expires_at: datetime):
        target, policy, now = self._target(target_id)
        expiry = min(expires_at, target["expires_at"], policy.effective_expires_at)
        if expiry <= now:
            raise ParserError("SNAPSHOT_EXPIRED")
        active = self._scope(target["faculty_id"], target["offering_id"])
        historical = self._scope(target["faculty_id"], None)
        return self.db.scalar(
            text("""
            WITH candidates AS MATERIALIZED (
                SELECT d.id,d.target_id,d.scope_id,d.published_revision,d.checksum,d.expires_at,d.active,
                       d.index_status,d.staged_revision,t.expires_at AS target_expiry
                FROM ai.documents d
                LEFT JOIN ai.targets t ON t.id=d.target_id
                LEFT JOIN public.thesis_submissions sub ON sub.assignment_id=d.assignment_id
                JOIN public.files f ON f.id=coalesce(d.seed_file_id,t.file_id)
                WHERE d.scope_id IN (:active,:historical) AND d.revoked_at IS NULL
                  AND d.expires_at>:now AND (CAST(:allow_all AS boolean) OR d.checksum=ANY(CAST(:allow AS text[])))
                  AND f.status='READY' AND f.scanned_at IS NOT NULL AND f.sha256=d.checksum
                  AND (t.id IS NULL OR (t.assignment_id<>:assignment AND t.expires_at>:now
                    AND (t.owner_id<>:owner OR t.offering_id<>:offering)
                    AND (d.active OR t.submission_version_id=sub.current_version_id)))
            ), selected AS (
                SELECT DISTINCT ON (coalesce(target_id,id)) * FROM candidates WHERE active
                ORDER BY coalesce(target_id,id),(scope_id=:active) DESC,id
            ), snapshot AS (
                INSERT INTO ai.corpus_snapshots(target_id,active_scope_id,historical_scope_id,
                    active_revision,historical_revision,config_hash,policy_revision,
                    eligible_count,pending_count,failed_count,expires_at)
                SELECT :target,a.id,h.id,a.revision,h.revision,:config,:policy,
                    (SELECT count(*) FROM selected),
                    (SELECT count(*) FROM candidates WHERE index_status IN ('PENDING','INDEXING')
                        OR staged_revision IS NOT NULL),
                    (SELECT count(*) FROM candidates WHERE index_status IN ('PARTIAL','FAILED')),
                    LEAST(:expiry,(SELECT min(LEAST(expires_at,target_expiry)) FROM selected))
                FROM ai.corpus_revisions a CROSS JOIN ai.corpus_revisions h
                WHERE a.id=:active AND h.id=:historical RETURNING id
            ), membership AS (
                INSERT INTO ai.snapshot_members(snapshot_id,document_id,index_revision,checksum)
                SELECT snapshot.id,c.id,c.published_revision,c.checksum
                FROM snapshot CROSS JOIN selected c
            )
            SELECT id FROM snapshot
        """),
            {
                "target": target_id,
                "active": active,
                "historical": historical,
                "expiry": expiry,
                "now": now,
                "assignment": target["assignment_id"],
                "owner": target["owner_id"],
                "offering": target["offering_id"],
                "config": config_hash,
                "policy": target["policy_revision"],
                "allow": sorted(policy.ai_parser_qa_checksums),
                "allow_all": policy.ai_allow_all_dev_files,
            },
        )

    def member_ids(self, target_id: UUID, snapshot_id: UUID):
        _, policy, now = self._target(target_id)
        row = (
            self.db.execute(
                text("""
            SELECT s.expires_at,
                s.active_revision=a.revision AND s.historical_revision=h.revision AS revisions_match,
                (SELECT array_agg(m.document_id ORDER BY m.document_id)
                    FROM ai.snapshot_members m WHERE m.snapshot_id=s.id) AS members,
                EXISTS (
                    SELECT 1 FROM ai.snapshot_members m
                    JOIN ai.documents d ON d.id=m.document_id
                    LEFT JOIN ai.targets t ON t.id=d.target_id
                    JOIN public.files f ON f.id=coalesce(d.seed_file_id,t.file_id)
                    WHERE m.snapshot_id=s.id AND (
                        d.revoked_at IS NOT NULL OR NOT d.active OR d.expires_at<=:now
                        OR t.expires_at<=:now OR f.status<>'READY' OR f.scanned_at IS NULL
                        OR f.sha256<>m.checksum OR (NOT CAST(:allow_all AS boolean) AND NOT m.checksum=ANY(CAST(:allow AS text[])))
                        OR d.published_revision<>m.index_revision)
                ) AS invalid_member
            FROM ai.corpus_snapshots s
            JOIN ai.corpus_revisions a ON a.id=s.active_scope_id
            JOIN ai.corpus_revisions h ON h.id=s.historical_scope_id
            WHERE s.id=:id AND s.target_id=:target
        """),
                {
                    "id": snapshot_id,
                    "target": target_id,
                    "now": now,
                    "allow": sorted(policy.ai_parser_qa_checksums),
                    "allow_all": policy.ai_allow_all_dev_files,
                },
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise ParserError("SNAPSHOT_NOT_FOUND")
        if row["expires_at"] <= now or not row["revisions_match"] or row["invalid_member"]:
            raise ParserError("SNAPSHOT_STALE")
        return tuple(row["members"] or ())
