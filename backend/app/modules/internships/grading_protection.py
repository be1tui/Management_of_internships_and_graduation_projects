from sqlalchemy import text

from app.core.exceptions import DomainError


def assert_source_mutable(db, placement_id, enrollment_id):
    protected = db.scalar(
        text("""SELECT EXISTS(SELECT 1 FROM internship_grades
        WHERE placement_id=:pid AND status='APPROVED') OR EXISTS(SELECT 1 FROM final_grades
        WHERE enrollment_id=:eid AND grade_status IN ('CALCULATED','APPROVED','LOCKED','PUBLISHED'))"""),
        {"pid": placement_id, "eid": enrollment_id},
    )
    if protected:
        raise DomainError(
            409,
            "GRADING_PROTECTED",
            "Nguồn điểm đã được sử dụng; cần quy trình đính chính trước khi thay đổi hồ sơ hoặc phiếu",
        )
