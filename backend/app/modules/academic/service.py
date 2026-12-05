import hashlib
import json
from datetime import timedelta

import jwt
from sqlalchemy import text

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.core.security import now
from app.modules.academic import repository as repo
from app.modules.auth.service import audit


def training_actor(db, principal):
    lock_actor(db, principal)
    if not principal.has_role("TRAINING"):
        raise DomainError(403, "FORBIDDEN", "Cần quyền Đào tạo")


def catalog_create(db, principal, table, payload):
    from app.modules.academic.catalog_changes import with_revision

    training_actor(db, principal)
    values = payload.model_dump()
    if table in {"faculties", "academic_terms"}:
        if not principal.permits("TRAINING"):
            raise DomainError(403, "FORBIDDEN", "Cần quyền Đào tạo toàn trường để tạo danh mục này")
    else:
        faculty_id = values.get("faculty_id")
        if table == "student_classes":
            faculty_id = db.scalar(
                text("SELECT faculty_id FROM programs WHERE id=:id"), {"id": values["program_id"]}
            )
            if not faculty_id:
                raise DomainError(404, "NOT_FOUND", "Không tìm thấy chương trình đào tạo")
        if not principal.permits("TRAINING", faculty_id=faculty_id):
            raise DomainError(403, "FORBIDDEN", "Không có quyền trong khoa này")
    # Table names and keys originate only from constant routes and typed whitelists.
    columns = ",".join(values)
    binds = ",".join(":" + key for key in values)
    row = (
        db.execute(text(f"INSERT INTO {table}({columns}) VALUES ({binds}) RETURNING *"), values)
        .mappings()
        .one()
    )
    audit(db, principal.user_id, "ACADEMIC_CREATED", row["id"], entity=table)
    db.commit()
    return with_revision(table, row)


def create_offering(db, principal, payload):
    training_actor(db, principal)
    if not principal.permits("TRAINING", faculty_id=payload.faculty_id):
        raise DomainError(403, "FORBIDDEN", "Không có quyền mở đợt trong khoa này")
    values = payload.model_dump()
    columns = ",".join(values)
    binds = ",".join(":" + key for key in values)
    row = (
        db.execute(
            text(f"INSERT INTO course_offerings({columns}) VALUES ({binds}) RETURNING *"), values
        )
        .mappings()
        .one()
    )
    audit(db, principal.user_id, "OFFERING_CREATED", row["id"], entity="course_offerings")
    db.commit()
    return dict(row)


def update_offering(db, principal, oid, payload):
    training_actor(db, principal)
    offering = repo.get_offering(db, principal, oid, lock=True)
    if offering["status"] in {"CLOSED", "ARCHIVED"}:
        raise DomainError(
            409, "OFFERING_LOCKED", "Không thể sửa đợt học phần đã đóng hoặc lưu trữ"
        )
    if offering["status"] == "ACTIVE" and payload.reviewer_required != offering["reviewer_required"]:
        raise DomainError(
            409,
            "REVIEWER_RULE_LOCKED",
            "Không thể đổi quy định phản biện độc lập khi đợt đang diễn ra",
        )
    values = payload.model_dump(exclude={"reason"})
    assignments = ",".join(f"{key}=:{key}" for key in values)
    row = (
        db.execute(
            text(f"UPDATE course_offerings SET {assignments},updated_at=now() WHERE id=:id RETURNING *"),
            {**values, "id": oid},
        )
        .mappings()
        .one()
    )
    db.execute(
        text(
            "INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason) VALUES ('course_offerings',:id,'UPDATE',:actor,:reason)"
        ),
        {"id": oid, "actor": principal.user_id, "reason": payload.reason},
    )
    audit(db, principal.user_id, "OFFERING_UPDATED", oid, entity="course_offerings")
    db.commit()
    return dict(row)


