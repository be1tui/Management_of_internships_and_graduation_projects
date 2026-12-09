from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal, require_role
from app.db.session import get_db
from app.modules.grades import schemas, service

router = APIRouter(prefix="/api/v1", tags=["grades"])


@router.get("/grades")
def list_grades(
    offering_id: UUID | None = Query(default=None),
    grade_status: str | None = Query(default=None),
    is_current: bool | None = Query(default=None),
    include_archived: bool = Query(default=False),
    page: Page = Depends(),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_grades(
        db,
        principal,
        page,
        offering_id=offering_id,
        grade_status=grade_status,
        is_current=is_current,
        include_archived=include_archived,
    )
    return {"data": rows, "meta": page.meta(total)}


@router.post("/grades/recalculate")
def recalculate_grades(
    payload: schemas.GradeRecalculateRequest | None = Body(default=None),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.recalculate_grades(db, principal, payload)}


@router.get("/grades/me")
def my_grades(
    principal: Principal = Depends(require_role("STUDENT")),
    db: Session = Depends(get_db),
):
    return {"data": service.my_grades(db, principal)}


@router.post("/grades/{grade_id}/appeals", status_code=201)
def submit_appeal(
    grade_id: UUID,
    payload: schemas.GradeAppealCreate,
    principal: Principal = Depends(require_role("STUDENT")),
    db: Session = Depends(get_db),
):
    return {"data": service.submit_appeal(db, principal, grade_id, payload)}


@router.post("/grades/{grade_id}/{action}")
def transition_grade(
    grade_id: UUID,
    action: Literal["approve", "lock", "publish"],
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.transition_grade(db, principal, grade_id, action)}


@router.get("/grade-appeals")
def list_grade_appeals(
    offering_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    page: Page = Depends(),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_grade_appeals(
        db, principal, page, offering_id=offering_id, status=status, include_archived=include_archived
    )
    return {"data": rows, "meta": page.meta(total)}


@router.patch("/grade-appeals/{appeal_id}/resolve")
def resolve_grade_appeal(
    appeal_id: UUID,
    payload: schemas.GradeAppealResolve,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.resolve_grade_appeal(db, principal, appeal_id, payload)}


@router.get("/grade-change-requests")
def list_grade_change_requests(
    offering_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    page: Page = Depends(),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_grade_change_requests(
        db, principal, page, offering_id=offering_id, status=status, include_archived=include_archived
    )
    return {"data": rows, "meta": page.meta(total)}


@router.post("/grade-change-requests/{request_id}/apply")
def apply_grade_change_request(
    request_id: UUID,
    payload: schemas.GradeChangeApply | None = Body(default=None),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.apply_grade_change_request(db, principal, request_id, payload)}
