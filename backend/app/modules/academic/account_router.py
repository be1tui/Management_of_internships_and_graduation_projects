from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.permissions import Principal, require_role
from app.db.session import get_db
from app.modules.academic.account_imports import import_accounts, send_student_invitation
from app.modules.academic.import_files import (
    build_student_accounts_template_xlsx,
    parse_student_accounts_file,
)
from app.modules.academic.schemas import StudentAccountsImport

router = APIRouter(prefix="/api/v1/academic/student-accounts", tags=["academic-accounts"])
training = require_role("TRAINING")


@router.get("/template")
def download_accounts_template(principal: Principal = Depends(training)):
    return Response(
        content=build_student_accounts_template_xlsx(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="mau_tai_khoan_sinh_vien.xlsx"'
        },
    )


@router.post("/import")
def import_json(
    payload: StudentAccountsImport,
    principal: Principal = Depends(training),
    db: Session = Depends(get_db),
):
    return {"data": import_accounts(db, principal, payload)}


@router.post("/import-file")
def import_file(
    class_id: Annotated[UUID, Form()],
    reason: Annotated[str, Form(min_length=5, max_length=2000)],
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
    payload = StudentAccountsImport(
        class_id=class_id,
        reason=reason,
        source_verified=True,
        mode=mode,
        preview_token=preview_token,
        rows=parse_student_accounts_file(file.filename or "", file.file.read(2 * 1024 * 1024 + 1)),
    )
    return {"data": import_accounts(db, principal, payload)}


@router.post("/{user_id}/send-invite")
def send_invitation(
    user_id: UUID, principal: Principal = Depends(training), db: Session = Depends(get_db)
):
    return {"data": send_student_invitation(db, principal, user_id)}
