from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.theses import (
    assignment_service,
    auto_assign_service,
    proposal_service,
    submission_service,
    weekly_service,
)
from app.modules.theses.schemas import (
    AdvisorEvaluationCreate,
    AdvisorProposalReview,
    AutoAssignCommitInput,
    AutoAssignPreviewInput,
    BulkAssignEnrollmentStaffInput,
    DefenseEligibilityInput,
    EnrollmentStaffAssignInput,
    FacultyProposalApprove,
    ProposalCreate,
    ReassignAdvisorInput,
    ReviewerAssignCreate,
    ReviewerEvaluationCreate,
    RollbackAdvisorAssignmentsInput,
    ThesisSubmissionCreate,
    ThesisSubmissionVerify,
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
    offering_id: UUID | None = None,
    faculty_id: UUID | None = None,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.list_advisors(db, principal, offering_id=offering_id, faculty_id=faculty_id)}


@router.get("/thesis/staff")
def list_staff_by_role(
    role: Literal["ADVISOR", "REVIEWER", "PANEL"] = Query("ADVISOR"),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": proposal_service.list_staff_by_role(db, principal, role)}


@router.get("/thesis/faculty-review-board")
def faculty_review_board(
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": submission_service.list_faculty_review_board(
            db, principal, offering_id=offering_id, include_archived=include_archived
        )
    }


@router.get("/thesis/proposals")
def list_proposals(
    page: Annotated[Page, Query()],
    scope: Literal["student", "advisor", "faculty"] = "student",
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = proposal_service.list_proposals(
        db, principal, scope, page, offering_id=offering_id, include_archived=include_archived
    )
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
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = assignment_service.list_assignments(
        db, principal, scope, page, offering_id=offering_id, include_archived=include_archived
    )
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


@router.get("/thesis/reviewers")
def list_reviewers(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": assignment_service.list_reviewers(db, principal)}


@router.get("/thesis/my-staff")
def get_my_staff(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": assignment_service.get_student_my_staff(db, principal)}


@router.get("/thesis/advisor/students")
def list_advisor_students(
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": assignment_service.list_advisor_students(
            db, principal, offering_id=offering_id, include_archived=include_archived
        )
    }


@router.get("/thesis/reviewer/students")
def list_reviewer_students(
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": assignment_service.list_reviewer_students(
            db, principal, offering_id=offering_id, include_archived=include_archived
        )
    }


@router.get("/thesis/faculty/enrollments")
def list_faculty_enrollments(
    offering_id: UUID | None = None,
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": assignment_service.list_faculty_enrollments(
            db, principal, offering_id=offering_id, include_archived=include_archived
        )
    }


@router.get("/thesis/faculty/advisor-history")
def list_faculty_advisor_history(
    offering_id: UUID | None = None,
    enrollment_id: UUID | None = None,
    action: Literal[
        "ENROLLMENT_ADVISOR_ASSIGNED",
        "ENROLLMENT_ADVISOR_REASSIGNED",
        "ENROLLMENT_ADVISOR_UNASSIGNED",
    ]
    | None = None,
    source: Literal[
        "MANUAL",
        "BULK",
        "EXCEL",
        "AUTO_ASSIGN",
        "ASSIGNMENT_REASSIGN",
        "ROLLBACK",
    ]
    | None = None,
    advisor_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": assignment_service.list_advisor_assignment_history(
            db,
            principal,
            offering_id=offering_id,
            enrollment_id=enrollment_id,
            action=action,
            source=source,
            advisor_id=advisor_id,
            limit=limit,
        )
    }


@router.patch("/thesis/faculty/enrollments/{enrollment_id}/staff")
def assign_enrollment_staff(
    enrollment_id: UUID,
    payload: EnrollmentStaffAssignInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": assignment_service.assign_enrollment_staff(db, principal, enrollment_id, payload)
    }


@router.post("/thesis/faculty/enrollments/bulk-assign")
def bulk_assign_enrollment_staff(
    payload: BulkAssignEnrollmentStaffInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": assignment_service.bulk_assign_enrollment_staff(db, principal, payload)}


@router.post("/thesis/faculty/enrollments/auto-assign/preview")
def preview_auto_assign(
    payload: AutoAssignPreviewInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": auto_assign_service.preview_auto_assign(db, principal, payload)}


@router.post("/thesis/faculty/enrollments/auto-assign/commit")
def commit_auto_assign(
    payload: AutoAssignCommitInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": auto_assign_service.commit_auto_assign(db, principal, payload)}


@router.post("/thesis/faculty/enrollments/rollback-advisors")
def rollback_offering_advisors(
    payload: RollbackAdvisorAssignmentsInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": assignment_service.rollback_offering_advisors(db, principal, payload)}


@router.get("/thesis/faculty/enrollments/export-template")
def export_faculty_enrollment_template(
    offering_id: UUID | None = None,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = assignment_service.export_enrollment_staff_template(db, principal, offering_id)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="phan-cong-gvhd-mau.xlsx"'},
    )


@router.post("/thesis/faculty/enrollments/import-excel")
def import_faculty_enrollment_excel(
    file: Annotated[UploadFile, File()],
    offering_id: Annotated[UUID | None, Form()] = None,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = file.file.read(2 * 1024 * 1024 + 1)
    return {
        "data": assignment_service.import_enrollment_staff_excel(
            db, principal, file.filename or "", content, offering_id
        )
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
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = weekly_service.list_weekly_reports(
        db, principal, scope, page, offering_id=offering_id, include_archived=include_archived
    )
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


@router.get("/thesis/assignments/{assignment_id}/submissions")
def get_thesis_submission(
    assignment_id: UUID,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": submission_service.get_thesis_submission(db, principal, assignment_id)}


@router.post("/thesis/assignments/{assignment_id}/submissions", status_code=201)
def submit_thesis_final(
    assignment_id: UUID,
    payload: ThesisSubmissionCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": submission_service.submit_thesis_final(db, principal, assignment_id, payload)}


@router.patch("/thesis/submissions/{submission_id}/verify")
def verify_thesis_submission(
    submission_id: UUID,
    payload: ThesisSubmissionVerify,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": submission_service.verify_thesis_submission(db, principal, submission_id, payload)
    }


@router.get("/advisor-evaluations")
def list_advisor_evaluations(
    page: Annotated[Page, Query()],
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = submission_service.list_advisor_evaluations(
        db, principal, page, offering_id=offering_id, include_archived=include_archived
    )
    return {"data": rows, "meta": page.meta(total)}


@router.post("/thesis/assignments/{assignment_id}/advisor-evaluation", status_code=201)
def submit_advisor_evaluation(
    assignment_id: UUID,
    payload: AdvisorEvaluationCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": submission_service.submit_advisor_evaluation(db, principal, assignment_id, payload)
    }


@router.get("/reviewer-assignments")
def list_reviewer_assignments(
    page: Annotated[Page, Query()],
    scope: Literal["me", "faculty"] = "me",
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = submission_service.list_reviewer_assignments(
        db, principal, scope, page, offering_id=offering_id, include_archived=include_archived
    )
    return {"data": rows, "meta": page.meta(total)}


@router.post("/reviewer-assignments", status_code=201)
def assign_reviewer(
    payload: ReviewerAssignCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": submission_service.assign_reviewer(db, principal, payload)}


@router.post("/reviewer-assignments/{ra_id}/evaluation", status_code=201)
def submit_reviewer_evaluation(
    ra_id: UUID,
    payload: ReviewerEvaluationCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": submission_service.submit_reviewer_evaluation(db, principal, ra_id, payload)}