def transition_offering(db, principal, oid, payload):
    training_actor(db, principal)
    offering = repo.get_offering(db, principal, oid, lock=True)
    transitions = {"DRAFT": "OPEN", "OPEN": "ACTIVE", "ACTIVE": "CLOSED", "CLOSED": "ARCHIVED"}
    if (
        offering["status"] != payload.expected_status
        or transitions.get(offering["status"]) != payload.status
    ):
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            "Trạng thái đợt đã thay đổi hoặc chuyển trạng thái không hợp lệ",
        )
    if payload.status == "ACTIVE" and not db.scalar(
        text("SELECT id FROM grading_policies WHERE offering_id=:oid AND status='ACTIVE'"),
        {"oid": oid},
    ):
        raise DomainError(
            409, "POLICY_REQUIRED", "Cần chính sách điểm ACTIVE trước khi kích hoạt đợt"
        )
    row = (
        db.execute(
            text("UPDATE course_offerings SET status=:status WHERE id=:id RETURNING *"),
            {"id": oid, "status": payload.status},
        )
        .mappings()
        .one()
    )
    db.execute(
        text(
            "INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason) VALUES ('course_offerings',:id,:action,:actor,:reason)"
        ),
        {"id": oid, "action": payload.status, "actor": principal.user_id, "reason": payload.reason},
    )
    db.commit()
    return dict(row)


def create_policy(db, principal, payload):
    training_actor(db, principal)
    offering = repo.get_offering(db, principal, payload.offering_id, lock=True)
    if offering["status"] in {"CLOSED", "ARCHIVED"}:
        raise DomainError(409, "OFFERING_CLOSED", "Đợt đã đóng")
    version = db.scalar(
        text("SELECT COALESCE(max(version),0)+1 FROM grading_policies WHERE offering_id=:id"),
        {"id": payload.offering_id},
    )
    if payload.activate:
        db.execute(
            text(
                "UPDATE grading_policies SET status='FROZEN' WHERE offering_id=:id AND status='ACTIVE'"
            ),
            {"id": payload.offering_id},
        )
    values = payload.model_dump(exclude={"policy_json", "activate"})
    values.update(
        version=version,
        policy_json=json.dumps(payload.policy_json.model_dump()),
        status="ACTIVE" if payload.activate else "DRAFT",
    )
    columns = ",".join(values)
    binds = ",".join(
        "CAST(:policy_json AS jsonb)" if key == "policy_json" else ":" + key for key in values
    )
    row = (
        db.execute(
            text(
                f"INSERT INTO grading_policies({columns},effective_at) VALUES ({binds},:effective) RETURNING *"
            ),
            {**values, "effective": now() if payload.activate else None},
        )
        .mappings()
        .one()
    )
    audit(db, principal.user_id, "POLICY_CREATED", row["id"], entity="grading_policies")
    db.commit()
    return dict(row)


def preview_digest(payload):
    canonical = payload.model_dump(mode="json", exclude={"mode", "preview_token"})
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def state_digest(results):
    return hashlib.sha256(
        json.dumps(results, sort_keys=True, default=str, ensure_ascii=False).encode()
    ).hexdigest()


