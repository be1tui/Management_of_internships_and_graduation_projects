"""Write-side API transactions and read-side operational projections."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.encoders import jsonable_encoder
from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.ai.access import (
    DETAIL_ROLES,
    assignment,
    enabled,
    missing,
    offering_scope,
    require_role,
    role_for,
    version_scope,
)
from app.modules.ai.corpus import Corpus, Grant
from app.modules.ai.document import ParserError
from app.modules.ai.jobs import TRANSIENT, Jobs, profile_hash
from app.modules.ai.parser import QAParserSettings
from app.modules.ai.reports import fetch_report, summary_job, target_allowed
from app.modules.files.validation import MIMES, RULES

REVIEW_ROLES = {
    "STUDENT_EXPLANATION": "STUDENT",
    "ADVISOR_COMMENT": "ADVISOR",
    "REVIEWER_COMMENT": "REVIEWER",
    "FACULTY_CONCLUSION": "FACULTY",
}
ERROR_MAP = {
    "NOT_ENABLED": 403,
    "POLICY_BLOCKED": 403,
    "FORBIDDEN": 403,
    "SOURCE_NOT_FOUND": 404,
    "SCOPE_NOT_FOUND": 404,
    "TARGET_NOT_FOUND": 404,
    "FILE_SIZE": 422,
    "UNSUPPORTED_MIME": 422,
    "QUEUE_LIMIT": 429,
    "RECHECK_COOLDOWN": 429,
}
JOB_SCOPE = """
SELECT j.*,t.assignment_id,t.submission_version_id,t.owner_id,a.advisor_id,
       coalesce(t.faculty_id,s.faculty_id) AS faculty_id,
       coalesce(t.offering_id,s.offering_id) AS offering_id
