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
    source_label: Annotated[str | None, Query(pattern=r"^Nguon-[a-f0-9]{16}$")] = None,
):
    row, _ = reports.fetch_report(db, principal, report_id)
    return page_result(
        page, reports.matches(db, row, page, match_type=type, source_label=source_label)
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
        return operations.recheck(db, principal, payload.version_ids, payload.reason, key)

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
        lambda: operations.reconcile(db, principal, payload.offering_id, payload.reason),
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
    operations.audit(db, principal, "EXPORT", report_id, format.upper())
    db.commit()
    return Response(
        payload,
        media_type="application/pdf" if format == "pdf" else "text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="datn-similarity.{format}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/ai/statistics")
def statistics(offering_id: UUID, principal: Actor, db: Db):
    return {"data": operations.statistics(db, principal, offering_id)}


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
