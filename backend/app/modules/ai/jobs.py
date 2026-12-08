"""PostgreSQL queue. All public methods participate in the caller's transaction."""

import hashlib
import json
import random
from uuid import UUID, uuid4

from sqlalchemy import text

from app.core.permissions import Principal, lock_actor
from app.modules.ai.corpus import Corpus, require_qa
from app.modules.ai.document import ParserError
from app.modules.ai.lexical import REVISION
from app.modules.ai.parser import QAParserSettings
from app.modules.files.validation import MIMES, RULES

LEASE_SECONDS = 60
DEPENDENCY_SECONDS = 600
TRANSIENT = {
    "PARSER_BUSY",
    "PARSER_TIMEOUT",
    "PARSER_UNAVAILABLE",
    "STORAGE_UNAVAILABLE",
    "SCANNER_UNAVAILABLE",
    "SNAPSHOT_STALE",
    "DATABASE_UNAVAILABLE",
}
CLEAR_LEASE = (
    "lease_token=NULL,lease_owner=NULL,lease_expires_at=NULL,heartbeat_at=NULL,progress=NULL"
)


def profile_hash(check_scope: str = "INTERNAL"):
    settings = QAParserSettings()
    options = {
        "engine": REVISION,
        "tokenizer": "unicode-orthographic-v1",
        "normalization": "vi-nfc-v1",
        "exclude_citations": settings.ai_exclude_quoted_citations,
        "semantic": settings.ai_semantic_enabled,
        "semantic_provider": settings.ai_semantic_provider if settings.ai_semantic_enabled else None,
    }
    if check_scope != "INTERNAL":
        options["check_scope"] = check_scope
    return hashlib.sha256(json.dumps(options, sort_keys=True).encode()).hexdigest()


class LeaseLost(Exception):
    pass


