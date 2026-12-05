"""Official student accounts: validate/preview/atomic import; invitations are explicit.

No password generation, profile inference or implicit eligibility/enrollment. An exact
existing identity is preserved; an ambiguous/cross-scope identity is never overwritten.
"""

import json
import re
from decimal import Decimal

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.academic.import_files import parse_gpa_cell
from app.modules.academic.service import (
    make_preview_token,
    state_digest,
    training_actor,
    verify_preview_token,
)
from app.modules.auth.service import audit

PURPOSE = "STUDENT_ACCOUNTS"
EMAIL = TypeAdapter(EmailStr)


def authorized_class(db, principal, class_id, lock=False):
    row = (
        db.execute(
            text(
                """SELECT c.id,c.code,c.cohort,c.program_id,p.faculty_id,f.status faculty_status
        FROM student_classes c JOIN programs p ON p.id=c.program_id JOIN faculties f ON f.id=p.faculty_id
        WHERE c.id=:id"""
                + (" FOR SHARE OF c,p,f" if lock else "")
            ),
            {"id": class_id},
        )
        .mappings()
        .first()
    )
    if not row or not principal.permits("TRAINING", faculty_id=row["faculty_id"]):
        raise DomainError(404, "CLASS_NOT_FOUND", "Không tìm thấy lớp trong phạm vi được cấp")
    if row["faculty_status"] != "ACTIVE":
        raise DomainError(409, "FACULTY_INACTIVE", "Khoa không còn hoạt động")
    return dict(row)


def inspect_accounts(db, principal, payload, lock=False):
    cls = authorized_class(db, principal, payload.class_id, lock)
    results, states = [], []
    seen = {"student_code": set(), "username": set(), "email": set()}
    for index, raw in enumerate(payload.rows, 1):
        values = {key: value.strip() for key, value in raw.model_dump().items()}
        errors = []
        for key, label in [("student_code", "Mã SV"), ("full_name", "Họ tên")]:
            if not values[key]:
                errors.append(f"{label} không được trống")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,100}", values["username"]):
            errors.append("Tên đăng nhập cần 3–100 ký tự chữ/số/dấu . _ -")
        try:
            values["email"] = str(EMAIL.validate_python(values["email"]))
        except ValidationError:
            errors.append("Email không hợp lệ")
        parsed_gpa, gpa_error = parse_gpa_cell(values.get("gpa", ""))
        if gpa_error:
            errors.append(gpa_error)
        for key in seen:
            value = values[key] if key == "student_code" else values[key].casefold()
            if value in seen[key]:
                errors.append(
                    {"student_code": "Mã SV", "email": "Email", "username": "Tên đăng nhập"}[key]
                    + " trùng trong file"
                )
            seen[key].add(value)
        # Query conflicts without exposing the identity of another faculty's account.
        matches = (
            db.execute(
                text(
                    """SELECT u.id,u.username,u.email,u.status,u.updated_at,
            sp.student_code,sp.full_name,sp.class_id,sp.gpa,sp.updated_at profile_updated_at,
            EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE ur.user_id=u.id
                AND r.code='STUDENT' AND (ur.faculty_id IS NULL OR ur.faculty_id=:faculty)
                AND ur.offering_id IS NULL AND (ur.valid_from IS NULL OR ur.valid_from<=now())
                AND (ur.valid_to IS NULL OR ur.valid_to>now())) has_student_role
            FROM users u LEFT JOIN student_profiles sp ON sp.user_id=u.id
            WHERE u.username=:username OR u.email=:email OR sp.student_code=:student_code
            ORDER BY u.id"""
                    + (" FOR UPDATE OF u" if lock else "")
                ),
                {**values, "faculty": cls["faculty_id"]},
            )
            .mappings()
            .all()
        )
        exact = len(matches) == 1 and (
            matches[0]["student_code"] == values["student_code"]
            and matches[0]["full_name"] == values["full_name"]
            and matches[0]["class_id"] == payload.class_id
            and str(matches[0]["username"]).casefold() == values["username"].casefold()
            and str(matches[0]["email"]).casefold() == values["email"].casefold()
            and matches[0]["has_student_role"]
        )
        if matches and not exact:
            errors.append(
                "Mã SV, email hoặc tên đăng nhập đã được sử dụng; cần kiểm duyệt hồ sơ riêng"
            )
        action = "INVALID" if errors else "SKIP_EXISTING" if exact else "CREATE"
        existing_gpa = (
            float(matches[0]["gpa"])
            if exact and matches[0]["gpa"] is not None
            else None
        )
        next_gpa = float(parsed_gpa) if parsed_gpa is not None else None
        results.append(
            {
                "line": index,
                **values,
                "gpa": next_gpa,
                "existing_gpa": existing_gpa,
                "errors": errors,
                "action": action,
                "user_id": matches[0]["id"] if exact else None,
            }
        )
        states.append([dict(row) for row in matches])
    return cls, results, {"class": cls, "accounts": states}


