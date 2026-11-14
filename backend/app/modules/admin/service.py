from urllib.parse import urlencode

from sqlalchemy import text

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.core.mail import send_action_email
from app.core.permissions import active_roles, lock_actor
from app.modules.auth.repository import USER_FIELDS, USER_JOIN, user_read
from app.modules.auth.service import action_token, audit, revoke_all


def require_admin_after_lock(db, principal):
    lock_actor(db, principal)
    if not principal.has_role("ADMIN"):
        raise DomainError(403, "FORBIDDEN", "Cần quyền quản trị hệ thống")


def list_users(db, page, search=None):
    condition = "(:search IS NULL OR u.username::text ILIKE :pattern OR u.email::text ILIKE :pattern OR COALESCE(sp.full_name,st.full_name,'') ILIKE :pattern)"
    params = {
        "search": search or None,
        "pattern": f"%{search or ''}%",
        "offset": page.offset,
        "limit": page.page_size,
    }
    # Cast nullable bind explicitly; avoid unknown parameter type with psycopg.
    condition = condition.replace(":search IS NULL", "CAST(:search AS text) IS NULL")
    total = db.scalar(text(f"SELECT count(*) {USER_JOIN} WHERE {condition}"), params)
    rows = db.execute(
        text(
            f"SELECT {USER_FIELDS} {USER_JOIN} WHERE {condition} ORDER BY u.created_at DESC,u.id OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [{**dict(row), "roles": active_roles(db, row["id"])} for row in rows], total


def send_invite(db, user):
    token = action_token(db, user["id"], "ACCOUNT_INVITE", minutes=24 * 60)
    send_action_email(
        user["email"],
        "Lời mời kích hoạt tài khoản DATN",
        get_settings().web_origin + "/account/activate?" + urlencode({"token": token}),
    )


def invite_user(db, principal, payload):
    # Serialize administrative account changes before acquiring user rows.
    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    require_admin_after_lock(db, principal)
    if len({(r.role_code, r.faculty_id, r.offering_id) for r in payload.roles}) != len(
        payload.roles
    ):
        raise DomainError(422, "DUPLICATE_ROLE", "Vai trò/phạm vi bị trùng")
    uid = db.scalar(
        text(
            "INSERT INTO users(username,email,status) VALUES (:name,:email,'INVITED') RETURNING id"
        ),
        {"name": payload.username, "email": str(payload.email)},
    )
    for grant in payload.roles:
        if grant.role_code == "ADMIN" and (grant.faculty_id or grant.offering_id):
            raise DomainError(422, "INVALID_SCOPE", "ADMIN không gán scope học vụ")
        if grant.offering_id:
            faculty = db.scalar(
                text("SELECT faculty_id FROM course_offerings WHERE id=:id"),
                {"id": grant.offering_id},
            )
            if faculty is None or (grant.faculty_id is not None and faculty != grant.faculty_id):
                raise DomainError(422, "INVALID_SCOPE", "Đợt học phần không thuộc phạm vi khoa")
        db.execute(
            text(
                "INSERT INTO user_roles(user_id,role_id,faculty_id,offering_id) SELECT :uid,id,:faculty,:offering FROM roles WHERE code=:code"
            ),
            {
                "uid": uid,
                "faculty": grant.faculty_id,
                "offering": grant.offering_id,
                "code": grant.role_code,
            },
        )
    db.execute(text("INSERT INTO user_settings(user_id) VALUES (:uid)"), {"uid": uid})
    user = user_read(db, uid)
    send_invite(db, user)
    db.execute(
        text(
            "INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason) VALUES ('users',:id,'INVITE',:actor,:reason)"
        ),
        {"id": uid, "actor": principal.user_id, "reason": payload.reason},
    )
    audit(db, principal.user_id, "USER_INVITED", uid)
    db.commit()
    return {**user, "roles": active_roles(db, uid)}


def resend_invite(db, principal, uid):
    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    require_admin_after_lock(db, principal)
    user = (
        db.execute(text("SELECT id,email,status FROM users WHERE id=:uid FOR UPDATE"), {"uid": uid})
        .mappings()
        .first()
    )
    if not user:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy tài khoản")
    if user["status"] != "INVITED":
        raise DomainError(409, "USER_NOT_INVITED", "Chỉ gửi lời mời cho tài khoản chưa kích hoạt")
    send_invite(db, user)
    audit(db, principal.user_id, "INVITE_RESENT", uid)
    db.commit()


def change_status(db, principal, uid, payload):
    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    require_admin_after_lock(db, principal)
    user = (
        db.execute(text("SELECT * FROM users WHERE id=:uid FOR UPDATE"), {"uid": uid})
        .mappings()
        .first()
    )
    if not user:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy tài khoản")
    if uid == principal.user_id:
        raise DomainError(
            409, "SELF_STATUS_CHANGE", "Không tự thay trạng thái tài khoản quản trị đang dùng"
        )
    if payload.status == "ACTIVE" and (not user["password_hash"] or not user["email_verified_at"]):
        raise DomainError(
            409, "ACTIVATION_REQUIRED", "Tài khoản phải kích hoạt qua lời mời đã xác minh"
        )
    db.execute(
        text(
            "UPDATE users SET status=:status,authz_version=authz_version+1,locked_until=NULL,failed_login_count=0 WHERE id=:uid"
        ),
        {"status": payload.status, "uid": uid},
    )
    revoke_all(db, uid, "STATUS_CHANGED")
    db.execute(
        text(
            "INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason) VALUES ('users',:id,:action,:actor,:reason)"
        ),
        {"id": uid, "action": payload.status, "actor": principal.user_id, "reason": payload.reason},
    )
    audit(db, principal.user_id, "USER_STATUS_CHANGED", uid)
    db.commit()
    return {**user_read(db, uid), "roles": active_roles(db, uid)}
