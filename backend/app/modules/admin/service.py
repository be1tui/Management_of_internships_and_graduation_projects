import json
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
    if not principal.permits("ADMIN"):
        raise DomainError(403, "FORBIDDEN", "Cần quyền quản trị hệ thống")


def search_pattern(search):
    # Search text is literal: '%'/'_' in real usernames are not wildcard operators.
    value = (search or "").strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return "%" + value + "%"


def sort_expression(sort, columns, tie_breaker):
    key = sort.removeprefix("-")
    if key not in columns:
        raise DomainError(422, "INVALID_SORT", "Cột sắp xếp không được hỗ trợ")
    direction = "DESC" if sort.startswith("-") else "ASC"
    return f"{columns[key]} {direction} NULLS LAST, {tie_breaker} {direction}"


def list_users(db, page, search=None, status=None, sort="-created_at"):
    condition = """(CAST(:search AS text) IS NULL OR u.username::text ILIKE :pattern OR u.email::text ILIKE :pattern
        OR COALESCE(sp.full_name,st.full_name,emp.contact_person,emp.legal_name,'') ILIKE :pattern
        OR EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=u.id
            AND (r.code ILIKE :pattern OR r.name ILIKE :pattern)
            AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now())))
        AND (CAST(:status AS varchar) IS NULL OR u.status=:status)"""
    params = {
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "status": status,
        "offset": page.offset,
        "limit": page.page_size,
    }
    ordering = sort_expression(
        sort,
        {
            "created_at": "u.created_at",
            "full_name": "COALESCE(sp.full_name,st.full_name,emp.contact_person,emp.legal_name,u.username::text)",
            "email": "u.email",
            "username": "u.username",
            "last_login_at": "u.last_login_at",
            "status": "u.status",
        },
        "u.id",
    )
    total = db.scalar(text(f"SELECT count(*) {USER_JOIN} WHERE {condition}"), params)
    rows = db.execute(
        text(
            f"SELECT {USER_FIELDS} {USER_JOIN} WHERE {condition} ORDER BY {ordering} OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [{**dict(row), "roles": active_roles(db, row["id"])} for row in rows], total


def list_audit_logs(db, page, search=None, entity=None, action=None, sort="-created_at"):
    actor_name = "COALESCE(sp.full_name,st.full_name,emp.contact_person,emp.legal_name,u.username::text)"
    joins = """FROM audit_logs a LEFT JOIN users u ON u.id=a.actor_id
        LEFT JOIN student_profiles sp ON sp.user_id=u.id LEFT JOIN staff_profiles st ON st.user_id=u.id
        LEFT JOIN LATERAL (
            SELECT NULLIF(BTRIM(ent.contact_person), '') contact_person,
                   NULLIF(BTRIM(ent.legal_name), '') legal_name
            FROM enterprise_members em
            JOIN enterprises ent ON ent.id=em.enterprise_id
            WHERE em.user_id=u.id
            ORDER BY em.active DESC, em.created_at DESC
            LIMIT 1
        ) emp ON TRUE"""
    condition = f"""(CAST(:search AS text) IS NULL OR a.action ILIKE :pattern OR a.entity ILIKE :pattern
        OR {actor_name} ILIKE :pattern OR u.email::text ILIKE :pattern)
        AND (CAST(:entity AS varchar) IS NULL OR a.entity=:entity)
        AND (CAST(:action AS varchar) IS NULL OR a.action=:action)"""
    params = {
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "entity": entity,
        "action": action,
        "offset": page.offset,
        "limit": page.page_size,
    }
    ordering = sort_expression(
        sort,
        {
            "created_at": "a.created_at",
            "action": "a.action",
            "entity": "a.entity",
            "actor_name": actor_name,
        },
        "a.id",
    )
    total = db.scalar(text(f"SELECT count(*) {joins} WHERE {condition}"), params)
    rows = db.execute(
        text(
            f"SELECT a.*,{actor_name} actor_name {joins} WHERE {condition} ORDER BY {ordering} OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [dict(row) for row in rows], total


def send_invite(db, user):
    token = action_token(db, user["id"], "ACCOUNT_INVITE", minutes=24 * 60)
    send_action_email(
        user["email"],
        "Lời mời kích hoạt tài khoản DATN",
        get_settings().web_origin + "/account/activate?" + urlencode({"token": token}),
    )


def invite_user(db, principal, payload):
    from app.modules.admin.role_service import validate_scope

    # Serialize administrative account changes before acquiring user rows.
    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    require_admin_after_lock(db, principal)
    for grant in payload.roles:
        validate_scope(db, grant)
    if len({(r.role_code, r.faculty_id, r.offering_id) for r in payload.roles}) != len(
        payload.roles
    ):
        raise DomainError(422, "DUPLICATE_ROLE", "Vai trò/phạm vi bị trùng")
    uid = db.scalar(
        text(
            "INSERT INTO users(username,email,phone,status) VALUES (:name,:email,:phone,'INVITED') RETURNING id"
        ),
        {"name": payload.username, "email": str(payload.email), "phone": payload.phone},
    )
    staff_faculty_id = payload.faculty_id or next(
        (grant.faculty_id for grant in payload.roles if grant.faculty_id is not None),
        None,
    )
    needs_staff_profile = any(
        grant.role_code in {"FACULTY", "ADVISOR", "REVIEWER", "PANEL"} for grant in payload.roles
    )
    if (payload.staff_code or needs_staff_profile) and staff_faculty_id is None:
        if payload.staff_code:
            raise DomainError(
                422, "STAFF_FACULTY_REQUIRED", "Cần chọn Khoa khi tạo hồ sơ cán bộ/giảng viên"
            )
    if staff_faculty_id is not None and (
        payload.staff_code or payload.full_name or payload.title or needs_staff_profile
    ):
        staff_code = payload.staff_code or f"GV_{payload.username[:24]}"
        db.execute(
            text("""
            INSERT INTO staff_profiles(user_id,staff_code,faculty_id,full_name,title,max_supervisions,expertise,phone)
            VALUES (:uid,:code,:faculty,:full_name,:title,:max_sup,:expertise,:phone)
        """),
            {
                "uid": uid,
                "code": staff_code,
                "faculty": staff_faculty_id,
                "full_name": payload.full_name or payload.username,
                "title": payload.title,
                "max_sup": payload.max_supervisions,
                "expertise": payload.expertise,
                "phone": payload.phone,
            },
        )
    for grant in payload.roles:
        assignment_id = db.scalar(
            text(
                "INSERT INTO user_roles(user_id,role_id,faculty_id,offering_id,valid_from,valid_to) SELECT :uid,id,:faculty,:offering,:start,:end FROM roles WHERE code=:code RETURNING id"
            ),
            {
                "uid": uid,
                "faculty": grant.faculty_id,
                "offering": grant.offering_id,
                "code": grant.role_code,
                "start": grant.valid_from,
                "end": grant.valid_to,
            },
        )
        db.execute(
            text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason)
            VALUES ('user_roles',:id,'ROLE_GRANTED',:actor,:reason)"""),
            {"id": assignment_id, "actor": principal.user_id, "reason": payload.reason},
        )
        db.execute(
            text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
            VALUES (:actor,'user_roles',:id,'ROLE_GRANTED',CAST(:payload AS jsonb))"""),
            {
                "actor": principal.user_id,
                "id": assignment_id,
                "payload": json.dumps({"user_id": str(uid), **grant.model_dump(mode="json")}),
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


def _sync_enterprise_on_user_status(db, actor_id, uid, new_status):
    """Đồng bộ trạng thái doanh nghiệp, liên kết và tin tuyển dụng theo tài khoản DN (mô hình 1 DN = 1 tài khoản)."""
    enterprise_ids = db.scalars(
        text("SELECT enterprise_id FROM enterprise_members WHERE user_id=:uid"),
        {"uid": uid},
    ).all()
    if not enterprise_ids:
        return
    if new_status in {"LOCKED", "SUSPENDED", "DISABLED"}:
        db.execute(
            text("UPDATE enterprise_members SET active=false, updated_at=now() WHERE user_id=:uid AND active=true"),
            {"uid": uid},
        )
        for eid in enterprise_ids:
            other_active = db.scalar(
                text(
                    """SELECT 1 FROM enterprise_members em
                       JOIN users u ON u.id = em.user_id
                       WHERE em.enterprise_id=:eid AND em.user_id<>:uid
                         AND em.active=true AND u.status='ACTIVE'
                       LIMIT 1"""
                ),
                {"eid": eid, "uid": uid},
            )
            if other_active:
                continue
            db.execute(
                text("UPDATE enterprises SET status='SUSPENDED', updated_at=now() WHERE id=:eid AND status='ACTIVE'"),
                {"eid": eid},
            )
            db.execute(
                text(
                    "UPDATE enterprise_partnerships SET status='SUSPENDED', updated_at=now() WHERE enterprise_id=:eid AND status='ACTIVE'"
                ),
                {"eid": eid},
            )
            db.execute(
                text(
                    """UPDATE internship_postings
                       SET status='CLOSED', updated_at=now()
                       WHERE partnership_id IN (SELECT id FROM enterprise_partnerships WHERE enterprise_id=:eid)
                         AND status IN ('DRAFT','PENDING_REVIEW','PUBLISHED')"""
                ),
                {"eid": eid},
            )
            audit(db, actor_id, "ENTERPRISE_SUSPENDED_BY_USER_LOCK", eid)
    elif new_status == "ACTIVE":
        db.execute(
            text("UPDATE enterprise_members SET active=true, updated_at=now() WHERE user_id=:uid AND active=false"),
            {"uid": uid},
        )
        for eid in enterprise_ids:
            db.execute(
                text("UPDATE enterprises SET status='ACTIVE', updated_at=now() WHERE id=:eid AND status='SUSPENDED'"),
                {"eid": eid},
            )
            db.execute(
                text(
                    """UPDATE enterprise_partnerships
                       SET status='ACTIVE', updated_at=now()
                       WHERE enterprise_id=:eid AND status='SUSPENDED'
                         AND verified_by IS NOT NULL AND valid_to >= CURRENT_DATE"""
                ),
                {"eid": eid},
            )
            audit(db, actor_id, "ENTERPRISE_RESTORED_BY_USER_UNLOCK", eid)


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
    _sync_enterprise_on_user_status(db, principal.user_id, uid, payload.status)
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