FROM ai.jobs j LEFT JOIN ai.targets t ON t.id=j.target_id
LEFT JOIN public.thesis_assignments a ON a.id=t.assignment_id
LEFT JOIN ai.documents d ON d.id=j.document_id
LEFT JOIN ai.corpus_revisions s ON s.id=d.scope_id
"""


def domain_error(exc):
    code = str(exc)
    status = ERROR_MAP.get(code, 409)
    details = {"retry_after": 300 if code == "RECHECK_COOLDOWN" else 60} if status == 429 else None
    return DomainError(status, code, "Không thể thực hiện thao tác kiểm tra tương đồng", details)


def audit(db, principal, action, object_id, reason=None):
    db.execute(
        text("""
        INSERT INTO ai.api_events(actor_id,action,object_id,reason)
        VALUES (:actor,:action,:id,:reason)
    """),
        {"actor": principal.user_id, "action": action, "id": object_id, "reason": reason},
    )


def idempotent(db, principal, action, key, args, perform):
    if not key or not 1 <= len(key) <= 128:
        raise DomainError(
            422, "IDEMPOTENCY_KEY_REQUIRED", "Cần Idempotency-Key dài 1 đến 128 ký tự"
        )
    params = {
        "actor": principal.user_id,
        "action": action,
        "key": hashlib.sha256(key.encode()).hexdigest(),
        "payload": hashlib.sha256(
            json.dumps(jsonable_encoder(args), sort_keys=True).encode()
        ).hexdigest(),
    }
    inserted = db.scalar(
        text("""
        INSERT INTO ai.requests(actor_id,action,key_hash,payload_hash)
        VALUES (:actor,:action,:key,:payload)
        ON CONFLICT DO NOTHING RETURNING actor_id
    """),
        params,
    )
    if inserted is None:
        row = db.execute(
            text("""
            SELECT payload_hash,outcome FROM ai.requests
            WHERE actor_id=:actor AND action=:action AND key_hash=:key
        """),
            params,
        ).one()
        if row.payload_hash != params["payload"]:
            raise DomainError(409, "IDEMPOTENCY_CONFLICT", "Khóa đã được dùng cho nội dung khác")
        return row.outcome
    data = jsonable_encoder(perform())
    db.execute(
        text("""
        UPDATE ai.requests SET outcome=CAST(:outcome AS jsonb)
        WHERE actor_id=:actor AND action=:action AND key_hash=:key
    """),
        {**params, "outcome": json.dumps(data)},
    )
    return data


def _target_expires_at(db, version_id, policy: QAParserSettings):
    expiry = policy.effective_expires_at
    existing = db.scalar(
        text("SELECT expires_at FROM ai.targets WHERE submission_version_id=:version"),
        {"version": version_id},
    )
    if existing is not None and expiry is not None:
        return min(expiry, existing)
    return expiry


def maybe_enqueue_submission(db, principal, version_id, file_id):
    config = QAParserSettings()
    if not config.ai_plagiarism_enabled or not config.ai_auto_check_on_submit:
        return None
    try:
        enabled(db)
    except DomainError as exc:
        if exc.code == "POLICY_BLOCKED":
            return {"state": "POLICY_BLOCKED"}
        raise
    checksum = db.scalar(text("SELECT sha256 FROM public.files WHERE id=:id"), {"id": file_id})
    try:
        config.require_checksum(checksum)
    except ParserError:
        return {"state": "POLICY_BLOCKED"}
    try:
        job_id = Jobs(db).enqueue_submission(
            principal, version_id, Grant("QA_ALLOWLIST", config.effective_expires_at)
        )
    except ParserError as exc:
        raise domain_error(exc) from None
    return {"state": "QUEUED", "job_id": job_id}


def maybe_index_verified_submission(db, principal, version_id):
    """Index only final Faculty-verified thesis submissions into the plagiarism corpus."""
    config = QAParserSettings()
    if not config.ai_plagiarism_enabled or not config.ai_auto_index_on_verify:
        return None
    try:
        enabled(db)
    except DomainError as exc:
        if exc.code == "POLICY_BLOCKED":
            return {"state": "POLICY_BLOCKED"}
        raise
    row = (
        db.execute(
            text("""
        SELECT v.id AS version_id, s.status AS submission_status, s.current_version_id,
               o.faculty_id, o.id AS offering_id,
               f.sha256 AS checksum, f.status AS file_status, f.scanned_at, f.mime_type, f.size_bytes
        FROM public.thesis_submission_versions v
        JOIN public.thesis_submissions s ON s.id = v.submission_id
        JOIN public.thesis_assignments a ON a.id = s.assignment_id
        JOIN public.course_offerings o ON o.id = a.offering_id
        JOIN public.files f ON f.id = v.report_file_id
        WHERE v.id = :id
    """),
            {"id": version_id},
        )
        .mappings()
        .one_or_none()
    )
    if (
        row is None
        or row["submission_status"] != "VERIFIED"
        or row["current_version_id"] != version_id
        or row["file_status"] != "READY"
        or row["scanned_at"] is None
        or row["mime_type"] not in {MIMES[".pdf"], MIMES[".docx"]}
        or not 0 < row["size_bytes"] <= RULES["REPORT"][1]
    ):
        return {"state": "SKIPPED"}
    try:
        config.require_checksum(row["checksum"])
    except ParserError:
        return {"state": "POLICY_BLOCKED"}
    historical = principal.permits("FACULTY", row["faculty_id"], None)
    if not historical and not principal.permits("FACULTY", row["faculty_id"], row["offering_id"]):
        return {"state": "SKIPPED"}
    expires_at = _target_expires_at(db, version_id, config)
    if expires_at is None:
        return {"state": "POLICY_BLOCKED"}
    try:
        with db.begin_nested():
            corpus = Corpus(db, principal, uuid4())
            doc_id = corpus.add_submission(
                version_id,
                Grant("VERIFIED_SUBMISSION", expires_at),
                historical=historical,
            )
            job_id = Jobs(db).enqueue_index(principal, doc_id, f"verified:{version_id}")
    except ParserError as exc:
        if str(exc) in {"SOURCE_EXISTS", "INDEX_ALREADY_QUEUED"}:
            return {"state": "ALREADY_INDEXED"}
        raise domain_error(exc) from None
    return {
        "state": "QUEUED",
        "document_id": doc_id,
        "index_job_id": job_id,
        "scope": "CORPUS_HISTORICAL" if historical else "ACTIVE_WITHIN_OFFERING",
    }


def quota(db, assignment_id, principal):
    row = db.execute(
        text("""
        SELECT attempt_limit,reserved,charged FROM ai.precheck_quota
        WHERE assignment_id=:id AND owner_id=:owner
    """),
        {"id": assignment_id, "owner": principal.user_id},
    ).one_or_none()
    limit, reserved, charged = row if row else (2, 0, 0)
    return {
        "limit": limit,
        "reserved": reserved,
        "charged": charged,
        "remaining": limit - reserved - charged,
    }


def prechecks(db, principal, assignment_id, page):
    policy = enabled(db)
    require_role(principal, "STUDENT")
    scope = assignment(db, assignment_id)
    role_for(db, principal, scope, None, roles=("STUDENT",))
    args = {
        "assignment": assignment_id,
        "actor": principal.user_id,
        "allow": list(policy.ai_parser_qa_checksums),
        "allow_all": policy.ai_allow_all_dev_files,
    }
    clauses = """
        FROM ai.jobs j JOIN ai.targets t ON t.id=j.target_id
        WHERE t.assignment_id=:assignment AND t.owner_id=:actor AND t.target_type='DRAFT'
          AND t.expires_at>clock_timestamp()
          AND (CAST(:allow_all AS boolean) OR t.checksum=ANY(CAST(:allow AS text[])))
    """
    total = db.scalar(text("SELECT count(*) " + clauses), args)
    rows = db.execute(
        text(
            """
        SELECT j.*,(SELECT id FROM ai.similarity_reports WHERE job_id=j.id) AS report_id
    """
            + clauses
            + " ORDER BY j.created_at DESC,j.id DESC LIMIT :size OFFSET :offset"
        ),
        {**args, "size": page.page_size, "offset": page.offset},
    ).mappings()
    return {
        "quota": quota(db, assignment_id, principal),
        "items": [{**summary_job(row), "report_id": row["report_id"]} for row in rows],
    }, total


def get_job(db, principal, job_id, *, requested_role=None, lock=False):
    policy = enabled(db)
    roles = (requested_role,) if requested_role else DETAIL_ROLES + ("ADMIN",)
    require_role(principal, *roles)
    row = (
        db.execute(
            text(JOB_SCOPE + " WHERE j.id=:id" + (" FOR UPDATE OF j" if lock else "")),
            {"id": job_id},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        missing()
    if row["assignment_id"] is not None:
        detail = tuple(role for role in roles if role != "ADMIN")
        # On regular poll, prefer the legitimate content role. Admin only sees operational metadata.
        if detail and any(principal.has_role(role) for role in detail):
            role_for(db, principal, row, row["submission_version_id"], roles=detail)
            if not lock:
                target_allowed(policy, row)
        else:
            require_role(principal, "ADMIN")
    elif not (
        ("ADMIN" in roles and principal.has_role("ADMIN"))
        or (
            "FACULTY" in roles
            and principal.permits("FACULTY", row["faculty_id"], row["offering_id"])
        )
    ):
        missing()
    return row


def scoped_listing(
    db,
    principal,
    page,
    *,
    corpus=False,
    faculty=None,
    offering=None,
    index_status=None,
    scope=None,
    q=None,
):
    enabled(db)
    require_role(principal, *(("FACULTY",) if corpus else ("FACULTY", "ADMIN")))
    search = f"%{q.strip()}%" if q and q.strip() else None
    params = {
        "actor": principal.user_id,
        "size": page.page_size,
        "offset": page.offset,
        "admin": not corpus and principal.has_role("ADMIN"),
        "faculty": faculty,
        "offering": offering,
        "index_status": index_status,
        "scope": scope,
        "q": search,
    }
    if corpus:
        query = """
            SELECT d.id,d.source_type,s.scope,s.faculty_id,s.offering_id,d.index_status,d.active,
                   d.published_revision,d.created_at,d.expires_at,d.revoked_at,
                   d.evidence_ref,f.original_name
            FROM ai.documents d
            JOIN ai.corpus_revisions s ON s.id=d.scope_id
            LEFT JOIN ai.targets t ON t.id=d.target_id
            LEFT JOIN public.files f ON f.id=coalesce(d.seed_file_id,t.file_id)
        """
        condition = """(CAST(:index_status AS text) IS NULL OR index_status=:index_status)
          AND (CAST(:scope AS ai.scope) IS NULL OR items.scope=CAST(:scope AS ai.scope))
          AND (CAST(:q AS text) IS NULL OR coalesce(items.original_name,'') ILIKE CAST(:q AS text)
               OR coalesce(items.evidence_ref,'') ILIKE CAST(:q AS text))"""
    else:
        query = (
            "SELECT failed.*, f.original_name FROM ("
            + JOB_SCOPE
            + ") AS failed"
            + " LEFT JOIN ai.documents d ON d.id=failed.document_id"
            + " LEFT JOIN ai.targets t ON t.id=failed.target_id"
            + " LEFT JOIN public.files f ON f.id=coalesce(d.seed_file_id,t.file_id)"
        )
        condition = "status='FAILED'"
    where = """
        WHERE condition AND (CAST(:faculty AS uuid) IS NULL OR items.faculty_id=:faculty)
          AND (CAST(:offering AS uuid) IS NULL OR items.offering_id=:offering)
          AND (:admin OR EXISTS (
          SELECT 1 FROM public.user_roles ur JOIN public.roles r ON r.id=ur.role_id
          WHERE r.code='FACULTY' AND ur.user_id=:actor
            AND (ur.faculty_id IS NULL OR ur.faculty_id=items.faculty_id)
            AND (ur.offering_id IS NULL OR ur.offering_id=items.offering_id)
            AND (ur.valid_from IS NULL OR ur.valid_from<=now())
            AND (ur.valid_to IS NULL OR ur.valid_to>now())))
    """.replace("condition", condition)
    scoped = " FROM (" + query + ") AS items " + where
    total = db.scalar(text("SELECT count(*)" + scoped), params)
    rows = db.execute(
        text("SELECT *" + scoped + " ORDER BY created_at DESC,id DESC LIMIT :size OFFSET :offset"),
        params,
    ).mappings()
    return [dict(row) if corpus else summary_job(row) for row in rows], total


def retry(db, principal, job_id, reason):
    require_role(principal, "FACULTY", "ADMIN")
    if principal.has_role("ADMIN"):
        row = get_job(db, principal, job_id, requested_role="ADMIN", lock=True)
    else:
        row = get_job(db, principal, job_id, requested_role="FACULTY", lock=True)
    lock_actor(db, principal)
    role = "ADMIN" if principal.has_role("ADMIN") else "FACULTY"
    get_job(db, principal, job_id, requested_role=role, lock=True)
    if (
        row["status"] != "FAILED"
        or row["trigger_kind"] == "DRAFT"
        or row["error_code"] not in TRANSIENT | {"LEASE_EXPIRED", "AUTHORITY_REVOKED"}
        or row["operator_retries"]
        or row["config_hash"] != profile_hash()
        or row["request_session_id"] is None
    ):
        raise DomainError(409, "RETRY_NOT_ALLOWED", "Job này không đủ điều kiện thử lại")
    target_allowed(enabled(db), row)
    if db.scalar(
        text("SELECT EXISTS(SELECT 1 FROM ai.similarity_reports WHERE job_id=:id)"), {"id": job_id}
    ):
        raise DomainError(409, "RETRY_NOT_ALLOWED", "Job đã có báo cáo")
    Jobs(db)._budget(row["requested_by"], row["faculty_id"])
    db.execute(
        text("""
        UPDATE ai.jobs SET status='QUEUED',attempts=0,operator_retries=operator_retries+1,
            error_code=NULL,finished_at=NULL,next_run_at=clock_timestamp(),
            requested_by=:actor,request_session_id=:sid,request_authz_version=:ver
        WHERE id=:id
    """),
        {
            "id": job_id,
            "actor": principal.user_id,
            "sid": principal.session_id,
            "ver": principal.authz_version,
        },
    )
    if row["document_id"]:
        db.execute(
            text("UPDATE ai.documents SET index_status='PENDING' WHERE id=:doc AND index_status='FAILED'"),
            {"doc": row["document_id"]},
        )
    audit(db, principal, "RETRY", job_id, reason)
    return {"job_id": job_id, "state": "QUEUED"}


def create_review(db, principal, report_id, payload):
    lock_actor(db, principal)
    role = REVIEW_ROLES[payload.action]
    row, _ = fetch_report(db, principal, report_id, roles=(role,))
    if row["submission_version_id"] is None:
        missing()
    if payload.supersedes_id and not db.scalar(
        text("""
        SELECT EXISTS(SELECT 1 FROM ai.similarity_reviews old
           WHERE old.id=:old AND old.report_id=:report AND old.action_type=:action
             AND (old.actor_id=:actor OR :role='FACULTY')
             AND NOT EXISTS(SELECT 1 FROM ai.similarity_reviews v WHERE v.supersedes_id=old.id))
    """),
        {
            "old": payload.supersedes_id,
            "report": report_id,
            "action": payload.action,
            "actor": principal.user_id,
            "role": role,
        },
    ):
        raise DomainError(
            409, "REVIEW_CONFLICT", "Nhận xét gốc không hợp lệ hoặc đã được đính chính"
        )
    result = (
        db.execute(
            text("""
        INSERT INTO ai.similarity_reviews(report_id,actor_id,actor_role,action_type,content,supersedes_id)
        VALUES (:report,:actor,:role,:action,:body,:old)
        RETURNING id AS review_id,actor_role AS role,created_at
    """),
            {
                "report": report_id,
                "actor": principal.user_id,
                "role": role,
                "action": payload.action,
                "body": payload.text,
                "old": payload.supersedes_id,
            },
        )
        .mappings()
        .one()
    )
    audit(db, principal, "REVIEW", result["review_id"])
    return dict(result)


def seed(db, principal, payload, key):
    policy = enabled(db)
    require_role(principal, "FACULTY")
    if payload.offering_id is not None:
        faculty = offering_scope(db, principal, payload.offering_id)
        if faculty != payload.faculty_id:
            missing()
    expires_at = payload.expires_at
    if expires_at is None:
        if policy.effective_expires_at is None:
            raise DomainError(403, "POLICY_BLOCKED", "Phạm vi xử lý chưa được phê duyệt")
        expires_at = min(datetime.now(UTC) + timedelta(days=3650), policy.effective_expires_at)
    corpus = Corpus(db, principal, uuid4())
    source = corpus.add_seed(
        payload.faculty_id,
        payload.offering_id,
        payload.file_id,
        Grant(payload.evidence_ref, expires_at, payload.policy_revision),
    )
    job = Jobs(db).enqueue_index(principal, source, key)
    return {"document_id": source, "index_job_id": job, "state": "QUEUED"}


def revoke(db, principal, doc_id, reason):
    enabled(db)
    require_role(principal, "FACULTY")
    corpus = Corpus(db, principal, uuid4())
    corpus.revoke(doc_id)
    db.execute(
        text("""
        INSERT INTO ai.cleanup_pending(document_id,requested_by) VALUES (:id,:actor)
        ON CONFLICT (document_id) DO NOTHING
    """),
        {"id": doc_id, "actor": principal.user_id},
    )
    audit(db, principal, "REVOKE", doc_id, reason)
    return {"document_id": doc_id, "state": "REVOKED", "cleanup_pending": True}


def recheck(db, principal, version_ids, reason, key, *, check_scope="INTERNAL"):
    policy = enabled(db)
    require_role(principal, "FACULTY")
    versions = []
    for version_id in version_ids:
        try:
            scope = version_scope(db, version_id)
            role_for(db, principal, scope, version_id, roles=("FACULTY",))
            versions.append((scope["faculty_id"], version_id))
        except DomainError:
            versions.append((None, version_id))
    results = {}
    lock_actor(db, principal)
    corpus = Corpus(db, principal, uuid4())
    for faculty in sorted({faculty for faculty, _ in versions if faculty is not None}):
        corpus._lock(faculty)
    for faculty, version_id in sorted(versions, key=lambda pair: (str(pair[0]), pair[1])):
        try:
            with db.begin_nested():
                if faculty is None:
                    missing()
                target = Corpus(db, principal, uuid4()).submission_target(
                    version_id, Grant("QA_ALLOWLIST", _target_expires_at(db, version_id, policy))
                )
                job_key = (
                    hashlib.sha256(f"{key}:{version_id}:{check_scope}".encode()).hexdigest()
                    if check_scope != "INTERNAL"
                    else hashlib.sha256(f"{key}:{version_id}".encode()).hexdigest()
                )
                jobs_svc = Jobs(db)
                job = (
                    jobs_svc.enqueue_check(principal, target, job_key)
                    if check_scope == "INTERNAL"
                    else jobs_svc.enqueue_check(
                        principal, target, job_key, check_scope=check_scope
                    )
                )
                audit(db, principal, "RECHECK", job, reason)
                results[version_id] = {"version_id": version_id, "job_id": job}
        except DomainError as exc:
            results[version_id] = {"version_id": version_id, "code": exc.code}
        except ParserError as exc:
            error = domain_error(exc)
            results[version_id] = {
                "version_id": version_id,
                "code": error.code,
                **(error.details or {}),
            }
    return {"items": [results[version_id] for version_id in version_ids]}


def reconcile(db, principal, offering_id, reason, *, check_scope="INTERNAL"):
    policy = enabled(db)
    faculty = offering_scope(db, principal, offering_id)
    lock_actor(db, principal)
    corpus = Corpus(db, principal, uuid4())
    corpus._lock(faculty)
    if not db.scalar(
        text("""
        SELECT thesis_submission_deadline<=clock_timestamp() FROM public.course_offerings WHERE id=:id
    """),
        {"id": offering_id},
    ):
        raise DomainError(409, "RECONCILE_TOO_EARLY", "Chỉ đối soát khi hết hạn nộp")
    active, historical = corpus._scope(faculty, offering_id), corpus._scope(faculty, None)
    states = db.execute(
        text("""
        SELECT count(*) FILTER (WHERE index_status IN ('PENDING','INDEXING') OR staged_revision IS NOT NULL),
               count(*) FILTER (WHERE index_status IN ('PARTIAL','FAILED'))
        FROM ai.documents WHERE scope_id=:scope AND revoked_at IS NULL AND expires_at>clock_timestamp()
    """),
        {"scope": active},
    ).one()
    if states[0]:
        raise DomainError(
            409,
            "INDEX_PENDING",
            "Kho đang có nguồn chờ xử lý",
            {"pending": states[0], "failed": states[1]},
        )
    revisions = {
        r.id: r.revision
        for r in db.execute(
            text("""
        SELECT id,revision FROM ai.corpus_revisions WHERE id IN (:active,:historical)
    """),
            {"active": active, "historical": historical},
        )
    }
    args = {
        "offering": offering_id,
        "active": revisions[active],
        "historical": revisions[historical],
        "allow": sorted(policy.ai_parser_qa_checksums),
        "allow_all": policy.ai_allow_all_dev_files,
    }
    versions = db.scalars(
        text("""
        SELECT v.id FROM public.thesis_submission_versions v
        JOIN public.thesis_submissions s ON v.id=s.current_version_id
        JOIN public.thesis_assignments a ON a.id=s.assignment_id
        JOIN public.files f ON f.id=v.report_file_id
        WHERE a.offering_id=:offering AND s.status IN ('SUBMITTED','VERIFIED')
          AND (CAST(:allow_all AS boolean) OR f.sha256=ANY(CAST(:allow AS text[])))
          AND f.status='READY' AND f.scanned_at IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM ai.reconcile_items i WHERE i.offering_id=:offering
             AND i.active_revision=:active AND i.historical_revision=:historical AND i.version_id=v.id)
        ORDER BY v.id LIMIT 51
    """),
        args,
    ).all()
    jobs = []
    for version_id in versions[:50]:
        target = corpus.submission_target(
            version_id, Grant("QA_ALLOWLIST", _target_expires_at(db, version_id, policy))
        )
        key = (
            f"{offering_id}:{args['active']}:{args['historical']}:{check_scope}:{version_id}"
            if check_scope != "INTERNAL"
            else f"{offering_id}:{args['active']}:{args['historical']}:{version_id}"
        )
        jobs_svc = Jobs(db)
        job = (
            jobs_svc.enqueue_check(principal, target, key, trigger="RECONCILE")
            if check_scope == "INTERNAL"
            else jobs_svc.enqueue_check(
                principal, target, key, trigger="RECONCILE", check_scope=check_scope
            )
        )
        db.execute(
            text("""
            INSERT INTO ai.reconcile_items(offering_id,active_revision,historical_revision,version_id,job_id)
            VALUES (:offering,:active,:historical,:version,:job)
        """),
            {**args, "version": version_id, "job": job},
        )
        audit(db, principal, "RECONCILE", job, reason)
        jobs.append({"version_id": version_id, "job_id": job})
    return {
        "items": jobs,
        "revision": {"active": args["active"], "historical": args["historical"]},
        "pending": states[0],
        "failed": states[1],
        "has_more": len(versions) > 50,
    }


def statistics(db, principal, offering_id):
    policy = enabled(db)
    offering_scope(db, principal, offering_id, roles=("TRAINING", "FACULTY"))
    row = db.execute(
        text("""
        WITH latest AS (
            SELECT DISTINCT ON (t.owner_id) t.owner_id,r.lexical_percent
            FROM ai.similarity_reports r JOIN ai.targets t ON t.id=r.target_id
            JOIN public.files f ON f.id=t.file_id
            JOIN ai.corpus_snapshots snap ON snap.id=r.snapshot_id
            JOIN ai.corpus_revisions ac ON ac.id=snap.active_scope_id
            JOIN ai.corpus_revisions hi ON hi.id=snap.historical_scope_id
            WHERE t.offering_id=:offering AND t.submission_version_id IS NOT NULL
              AND r.lexical_percent IS NOT NULL AND t.expires_at>clock_timestamp()
              AND snap.expires_at>clock_timestamp()
              AND snap.active_revision=ac.revision AND snap.historical_revision=hi.revision
              AND :policy_expiry>clock_timestamp()
              AND (CAST(:allow_all AS boolean) OR t.checksum=ANY(CAST(:allow AS text[])))
              AND f.status='READY' AND f.scanned_at IS NOT NULL AND f.sha256=t.checksum
              AND NOT EXISTS (SELECT 1 FROM ai.snapshot_members m JOIN ai.documents d ON d.id=m.document_id
                LEFT JOIN ai.targets st ON st.id=d.target_id
                JOIN public.files sf ON sf.id=coalesce(st.file_id,d.seed_file_id)
                WHERE m.snapshot_id=snap.id AND (NOT d.active OR d.revoked_at IS NOT NULL
                   OR d.expires_at<=clock_timestamp() OR sf.status<>'READY' OR sf.scanned_at IS NULL
                   OR sf.sha256<>m.checksum
                   OR (NOT CAST(:allow_all AS boolean) AND NOT m.checksum=ANY(CAST(:allow AS text[])))))
            ORDER BY t.owner_id,r.created_at DESC,r.id DESC
        )
        SELECT count(*) n,round(avg(lexical_percent),2) average FROM latest
    """),
        {
            "offering": offering_id,
            "policy_expiry": policy.effective_expires_at,
            "allow": sorted(policy.ai_parser_qa_checksums),
            "allow_all": policy.ai_allow_all_dev_files,
        },
    ).one()
    if row.n < 10:
        return {"offering_id": offering_id, "suppressed": True}
    return {
        "offering_id": offering_id,
        "suppressed": False,
        "count": row.n,
        "average_lexical_percent": row.average,
    }
