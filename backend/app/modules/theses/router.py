from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.theses import proposal_service
from app.modules.theses.schemas import (
    AdvisorProposalReview,
    FacultyProposalApprove,
    ProposalCreate,
)

router = APIRouter(prefix="/api/v1/thesis", tags=["thesis"])


@router.get("/topics")
def list_topics(
    page: Annotated[Page, Query()],
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = proposal_service.list_topics(db, principal, page)
    return {"data": rows, "meta": page.meta(total)}


@router.get("/advisors")
def list_advisors(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.list_advisors(db, principal)}


@router.get("/proposals")
def list_proposals(
    page: Annotated[Page, Query()],
    scope: Literal["student", "advisor", "faculty"] = "student",
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = proposal_service.list_proposals(db, principal, scope, page)
    return {"data": rows, "meta": page.meta(total)}


@router.post("/proposals", status_code=201)
def create_proposal(
    payload: ProposalCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.create_proposal(db, principal, payload)}


@router.patch("/proposals/{proposal_id}/advisor-review")
def advisor_review(
    proposal_id: UUID,
    payload: AdvisorProposalReview,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.advisor_review_proposal(db, principal, proposal_id, payload)}


@router.patch("/proposals/{proposal_id}/faculty-approve")
def faculty_approve(
    proposal_id: UUID,
    payload: FacultyProposalApprove,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.faculty_approve_proposal(db, principal, proposal_id, payload)}
