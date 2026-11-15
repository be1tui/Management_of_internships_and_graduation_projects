from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.internships import posting_service as service
from app.modules.internships.posting_schemas import (
    PostingCreate,
    PostingModerate,
    PostingStatus,
    PostingSubmit,
    WorkMode,
)

router = APIRouter(prefix="/api/v1/internship-postings", tags=["internship-postings"])


@router.get("")
def list_postings(
    page: Annotated[Page, Query()],
    scope: Literal["student", "enterprise", "faculty"] = "student",
    search: str | None = Query(None, max_length=200),
    work_mode: WorkMode | None = None,
    status: PostingStatus | None = None,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_postings(db, principal, scope, page, search, work_mode, status)
    return {"data": rows, "meta": page.meta(total)}


@router.post("", status_code=201)
def create_posting(
    payload: PostingCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.create_posting(db, principal, payload)}


@router.post("/{posting_id}/submit")
def submit_posting(
    posting_id: UUID,
    payload: PostingSubmit | None = None,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.submit_posting(db, principal, posting_id, payload)}


@router.patch("/{posting_id}/moderate")
def moderate_posting(
    posting_id: UUID,
    payload: PostingModerate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.moderate_posting(db, principal, posting_id, payload)}
