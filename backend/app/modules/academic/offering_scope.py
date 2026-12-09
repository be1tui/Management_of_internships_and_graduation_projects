"""Tiện ích kiểm soát phạm vi hiển thị và khóa ghi theo trạng thái đợt học phần (CLOSED/ARCHIVED)."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError

CLOSED_OFFERING_STATUSES = ("CLOSED", "ARCHIVED")


def offering_visibility_sql(
    alias: str = "o",
    *,
    offering_id: UUID | None = None,
    include_archived: bool = False,
) -> str:
    """Trả về điều kiện SQL lọc đợt học phần: ẩn CLOSED/ARCHIVED mặc định trừ khi chỉ định đợt hoặc include_archived."""
    if offering_id is not None:
        return f"{alias}.id = :offering_id"
    if include_archived:
        return "1=1"
    return f"{alias}.status NOT IN ('CLOSED', 'ARCHIVED')"


def ensure_offering_writable(db: Session, offering_id: UUID | None) -> None:
    """Chặn mọi thao tác ghi nếu đợt học phần đã CLOSED hoặc ARCHIVED."""
    if offering_id is None:
        return
    status = db.scalar(
        text("SELECT status FROM course_offerings WHERE id = :oid"),
        {"oid": offering_id},
    )
    if status in CLOSED_OFFERING_STATUSES:
        raise DomainError(
            409,
            "OFFERING_CLOSED",
            "Đợt học phần đã đóng hoặc lưu trữ (chỉ xem), không thể thay đổi dữ liệu",
        )
