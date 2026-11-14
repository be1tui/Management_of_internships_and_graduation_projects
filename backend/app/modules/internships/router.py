from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal, require_role
from app.db.session import get_db
from app.modules.internships import external_service as service
from app.modules.internships import schemas

router = APIRouter(prefix="/api/v1", tags=["internships"])


@router.get("/external-company-requests/enrollments")
def choices(principal: Principal = Depends(require_role("STUDENT")), db: Session = Depends(get_db)):
    rows = db.execute(
        text("""SELECT ce.id,ce.offering_id,ce.status,o.name offering_name,o.start_at,o.end_at
        FROM course_enrollments ce JOIN course_offerings o ON o.id=ce.offering_id
        WHERE ce.student_id=:uid AND ce.status='ACTIVE' AND o.status IN ('OPEN','ACTIVE')
        ORDER BY o.start_at DESC,ce.id"""),
        {"uid": principal.user_id},
    ).mappings()
    return {"data": [dict(row) for row in rows]}


@router.get("/external-company-requests")
def requests(
    page: Annotated[Page, Query()],
    scope: Literal["student", "faculty"] = "student",
    search: str | None = Query(None, max_length=200),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_requests(db, principal, scope, page, search)
    return {"data": rows, "meta": page.meta(total)}


@router.post("/external-company-requests", status_code=201)
def create(
    payload: schemas.ExternalCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.create(db, principal, payload)}


@router.patch("/external-company-requests/{request_id}/review")
def review(
    request_id: UUID,
    payload: schemas.ExternalReview,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.review(db, principal, request_id, payload)}
