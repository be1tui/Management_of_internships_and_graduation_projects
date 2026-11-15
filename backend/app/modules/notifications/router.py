from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.pagination import Page
from app.core.permissions import Principal, lock_actor, require_principal, require_role
from app.db.session import get_db
from app.modules.notifications.scheduler import run_all_maintenance

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])
FIELDS = "id,recipient_id,type,subject,COALESCE(payload_json->>'body','') body,payload_json->>'link' link,read_at,created_at"


@router.get("")
def notifications(
    page: Annotated[Page, Query()],
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    params = {"uid": principal.user_id, "limit": page.page_size, "offset": page.offset}
    count = db.scalar(text("SELECT count(*) FROM notifications WHERE recipient_id=:uid"), params)
    rows = db.execute(
        text(
            f"SELECT {FIELDS} FROM notifications WHERE recipient_id=:uid ORDER BY created_at DESC,id OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return {"data": [dict(r) for r in rows], "meta": page.meta(count)}


@router.patch("/{notification_id}/read")
def read(
    notification_id: UUID,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    lock_actor(db, principal)
    row = (
        db.execute(
            text(
                f"UPDATE notifications SET read_at=COALESCE(read_at,now()) WHERE id=:id AND recipient_id=:uid RETURNING {FIELDS}"
            ),
            {"id": notification_id, "uid": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy thông báo")
    db.commit()
    return {"data": dict(row)}


@router.post("/run-maintenance")
def trigger_maintenance(
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    lock_actor(db, principal)
    return {"data": run_all_maintenance(db)}