def make_preview_token(payload, principal, purpose, results):
    settings = get_settings()
    return jwt.encode(
        {
            "sub": str(principal.user_id),
            "purpose": purpose,
            "digest": preview_digest(payload),
            "state": state_digest(results),
            "authz_version": principal.authz_version,
            "exp": now() + timedelta(minutes=10),
            "iss": settings.jwt_issuer,
            "aud": "datn-import-preview",
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def verify_preview_token(payload, principal, purpose):
    settings = get_settings()
    try:
        token = jwt.decode(
            payload.preview_token or "",
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience="datn-import-preview",
            options={"require": ["sub", "purpose", "digest", "state", "authz_version", "exp"]},
        )
        valid = (
            token["sub"] == str(principal.user_id)
            and token["purpose"] == purpose
            and token["digest"] == preview_digest(payload)
            and token["authz_version"] == principal.authz_version
        )
    except jwt.PyJWTError:
        valid = False
    if not valid:
        raise DomainError(409, "PREVIEW_REQUIRED", "Cần preview lại đúng dữ liệu trước khi commit")
    return token["state"]


def validate_import(db, principal, payload, purpose, lock=False):
    offering = repo.get_offering(db, principal, payload.offering_id, lock=lock)
    if offering["status"] not in {"OPEN", "ACTIVE"}:
        raise DomainError(409, "OFFERING_NOT_OPEN", "Đợt chưa mở hoặc đã đóng")
    if purpose == "ENROLLMENTS" and now() > offering["enrollment_deadline"]:
        raise DomainError(
            409,
            "ENROLLMENT_DEADLINE",
            "Đã quá hạn ghi danh; cần quyết định mở lại hạn qua quy trình học vụ",
        )
    results, seen = [], set()
    if lock:
        # Fixed row order for imports into different offerings with overlapping students.
        db.execute(
            text(
                "SELECT user_id FROM student_profiles WHERE student_code=ANY(:codes) ORDER BY user_id FOR UPDATE"
            ),
            {"codes": [row.student_code for row in payload.rows]},
        ).all()
    for index, data in enumerate(payload.rows, start=1):
        row = (
            db.execute(
                text(
                    """SELECT sp.user_id,sp.full_name,sp.status,c.code class_code,p.faculty_id
            FROM student_profiles sp JOIN student_classes c ON c.id=sp.class_id JOIN programs p ON p.id=c.program_id
            WHERE sp.student_code=:code"""
                    + (" FOR UPDATE OF sp" if lock else "")
                ),
                {"code": data.student_code},
            )
            .mappings()
            .first()
        )
        errors = []
        if data.student_code in seen:
            errors.append("Mã sinh viên trùng trong file")
        seen.add(data.student_code)
        if not row:
            errors.append("Chưa có hồ sơ chính thức; không tự tạo sinh viên từ tên/lớp trong file")
        elif row["faculty_id"] != offering["faculty_id"]:
            errors.append("Sinh viên không thuộc khoa của đợt")
            row = None  # Never return another faculty's profile or decisions in preview errors.
        elif row["status"] != "ACTIVE":
            errors.append("Hồ sơ sinh viên không ACTIVE")
        elif purpose == "ENROLLMENTS":
            if data.full_name is not None and data.full_name != row["full_name"]:
                errors.append("Họ tên khác hồ sơ chính thức")
            if data.class_code is not None and data.class_code != row["class_code"]:
                errors.append("Lớp khác hồ sơ chính thức")
            eligible = db.scalar(
                text(
                    "SELECT status FROM student_eligibility_checks WHERE student_id=:sid AND offering_id=:oid"
                ),
                {"sid": row["user_id"], "oid": payload.offering_id},
            )
            if eligible not in {"APPROVED", "OVERRIDDEN"}:
                errors.append("Chưa được APPROVED/OVERRIDDEN eligibility")
        active, prior_decision = None, None
        if row:
            prior = (
                db.execute(
                    text(
                        "SELECT status,updated_at FROM student_eligibility_checks WHERE student_id=:sid AND offering_id=:oid"
                    ),
                    {"sid": row["user_id"], "oid": payload.offering_id},
                )
                .mappings()
                .first()
            )
            prior_decision = (
                {"status": prior["status"], "updated_at": str(prior["updated_at"])}
                if prior
                else None
            )
            active = db.scalar(
                text(
                    "SELECT id FROM course_enrollments WHERE student_id=:sid AND offering_id=:oid AND status='ACTIVE'"
                ),
                {"sid": row["user_id"], "oid": payload.offering_id},
            )
        results.append(
            {
                "line": index,
                "student_code": data.student_code,
                "full_name": row["full_name"] if row else getattr(data, "full_name", None),
                "class_code": row["class_code"] if row else getattr(data, "class_code", None),
                "student_id": row["user_id"] if row else None,
                "errors": errors,
                "action": "INVALID"
                if errors
                else "SKIP_ACTIVE"
                if active and purpose == "ENROLLMENTS"
                else "UPSERT"
                if purpose == "ELIGIBILITY"
                else "CREATE",
                "active_id": active,
                "prior_decision": prior_decision,
            }
        )
        if purpose == "ELIGIBILITY" and active and data.status != "APPROVED":
            errors.append("Không đổi eligibility của enrollment ACTIVE qua import")
    return results


def import_rows(db, principal, payload, purpose):
    expected_state = None
    if payload.mode == "COMMIT":
        training_actor(db, principal)
        expected_state = verify_preview_token(payload, principal, purpose)
    results = validate_import(db, principal, payload, purpose, lock=payload.mode == "COMMIT")
    errors = sum(bool(row["errors"]) for row in results)
    if payload.mode == "PREVIEW":
        return {
            "rows": results,
            "error_count": errors,
            "preview_token": make_preview_token(payload, principal, purpose, results)
            if not errors
            else None,
            "imported_count": 0,
        }
    if errors:
        raise DomainError(
            422,
            "IMPORT_INVALID",
            "Dữ liệu thay đổi hoặc có dòng không hợp lệ; chưa ghi dòng nào",
            {"rows": results},
        )
    if expected_state != state_digest(results):
        raise DomainError(
            409, "PREVIEW_STALE", "Hồ sơ hoặc quyết định đã thay đổi sau preview; cần kiểm tra lại"
        )
    imported = 0
    for result, data in zip(results, payload.rows, strict=True):
        sid = result["student_id"]
        if purpose == "ELIGIBILITY":
            # Eligibility can be withdrawn only before ACTIVE enrollment; suspension needs a separate audited flow.
            if result["active_id"] and data.status not in {"APPROVED"}:
                raise DomainError(
                    409,
                    "ACTIVE_ENROLLMENT",
                    "Không đổi eligibility của enrollment ACTIVE qua import",
                )
            db.execute(
                text("""INSERT INTO student_eligibility_checks(offering_id,student_id,source,status,reason,reviewed_by,reviewed_at)
                VALUES (:oid,:sid,'IMPORT',:status,:reason,:actor,now()) ON CONFLICT(offering_id,student_id)
                DO UPDATE SET source='IMPORT',status=EXCLUDED.status,reason=EXCLUDED.reason,reviewed_by=EXCLUDED.reviewed_by,reviewed_at=EXCLUDED.reviewed_at"""),
                {
                    "oid": payload.offering_id,
                    "sid": sid,
                    "status": data.status,
                    "reason": data.reason,
                    "actor": principal.user_id,
                },
            )
            db.execute(
                text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason)
                SELECT 'student_eligibility_checks',id,:status,:actor,:reason
                FROM student_eligibility_checks WHERE offering_id=:oid AND student_id=:sid"""),
                {
                    "oid": payload.offering_id,
                    "sid": sid,
                    "status": data.status,
                    "actor": principal.user_id,
                    "reason": data.reason,
                },
            )
        elif result["action"] == "SKIP_ACTIVE":
            continue
        else:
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
                text("UPDATE course_enrollments SET status='ACTIVE' WHERE id=:eid"), {"eid": eid}
            )
        imported += 1
    audit(
        db,
        principal.user_id,
        "ELIGIBILITY_IMPORTED" if purpose == "ELIGIBILITY" else "ENROLLMENTS_IMPORTED",
        payload.offering_id,
        entity="course_offerings",
    )
    db.commit()
    return {"imported_count": imported, "skipped_count": len(results) - imported, "error_count": 0}


def review_eligibility(db, principal, eligibility_id, payload):
    training_actor(db, principal)
    oid = db.scalar(
        text("SELECT offering_id FROM student_eligibility_checks WHERE id=:id"),
        {"id": eligibility_id},
    )
    if not oid:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy kiểm tra điều kiện")
    offering = repo.get_offering(db, principal, oid, lock=True)
    if offering["status"] not in {"OPEN", "ACTIVE"}:
        raise DomainError(409, "OFFERING_NOT_OPEN", "Chỉ xét duyệt điều kiện trong đợt đang mở")
    row = (
        db.execute(
            text("SELECT * FROM student_eligibility_checks WHERE id=:id FOR UPDATE"),
            {"id": eligibility_id},
        )
        .mappings()
        .one()
    )
    if row["status"] != payload.expected_status:
        raise DomainError(409, "STALE_STATE", "Eligibility đã thay đổi; cần tải lại")
    if payload.status == "REJECTED" and db.scalar(
        text(
            "SELECT id FROM course_enrollments WHERE student_id=:sid AND offering_id=:oid AND status='ACTIVE'"
        ),
        {"sid": row["student_id"], "oid": oid},
    ):
        raise DomainError(409, "ACTIVE_ENROLLMENT", "Cần quy trình đình chỉ enrollment đang ACTIVE")
    updated = (
        db.execute(
            text(
                "UPDATE student_eligibility_checks SET status=:status,reason=:reason,source=:source,reviewed_by=:actor,reviewed_at=now() WHERE id=:id RETURNING *"
            ),
            {
                "status": payload.status,
                "source": "OVERRIDE" if payload.status == "OVERRIDDEN" else row["source"],
                "reason": payload.reason,
                "actor": principal.user_id,
                "id": eligibility_id,
            },
        )
        .mappings()
        .one()
    )
    db.execute(
        text(
            "INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason) VALUES ('student_eligibility_checks',:id,:status,:actor,:reason)"
        ),
        {
            "id": eligibility_id,
            "status": payload.status,
            "actor": principal.user_id,
            "reason": payload.reason,
        },
    )
    audit(
        db,
        principal.user_id,
        "ELIGIBILITY_REVIEWED",
        eligibility_id,
        entity="student_eligibility_checks",
    )
    db.commit()
    return dict(updated)


def create_student(db, principal, payload):
    from app.modules.admin.service import send_invite

    training_actor(db, principal)
    faculty = db.scalar(
        text(
            "SELECT p.faculty_id FROM student_classes c JOIN programs p ON p.id=c.program_id WHERE c.id=:id"
        ),
        {"id": payload.class_id},
    )
    if not faculty or not principal.permits("TRAINING", faculty_id=faculty):
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy lớp trong phạm vi được cấp")
    uid = db.scalar(
        text(
            "INSERT INTO users(username,email,status) VALUES (:username,:email,'INVITED') RETURNING id"
        ),
        {"username": payload.username, "email": str(payload.email)},
    )
    db.execute(
        text(
            "INSERT INTO student_profiles(user_id,student_code,class_id,full_name,gpa) VALUES (:uid,:code,:class,:name,:gpa)"
        ),
        {
            "uid": uid,
            "code": payload.student_code,
            "class": payload.class_id,
            "name": payload.full_name,
            "gpa": payload.gpa,
        },
    )
    db.execute(
        text(
            "INSERT INTO user_roles(user_id,role_id,faculty_id) SELECT :uid,id,:faculty FROM roles WHERE code='STUDENT'"
        ),
        {"uid": uid, "faculty": faculty},
    )
    db.execute(text("INSERT INTO user_settings(user_id) VALUES (:uid)"), {"uid": uid})
    send_invite(db, {"id": uid, "email": str(payload.email)})
    db.execute(
        text(
            "INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason) VALUES ('student_profiles',:id,'CREATE_OFFICIAL',:actor,:reason)"
        ),
        {"id": uid, "actor": principal.user_id, "reason": payload.reason},
    )
    audit(db, principal.user_id, "STUDENT_CREATED", uid, entity="student_profiles")
    result = (
        db.execute(text("SELECT * FROM student_profiles WHERE user_id=:id"), {"id": uid})
        .mappings()
        .one()
    )
    data = dict(result)
    if data.get("gpa") is not None:
        data["gpa"] = float(data["gpa"])
    db.commit()
    return data


def create_staff(db, principal, payload):
    from app.modules.academic.staff_profiles import create_profile

    return create_profile(db, principal, payload)
