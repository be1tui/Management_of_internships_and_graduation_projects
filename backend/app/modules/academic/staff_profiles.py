import hashlib
import json

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.admin.service import search_pattern, sort_expression

STAFF_ROLE = """EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
    LEFT JOIN course_offerings o ON o.id=ur.offering_id WHERE ur.user_id=u.id
    AND r.code IN ('TRAINING','FACULTY','ADVISOR','REVIEWER','PANEL')
    AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now())
    AND (ur.faculty_id IS NULL OR ur.faculty_id=:faculty)
    AND (ur.offering_id IS NULL OR o.faculty_id=:faculty))"""
SCOPE = """EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
    WHERE ur.user_id=:actor AND r.code='TRAINING' AND ur.offering_id IS NULL
    AND (ur.faculty_id IS NULL OR ur.faculty_id=sp.faculty_id)
    AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now()))"""
JOINS = (
    "FROM staff_profiles sp JOIN users u ON u.id=sp.user_id JOIN faculties f ON f.id=sp.faculty_id"
)
FIELDS = "sp.*,u.username,u.email,u.status account_status,f.name faculty_name"


def read_profile(row):
    data = dict(row)
    snapshot = {
        k: data[k]
        for k in [
            "user_id",
            "staff_code",
            "faculty_id",
            "full_name",
            "title",
            "expertise",
            "max_supervisions",
            "phone",
            "updated_at",
        ]
    }
    data["revision"] = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, default=str).encode()
    ).hexdigest()
    return data


def authorize_faculty(db, principal, faculty_id):
    if not principal.permits("TRAINING", faculty_id=faculty_id) or not db.scalar(
        text("SELECT EXISTS(SELECT 1 FROM faculties WHERE id=:id)"), {"id": faculty_id}
    ):
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy khoa trong phạm vi được cấp")


def candidates(db, principal, faculty_id, page, search=None):
    authorize_faculty(db, principal, faculty_id)
    condition = f"""u.status IN ('INVITED','ACTIVE') AND {STAFF_ROLE}
        AND NOT EXISTS(SELECT 1 FROM staff_profiles sp WHERE sp.user_id=u.id)
        AND (CAST(:search AS text) IS NULL OR u.username::text ILIKE :pattern OR u.email::text ILIKE :pattern)"""
    params = {
        "faculty": faculty_id,
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "offset": page.offset,
        "limit": page.page_size,
    }
    total = db.scalar(text(f"SELECT count(*) FROM users u WHERE {condition}"), params)
    rows = db.execute(
        text(
            f"SELECT u.id,u.username,u.email,u.status FROM users u WHERE {condition} ORDER BY u.username,u.id OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [dict(r) for r in rows], total


def list_profiles(db, principal, page, faculty_id=None, search=None, sort="staff_code"):
    condition = f"""{SCOPE} AND (CAST(:faculty AS uuid) IS NULL OR sp.faculty_id=:faculty)
        AND (CAST(:search AS text) IS NULL OR sp.staff_code ILIKE :pattern OR sp.full_name ILIKE :pattern OR u.username::text ILIKE :pattern OR u.email::text ILIKE :pattern)"""
    params = {
        "actor": principal.user_id,
        "faculty": faculty_id,
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "offset": page.offset,
        "limit": page.page_size,
    }
    order = sort_expression(
        sort,
        {
            "staff_code": "sp.staff_code",
            "full_name": "sp.full_name",
            "max_supervisions": "sp.max_supervisions",
        },
        "sp.user_id",
    )
    total = db.scalar(text(f"SELECT count(*) {JOINS} WHERE {condition}"), params)
    rows = db.execute(
        text(
            f"SELECT {FIELDS} {JOINS} WHERE {condition} ORDER BY {order} OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [read_profile(row) for row in rows], total


def record_decision(db, principal, user_id, action, reason, before, after):
    db.execute(
        text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason)
        VALUES ('staff_profiles',:id,:action,:actor,:reason)"""),
        {"id": user_id, "action": action, "actor": principal.user_id, "reason": reason},
    )
    db.execute(
        text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
        VALUES (:actor,'staff_profiles',:id,:action,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {
            "id": user_id,
            "action": action,
            "actor": principal.user_id,
            "before": json.dumps(before, default=str),
            "after": json.dumps(after, default=str),
        },
    )


def create_profile(db, principal, payload):
    from app.modules.academic.service import training_actor

    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    training_actor(db, principal)
    authorize_faculty(db, principal, payload.faculty_id)
    user = (
        db.execute(
            text("SELECT id,status FROM users WHERE id=:id FOR UPDATE"), {"id": payload.user_id}
        )
        .mappings()
        .first()
    )
    if (
        not user
        or user["status"] not in {"INVITED", "ACTIVE"}
        or not db.scalar(
            text(f"SELECT EXISTS(SELECT 1 FROM users u WHERE u.id=:id AND {STAFF_ROLE})"),
            {"id": payload.user_id, "faculty": payload.faculty_id},
        )
    ):
        raise DomainError(
            409,
            "STAFF_ROLE_REQUIRED",
            "Cần tài khoản INVITED/ACTIVE và vai trò cán bộ còn hiệu lực đúng khoa",
        )
    values = payload.model_dump(exclude={"reason"})
    columns, binds = ",".join(values), ",".join(":" + k for k in values)
    row = dict(
        db.execute(
            text(f"INSERT INTO staff_profiles({columns}) VALUES ({binds}) RETURNING *"), values
        )
        .mappings()
        .one()
    )
    record_decision(db, principal, payload.user_id, "STAFF_CREATED", payload.reason, None, row)
    result = (
        db.execute(text(f"SELECT {FIELDS} {JOINS} WHERE sp.user_id=:id"), {"id": payload.user_id})
        .mappings()
        .one()
    )
    data = read_profile(result)
    db.commit()
    return data


def edit_profile(db, principal, user_id, payload):
    from app.modules.academic.service import training_actor

    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    training_actor(db, principal)
    row = (
        db.execute(
            text(f"SELECT {FIELDS} {JOINS} WHERE sp.user_id=:id AND {SCOPE} FOR UPDATE OF sp"),
            {"id": user_id, "actor": principal.user_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy hồ sơ cán bộ trong phạm vi được cấp")
    before = read_profile(row)
    if before["revision"] != payload.expected_revision:
        raise DomainError(409, "STALE_PROFILE", "Hồ sơ đã thay đổi; cần tải lại trước khi sửa")
    values = payload.model_dump(exclude={"reason", "expected_revision"})
    assignments = ",".join(k + "=:" + k for k in values)
    updated = dict(
        db.execute(
            text(f"UPDATE staff_profiles SET {assignments} WHERE user_id=:id RETURNING *"),
            {**values, "id": user_id},
        )
        .mappings()
        .one()
    )
    record_decision(
        db,
        principal,
        user_id,
        "STAFF_UPDATED",
        payload.reason,
        {k: before[k] for k in updated},
        updated,
    )
    result = (
        db.execute(text(f"SELECT {FIELDS} {JOINS} WHERE sp.user_id=:id"), {"id": user_id})
        .mappings()
        .one()
    )
    data = read_profile(result)
    db.commit()
    return data
