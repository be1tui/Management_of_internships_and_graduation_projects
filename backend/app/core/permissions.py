from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.security import decode_access_token, now
from app.db.session import get_db

bearer = HTTPBearer(auto_error=False)


@dataclass
class Principal:
    user_id: UUID
    session_id: UUID
    authz_version: int
    roles: list[dict]

    def has_role(self, code: str):
        return any(r["role_code"] == code for r in self.roles)

    def permits(self, code: str, faculty_id: UUID | None = None, offering_id: UUID | None = None):
        """No ADMIN bypass for academic/business actions: appendix H is explicit."""
        return any(
            r["role_code"] == code
            and (r["faculty_id"] is None or r["faculty_id"] == faculty_id)
            and (r["offering_id"] is None or r["offering_id"] == offering_id)
            for r in self.roles
        )


def active_roles(db: Session, user_id: UUID):
    return [
        dict(row)
        for row in db.execute(
            text("""SELECT ur.id,ur.user_id,r.code role_code,r.name role_name,
        ur.faculty_id,f.name faculty_name,ur.offering_id,ur.valid_from,ur.valid_to
        FROM user_roles ur JOIN roles r ON r.id=ur.role_id LEFT JOIN faculties f ON f.id=ur.faculty_id
        WHERE ur.user_id=:uid AND (ur.valid_from IS NULL OR ur.valid_from<=now())
          AND (ur.valid_to IS NULL OR ur.valid_to>now()) ORDER BY r.code,ur.id"""),
            {"uid": user_id},
        ).mappings()
    ]


def require_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise DomainError(401, "UNAUTHORIZED", "Vui lòng đăng nhập")
    payload = decode_access_token(credentials.credentials)
    row = (
        db.execute(
            text("""SELECT u.id,u.status,u.authz_version,s.revoked_at,s.expires_at
        FROM users u JOIN auth_sessions s ON s.user_id=u.id
        WHERE u.id=:uid AND s.id=:sid"""),
            {"uid": payload["sub"], "sid": payload["sid"]},
        )
        .mappings()
        .first()
    )
    if (
        not row
        or row["status"] != "ACTIVE"
        or row["revoked_at"] is not None
        or row["expires_at"] <= now()
        or row["authz_version"] != payload["authz_version"]
    ):
        raise DomainError(401, "SESSION_REVOKED", "Phiên đăng nhập đã hết hạn hoặc bị thu hồi")
    return Principal(row["id"], payload["sid"], row["authz_version"], active_roles(db, row["id"]))


def require_role(code: str):
    def dependency(principal: Principal = Depends(require_principal)):
        if not principal.has_role(code) or (code == "ADMIN" and not principal.permits("ADMIN")):
            raise DomainError(403, "FORBIDDEN", "Bạn không có quyền thực hiện thao tác này")
        return principal

    return dependency


def lock_actor(db: Session, principal: Principal, *, check_session: bool = True):
    """Revalidate after acquiring the user lock; used by all account mutations."""
    user = (
        db.execute(text("SELECT * FROM users WHERE id=:uid FOR UPDATE"), {"uid": principal.user_id})
        .mappings()
        .one()
    )
    session = (
        db.execute(
            text("SELECT * FROM auth_sessions WHERE id=:sid FOR UPDATE"),
            {"sid": principal.session_id},
        )
        .mappings()
        .one()
    )
    if (
        user["status"] != "ACTIVE"
        or user["authz_version"] != principal.authz_version
        or (check_session and (session["revoked_at"] is not None or session["expires_at"] <= now()))
    ):
        raise DomainError(401, "SESSION_REVOKED", "Phiên đăng nhập đã bị thu hồi")
    principal.roles = active_roles(db, principal.user_id)
    return user
