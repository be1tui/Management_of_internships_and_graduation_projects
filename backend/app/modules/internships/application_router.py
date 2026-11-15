from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.internships import application_service as service
from app.modules.internships.application_schemas import ApplicationCreate, ApplicationStatus

router = APIRouter(prefix="/api/v1", tags=["internship-applications"])


@router.post("/internship-postings/{posting_id}/apply", status_code=201)
def apply_to_posting(
    posting_id: UUID,
    payload: ApplicationCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.apply_to_posting(db, principal, posting_id, payload)}


@router.get("/internship-applications")
def list_applications(
    page: Annotated[Page, Query()],
    scope: Literal["student", "enterprise"] = "student",
    status: ApplicationStatus | None = None,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_applications(db, principal, scope, page, status)
    return {"data": rows, "meta": page.meta(total)}
