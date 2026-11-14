import hashlib
import json

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.admin.schemas import RoleGrant
from app.modules.auth.service import revoke_all


def catalog(db):
    return {
        "roles": [
            dict(r)
            for r in db.execute(
                text("SELECT code,name FROM roles WHERE code<>'ENTERPRISE' ORDER BY code")
            ).mappings()
        ],
        "faculties": [
            dict(r)
            for r in db.execute(text("SELECT id,code,name FROM faculties ORDER BY code")).mappings()
        ],
        "offerings": [
            dict(r)
            for r in db.execute(
                text(
                    "SELECT id,faculty_id,name,status FROM course_offerings ORDER BY start_at DESC,id"
                )
            ).mappings()
        ],
    }


def validate_scope(db, grant, user_id=None):
    if grant.role_code == "ADMIN" and (grant.faculty_id or grant.offering_id):
        raise DomainError(422, "INVALID_SCOPE", "ADMIN chỉ có phạm vi quản trị toàn hệ thống")
    if grant.faculty_id and not db.scalar(
        text("SELECT EXISTS(SELECT 1 FROM faculties WHERE id=:id)"), {"id": grant.faculty_id}
    ):
        raise DomainError(422, "INVALID_SCOPE", "Khoa không tồn tại")
    offering_faculty = None
    if grant.offering_id:
        offering_faculty = db.scalar(
            text("SELECT faculty_id FROM course_offerings WHERE id=:id"), {"id": grant.offering_id}
        )
        if offering_faculty is None or (
            grant.faculty_id is not None and offering_faculty != grant.faculty_id
        ):
            raise DomainError(422, "INVALID_SCOPE", "Đợt học phần không thuộc khoa được chọn")
        if grant.faculty_id is None:
            grant.faculty_id = offering_faculty
    if grant.role_code == "STUDENT":
        faculty = (
            db.scalar(
                text(
                    "SELECT p.faculty_id FROM student_profiles sp JOIN student_classes c ON c.id=sp.class_id JOIN programs p ON p.id=c.program_id WHERE sp.user_id=:id"
                ),
                {"id": user_id},
            )
            if user_id
            else None
        )
        if faculty is None:
            raise DomainError(
                422,
                "OFFICIAL_STUDENT_REQUIRED",
                "Sinh viên cần hồ sơ chính thức từ import học vụ, không mời sinh viên qua form quản trị",
            )
        if grant.faculty_id != faculty or (offering_faculty and offering_faculty != faculty):
            raise DomainError(
                422, "STUDENT_SCOPE_MISMATCH", "Quyền STUDENT phải gắn khoa của hồ sơ chính thức"
            )


def read_roles(db, user_id):
    user = (
        db.execute(text("SELECT id,status,authz_version FROM users WHERE id=:id"), {"id": user_id})
        .mappings()
        .first()
    )
    if user is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy tài khoản")
    rows = [
        dict(r)
        for r in db.execute(
            text("""SELECT ur.*,r.code role_code,r.name role_name,
        f.name faculty_name,o.name offering_name,
        CASE WHEN ur.valid_to IS NOT NULL AND ur.valid_to<=now() THEN 'EXPIRED'
             WHEN ur.valid_from IS NOT NULL AND ur.valid_from>now() THEN 'SCHEDULED' ELSE 'ACTIVE' END state
        FROM user_roles ur JOIN roles r ON r.id=ur.role_id LEFT JOIN faculties f ON f.id=ur.faculty_id
        LEFT JOIN course_offerings o ON o.id=ur.offering_id WHERE ur.user_id=:id ORDER BY r.code,ur.id"""),
            {"id": user_id},
        ).mappings()
    ]
    # Derived labels/state do not invalidate an edit merely because a deadline passes.
    snapshot = {
        "user": dict(user),
        "roles": [
            {
                k: v
                for k, v in row.items()
                if k not in {"faculty_name", "offering_name", "role_name", "state"}
            }
            for row in rows
        ],
    }
    revision = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, default=str).encode()
    ).hexdigest()
    return {
        "user_id": user_id,
        "account_status": user["status"],
        "revision": revision,
        "assignments": rows,
    }


