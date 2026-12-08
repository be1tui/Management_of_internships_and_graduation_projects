"""Unified 1-file student onboarding: accounts/profiles + eligibility + enrollment."""

import json
import re
from decimal import Decimal

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.security import now
from app.modules.academic import repository as repo
from app.modules.academic.import_files import parse_gpa_cell
from app.modules.academic.service import (
    make_preview_token,
    state_digest,
    training_actor,
    verify_preview_token,
)
from app.modules.auth.service import audit

PURPOSE = "UNIFIED_STUDENT_ONBOARDING"
EMAIL = TypeAdapter(EmailStr)
VALID_ELIGIBILITY = {"APPROVED", "PENDING", "REJECTED"}


def _inspect_unified_rows(db, principal, payload, lock=False):
    offering = repo.get_offering(db, principal, payload.offering_id, lock=lock)
    if offering["status"] not in {"OPEN", "ACTIVE"}:
        raise DomainError(409, "OFFERING_NOT_OPEN", "Đợt chưa mở hoặc đã đóng")

    class_rows = (
        db.execute(
            text(
                """SELECT c.id,c.code,p.faculty_id,f.status faculty_status
                FROM student_classes c
                JOIN programs p ON p.id=c.program_id
                JOIN faculties f ON f.id=p.faculty_id
                WHERE p.faculty_id=:fid"""
            ),
            {"fid": offering["faculty_id"]},
        )
        .mappings()
        .all()
    )
    classes_by_code = {row["code"]: dict(row) for row in class_rows}

    if lock:
        db.execute(
            text(
                "SELECT user_id FROM student_profiles WHERE student_code=ANY(:codes) ORDER BY user_id FOR UPDATE"
            ),
            {"codes": [row.student_code.strip() for row in payload.rows]},
        ).all()

    results, states = [], []
    seen = {"student_code": set(), "username": set(), "email": set()}
    has_approved = False

    for index, raw in enumerate(payload.rows, 1):
        values = {key: value.strip() for key, value in raw.model_dump().items()}
        values["eligible_status"] = values["eligible_status"].upper()
        errors = []

        for key, label in [
            ("student_code", "Mã SV"),
            ("full_name", "Họ tên"),
            ("class_code", "Mã lớp"),
        ]:
            if not values[key]:
                errors.append(f"{label} không được trống")

        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,100}", values["username"]):
            errors.append("Tên đăng nhập cần 3–100 ký tự chữ/số/dấu . _ -")

        try:
            values["email"] = str(EMAIL.validate_python(values["email"]))
        except ValidationError:
            errors.append("Email không hợp lệ")

        if values["eligible_status"] not in VALID_ELIGIBILITY:
            errors.append("Trạng thái điều kiện phải là APPROVED, PENDING hoặc REJECTED")
        elif values["eligible_status"] == "APPROVED":
            has_approved = True

        if len(values["reason"]) < 5:
            errors.append("Lý do tối thiểu 5 ký tự")

        parsed_gpa, gpa_error = parse_gpa_cell(values.get("gpa", ""))
        if gpa_error:
            errors.append(gpa_error)

        for key in seen:
            val = values[key] if key == "student_code" else values[key].casefold()
            if val in seen[key]:
                label = {"student_code": "Mã SV", "email": "Email", "username": "Tên đăng nhập"}[
                    key
                ]
                errors.append(f"{label} trùng trong file")
            seen[key].add(val)

        cls = classes_by_code.get(values["class_code"])
        if values["class_code"] and not cls:
            errors.append("Mã lớp không tồn tại trong khoa của đợt học phần")
        elif cls and cls["faculty_status"] != "ACTIVE":
            errors.append("Khoa của lớp không còn hoạt động")

        matches = (
            db.execute(
                text(
                    """SELECT u.id,u.username,u.email,u.status,u.updated_at,
                    sp.student_code,sp.full_name,sp.class_id,sp.gpa,sp.status profile_status,
                    sp.updated_at profile_updated_at,
                    EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                        WHERE ur.user_id=u.id AND r.code='STUDENT'
                        AND (ur.faculty_id IS NULL OR ur.faculty_id=:faculty)
                        AND ur.offering_id IS NULL
                        AND (ur.valid_from IS NULL OR ur.valid_from<=now())
                        AND (ur.valid_to IS NULL OR ur.valid_to>now())) has_student_role
                    FROM users u LEFT JOIN student_profiles sp ON sp.user_id=u.id
                    WHERE u.username=:username OR u.email=:email OR sp.student_code=:student_code
                    ORDER BY u.id"""
                    + (" FOR UPDATE OF u" if lock else "")
                ),
                {**values, "faculty": offering["faculty_id"]},
            )
            .mappings()
            .all()
        )

        exact = (
            cls is not None
            and len(matches) == 1
            and matches[0]["student_code"] == values["student_code"]
            and matches[0]["full_name"] == values["full_name"]
            and matches[0]["class_id"] == cls["id"]
            and str(matches[0]["username"]).casefold() == values["username"].casefold()
            and str(matches[0]["email"]).casefold() == values["email"].casefold()
            and matches[0]["has_student_role"]
        )

        existing_uid = None
        account_action = "CREATE"
        enrollment_action = (
            "CREATE" if values["eligible_status"] == "APPROVED" else "ELIGIBILITY_ONLY"
        )

        if matches and not exact:
            errors.append(
                "Mã SV, email, tên đăng nhập hoặc lớp không khớp với hồ sơ hiện có trong hệ thống"
            )
        elif exact:
            existing_uid = matches[0]["id"]
            account_action = "SKIP_EXISTING"
            if matches[0]["profile_status"] != "ACTIVE":
                errors.append("Hồ sơ sinh viên hiện không ở trạng thái ACTIVE")
            active_enrollment = db.scalar(
                text(
                    "SELECT id FROM course_enrollments WHERE student_id=:sid AND offering_id=:oid AND status='ACTIVE'"
                ),
                {"sid": existing_uid, "oid": payload.offering_id},
            )
            if active_enrollment:
                if values["eligible_status"] != "APPROVED":
                    errors.append("Không đổi điều kiện của sinh viên đã ghi danh ACTIVE qua import")
                else:
                    enrollment_action = "SKIP_ACTIVE"

        if errors:
            account_action = "INVALID"
            enrollment_action = "INVALID"

        existing_gpa = (
            float(matches[0]["gpa"])
            if exact and matches[0]["gpa"] is not None
            else None
        )
        next_gpa = float(parsed_gpa) if parsed_gpa is not None else None

        results.append(
            {
                "line": index,
                "student_code": values["student_code"],
                "full_name": values["full_name"],
                "email": values["email"],
                "username": values["username"],
                "class_code": values["class_code"],
                "class_id": cls["id"] if cls else None,
                "faculty_id": offering["faculty_id"],
                "eligible_status": values["eligible_status"],
                "reason": values["reason"],
                "gpa": next_gpa,
                "existing_gpa": existing_gpa,
                "student_id": existing_uid,
                "account_action": account_action,
                "enrollment_action": enrollment_action,
                "errors": errors,
            }
        )
        states.append(
            {
                "line": index,
                "account_action": account_action,
                "enrollment_action": enrollment_action,
                "student_id": str(existing_uid) if existing_uid else None,
                "gpa": str(parsed_gpa) if parsed_gpa is not None else None,
                "existing_gpa": str(matches[0]["gpa"]) if exact and matches[0]["gpa"] is not None else None,
                "updated_at": str(matches[0]["updated_at"]) if exact else None,
                "profile_updated_at": str(matches[0]["profile_updated_at"]) if exact else None,
            }
        )

    if has_approved and now() > offering["enrollment_deadline"]:
        raise DomainError(
            409,
            "ENROLLMENT_DEADLINE",
            "Đã quá hạn ghi danh của đợt học phần; không thể tự động ghi danh sinh viên APPROVED",
        )
    return results, states


