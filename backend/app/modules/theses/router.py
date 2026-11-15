from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.theses import assignment_service, proposal_service, weekly_service
from app.modules.theses.schemas import (
    AdvisorProposalReview,
    DefenseEligibilityInput,
    FacultyProposalApprove,
    ProposalCreate,
    ReassignAdvisorInput,
    WeeklyReportVersionCreate,
    WeeklyReviewInput,
)

router = APIRouter(prefix="/api/v1", tags=["thesis"])


@router.get("/thesis/topics")
def list_topics(
    page: Annotated[Page, Query()],
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = proposal_service.list_topics(db, principal, page)
    return {"data": rows, "meta": page.meta(total)}


@router.get("/thesis/advisors")
def list_advisors(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.list_advisors(db, principal)}


@router.get("/thesis/proposals")
def list_proposals(
    page: Annotated[Page, Query()],
    scope: Literal["student", "advisor", "faculty"] = "student",
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = proposal_service.list_proposals(db, principal, scope, page)
    return {"data": rows, "meta": page.meta(total)}


@router.post("/thesis/proposals", status_code=201)
def create_proposal(
    payload: ProposalCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.create_proposal(db, principal, payload)}


@router.patch("/thesis/proposals/{proposal_id}/advisor-review")
def advisor_review(
    proposal_id: UUID,
    payload: AdvisorProposalReview,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.advisor_review_proposal(db, principal, proposal_id, payload)}


@router.patch("/thesis/proposals/{proposal_id}/faculty-approve")
def faculty_approve(
    proposal_id: UUID,
    payload: FacultyProposalApprove,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.faculty_approve_proposal(db, principal, proposal_id, payload)}


@router.get("/thesis/assignments")
def list_assignments(
    page: Annotated[Page, Query()],
    scope: Literal["student", "advisor", "faculty"] = "student",
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = assignment_service.list_assignments(db, principal, scope, page)
    return {"data": rows, "meta": page.meta(total)}


@router.patch("/thesis/assignments/{assignment_id}/advisor")
def reassign_advisor(
    assignment_id: UUID,
    payload: ReassignAdvisorInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": assignment_service.reassign_advisor(db, principal, assignment_id, payload)}


@router.patch("/thesis/assignments/{assignment_id}/defense-eligibility")
def set_defense_eligibility(
    assignment_id: UUID,
    payload: DefenseEligibilityInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": assignment_service.set_defense_eligibility(db, principal, assignment_id, payload)
    }


@router.get("/thesis/assignments/{assignment_id}/weekly-calendar")
def weekly_calendar(
    assignment_id: UUID,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": weekly_service.get_weekly_calendar(db, principal, assignment_id)}


@router.get("/weekly-reports")
def list_weekly_reports(
    page: Annotated[Page, Query()],
    scope: Literal["advisor", "faculty"] = "advisor",
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = weekly_service.list_weekly_reports(db, principal, scope, page)
    return {"data": rows, "meta": page.meta(total)}


@router.post(
    "/thesis/assignments/{assignment_id}/weekly-reports/{week_no}/versions", status_code=201
)
def create_weekly_version(
    assignment_id: UUID,
    week_no: int,
    payload: WeeklyReportVersionCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": weekly_service.create_weekly_version(db, principal, assignment_id, week_no, payload)
    }


@router.post("/weekly-report-versions/{version_id}/review")
def review_weekly_version(
    version_id: UUID,
    payload: WeeklyReviewInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": weekly_service.review_weekly_version(db, principal, version_id, payload)}
