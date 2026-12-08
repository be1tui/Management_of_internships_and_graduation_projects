from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.pagination import Page
from app.core.permissions import Principal, require_role
from app.db.session import get_db
from app.modules.academic import repository, schemas, service, staff_profiles, student_profiles
from app.modules.academic.catalog_changes import change_catalog
from app.modules.academic.import_files import (
    build_unified_student_template_xlsx,
    parse_eligibility_file,
    parse_enrollment_file,
    parse_unified_student_file,
)
from app.modules.academic.unified_import import import_unified_students
from app.modules.admin.schemas import UserStatusFilter

router = APIRouter(prefix="/api/v1/academic", tags=["academic"])
training = require_role("TRAINING")


@router.get("/catalog")
def catalog(principal: Principal = Depends(training), db: Session = Depends(get_db)):
    return {"data": repository.catalog(db, principal)}


@router.post("/faculties", status_code=201)
def faculty(
    payload: schemas.FacultyCreate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.catalog_create(db, principal, "faculties", payload)}


@router.post("/programs", status_code=201)
def program(
    payload: schemas.ProgramCreate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.catalog_create(db, principal, "programs", payload)}


@router.post("/classes", status_code=201)
def student_class(
    payload: schemas.ClassCreate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.catalog_create(db, principal, "student_classes", payload)}


@router.post("/terms", status_code=201)
def term(
    payload: schemas.TermCreate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.catalog_create(db, principal, "academic_terms", payload)}


@router.post("/students", status_code=201)
def student(
    payload: schemas.StudentCreate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.create_student(db, principal, payload)}