def import_unified_students(db, principal, payload):
    expected = None
    if payload.mode == "COMMIT":
        db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
        training_actor(db, principal)
        expected = verify_preview_token(payload, principal, PURPOSE)

    rows, states = _inspect_unified_rows(db, principal, payload, lock=payload.mode == "COMMIT")
    errors = sum(bool(row["errors"]) for row in rows)

    if payload.mode == "PREVIEW":
        return {
            "rows": rows,
            "error_count": errors,
            "preview_token": make_preview_token(payload, principal, PURPOSE, states)
            if not errors
            else None,
            "imported_count": 0,
            "enrolled_count": 0,
            "skipped_count": 0,
            "created_user_ids": [],
        }

    if errors:
        raise DomainError(
            422,
            "UNIFIED_IMPORT_INVALID",
            "Danh sách có lỗi; chưa ghi dữ liệu nào",
            {"rows": rows},
        )
    if expected != state_digest(states):
        raise DomainError(409, "PREVIEW_STALE", "Dữ liệu đã thay đổi sau preview; cần kiểm tra lại")

    created_user_ids = []
    enrolled_count = 0
    skipped_count = 0

    for row in rows:
        sid = row["student_id"]
        if row["account_action"] == "CREATE":
            sid = db.scalar(
                text(
                    "INSERT INTO users(username,email,status) VALUES (:username,:email,'INVITED') RETURNING id"
                ),
                {"username": row["username"], "email": row["email"]},
            )
            db.execute(
                text(
                    "INSERT INTO student_profiles(user_id,student_code,class_id,full_name,gpa) VALUES (:uid,:student_code,:class_id,:full_name,:gpa)"
                ),
                {
                    "uid": sid,
                    "student_code": row["student_code"],
                    "class_id": row["class_id"],
                    "full_name": row["full_name"],
                    "gpa": Decimal(f"{row['gpa']:.2f}") if row["gpa"] is not None else None,
                },
            )
            db.execute(
                text(
                    "INSERT INTO user_roles(user_id,role_id,faculty_id) SELECT :uid,id,:faculty FROM roles WHERE code='STUDENT'"
                ),
                {"uid": sid, "faculty": row["faculty_id"]},
            )
            db.execute(text("INSERT INTO user_settings(user_id) VALUES (:uid)"), {"uid": sid})
            db.execute(
                text(
                    "INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason) VALUES ('student_profiles',:id,'IMPORT_OFFICIAL',:actor,:reason)"
                ),
                {"id": sid, "actor": principal.user_id, "reason": row["reason"]},
            )
            audit(db, principal.user_id, "STUDENT_ACCOUNT_IMPORTED", sid, entity="student_profiles")
            created_user_ids.append(sid)
        else:
            skipped_count += 1
            if row["gpa"] is not None and row["gpa"] != row["existing_gpa"]:
                db.execute(
                    text("UPDATE student_profiles SET gpa=:gpa WHERE user_id=:uid"),
                    {"gpa": Decimal(f"{row['gpa']:.2f}"), "uid": sid},
                )
                db.execute(
                    text(
                        """INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
                        VALUES (:actor,'student_profiles',:id,'STUDENT_GPA_UPDATED',CAST(:before AS jsonb),CAST(:after AS jsonb))"""
                    ),
                    {
                        "actor": principal.user_id,
                        "id": sid,
                        "before": json.dumps({"gpa": row["existing_gpa"]}),
                        "after": json.dumps({"gpa": row["gpa"]}),
                    },
                )

        db.execute(
            text(
                """INSERT INTO student_eligibility_checks(offering_id,student_id,source,status,reason,reviewed_by,reviewed_at)
                VALUES (:oid,:sid,'IMPORT',:status,:reason,:actor,now())
                ON CONFLICT(offering_id,student_id)
                DO UPDATE SET source='IMPORT',status=EXCLUDED.status,reason=EXCLUDED.reason,
                    reviewed_by=EXCLUDED.reviewed_by,reviewed_at=EXCLUDED.reviewed_at"""
            ),
            {
                "oid": payload.offering_id,
                "sid": sid,
                "status": row["eligible_status"],
                "reason": row["reason"],
                "actor": principal.user_id,
            },
        )
        db.execute(
            text(
                """INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason)
                SELECT 'student_eligibility_checks',id,:status,:actor,:reason
                FROM student_eligibility_checks WHERE offering_id=:oid AND student_id=:sid"""
            ),
            {
                "oid": payload.offering_id,
                "sid": sid,
                "status": row["eligible_status"],
                "actor": principal.user_id,
                "reason": row["reason"],
            },
        )

        if row["enrollment_action"] == "CREATE":
            attempt = db.scalar(
                text(
                    "SELECT COALESCE(max(attempt_no),0)+1 FROM course_enrollments WHERE student_id=:sid"
                ),
                {"sid": sid},
            )
            eid = db.scalar(
                text(
                    "INSERT INTO course_enrollments(offering_id,student_id,attempt_no,status) VALUES (:oid,:sid,:attempt,'PENDING') RETURNING id"
                ),
                {"oid": payload.offering_id, "sid": sid, "attempt": attempt},
            )
            db.execute(
                text(
                    "UPDATE student_eligibility_checks SET enrollment_id=:eid WHERE offering_id=:oid AND student_id=:sid"
                ),
                {"eid": eid, "oid": payload.offering_id, "sid": sid},
            )
            db.execute(
                text("UPDATE course_enrollments SET status='ACTIVE' WHERE id=:eid"),
                {"eid": eid},
            )
            enrolled_count += 1

    audit(
        db,
        principal.user_id,
        "UNIFIED_STUDENT_IMPORTED",
        payload.offering_id,
        entity="course_offerings",
    )
    db.commit()
    return {
        "imported_count": len(created_user_ids),
        "enrolled_count": enrolled_count,
        "skipped_count": skipped_count,
        "error_count": 0,
        "created_user_ids": created_user_ids,
        "message": "Đã nhập tài khoản, điều kiện và ghi danh đợt học phần thành công.",
    }
