"""Audited catalog changes; database foreign keys remain the deletion authority."""

import hashlib
import json

from sqlalchemy import text

from app.core.exceptions import DomainError

TABLES = {
    "faculties": "faculties",
    "programs": "programs",
    "classes": "student_classes",
    "terms": "academic_terms",
}


def with_revision(table, row):
    data = dict(row)
    snapshot = {
        k: v
        for k, v in data.items()
        if k != "revision" and not (table == "student_classes" and k == "faculty_id")
    }
    data["revision"] = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, default=str).encode()
    ).hexdigest()
    return data


def change_catalog(db, principal, kind, item_id, payload, delete=False):
    from app.modules.academic.service import training_actor

    training_actor(db, principal)
    table = TABLES[kind]
    # Scope first: do not reveal another faculty's catalog row even for a stale request.
    if table in {"faculties", "academic_terms"}:
        if not principal.permits("TRAINING"):
            raise DomainError(403, "FORBIDDEN", "Cần quyền Đào tạo toàn trường")
        scope, params = "", {"id": item_id}
    else:
        scope = """AND EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
            WHERE ur.user_id=:actor AND r.code='TRAINING' AND ur.offering_id IS NULL
            AND (ur.faculty_id IS NULL OR ur.faculty_id={faculty})
            AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now()))"""
        faculty = (
            "c.faculty_id"
            if table == "programs"
            else "(SELECT p.faculty_id FROM programs p WHERE p.id=c.program_id)"
        )
        scope = scope.format(faculty=faculty)
        params = {"id": item_id, "actor": principal.user_id}
    row = (
        db.execute(
            text(f"SELECT c.* FROM {table} c WHERE c.id=:id {scope} FOR UPDATE OF c"), params
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy danh mục trong phạm vi được cấp")
    before = dict(row)
    if with_revision(table, before)["revision"] != payload.expected_revision:
        raise DomainError(
            409, "STALE_CATALOG", "Danh mục đã thay đổi; cần tải lại trước khi quyết định"
        )
    if (
        not delete
        and table == "academic_terms"
        and db.scalar(
            text("SELECT EXISTS(SELECT 1 FROM course_offerings WHERE term_id=:id)"), {"id": item_id}
        )
    ):
        raise DomainError(
            409,
            "TERM_IN_USE",
            "Học kỳ đã có đợt học phần; không đổi mốc học vụ qua thao tác danh mục",
        )
    if delete:
        # No CASCADE in the baseline FK: a concurrent/new reference fails atomically.
        db.execute(text(f"DELETE FROM {table} WHERE id=:id"), {"id": item_id})
        after = None
    else:
        values = payload.model_dump(exclude={"reason", "expected_revision"})
        assignments = ",".join(f"{key}=:{key}" for key in values)
        after = dict(
            db.execute(
                text(f"UPDATE {table} SET {assignments} WHERE id=:item_id RETURNING *"),
                {**values, "item_id": item_id},
            )
            .mappings()
            .one()
        )
    action = "CATALOG_DELETED" if delete else "CATALOG_UPDATED"
    db.execute(
        text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason)
        VALUES (:entity,:id,:action,:actor,:reason)"""),
        {
            "entity": table,
            "id": item_id,
            "action": action,
            "actor": principal.user_id,
            "reason": payload.reason,
        },
    )
    db.execute(
        text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
        VALUES (:actor,:entity,:id,:action,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {
            "actor": principal.user_id,
            "entity": table,
            "id": item_id,
            "action": action,
            "before": json.dumps(before, default=str),
            "after": json.dumps(after, default=str),
        },
    )
    db.commit()
    return {"id": item_id, "deleted": True} if delete else with_revision(table, after)