class Jobs:
    def __init__(self, db):
        require_qa(db)
        self.db = db

    def _identity(self, principal, action, key, args):
        if not 1 <= len(key) <= 128:
            raise ParserError("INVALID_IDEMPOTENCY_KEY")
        namespace = f"{principal.user_id}:{action}:{key}".encode()
        return hashlib.sha256(namespace).hexdigest(), hashlib.sha256(
            json.dumps(args, default=str, sort_keys=True).encode()
        ).hexdigest()

    def _replay(self, identity, payload):
        row = self.db.execute(
            text("""
            SELECT id,payload_hash FROM ai.jobs WHERE idempotency_key=:key
        """),
            {"key": identity},
        ).one_or_none()
        if row and row.payload_hash != payload:
            raise ParserError("IDEMPOTENCY_CONFLICT")
        return row.id if row else None

    def _budget(self, actor, faculty):
        # Serialize queue budget checks and new reservations across producer processes.
        self.db.execute(text("SELECT pg_advisory_xact_lock(41770104)"))
        depth, own, burst, faculty_depth = self.db.execute(
            text("""
            SELECT count(*) FILTER (WHERE status IN ('QUEUED','RUNNING')),
                count(*) FILTER (WHERE requested_by=:actor AND status IN ('QUEUED','RUNNING')),
                count(*) FILTER (WHERE requested_by=:actor AND j.created_at>clock_timestamp()-interval '1 minute'),
                count(*) FILTER (WHERE status IN ('QUEUED','RUNNING')
                    AND coalesce(t.faculty_id,s.faculty_id)=:faculty)
            FROM ai.jobs j
            LEFT JOIN ai.targets t ON t.id=j.target_id
            LEFT JOIN ai.documents d ON d.id=j.document_id
            LEFT JOIN ai.corpus_revisions s ON s.id=d.scope_id
            WHERE status IN ('QUEUED','RUNNING')
                OR (requested_by=:actor AND j.created_at>clock_timestamp()-interval '1 minute')
        """),
            {"actor": actor, "faculty": faculty},
        ).one()
        if depth >= 200 or own >= 50 or burst >= 50 or faculty_depth >= 100:
            raise ParserError("QUEUE_LIMIT")

    def _insert(
        self,
        principal,
        identity,
        payload,
        checksum,
        trigger,
        *,
        target=None,
        document=None,
        revision=None,
        generation=None,
        dependency=None,
        check_scope="INTERNAL",
    ):
        return self.db.scalar(
            text("""
            INSERT INTO ai.jobs(job_type,target_id,document_id,index_revision,generation,
                trigger_kind,check_scope,checksum,config_hash,profile,requested_by,request_session_id,
                request_authz_version,depends_on,dependency_deadline,idempotency_key,payload_hash,priority)
            VALUES (:kind,:target,:document,:revision,:generation,:trigger,:check_scope,:checksum,:config,
                'LEXICAL_QA',:actor,:session,:authz,:dependency,
                CASE WHEN CAST(:dependency AS uuid) IS NOT NULL
                    THEN clock_timestamp() + make_interval(secs=>:timeout) END,:key,:payload,:priority)
            RETURNING id
        """),
            {
                "kind": "INDEX_DOCUMENT" if document else "CHECK_SIMILARITY",
                "target": target,
                "document": document,
                "revision": revision,
                "generation": generation,
                "trigger": trigger,
                "check_scope": check_scope,
                "checksum": checksum,
                "config": profile_hash(check_scope=check_scope),
                "actor": principal.user_id,
                "session": principal.session_id,
                "authz": principal.authz_version,
                "dependency": dependency,
                "timeout": DEPENDENCY_SECONDS,
                "key": identity,
                "payload": payload,
                "priority": 10 if trigger == "DRAFT" else 20,
            },
        )

    def enqueue_index(self, principal: Principal, document_id: UUID, key: str):
        corpus = Corpus(self.db, principal, uuid4())
        source = corpus._source(document_id)
        checksum = source["checksum"]
        corpus._require_source(source, checksum)
        identity, payload = self._identity(principal, "INDEX", key, (document_id, checksum))
        if previous := self._replay(identity, payload):
            return previous
        if source["staged_revision"] or self.db.scalar(
            text("""
            SELECT EXISTS(SELECT 1 FROM ai.jobs WHERE document_id=:id AND status IN ('QUEUED','RUNNING'))
        """),
            {"id": document_id},
        ):
            raise ParserError("INDEX_ALREADY_QUEUED")
        self._budget(principal.user_id, source["faculty_id"])
        revision = self.db.scalar(
            text("""
            INSERT INTO ai.document_index_revisions(document_id,index_revision)
            SELECT :id,coalesce(max(index_revision),0)+1 FROM ai.document_index_revisions
            WHERE document_id=:id RETURNING index_revision
        """),
            {"id": document_id},
        )
        return self._insert(
            principal, identity, payload, checksum, "INDEX", document=document_id, revision=revision
        )

    def enqueue_check(
        self,
        principal: Principal,
        target_id: UUID,
        key: str,
        *,
        trigger="RECHECK",
        dependency=None,
        check_scope="INTERNAL",
    ):
        corpus = Corpus(self.db, principal, uuid4())
        target, _, _ = corpus._target(target_id)
        return self._enqueue_check_for_target(
            principal, target, key, trigger, dependency, check_scope=check_scope
        )

    def enqueue_submission(
        self,
        principal: Principal,
        version_id: UUID,
        grant,
        *,
        check_scope: str | None = None,
    ):
        corpus = Corpus(self.db, principal, uuid4(), student_official=True)
        row = corpus._submission(version_id)
        if row["owner_id"] != principal.user_id or not principal.permits(
            "STUDENT", row["faculty_id"], row["offering_id"]
        ):
            raise ParserError("FORBIDDEN")
        corpus._grant(row["checksum"], grant)
        corpus._lock(row["faculty_id"])
        target_id = corpus._submission_target(version_id, row, grant)
        target, _, _ = corpus._target(target_id)
        scope = check_scope or QAParserSettings().ai_default_official_scope
        return self._enqueue_check_for_target(
            principal, target, str(version_id), "AUTO", None, check_scope=scope
        )

    def enqueue_precheck(self, principal: Principal, assignment_id: UUID, file_id: UUID, key: str):
        """Reserve a draft attempt only after session, assignment, deadline and file checks."""
        lock_actor(self.db, principal)
        row = (
            self.db.execute(
                text("""
            SELECT a.id AS assignment_id,o.id AS offering_id,o.faculty_id,e.student_id,
                   f.id AS file_id,f.sha256 AS checksum,a.status, o.thesis_submission_deadline,
                   f.status AS file_status,f.scanned_at,f.mime_type,f.size_bytes
            FROM public.thesis_assignments a JOIN public.course_offerings o ON o.id=a.offering_id
            JOIN public.course_enrollments e ON e.id=a.enrollment_id
            JOIN public.files f ON f.id=:file AND f.owner_id=e.student_id
            WHERE a.id=:assignment AND e.student_id=:actor
        """),
                {"file": file_id, "assignment": assignment_id, "actor": principal.user_id},
            )
            .mappings()
            .one_or_none()
        )
        if not row or not principal.permits("STUDENT", row["faculty_id"], row["offering_id"]):
            raise ParserError("FORBIDDEN")
        policy = QAParserSettings()
        if not policy.ai_student_precheck_enabled:
            raise ParserError("NOT_ENABLED")
        policy.require_checksum(row["checksum"])
        identity, payload = self._identity(
            principal, "DRAFT", key, (assignment_id, file_id, row["checksum"])
        )
        if previous := self._replay(identity, payload):
            return previous
        if row["file_status"] != "READY" or not row["scanned_at"]:
            raise ParserError("FILE_NOT_READY")
        if row["mime_type"] not in {MIMES[".docx"], MIMES[".pdf"]}:
            raise ParserError("UNSUPPORTED_MIME")
        if not 0 < row["size_bytes"] <= RULES["REPORT"][1]:
            raise ParserError("FILE_SIZE")
        deadline = row["thesis_submission_deadline"]
        if (
            row["status"] != "ACTIVE"
            or deadline is None
            or deadline <= self.db.scalar(text("SELECT clock_timestamp()"))
        ):
            raise ParserError("PRECHECK_CLOSED")
        self._budget(principal.user_id, row["faculty_id"])
        quota = {"assignment": assignment_id, "owner": principal.user_id}
        self.db.execute(
            text("""
            INSERT INTO ai.precheck_quota(assignment_id,owner_id) VALUES (:assignment,:owner)
            ON CONFLICT DO NOTHING
        """),
            quota,
        )
        reserved = self.db.scalar(
            text("""
            UPDATE ai.precheck_quota SET reserved=reserved+1
            WHERE assignment_id=:assignment AND owner_id=:owner AND reserved+charged<attempt_limit
            RETURNING reserved
        """),
            quota,
        )
        if reserved is None:
            raise ParserError("QUOTA_EXHAUSTED")
        target_id = self.db.scalar(
            text("""
            INSERT INTO ai.targets(target_type,assignment_id,file_id,owner_id,faculty_id,offering_id,
                checksum,processing_basis,policy_revision,expires_at)
            VALUES ('DRAFT',:assignment_id,:file_id,:student_id,:faculty_id,:offering_id,
                :checksum,'QA_FIXTURE','synthetic-qa-v1',:expiry)
            RETURNING id
        """),
            {**row, "expiry": policy.effective_expires_at},
        )
        job_id = self._insert(
            principal, identity, payload, row["checksum"], "DRAFT", target=target_id, generation=1
        )
        self.db.execute(
            text("""
            INSERT INTO ai.precheck_ledger(job_id,assignment_id,owner_id,state)
            VALUES (:job,:assignment,:owner,'RESERVED')
        """),
            {"job": job_id, **quota},
        )
        return job_id

    def _enqueue_check_for_target(
        self, principal, target, key, trigger, dependency, *, check_scope="INTERNAL"
    ):
        if trigger not in {"AUTO", "RECHECK", "RECONCILE"} or target["target_type"] == "DRAFT":
            raise ParserError("INVALID_TRIGGER")
        if check_scope not in {"INTERNAL", "EXTERNAL", "FULL"}:
            raise ParserError("INVALID_SCOPE")
        target_id, checksum = target["id"], target["checksum"]
        identity_args = (
            (target_id, dependency, checksum)
            if check_scope == "INTERNAL"
            else (target_id, dependency, checksum, check_scope)
        )
        identity, payload = self._identity(principal, trigger, key, identity_args)
        if previous := self._replay(identity, payload):
            return previous
        if trigger == "AUTO":
            previous = self.db.scalar(
                text("""
                SELECT id FROM ai.jobs WHERE target_id=:id AND trigger_kind='AUTO' AND config_hash=:config
            """),
                {"id": target_id, "config": profile_hash(check_scope=check_scope)},
            )
            if previous:
                return previous
        if trigger == "RECHECK" and self.db.scalar(
            text("""
            SELECT EXISTS (SELECT 1 FROM ai.jobs WHERE target_id=:id AND trigger_kind='RECHECK'
                AND created_at > clock_timestamp()-interval '5 minutes')
        """),
            {"id": target_id},
        ):
            raise ParserError("RECHECK_COOLDOWN")
        if dependency and not self.db.scalar(
            text("""
            SELECT EXISTS(SELECT 1 FROM ai.jobs j JOIN ai.documents d ON d.id=j.document_id
                WHERE j.id=:job AND j.job_type='INDEX_DOCUMENT' AND d.target_id=:target)
        """),
            {"job": dependency, "target": target_id},
        ):
            raise ParserError("INVALID_DEPENDENCY")
        self._budget(principal.user_id, target["faculty_id"])
        generation = self.db.scalar(
            text("""
            SELECT coalesce(max(generation),0)+1 FROM ai.jobs WHERE target_id=:id
        """),
            {"id": target_id},
        )
        return self._insert(
            principal,
            identity,
            payload,
            checksum,
            trigger,
            target=target_id,
            generation=generation,
            dependency=dependency,
            check_scope=check_scope,
        )

    def claim(self, worker: UUID):
        if not QAParserSettings().ai_plagiarism_enabled:
            return None
        return (
            self.db.execute(
                text("""
            WITH selected AS (
                SELECT j.id FROM ai.jobs j LEFT JOIN ai.jobs dep ON dep.id=j.depends_on
                WHERE j.status='QUEUED' AND j.next_run_at<=clock_timestamp()
                    AND j.attempts<j.max_attempts AND j.request_session_id IS NOT NULL
                    AND (j.depends_on IS NULL OR (dep.status='SUCCEEDED'
                        AND dep.finished_at<=j.dependency_deadline))
                ORDER BY j.priority DESC,j.next_run_at,j.id FOR UPDATE OF j SKIP LOCKED LIMIT 1
            )
            UPDATE ai.jobs j SET status='RUNNING',attempts=j.attempts+1,
                lease_token=gen_random_uuid(),lease_owner=:worker,heartbeat_at=clock_timestamp(),
                lease_expires_at=clock_timestamp()+make_interval(secs=>:seconds),progress='CLAIMED',
                error_code=NULL
            FROM selected WHERE j.id=selected.id RETURNING j.*
        """),
                {"worker": str(worker), "seconds": LEASE_SECONDS},
            )
            .mappings()
            .one_or_none()
        )

    def heartbeat(self, job, progress):
        return (
            self.db.execute(
                text("""
            UPDATE ai.jobs SET heartbeat_at=clock_timestamp(),progress=:progress,
                lease_expires_at=clock_timestamp()+make_interval(secs=>:seconds)
            WHERE id=:id AND status='RUNNING' AND lease_token=:token AND lease_expires_at>clock_timestamp()
        """),
                {
                    "id": job["id"],
                    "token": job["lease_token"],
                    "progress": progress,
                    "seconds": LEASE_SECONDS,
                },
            ).rowcount
            == 1
        )

    def fence(self, job):
        row = (
            self.db.execute(
                text("""
            SELECT * FROM ai.jobs WHERE id=:id AND status='RUNNING' AND lease_token=:token
                AND lease_expires_at>clock_timestamp() FOR UPDATE
        """),
                {"id": job["id"], "token": job["lease_token"]},
            )
            .mappings()
            .one_or_none()
        )
        if not row:
            raise LeaseLost()
        return row

    def _settle(self, job_id, charge, reason):
        row = (
            self.db.execute(
                text("""
            UPDATE ai.precheck_ledger SET state=:state,settled_at=clock_timestamp(),reason_code=:reason
            WHERE job_id=:id AND state='RESERVED' RETURNING assignment_id,owner_id
        """),
                {"id": job_id, "state": "CHARGED" if charge else "RELEASED", "reason": reason},
            )
            .mappings()
            .one_or_none()
        )
        if row:
            self.db.execute(
                text("""
                UPDATE ai.precheck_quota SET reserved=reserved-1,charged=charged+:charge
                WHERE assignment_id=:assignment_id AND owner_id=:owner_id
            """),
                {**row, "charge": int(charge)},
            )

    def _end(self, job_id, status, code, charge=False):
        self.db.execute(
            text(f"""
            UPDATE ai.jobs SET status=:status,error_code=:error,finished_at=clock_timestamp(),{CLEAR_LEASE}
            WHERE id=:id
        """),
            {"status": status, "error": code, "id": job_id},
        )
        self._settle(job_id, charge, code or "REPORT_READY")

    def finish(self, job, status, *, useful=False):
        if status not in {"SUCCEEDED", "PARTIAL"}:
            raise ValueError("Invalid completion status")
        row = self.fence(job)
        self._end(row["id"], status, None, useful)

    def _retry(self, row, code):
        seconds = min(30, 10 * 2 ** (row["attempts"] - 1)) * random.uniform(0.8, 1.2)
        self.db.execute(
            text(f"""
            UPDATE ai.jobs SET status='QUEUED',error_code=:code,
                next_run_at=clock_timestamp()+make_interval(secs=>:backoff),{CLEAR_LEASE} WHERE id=:id
        """),
            {"id": row["id"], "code": code, "backoff": seconds},
        )

    def fail(self, job, code):
        row = self.fence(job)
        if code in TRANSIENT and row["attempts"] < row["max_attempts"]:
            self._retry(row, code)
        else:
            self._end(row["id"], "FAILED", code)
            self._mark_failed_index(row)

    def _mark_failed_index(self, row):
        if row["document_id"]:
            faculty = self.db.scalar(
                text("""
                SELECT s.faculty_id FROM ai.documents d JOIN ai.corpus_revisions s ON s.id=d.scope_id
                WHERE d.id=:id
            """),
                {"id": row["document_id"]},
            )
            self.db.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,41770102))"),
                {"scope": f"datn-ai-corpus:{faculty}"},
            )
            # Preserve a usable older published revision if its re-index failed.
            self.db.execute(
                text("""
                WITH changed AS (
                    UPDATE ai.documents SET index_status='FAILED'
                    WHERE id=:document_id AND index_status='PENDING' RETURNING scope_id
                )
                UPDATE ai.corpus_revisions SET revision=revision+1
                WHERE id IN (SELECT scope_id FROM changed)
            """),
                {"document_id": row["document_id"]},
            )

    def cancel(self, principal: Principal, job_id: UUID):
        row = (
            self.db.execute(
                text("""
            SELECT * FROM ai.jobs WHERE id=:id AND requested_by=:actor FOR UPDATE
        """),
                {"id": job_id, "actor": principal.user_id},
            )
            .mappings()
            .one_or_none()
        )
        lock_actor(self.db, principal)
        if not row or not principal.has_role(
            "STUDENT" if row["trigger_kind"] == "DRAFT" else "FACULTY"
        ):
            raise ParserError("FORBIDDEN")
        if row["document_id"]:
            Corpus(self.db, principal, uuid4())._source(row["document_id"])
        elif row["trigger_kind"] != "DRAFT":
            scope = self.db.execute(
                text("""
                SELECT faculty_id,offering_id FROM ai.targets WHERE id=:id
            """),
                {"id": row["target_id"]},
            ).one()
            if not principal.permits("FACULTY", scope.faculty_id, scope.offering_id):
                raise ParserError("FORBIDDEN")
        if row["status"] in {"QUEUED", "RUNNING"}:
            self._end(job_id, "CANCELLED", "CANCELLED_BY_REQUESTER")
            self._mark_failed_index(row)
        return row["status"] in {"QUEUED", "RUNNING"}

    def reap(self):
        """Requeue expired leases, settle terminal failures and bound dependency waiting."""
        rows = (
            self.db.execute(
                text("""
            SELECT j.*, dep.status AS dependency_status FROM ai.jobs j LEFT JOIN ai.jobs dep ON dep.id=j.depends_on
            WHERE (j.status='RUNNING' AND j.lease_expires_at<=clock_timestamp())
                OR (j.status='QUEUED' AND (
                    j.request_session_id IS NULL OR
                    (j.depends_on IS NOT NULL AND (
                        dep.status IN ('FAILED','CANCELLED','PARTIAL') OR
                        (coalesce(j.dependency_deadline,j.created_at)<=clock_timestamp()
                         AND NOT coalesce(dep.status='SUCCEEDED'
                             AND dep.finished_at<=j.dependency_deadline,false))))))
            ORDER BY j.created_at,j.id FOR UPDATE OF j SKIP LOCKED LIMIT 1
        """)
            )
            .mappings()
            .all()
        )
        for row in rows:
            if row["status"] == "RUNNING" and row["attempts"] < row["max_attempts"]:
                self._retry(row, "LEASE_EXPIRED")
                continue
            code = (
                "LEASE_EXPIRED"
                if row["status"] == "RUNNING"
                else (
                    "AUTHORITY_MISSING"
                    if row["request_session_id"] is None
                    else "DEPENDENCY_FAILED"
                    if row["dependency_status"] in {"FAILED", "CANCELLED", "PARTIAL"}
                    else "DEPENDENCY_TIMEOUT"
                )
            )
            self._end(row["id"], "FAILED", code)
            self._mark_failed_index(row)
        return len(rows)