@router.patch("/faculties/{item_id}")
def edit_faculty(
    item_id: UUID,
    payload: schemas.FacultyEdit,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": change_catalog(db, principal, "faculties", item_id, payload)}


@router.patch("/programs/{item_id}")
def edit_program(
    item_id: UUID,
    payload: schemas.ProgramEdit,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": change_catalog(db, principal, "programs", item_id, payload)}


@router.patch("/classes/{item_id}")
def edit_class(
    item_id: UUID,
    payload: schemas.ClassEdit,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": change_catalog(db, principal, "classes", item_id, payload)}


@router.patch("/terms/{item_id}")
def edit_term(
    item_id: UUID,
    payload: schemas.TermEdit,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": change_catalog(db, principal, "terms", item_id, payload)}


@router.delete("/catalog/{kind}/{item_id}")
def delete_catalog(
    kind: Literal["faculties", "programs", "classes", "terms"],
    item_id: UUID,
    payload: schemas.CatalogDecision,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": change_catalog(db, principal, kind, item_id, payload, delete=True)}


@router.post("/staff", status_code=201)
def staff(
    payload: schemas.StaffCreate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.create_staff(db, principal, payload)}


@router.get("/staff")
def list_staff(
    page: Annotated[Page, Query()],
    faculty_id: UUID | None = None,
    search: str | None = Query(None, max_length=200),
    sort: Literal[
        "staff_code",
        "-staff_code",
        "full_name",
        "-full_name",
        "max_supervisions",
        "-max_supervisions",
    ] = "staff_code",
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    rows, total = staff_profiles.list_profiles(db, principal, page, faculty_id, search, sort)
    return {"data": rows, "meta": page.meta(total)}


@router.get("/staff/candidates")
def staff_candidates(
    faculty_id: UUID,
    page: Annotated[Page, Query()],
    search: str | None = Query(None, max_length=200),
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    rows, total = staff_profiles.candidates(db, principal, faculty_id, page, search)
    return {"data": rows, "meta": page.meta(total)}


@router.patch("/staff/{user_id}")
def edit_staff(
    user_id: UUID,
    payload: schemas.StaffEdit,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": staff_profiles.edit_profile(db, principal, user_id, payload)}


@router.get("/students")
def list_students(
    page: Annotated[Page, Query()],
    search: str | None = Query(None, max_length=200),
    account_status: UserStatusFilter | None = None,
    class_id: UUID | None = None,
    sort: Literal[
        "student_code",
        "-student_code",
        "full_name",
        "-full_name",
        "class_code",
        "-class_code",
        "gpa",
        "-gpa",
        "account_status",
        "-account_status",
    ] = "student_code",
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    rows, total = student_profiles.list_profiles(
        db, principal, page, search, account_status, class_id, sort
    )
    return {"data": rows, "meta": page.meta(total)}


@router.patch("/students/{user_id}")
def correct_student_name(
    user_id: UUID,
    payload: schemas.StudentNameEdit,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": student_profiles.correct_name(db, principal, user_id, payload)}


@router.get("/offerings")
def offerings(principal: Principal = Depends(training), db: Session = Depends(get_db)):
    return {"data": repository.offerings(db, principal)}


@router.post("/offerings", status_code=201)
def create_offering(
    payload: schemas.OfferingCreate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.create_offering(db, principal, payload)}


@router.patch("/offerings/{offering_id}")
def update_offering(
    offering_id: UUID,
    payload: schemas.OfferingUpdate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.update_offering(db, principal, offering_id, payload)}


@router.patch("/offerings/{offering_id}/status")
def offering_status(
    offering_id: UUID,
    payload: schemas.OfferingTransition,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.transition_offering(db, principal, offering_id, payload)}


@router.post("/policies", status_code=201)
def policy(
    payload: schemas.PolicyCreate,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.create_policy(db, principal, payload)}


@router.get("/enrollments")
def enrollments(
    page: Annotated[Page, Query()],
    offering_id: UUID | None = None,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    rows, total = repository.enrollments(db, principal, page, offering_id)
    return {"data": rows, "meta": page.meta(total)}


@router.post("/enrollments/import")
def import_enrollments(
    payload: schemas.ImportEnrollments,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.import_rows(db, principal, payload, "ENROLLMENTS")}


@router.post("/eligibility/import")
def import_eligibility(
    payload: schemas.ImportEligibility,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.import_rows(db, principal, payload, "ELIGIBILITY")}


@router.post("/enrollments/import-file")
def import_file(
    offering_id: Annotated[UUID, Form()],
    file: Annotated[UploadFile, File()],
    mode: Annotated[Literal["PREVIEW", "COMMIT"], Form()] = "PREVIEW",
    preview_token: Annotated[str | None, Form()] = None,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    content = file.file.read(2 * 1024 * 1024 + 1)
    payload = schemas.ImportEnrollments(
        offering_id=offering_id,
        mode=mode,
        preview_token=preview_token,
        rows=parse_enrollment_file(file.filename or "", content),
    )
    return {"data": service.import_rows(db, principal, payload, "ENROLLMENTS")}


@router.get("/eligibility")
def eligibility(
    offering_id: UUID,
    page: Annotated[Page, Query()],
    search: str | None = Query(None, max_length=200),
    status: schemas.EligibilityStatus | None = None,
    sort: schemas.EligibilitySort = "student_code",
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    rows, total = repository.eligibility(db, principal, offering_id, page, search, status, sort)
    return {"data": rows, "meta": page.meta(total)}


@router.post("/eligibility/import-file")
def import_eligibility_file(
    offering_id: Annotated[UUID, Form()],
    file: Annotated[UploadFile, File()],
    mode: Annotated[Literal["PREVIEW", "COMMIT"], Form()] = "PREVIEW",
    preview_token: Annotated[str | None, Form()] = None,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    payload = schemas.ImportEligibility(
        offering_id=offering_id,
        mode=mode,
        preview_token=preview_token,
        rows=parse_eligibility_file(file.filename or "", file.file.read(2 * 1024 * 1024 + 1)),
    )
    return {"data": service.import_rows(db, principal, payload, "ELIGIBILITY")}


@router.patch("/eligibility/{eligibility_id}/review")
def review(
    eligibility_id: UUID,
    payload: schemas.EligibilityReview,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": service.review_eligibility(db, principal, eligibility_id, payload)}


@router.get("/eligibility/me")
def my_eligibility(
    principal: Principal = Depends(require_role("STUDENT")), db: Session = Depends(get_db)
):
    rows = db.execute(
        text(
            "SELECT * FROM student_eligibility_checks WHERE student_id=:id ORDER BY created_at DESC,id"
        ),
        {"id": principal.user_id},
    ).mappings()
    return {"data": [dict(r) for r in rows]}


@router.get("/student-onboarding/template")
def download_unified_template(principal: Principal = Depends(training)):
    return Response(
        content=build_unified_student_template_xlsx(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="mau_import_sinh_vien_1_file.xlsx"'
        },
    )


@router.post("/student-onboarding/import-file")
def import_unified_file(
    offering_id: Annotated[UUID, Form()],
    source_verified: Annotated[bool, Form()],
    file: Annotated[UploadFile, File()],
    mode: Annotated[Literal["PREVIEW", "COMMIT"], Form()] = "PREVIEW",
    preview_token: Annotated[str | None, Form()] = None,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    if not source_verified:
        raise DomainError(
            422, "OFFICIAL_SOURCE_REQUIRED", "Cần xác nhận danh sách đã đối chiếu hồ sơ chính thức"
        )
    content = file.file.read(2 * 1024 * 1024 + 1)
    payload = schemas.UnifiedStudentImport(
        offering_id=offering_id,
        source_verified=True,
        mode=mode,
        preview_token=preview_token,
        rows=parse_unified_student_file(file.filename or "", content),
    )
    return {"data": import_unified_students(db, principal, payload)}
