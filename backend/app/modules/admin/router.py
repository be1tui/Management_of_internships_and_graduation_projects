from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_role
from app.db.session import get_db
from app.modules.admin import bulk_import, role_service, schemas, service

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
    status: schemas.UserStatusFilter | None = None,
    sort: schemas.UserSort = "-created_at",
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    rows, total = service.list_users(db, page, search, status, sort)
    return {"data": rows, "meta": page.meta(total)}


@router.post("/users/invite", status_code=201)
def invite_user(
    payload: schemas.InviteUser,
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    return {"data": service.invite_user(db, principal, payload)}


@router.get("/users/import-template")
def download_import_template(principal: Principal = Depends(require_role("ADMIN"))):
    return Response(
        bulk_import.build_template_xlsx(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="admin-users-import-template.xlsx"'},
    )


@router.post("/users/import-file")
def import_users_file(
    file: Annotated[UploadFile, File()],
    reason: Annotated[str, Form(min_length=5, max_length=2000)],
    mode: Annotated[Literal["PREVIEW", "COMMIT"], Form()] = "PREVIEW",
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    content = file.file.read(2 * 1024 * 1024 + 1)
    return {
        "data": bulk_import.import_users_file(
            db, principal, file.filename or "", content, mode=mode, reason=reason.strip()
        )
    }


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
    entity: str | None = Query(None, max_length=60),
    action: str | None = Query(None, max_length=60),
    sort: schemas.AuditSort = "-created_at",
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    rows, total = service.list_audit_logs(db, page, search, entity, action, sort)
    return {"data": rows, "meta": page.meta(total)}


@router.get("/role-catalog")
def role_catalog(
    principal: Principal = Depends(require_role("ADMIN")), db: Session = Depends(get_db)
):
    return {"data": role_service.catalog(db)}


@router.get("/users/{user_id}/roles")
def user_roles(
    user_id: UUID,
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    return {"data": role_service.read_roles(db, user_id)}


@router.post("/users/{user_id}/roles", status_code=201)
def assign_role(
    user_id: UUID,
    payload: schemas.AssignRole,
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    return {"data": role_service.change_role(db, principal, user_id, payload)}


@router.patch("/users/{user_id}/roles/{assignment_id}")
def role_period(
    user_id: UUID,
    assignment_id: UUID,
    payload: schemas.RolePeriod,
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    return {"data": role_service.change_role(db, principal, user_id, payload, assignment_id)}


@router.delete("/users/{user_id}/roles/{assignment_id}")
def revoke_role(
    user_id: UUID,
    assignment_id: UUID,
    payload: schemas.RoleDecision,
    principal: Principal = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    return {
        "data": role_service.change_role(
            db, principal, user_id, payload, assignment_id, revoke=True
        )
    }