def change_role(db, principal, user_id, payload, assignment_id=None, revoke=False):
    from app.modules.admin.service import require_admin_after_lock

    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    require_admin_after_lock(db, principal)
    if user_id == principal.user_id:
        raise DomainError(
            409, "SELF_ROLE_CHANGE", "Không tự sửa quyền của tài khoản quản trị đang thao tác"
        )
    user = (
        db.execute(text("SELECT id,status FROM users WHERE id=:id FOR UPDATE"), {"id": user_id})
        .mappings()
        .first()
    )
    if user is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy tài khoản")
    before = read_roles(db, user_id)
    if before["revision"] != payload.expected_revision:
        raise DomainError(
            409, "STALE_ROLES", "Quyền hoặc trạng thái tài khoản đã thay đổi; cần tải lại"
        )
    existing = None
    if assignment_id:
        existing = next((r for r in before["assignments"] if r["id"] == assignment_id), None)
        if existing is None:
            raise DomainError(404, "NOT_FOUND", "Không tìm thấy quyền của tài khoản này")
        if existing["role_code"] == "ENTERPRISE":
            raise DomainError(
                409,
                "ENTERPRISE_WORKFLOW_REQUIRED",
                "Quyền doanh nghiệp phải quản lý qua liên kết và thành viên doanh nghiệp",
            )
    if not revoke:
        if user["status"] not in {"INVITED", "ACTIVE"}:
            raise DomainError(
                409,
                "USER_NOT_ELIGIBLE",
                "Chỉ cấp/đổi thời hạn quyền cho tài khoản INVITED hoặc ACTIVE",
            )
        grant = (
            payload
            if existing is None
            else RoleGrant(
                role_code=existing["role_code"],
                faculty_id=existing["faculty_id"],
                offering_id=existing["offering_id"],
                valid_from=payload.valid_from,
                valid_to=payload.valid_to,
            )
        )
        validate_scope(db, grant, user_id)
    if revoke:
        db.execute(
            text("DELETE FROM user_roles WHERE id=:id AND user_id=:uid"),
            {"id": assignment_id, "uid": user_id},
        )
        action = "ROLE_REVOKED"
    elif existing:
        db.execute(
            text("UPDATE user_roles SET valid_from=:start,valid_to=:end WHERE id=:id"),
            {"id": assignment_id, "start": payload.valid_from, "end": payload.valid_to},
        )
        action = "ROLE_PERIOD_CHANGED"
    else:
        assignment_id = db.scalar(
            text("""INSERT INTO user_roles(user_id,role_id,faculty_id,offering_id,valid_from,valid_to)
            SELECT :uid,id,:faculty,:offering,:start,:end FROM roles WHERE code=:role RETURNING id"""),
            {
                "uid": user_id,
                "faculty": payload.faculty_id,
                "offering": payload.offering_id,
                "start": payload.valid_from,
                "end": payload.valid_to,
                "role": payload.role_code,
            },
        )
        action = "ROLE_GRANTED"
    if not db.scalar(
        text("""SELECT EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id JOIN users u ON u.id=ur.user_id
        WHERE r.code='ADMIN' AND u.status='ACTIVE' AND ur.faculty_id IS NULL AND ur.offering_id IS NULL
        AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now()))""")
    ):
        raise DomainError(
            409, "ADMIN_REQUIRED", "Hệ thống cần ít nhất một quản trị viên đang hoạt động"
        )
    db.execute(text("UPDATE users SET authz_version=authz_version+1 WHERE id=:id"), {"id": user_id})
    revoke_all(db, user_id, "ROLES_CHANGED")
    after = read_roles(db, user_id)
    params = {
        "actor": principal.user_id,
        "id": assignment_id,
        "action": action,
        "reason": payload.reason,
    }
    db.execute(
        text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason)
        VALUES ('user_roles',:id,:action,:actor,:reason)"""),
        params,
    )
    db.execute(
        text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
        VALUES (:actor,'user_roles',:id,:action,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {
            **params,
            "before": json.dumps(before, default=str),
            "after": json.dumps(after, default=str),
        },
    )
    db.execute(
        text("""INSERT INTO notifications(recipient_id,type,subject,payload_json)
        VALUES (:uid,'ACCOUNT_ROLES_CHANGED','Quyền truy cập đã thay đổi; vui lòng đăng nhập lại',CAST(:payload AS jsonb))"""),
        {
            "uid": user_id,
            "payload": json.dumps({"action": action, "assignment_id": str(assignment_id)}),
        },
    )
    db.commit()
    return after
