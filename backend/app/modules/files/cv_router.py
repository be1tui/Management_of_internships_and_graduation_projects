from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.permissions import Principal, lock_actor, require_principal
from app.db.session import get_db
from app.modules.files import service

router = APIRouter(prefix="/api/v1/student-cvs", tags=["student-cvs"])
FIELDS = "c.id,c.student_id,c.file_id,c.version,c.visibility,c.created_at,f.original_name file_name,f.size_bytes,f.mime_type,f.status file_status"


class CVInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_id: UUID


def profile(db, principal, lock=False):
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Chỉ sinh viên quản lý CV cá nhân")
    row = db.execute(
        text(
            "SELECT user_id FROM student_profiles WHERE user_id=:id"
            + (" FOR UPDATE" if lock else "")
        ),
        {"id": principal.user_id},
    ).first()
    if row is None:
        raise DomainError(
            409, "STUDENT_PROFILE_REQUIRED", "Cần hồ sơ sinh viên chính thức trước khi lưu CV"
        )


@router.get("")
def cvs(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    profile(db, principal)
    rows = db.execute(
        text(
            f"SELECT {FIELDS} FROM student_cvs c JOIN files f ON f.id=c.file_id WHERE c.student_id=:id ORDER BY c.version DESC"
        ),
        {"id": principal.user_id},
    ).mappings()
    return {"data": [dict(row) for row in rows]}


@router.post("", status_code=201)
def save_cv(
    payload: CVInput,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    lock_actor(db, principal)
    profile(db, principal, lock=True)
    file = service.owned(db, principal, payload.file_id, lock=True)
    if file["status"] != "READY" or file["scanned_at"] is None:
        raise DomainError(409, "FILE_NOT_READY", "CV chỉ nhận file đã quét đạt")
    if (
        file["mime_type"]
        not in {
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }
        or file["size_bytes"] > 10 * 1024 * 1024
    ):
        raise DomainError(422, "CV_FILE_TYPE", "CV phải là PDF/DOCX tối đa 10 MB")
    existing = db.scalar(
        text("SELECT id FROM student_cvs WHERE student_id=:uid AND file_id=:file"),
        {"uid": principal.user_id, "file": payload.file_id},
    )
    if existing is None:
        existing = db.scalar(
            text("""INSERT INTO student_cvs(student_id,file_id,version,visibility)
            SELECT :uid,:file,COALESCE(MAX(version),0)+1,'PRIVATE' FROM student_cvs WHERE student_id=:uid RETURNING id"""),
            {"uid": principal.user_id, "file": payload.file_id},
        )
        service.audit(
            db, principal, payload.file_id, "CV_VERSION_CREATED", {"cv_id": str(existing)}
        )
    result = dict(
        db.execute(
            text(
                f"SELECT {FIELDS} FROM student_cvs c JOIN files f ON f.id=c.file_id WHERE c.id=:id"
            ),
            {"id": existing},
        )
        .mappings()
        .one()
    )
    db.commit()
    return {"data": result}
