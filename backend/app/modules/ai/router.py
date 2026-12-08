"""Similarity API. All historical and operational routes stay behind the QA policy."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.ai import exporter, operations, reports, schemas
from app.modules.ai.access import assignment, bind_panel_version, enabled, require_role, role_for
from app.modules.ai.document import ParserError
from app.modules.ai.jobs import Jobs


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/v1", tags=["similarity"], dependencies=[Depends(no_store)])
Actor = Annotated[Principal, Depends(require_principal)]
Db = Annotated[Session, Depends(get_db)]
Paging = Annotated[Page, Query()]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


def page_result(page, values):
    data, total = values
    return {"data": data, "meta": page.meta(total)}


def mutation(db, action):
    try:
        data = action()
        db.commit()
    except ParserError as exc:
        db.rollback()
        raise operations.domain_error(exc) from None
    except IntegrityError:
        db.rollback()
        raise DomainError(
            409, "AI_CONFLICT", "Dữ liệu không còn phù hợp để thực hiện thao tác"
        ) from None
    return {"data": data}


def replay(db, principal, action, key, payload, perform):
    enabled(db)
    return mutation(db, lambda: operations.idempotent(db, principal, action, key, payload, perform))


@router.post(
    "/thesis/assignments/{assignment_id}/similarity-precheck",
    status_code=202,
    response_model=schemas.Envelope[schemas.DraftAccepted],
)
def enqueue_precheck(
    assignment_id: UUID, payload: schemas.Precheck, key: Key, principal: Actor, db: Db
):
    enabled(db)
    require_role(principal, "STUDENT")
    role_for(db, principal, assignment(db, assignment_id), None, roles=("STUDENT",))

    def perform():
        job_id = Jobs(db).enqueue_precheck(principal, assignment_id, payload.file_id, key)
        state = db.scalar(text("SELECT status FROM ai.jobs WHERE id=:id"), {"id": job_id})
        return {"job_id": job_id, "state": state, **operations.quota(db, assignment_id, principal)}

    return mutation(db, perform)


@router.get(
    "/thesis/assignments/{assignment_id}/similarity-prechecks",
    response_model=schemas.Paged[schemas.DraftHistory],
)
def prechecks(assignment_id: UUID, page: Paging, principal: Actor, db: Db):
    return page_result(page, operations.prechecks(db, principal, assignment_id, page))


@router.get("/thesis/submission-versions/{version_id}/similarity-report")
def latest_report(version_id: UUID, principal: Actor, db: Db):
    return {"data": reports.version_view(db, principal, version_id)}


@router.get("/thesis/submission-versions/{version_id}/similarity-reports")
def report_history(version_id: UUID, page: Paging, principal: Actor, db: Db):
    return page_result(page, reports.version_view(db, principal, version_id, page))


@router.get("/ai/similarity-reports/{report_id}")
def report_detail(report_id: UUID, principal: Actor, db: Db):
    return {"data": reports.report_view(db, principal, report_id)}


@router.get(
    "/ai/similarity-reports/{report_id}/matches",
    response_model=schemas.Paged[list[schemas.MatchView]],
)
def report_matches(
    report_id: UUID,
    page: Paging,
    principal: Actor,
    db: Db,
    type: Literal["EXACT", "NEAR_EXACT", "SEMANTIC"] | None = None,
    source_label: Annotated[str | None, Query(pattern=r"^(Nguon|Ext)-[a-f0-9]{16}$")] = None,
    source_category: Literal["INTERNAL", "ACADEMIC", "INTERNET"] | None = None,
):
    row, _ = reports.fetch_report(db, principal, report_id)
    return page_result(
        page,
        reports.matches(
            db,
            row,
            page,
            match_type=type,
            source_label=source_label,
            source_category=source_category,
        ),
    )


@router.get("/ai/jobs/failed", response_model=schemas.Paged[list[schemas.JobView]])
def failed_jobs(
    page: Paging,
    principal: Actor,
    db: Db,
    faculty_id: UUID | None = None,
    offering_id: UUID | None = None,
):
    return page_result(
        page,
        operations.scoped_listing(db, principal, page, faculty=faculty_id, offering=offering_id),
    )


@router.get("/ai/jobs/{job_id}", response_model=schemas.Envelope[schemas.JobView])
def job_status(job_id: UUID, principal: Actor, db: Db):
    return {"data": reports.summary_job(operations.get_job(db, principal, job_id))}


@router.post("/ai/jobs/{job_id}/retry", status_code=202)
def retry_job(job_id: UUID, payload: schemas.ReasonPayload, key: Key, principal: Actor, db: Db):
    require_role(principal, "FACULTY", "ADMIN")
    # Check live object scope even for a replay.
    operations.get_job(
        db, principal, job_id, requested_role="ADMIN" if principal.has_role("ADMIN") else "FACULTY"
    )
    return replay(
        db,
        principal,
        "RETRY",
        key,
        (job_id, payload),
        lambda: operations.retry(db, principal, job_id, payload.reason),
    )


@router.post("/ai/similarity-reports/{report_id}/reviews", status_code=201)
def post_review(report_id: UUID, payload: schemas.Review, key: Key, principal: Actor, db: Db):
    row, _ = reports.fetch_report(
        db, principal, report_id, roles=(operations.REVIEW_ROLES[payload.action],)
    )
    if row["submission_version_id"] is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy báo cáo trong phạm vi được cấp")
    return replay(
        db,
        principal,
        "REVIEW",
        key,
        (report_id, payload),
        lambda: operations.create_review(db, principal, report_id, payload),
    )


@router.get("/ai/corpus")
def corpus_metadata(
    page: Paging,
    principal: Actor,
    db: Db,
    faculty_id: UUID | None = None,
    offering_id: UUID | None = None,
    status: Literal["PENDING", "INDEXING", "READY", "PARTIAL", "FAILED", "REVOKED"] | None = None,
    scope: Literal["ACTIVE_WITHIN_OFFERING", "CORPUS_HISTORICAL"] | None = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
):
    return page_result(
        page,
        operations.scoped_listing(
            db,
            principal,
            page,
            corpus=True,
            faculty=faculty_id,
            offering=offering_id,
            index_status=status,
            scope=scope,
            q=q,
        ),
    )


@router.post("/ai/corpus/seed", status_code=202)
def seed_corpus(payload: schemas.Seed, key: Key, principal: Actor, db: Db):
    require_role(principal, "FACULTY")
    if not principal.permits("FACULTY", payload.faculty_id, payload.offering_id):
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phạm vi kho")
    return replay(
        db, principal, "SEED", key, payload, lambda: operations.seed(db, principal, payload, key)
    )


@router.delete("/ai/corpus/{doc_id}")
def revoke_source(doc_id: UUID, payload: schemas.ReasonPayload, key: Key, principal: Actor, db: Db):
    enabled(db)
    require_role(principal, "FACULTY")
    scope = db.execute(
        text("""
        SELECT s.faculty_id,s.offering_id FROM ai.documents d
        JOIN ai.corpus_revisions s ON s.id=d.scope_id WHERE d.id=:id
    """),
        {"id": doc_id},
    ).one_or_none()
    if not scope or not principal.permits("FACULTY", scope.faculty_id, scope.offering_id):
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy nguồn trong phạm vi được cấp")
    return replay(
        db,
        principal,
        "REVOKE",
        key,
        (doc_id, payload),
        lambda: operations.revoke(db, principal, doc_id, payload.reason),
    )


@router.post("/ai/similarity-checks/recheck", status_code=202)
def recheck(payload: schemas.Recheck, key: Key, principal: Actor, db: Db):
    require_role(principal, "FACULTY")

    def perform():
        return operations.recheck(
            db,
            principal,
            payload.version_ids,
            payload.reason,
            key,
            check_scope=payload.check_scope,
        )

    result = replay(db, principal, "RECHECK", key, payload, perform)
    for index, item in enumerate(result["data"]["items"]):
        if "job_id" not in item:
            continue
        try:
            operations.get_job(db, principal, UUID(item["job_id"]), requested_role="FACULTY")
        except DomainError:
            result["data"]["items"][index] = {"version_id": item["version_id"], "code": "NOT_FOUND"}
    return result


@router.post("/ai/similarity-checks/reconcile-offering", status_code=202)
def reconcile(payload: schemas.Reconcile, key: Key, principal: Actor, db: Db):
    enabled(db)
    operations.offering_scope(db, principal, payload.offering_id)
    return replay(
        db,
        principal,
        "RECONCILE",
        key,
        payload,
        lambda: operations.reconcile(
            db,
            principal,
            payload.offering_id,
            payload.reason,
            check_scope=payload.check_scope,
        ),
    )


@router.get(
    "/ai/similarity-reports/{report_id}/export",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}, "text/csv": {}}}},
)
def export(report_id: UUID, principal: Actor, db: Db, format: Literal["pdf", "csv"] = "csv"):
    row, role = reports.fetch_report(db, principal, report_id, roles=("FACULTY",))
    evidence, total = reports.matches(db, row, Page(page=1, page_size=100))
    if total > 100:
        raise DomainError(
            409, "EXPORT_LIMIT", "Báo cáo vượt giới hạn 100 đoạn của lượt xuất đồng bộ"
        )
    report = reports.project(db, row, role)
    if report["redacted"]:
        evidence = []
    payload = (
        exporter.pdf_bytes(report, evidence)
        if format == "pdf"
        else exporter.csv_bytes(report, evidence)
    )
    report_hash = exporter.compute_report_hash(report, evidence)
    operations.audit(db, principal, "EXPORT", report_id, format.upper())
    db.commit()
    return Response(
        payload,
        media_type="application/pdf" if format == "pdf" else "text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="datn-similarity.{format}"',
            "Cache-Control": "no-store",
            "X-Report-SHA256": report_hash,
        },
    )


@router.get("/ai/similarity-reports/{report_id}/document")
def report_document(report_id: UUID, principal: Actor, db: Db):
    row, _ = reports.fetch_report(db, principal, report_id)
    return {"data": reports.report_document(db, row)}


@router.post("/ai/similarity-reports/{report_id}/recalculate")
def recalculate_report(
    report_id: UUID, payload: schemas.RecalculateFilter, principal: Actor, db: Db
):
    row, _ = reports.fetch_report(db, principal, report_id)
    return {"data": reports.recalculate_report(db, row, payload)}


@router.get("/thesis/submission-versions/{version_id}/compare")
def compare_versions(
    version_id: UUID,
    other_version_id: UUID,
    principal: Actor,
    db: Db,
):
    return {"data": reports.compare_versions(db, principal, version_id, other_version_id)}


@router.get("/ai/statistics")
def statistics(offering_id: UUID, principal: Actor, db: Db):
    return {"data": operations.statistics(db, principal, offering_id)}


@router.get(
    "/ai/faculty/offerings", response_model=schemas.Paged[list[schemas.FacultyOfferingView]]
)
def faculty_offerings(page: Paging, principal: Actor, db: Db):
    enabled(db)
    require_role(principal, "FACULTY")
    scope = """
        FROM public.course_offerings o WHERE EXISTS (
            SELECT 1 FROM public.user_roles ur JOIN public.roles r ON r.id=ur.role_id
            WHERE ur.user_id=:actor AND r.code='FACULTY'
              AND (ur.faculty_id IS NULL OR ur.faculty_id=o.faculty_id)
              AND (ur.offering_id IS NULL OR ur.offering_id=o.id)
              AND (ur.valid_from IS NULL OR ur.valid_from<=now())
              AND (ur.valid_to IS NULL OR ur.valid_to>now()))
    """
    args = {"actor": principal.user_id, "size": page.page_size, "offset": page.offset}
    total = db.scalar(text("SELECT count(*) " + scope), args)
    rows = db.execute(
        text(
            "SELECT o.id,o.name,o.faculty_id,o.thesis_submission_deadline "
            + scope
            + " ORDER BY o.start_at DESC,o.id LIMIT :size OFFSET :offset"
        ),
        args,
    ).mappings()
    return page_result(
        page,
        (
            [
                {**row, "can_manage_history": principal.permits("FACULTY", row["faculty_id"])}
                for row in rows
            ],
            total,
        ),
    )


@router.get(
    "/ai/faculty/submissions", response_model=schemas.Paged[list[schemas.FacultySubmissionView]]
)
def faculty_submissions(
    offering_id: UUID,
    page: Paging,
    principal: Actor,
    db: Db,
    state: schemas.ReportState | None = None,
    assignment_id: UUID | None = None,
):
    policy = enabled(db)
    operations.offering_scope(db, principal, offering_id)
    args = {
        "offering": offering_id,
        "state": state,
        "assignment": assignment_id,
        "size": page.page_size,
        "offset": page.offset,
        "allow": sorted(policy.ai_parser_qa_checksums),
        "allow_all": policy.ai_allow_all_dev_files,
        "expiry": policy.effective_expires_at,
    }
    sql = f"""
        SELECT a.id AS assignment_id,s.id AS submission_id,s.status AS submission_status,
          v.id AS version_id,v.revision_no,v.submitted_at,
          coalesce(v.id=s.current_version_id,false) AS is_current,
          sp.full_name AS student_name,
          sp.student_code,topics.title AS topic_title,
          CASE WHEN job.status IN ('QUEUED','RUNNING','FAILED','CANCELLED') THEN job.status
               WHEN snap.id IS NOT NULL AND (
                 snap.expires_at<=clock_timestamp() OR snap.active_revision<>ac.revision
                 OR snap.historical_revision<>hi.revision OR t.expires_at<=clock_timestamp()
                 OR f.status<>'READY' OR f.scanned_at IS NULL OR f.sha256<>t.checksum
                 OR NOT ({reports.SNAPSHOT_SOURCES_ALLOWED})
               ) THEN 'STALE'
               ELSE coalesce(job.status,'NOT_RUN') END AS state
        FROM public.thesis_submissions s
        JOIN public.thesis_submission_versions v ON v.submission_id=s.id
        JOIN public.thesis_assignments a ON a.id=s.assignment_id
        JOIN public.course_enrollments e ON e.id=a.enrollment_id
        JOIN public.student_profiles sp ON sp.user_id=e.student_id
        JOIN public.thesis_topics topics ON topics.id=a.topic_id
        JOIN public.files f ON f.id=v.report_file_id
        LEFT JOIN ai.targets t ON t.submission_version_id=v.id
        LEFT JOIN LATERAL (SELECT j.id,j.status FROM ai.jobs j WHERE j.target_id=t.id
            ORDER BY j.generation DESC LIMIT 1) AS job ON true
        LEFT JOIN ai.similarity_reports r ON r.job_id=job.id
        LEFT JOIN ai.corpus_snapshots snap ON snap.id=r.snapshot_id
        LEFT JOIN ai.corpus_revisions ac ON ac.id=snap.active_scope_id
        LEFT JOIN ai.corpus_revisions hi ON hi.id=snap.historical_scope_id
        WHERE a.offering_id=:offering AND v.submitted_at IS NOT NULL
          AND (CAST(:allow_all AS boolean) OR f.sha256=ANY(CAST(:allow AS text[])))
          AND ((CAST(:assignment AS uuid) IS NULL AND v.id=s.current_version_id) OR a.id=:assignment)
          AND CAST(:expiry AS timestamptz)>clock_timestamp()
    """
    scope = " FROM (" + sql + ") AS available WHERE CAST(:state AS text) IS NULL OR state=:state"
    total = db.scalar(text("SELECT count(*)" + scope), args)
    rows = db.execute(
        text(
            "SELECT *" + scope + " ORDER BY submitted_at DESC,version_id LIMIT :size OFFSET :offset"
        ),
        args,
    ).mappings()
    return page_result(page, ([dict(row) for row in rows], total))


@router.get(
    "/ai/panel-bindings/{schedule_id}/summary",
    response_model=schemas.Envelope[schemas.PanelSummaryView],
    response_model_exclude_unset=True,
)
def panel_report(schedule_id: UUID, principal: Actor, db: Db):
    enabled(db)
    require_role(principal, "PANEL")
    version = db.scalar(
        text("""
        SELECT b.version_id FROM ai.panel_version_bindings b
        JOIN public.defense_schedules ds ON ds.id=b.schedule_id
        JOIN public.panel_members pm ON pm.panel_id=ds.panel_id
        WHERE b.schedule_id=:id AND pm.staff_id=:actor AND pm.active
          AND ds.status IN ('SCHEDULED','IN_PROGRESS')
    """),
        {"id": schedule_id, "actor": principal.user_id},
    )
    if version is None:
        return {"data": {"state": "NOT_RUN"}}
    # Force the panel projection even for a member with a second role.
    panel_actor = Principal(
        principal.user_id,
        principal.session_id,
        principal.authz_version,
        [role for role in principal.roles if role["role_code"] == "PANEL"],
    )
    return {"data": reports.version_view(db, panel_actor, version)}


@router.put("/ai/panel-bindings/{schedule_id}")
def bind_panel(schedule_id: UUID, payload: schemas.PanelBinding, principal: Actor, db: Db):
    def perform():
        bind_panel_version(db, principal, schedule_id, payload.version_id)
        operations.audit(db, principal, "BIND", schedule_id, str(payload.version_id))
        return {"schedule_id": schedule_id, "version_id": payload.version_id}

    return mutation(db, perform)


@router.get("/ai/operations/status")
def operational_status(principal: Actor, db: Db):
    enabled(db)
    require_role(principal, "ADMIN")
    statuses = db.execute(text("SELECT status,count(*) FROM ai.jobs GROUP BY status")).all()
    active_workers = db.scalar(
        text("""
        SELECT count(*) FROM ai.worker_heartbeat WHERE state<>'STOPPING'
            AND heartbeat_at>clock_timestamp()-interval '30 seconds'
    """)
    )
    return {"data": {"enabled": True, "queue": dict(statuses), "active_workers": active_workers}}
