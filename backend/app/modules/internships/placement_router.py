from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.internships import evaluation_service, grade_service
from app.modules.internships import placement_service as service
from app.modules.internships.submission_schemas import (
    CompanyEvaluationSubmit,
    EvaluationReview,
    FinalSubmission,
    InternshipGradeApprove,
    InternshipGradeCorrection,
    PlacementTransfer,
    SubmissionReview,
)

router = APIRouter(prefix="/api/v1", tags=["internship-submissions"])


@router.post("/internship-placements/{placement_id}/grade", status_code=201)
def approve_grade(
    placement_id: UUID,
    payload: InternshipGradeApprove,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": grade_service.approve(db, principal, placement_id, payload)}


@router.post("/internship-placements/{placement_id}/grade-corrections", status_code=201)
def correct_grade(
    placement_id: UUID,
    payload: InternshipGradeCorrection,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": grade_service.correct(db, principal, placement_id, payload)}


@router.get("/internship-placements/{placement_id}/grades")
def grade_history(
    placement_id: UUID,
    page: Annotated[Page, Query()],
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = grade_service.history(db, principal, placement_id, page)
    return {"data": rows, "meta": page.meta(total)}


@router.patch("/company-evaluations/{evaluation_id}/verify")
def verify_evaluation(
    evaluation_id: UUID,
    payload: EvaluationReview,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": evaluation_service.verify(db, principal, evaluation_id, payload)}


@router.get("/internship-placements")
def placements(
    page: Annotated[Page, Query()],
    scope: Literal["student", "faculty", "enterprise"] = "student",
    search: str | None = Query(None, max_length=200),
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.listing(
        db,
        principal,
        scope,
        page,
        search,
        offering_id=offering_id,
        include_archived=include_archived,
    )
    return {"data": rows, "meta": page.meta(total)}


@router.get("/internship-placements/{placement_id}/submissions")
def history(
    placement_id: UUID,
    page: Annotated[Page, Query()],
    scope: Literal["student", "faculty"] = "student",
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    service.placement(db, principal, placement_id, scope)
    total = db.scalar(
        text("SELECT count(*) FROM internship_submissions WHERE placement_id=:id"),
        {"id": placement_id},
    )
    ids = db.scalars(
        text(
            "SELECT id FROM internship_submissions WHERE placement_id=:id ORDER BY version DESC OFFSET :offset LIMIT :limit"
        ),
        {"id": placement_id, "offset": page.offset, "limit": page.page_size},
    )
    return {"data": [service.submission(db, sid, scope) for sid in ids], "meta": page.meta(total)}


@router.post("/internship-placements/{placement_id}/final-submission", status_code=201)
def submit(
    placement_id: UUID,
    payload: FinalSubmission,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.submit(db, principal, placement_id, payload)}


@router.post("/internship-placements/{placement_id}/evaluation", status_code=201)
def submit_company_evaluation(
    placement_id: UUID,
    payload: CompanyEvaluationSubmit,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": evaluation_service.submit_company_evaluation(db, principal, placement_id, payload)
    }


@router.post("/internship-placements/{placement_id}/transfer", status_code=201)
def transfer_placement(
    placement_id: UUID,
    payload: PlacementTransfer,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.transfer(db, principal, placement_id, payload)}


@router.patch("/internship-submissions/{submission_id}/verify")
def verify(
    submission_id: UUID,
    payload: SubmissionReview,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.review(db, principal, submission_id, payload)}