def import_accounts(db, principal, payload):
    if not payload.reason.strip():
        raise DomainError(422, "REASON_REQUIRED", "Cần lý do và nguồn danh sách chính thức")
    expected = None
    if payload.mode == "COMMIT":
        # Same order as admin account mutations; concurrent imports cannot grant duplicate identities.
        db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
        training_actor(db, principal)
        expected = verify_preview_token(payload, principal, PURPOSE)
    cls, rows, state = inspect_accounts(db, principal, payload, lock=payload.mode == "COMMIT")
    errors = sum(bool(row["errors"]) for row in rows)
    fingerprint = {"rows": rows, "state": state}
    if payload.mode == "PREVIEW":
        return {
            "rows": rows,
            "error_count": errors,
            "imported_count": 0,
            "invitations_sent": 0,
            "preview_token": make_preview_token(payload, principal, PURPOSE, fingerprint)
            if not errors
            else None,
        }
    if errors:
        raise DomainError(
            422,
            "ACCOUNT_IMPORT_INVALID",
            "Danh sách có lỗi; chưa ghi tài khoản nào",
            {"rows": rows},
        )
    if expected != state_digest(fingerprint):
        raise DomainError(409, "PREVIEW_STALE", "Hồ sơ đã thay đổi sau preview; cần kiểm tra lại")
    created = []
    for row in rows:
        if row["action"] == "SKIP_EXISTING":
            if row["gpa"] is not None and row["gpa"] != row["existing_gpa"]:
                db.execute(
                    text("UPDATE student_profiles SET gpa=:gpa WHERE user_id=:uid"),
                    {"gpa": Decimal(f"{row['gpa']:.2f}"), "uid": row["user_id"]},
                )
                db.execute(
                    text(
                        """INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
                        VALUES (:actor,'student_profiles',:id,'STUDENT_GPA_UPDATED',CAST(:before AS jsonb),CAST(:after AS jsonb))"""
                    ),
                    {
                        "actor": principal.user_id,
                        "id": row["user_id"],
                        "before": json.dumps({"gpa": row["existing_gpa"]}),
                        "after": json.dumps({"gpa": row["gpa"]}),
                    },
                )
            continue
        uid = db.scalar(
            text(
                "INSERT INTO users(username,email,status) VALUES (:username,:email,'INVITED') RETURNING id"
            ),
            row,
        )
        db.execute(
            text(
                "INSERT INTO student_profiles(user_id,student_code,class_id,full_name,gpa) VALUES (:uid,:student_code,:class_id,:full_name,:gpa)"
            ),
            {
                "uid": uid,
                "student_code": row["student_code"],
                "class_id": payload.class_id,
                "full_name": row["full_name"],
                "gpa": Decimal(f"{row['gpa']:.2f}") if row["gpa"] is not None else None,
            },
        )
        db.execute(
            text(
                "INSERT INTO user_roles(user_id,role_id,faculty_id) SELECT :uid,id,:faculty FROM roles WHERE code='STUDENT'"
            ),
            {"uid": uid, "faculty": cls["faculty_id"]},
        )
        db.execute(text("INSERT INTO user_settings(user_id) VALUES (:uid)"), {"uid": uid})
        db.execute(
            text(
                "INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason) VALUES ('student_profiles',:id,'IMPORT_OFFICIAL',:actor,:reason)"
            ),
            {"id": uid, "actor": principal.user_id, "reason": payload.reason.strip()},
        )
        audit(db, principal.user_id, "STUDENT_ACCOUNT_IMPORTED", uid, entity="student_profiles")
        created.append(uid)
    db.commit()
    return {
        "imported_count": len(created),
        "skipped_count": len(rows) - len(created),
        "error_count": 0,
        "invitations_sent": 0,
        "created_user_ids": created,
        "message": "Đã nhập hồ sơ INVITED. Chưa gửi lời mời; gửi bằng thao tác riêng sau khi kiểm tra danh sách.",
    }


def send_student_invitation(db, principal, user_id):
    from app.modules.admin.service import send_invite

    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    training_actor(db, principal)
    row = (
        db.execute(
            text(
                "SELECT u.id,u.email,u.status,sp.class_id FROM users u JOIN student_profiles sp ON sp.user_id=u.id WHERE u.id=:id FOR UPDATE OF u"
            ),
            {"id": user_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy hồ sơ trong phạm vi được cấp")
    authorized_class(db, principal, row["class_id"], lock=True)
    if row["status"] != "INVITED":
        raise DomainError(
            409, "USER_NOT_INVITED", "Tài khoản đã kích hoạt hoặc không ở trạng thái được mời"
        )
    send_invite(db, row)
    audit(db, principal.user_id, "STUDENT_INVITE_SENT", user_id, entity="student_profiles")
    db.commit()
    return {"sent": True, "message": "Dịch vụ SMTP đã nhận thư mời kích hoạt."}
