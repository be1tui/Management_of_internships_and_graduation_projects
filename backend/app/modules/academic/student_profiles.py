import hashlib
import json

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.admin.service import search_pattern, sort_expression

JOINS = """FROM student_profiles sp JOIN users u ON u.id=sp.user_id
    JOIN student_classes c ON c.id=sp.class_id JOIN programs p ON p.id=c.program_id
    JOIN faculties f ON f.id=p.faculty_id"""
SCOPE = """EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
    WHERE ur.user_id=:actor AND r.code='TRAINING' AND ur.offering_id IS NULL
    AND (ur.faculty_id IS NULL OR ur.faculty_id=p.faculty_id)
    AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now()))"""
FIELDS = """sp.*,u.username,u.email,u.status account_status,c.code class_code,c.cohort,
    p.faculty_id,f.name faculty_name"""


def read_profile(row):
    result = dict(row)
    if result.get("gpa") is not None:
        result["gpa"] = float(result["gpa"])
    snapshot = {
        k: result[k]
        for k in ["user_id", "student_code", "class_id", "full_name", "gpa", "status", "updated_at"]
    }
    result["revision"] = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, default=str).encode()
    ).hexdigest()
    return result


def list_profiles(
    db, principal, page, search=None, account_status=None, class_id=None, sort="student_code"
):
    condition = f"""{SCOPE} AND (CAST(:search AS text) IS NULL OR sp.student_code ILIKE :pattern
        OR sp.full_name ILIKE :pattern OR u.username::text ILIKE :pattern OR u.email::text ILIKE :pattern OR c.code ILIKE :pattern)
        AND (CAST(:status AS varchar) IS NULL OR u.status=:status)
        AND (CAST(:class AS uuid) IS NULL OR sp.class_id=:class)"""
    params = {
        "actor": principal.user_id,
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "status": account_status,
        "class": class_id,
        "offset": page.offset,
        "limit": page.page_size,
    }
    order = sort_expression(
        sort,
        {
            "student_code": "sp.student_code",
            "full_name": "sp.full_name",
            "class_code": "c.code",
            "gpa": "sp.gpa",
            "account_status": "u.status",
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


def correct_name(db, principal, user_id, payload):
    from app.modules.academic.service import training_actor

    # Same lock order as official account imports/invitations.
    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    training_actor(db, principal)
    params = {"id": user_id, "actor": principal.user_id}
    row = (
        db.execute(
            text(f"SELECT {FIELDS} {JOINS} WHERE sp.user_id=:id AND {SCOPE} FOR UPDATE OF sp"),
            params,
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy hồ sơ trong phạm vi được cấp")
    before = read_profile(row)
    if before["revision"] != payload.expected_revision:
        raise DomainError(
            409, "STALE_PROFILE", "Hồ sơ đã thay đổi; cần tải lại trước khi đính chính"
        )
    has_gpa_field = "gpa" in payload.model_fields_set
    new_gpa = float(payload.gpa) if payload.gpa is not None else None
    name_changed = payload.full_name != before["full_name"]
    gpa_changed = has_gpa_field and new_gpa != before["gpa"]

    if has_gpa_field:
        db.execute(
            text("UPDATE student_profiles SET full_name=:name, gpa=:gpa WHERE user_id=:id"),
            {"id": user_id, "name": payload.full_name, "gpa": payload.gpa},
        )
    else:
        db.execute(
            text("UPDATE student_profiles SET full_name=:name WHERE user_id=:id"),
            {"id": user_id, "name": payload.full_name},
        )

    if gpa_changed and not name_changed:
        approval_action = "GPA_UPDATED"
        audit_action = "STUDENT_GPA_UPDATED"
        before_json = {"gpa": before["gpa"]}
        after_json = {"gpa": new_gpa}
    elif has_gpa_field and gpa_changed and name_changed:
        approval_action = "PROFILE_CORRECTED"
        audit_action = "STUDENT_PROFILE_CORRECTED"
        before_json = {"full_name": before["full_name"], "gpa": before["gpa"]}
        after_json = {"full_name": payload.full_name, "gpa": new_gpa}
    else:
        approval_action = "NAME_CORRECTED"
        audit_action = "STUDENT_NAME_CORRECTED"
        before_json = {"full_name": before["full_name"]}
        after_json = {"full_name": payload.full_name}

    db.execute(
        text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason)
        VALUES ('student_profiles',:id,:action,:actor,:reason)"""),
        {**params, "action": approval_action, "reason": payload.reason},
    )
    db.execute(
        text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
        VALUES (:actor,'student_profiles',:id,:action,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {
            **params,
            "action": audit_action,
            "before": json.dumps(before_json),
            "after": json.dumps(after_json),
        },
    )
    updated = (
        db.execute(text(f"SELECT {FIELDS} {JOINS} WHERE sp.user_id=:id"), {"id": user_id})
        .mappings()
        .one()
    )
    result = read_profile(updated)
    db.commit()
    return result
