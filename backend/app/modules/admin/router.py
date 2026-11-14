from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_role
from app.db.session import get_db
from app.modules.admin import schemas, service

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/system-health")
def system_health(
    principal: Principal = Depends(require_role("ADMIN")), db: Session = Depends(get_db)
):
    from time import perf_counter

    from app.modules.health.router import check_storage

    started = perf_counter()
    services = []
    try:
        db.scalar(text("SELECT 1"))
        status = "HEALTHY"
    except Exception:
        db.rollback()
        status = "UNAVAILABLE"
    services.append(
        {
            "name": "PostgreSQL",
            "status": status,
            "latency_ms": round((perf_counter() - started) * 1000),
        }
    )
    started = perf_counter()
    try:
        storage = check_storage()
    except Exception:
        storage = False
    services.append(
        {
            "name": "MinIO",
            "status": "HEALTHY" if storage else "UNAVAILABLE",
            "latency_ms": round((perf_counter() - started) * 1000),
        }
    )
    # No backup job exists yet; no synthetic backup records or uptime metrics.
    return {"data": {"services": services, "backups": []}}


@router.get("/users")
def users(
    page: Annotated[Page, Query()],
    search: str | None = Query(None, max_length=200),
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    rows, total = service.list_users(db, page, search)
    return {"data": rows, "meta": page.meta(total)}


@router.post("/users/invite", status_code=201)
def invite_user(
    payload: schemas.InviteUser,
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    return {"data": service.invite_user(db, principal, payload)}


@router.post("/users/{user_id}/resend-invite")
def resend_invite(
    user_id: UUID,
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    service.resend_invite(db, principal, user_id)
    return {"data": {"sent": True, "message": "Dịch vụ SMTP đã nhận thư mời kích hoạt."}}


@router.patch("/users/{user_id}/status")
def change_status(
    user_id: UUID,
    payload: schemas.UserStatusUpdate,
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    return {"data": service.change_status(db, principal, user_id, payload)}


@router.get("/audit-logs")
def audit_logs(
    page: Annotated[Page, Query()],
    search: str | None = Query(None, max_length=200),
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    condition = (
        "(CAST(:search AS text) IS NULL OR a.action ILIKE :pattern OR a.entity ILIKE :pattern)"
    )
    params = {
        "search": search or None,
        "pattern": f"%{search or ''}%",
        "offset": page.offset,
        "limit": page.page_size,
    }
    total = db.scalar(text(f"SELECT count(*) FROM audit_logs a WHERE {condition}"), params)
    rows = db.execute(
        text(f"""SELECT a.*,COALESCE(sp.full_name,st.full_name,u.username::text) actor_name
        FROM audit_logs a LEFT JOIN users u ON u.id=a.actor_id
        LEFT JOIN student_profiles sp ON sp.user_id=u.id LEFT JOIN staff_profiles st ON st.user_id=u.id
        WHERE {condition} ORDER BY a.created_at DESC,a.id OFFSET :offset LIMIT :limit"""),
        params,
    ).mappings()
    return {"data": [dict(r) for r in rows], "meta": page.meta(total)}
