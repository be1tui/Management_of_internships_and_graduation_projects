"""Application service: nộp CV vào tin tuyển dụng và xem đơn ứng tuyển."""

import json
from datetime import date
from uuid import uuid4

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.academic.catalog_changes import with_revision
from app.modules.internships.posting_service import _require_enterprise_member

SELECT_APPLICATION = """
SELECT ia.*,
    p.title posting_title,
    p.position_name,
    p.work_mode,
    p.quota,
    ep.enterprise_id,
    e.legal_name enterprise_name,
    ce.student_id,
    ce.offering_id,
    o.name offering_name,
    sp.student_code,
    sp.full_name student_name,
    sc.code class_code,
    cv.file_id cv_file_id,
    cv.version cv_version,
    f.original_name cv_file_name,
    f.size_bytes cv_size_bytes
FROM internship_applications ia
JOIN internship_postings p ON p.id = ia.posting_id
JOIN enterprise_partnerships ep ON ep.id = p.partnership_id
JOIN enterprises e ON e.id = ep.enterprise_id
JOIN course_enrollments ce ON ce.id = ia.enrollment_id
JOIN course_offerings o ON o.id = ce.offering_id
JOIN student_profiles sp ON sp.user_id = ce.student_id
JOIN student_classes sc ON sc.id = sp.class_id
JOIN student_cvs cv ON cv.id = ia.cv_id
JOIN files f ON f.id = cv.file_id
"""


def _row_to_dict(row):
    data = with_revision("internship_applications", dict(row))
    data["consent_accepted"] = True
    return data


def _audit(db, principal, application_id, action, before, after, reason=None):
    params = {
        "actor": principal.user_id,
        "id": application_id,
        "action": action,
        "before": json.dumps(before, default=str) if before else None,
        "after": json.dumps(after, default=str),
        "reason": reason,
    }
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
            VALUES(:actor,'internship_applications',:id,:action,
                   CAST(:before AS jsonb),CAST(:after AS jsonb))"""
        ),
        params,
    )
    if reason:
        db.execute(
            text(
                """INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
                VALUES('internship_applications',:id,:action,:actor,:reason,
                       CAST(:before AS jsonb),CAST(:after AS jsonb))"""
            ),
            params,
        )


def _get_application(db, application_id, lock=False):
    suffix = " FOR UPDATE OF ia" if lock else ""
    row = (
        db.execute(
            text(SELECT_APPLICATION + " WHERE ia.id=:id" + suffix),
            {"id": application_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy đơn ứng tuyển")
    return dict(row)


def apply_to_posting(db, principal, posting_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Chỉ sinh viên mới được ứng tuyển")

    # Khóa posting + kiểm tra partnership ACTIVE còn hạn
    posting = (
        db.execute(
            text(
                """SELECT p.*, ep.status partnership_status, ep.valid_from, ep.valid_to,
                          e.status enterprise_status
                FROM internship_postings p
                JOIN enterprise_partnerships ep ON ep.id = p.partnership_id
                JOIN enterprises e ON e.id = ep.enterprise_id
                WHERE p.id=:id FOR SHARE OF p"""
            ),
            {"id": posting_id},
        )
        .mappings()
        .first()
    )
    if not posting:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy tin tuyển dụng")
    today = date.today()
    if (
        posting["status"] != "PUBLISHED"
        or posting["partnership_status"] != "ACTIVE"
        or posting["enterprise_status"] != "ACTIVE"
        or not (posting["valid_from"] <= today <= posting["valid_to"])
    ):
        raise DomainError(
            409,
            "POSTING_NOT_PUBLISHED",
            "Tin tuyển dụng không ở trạng thái đang nhận hồ sơ",
        )
    if posting["due_at"].timestamp() < db.scalar(text("SELECT extract(epoch from now())")):
        raise DomainError(409, "POSTING_EXPIRED", "Tin tuyển dụng đã hết hạn nộp hồ sơ")

    # Tìm enrollment ACTIVE hợp lệ của sinh viên
    if payload.enrollment_id:
        enrollment = (
            db.execute(
                text(
                    """SELECT ce.*, o.status offering_status
                    FROM course_enrollments ce
                    JOIN course_offerings o ON o.id = ce.offering_id
                    WHERE ce.id=:eid AND ce.student_id=:uid FOR UPDATE OF ce"""
                ),
                {"eid": payload.enrollment_id, "uid": principal.user_id},
            )
            .mappings()
            .first()
        )
    else:
        enrollment = (
            db.execute(
                text(
                    """SELECT ce.*, o.status offering_status
                    FROM course_enrollments ce
                    JOIN course_offerings o ON o.id = ce.offering_id
                    WHERE ce.student_id=:uid AND ce.status='ACTIVE' AND o.status IN ('OPEN','ACTIVE')
                    ORDER BY o.start_at DESC, ce.id LIMIT 1 FOR UPDATE OF ce"""
                ),
                {"uid": principal.user_id},
            )
            .mappings()
            .first()
        )
    if (
        not enrollment
        or enrollment["status"] != "ACTIVE"
        or enrollment["offering_status"] not in {"OPEN", "ACTIVE"}
    ):
        raise DomainError(
            409,
            "ENROLLMENT_NOT_ACTIVE",
            "Sinh viên chưa có lượt ghi danh đang hoạt động trong đợt mở",
        )

    # Kiểm tra chưa có placement ACTIVE/PENDING trong enrollment này
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM internship_placements WHERE enrollment_id=:eid AND status IN ('ACTIVE','PENDING'))"
        ),
        {"eid": enrollment["id"]},
    ):
        raise DomainError(
            409,
            "PLACEMENT_EXISTS",
            "Bạn đã có vị trí thực tập trong đợt này",
        )

    # Kiểm tra CV chính chủ và file READY
    cv = (
        db.execute(
            text(
                """SELECT cv.*, f.status file_status, f.scanned_at
                FROM student_cvs cv
                JOIN files f ON f.id = cv.file_id
                WHERE cv.id=:cid FOR SHARE OF cv"""
            ),
            {"cid": payload.cv_id},
        )
        .mappings()
        .first()
    )
    if not cv or cv["student_id"] != principal.user_id:
        raise DomainError(404, "CV_NOT_FOUND", "Không tìm thấy phiên bản CV hợp lệ của bạn")
    if cv["file_status"] != "READY" or cv["scanned_at"] is None:
        raise DomainError(409, "FILE_NOT_READY", "File CV chưa quét đạt an toàn")

    # Kiểm tra chưa ứng tuyển vào tin này
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM internship_applications WHERE posting_id=:pid AND enrollment_id=:eid)"
        ),
        {"pid": posting_id, "eid": enrollment["id"]},
    ):
        raise DomainError(409, "ALREADY_APPLIED", "Bạn đã ứng tuyển vào vị trí này trước đó")

    app_id = uuid4()
    db.execute(
        text(
            """INSERT INTO internship_applications(
                id, posting_id, enrollment_id, cv_id, cover_letter, status, row_version, applied_at
            ) VALUES (
                :id, :pid, :eid, :cid, :cover, 'APPLIED', 1, now()
            )"""
        ),
        {
            "id": app_id,
            "pid": posting_id,
            "eid": enrollment["id"],
            "cid": payload.cv_id,
            "cover": payload.cover_letter,
        },
    )
    _audit(
        db,
        principal,
        app_id,
        "APPLICATION_SUBMITTED",
        None,
        {
            "status": "APPLIED",
            "posting_id": str(posting_id),
            "enrollment_id": str(enrollment["id"]),
            "cv_id": str(payload.cv_id),
            "consent_accepted": True,
        },
        "Sinh viên nộp CV ứng tuyển và đồng ý chia sẻ hồ sơ",
    )
    result = _row_to_dict(_get_application(db, app_id))
    db.commit()
    return result


def list_applications(db, principal, scope, page, status=None):
    conds = ["1=1"]
    params = {
        "status": status,
        "offset": page.offset,
        "limit": page.page_size,
    }
    if scope == "student":
        if not principal.has_role("STUDENT"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Sinh viên")
        conds.append("ce.student_id = :actor")
        params["actor"] = principal.user_id
    elif scope == "enterprise":
        member = _require_enterprise_member(db, principal)
        conds.append("ep.enterprise_id = :eid")
        params["eid"] = member["enterprise_id"]
    elif scope == "faculty":
        from app.modules.internships.external_service import faculty_scope

        if not principal.has_role("FACULTY"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa")
        conds.append(faculty_scope("o"))
        params["actor"] = principal.user_id
    else:
        raise DomainError(422, "INVALID_SCOPE", "Phạm vi không hợp lệ")

    if status:
        conds.append("ia.status = :status")

    where = " AND ".join(conds)
    total = db.scalar(
        text(
            "SELECT count(*) FROM internship_applications ia "
            "JOIN internship_postings p ON p.id = ia.posting_id "
            "JOIN enterprise_partnerships ep ON ep.id = p.partnership_id "
            "JOIN course_enrollments ce ON ce.id = ia.enrollment_id "
            "JOIN course_offerings o ON o.id = ce.offering_id WHERE " + where
        ),
        params,
    )
    order_by = (
        "(ia.status = 'STUDENT_CONFIRMED') DESC, ia.student_confirmed_at DESC NULLS LAST, "
        "ia.applied_at DESC, ia.id DESC"
        if scope == "faculty"
        else "ia.applied_at DESC, ia.id DESC"
    )
    rows = db.execute(
        text(
            SELECT_APPLICATION
            + " WHERE "
            + where
            + f" ORDER BY {order_by} OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [_row_to_dict(r) for r in rows], total


ALLOWED_DECISION_TRANSITIONS = {
    "APPLIED": {"IN_REVIEW", "INTERVIEW", "REJECTED", "RESERVED"},
    "IN_REVIEW": {"INTERVIEW", "REJECTED", "RESERVED"},
    "INTERVIEW": {"REJECTED", "RESERVED"},
}


def decide_application(db, principal, application_id, payload):
    lock_actor(db, principal)
    member = _require_enterprise_member(db, principal, roles=("ADMIN", "RECRUITER"))
    before = _get_application(db, application_id, lock=True)
    if before["enterprise_id"] != member["enterprise_id"]:
        raise DomainError(403, "FORBIDDEN", "Không có quyền xử lý đơn của doanh nghiệp khác")
    if (
        payload.expected_row_version is not None
        and before["row_version"] != payload.expected_row_version
    ):
        raise DomainError(
            409, "STALE_APPLICATION", "Đơn ứng tuyển đã thay đổi; tải lại trước khi xử lý"
        )
    allowed = ALLOWED_DECISION_TRANSITIONS.get(before["status"], set())
    if payload.status not in allowed:
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            f"Không thể chuyển từ {before['status']} sang {payload.status}",
        )

    reserved_until_sql = "NULL"
    if payload.status == "RESERVED":
        # Khóa posting để kiểm tra quota đồng thời an toàn
        posting = (
            db.execute(
                text(
                    """SELECT p.id, p.quota, p.status, ep.status partnership_status, ep.valid_from, ep.valid_to
                    FROM internship_postings p
                    JOIN enterprise_partnerships ep ON ep.id = p.partnership_id
                    WHERE p.id=:pid FOR UPDATE OF p"""
                ),
                {"pid": before["posting_id"]},
            )
            .mappings()
            .one()
        )
        today = date.today()
        if (
            posting["status"] != "PUBLISHED"
            or posting["partnership_status"] != "ACTIVE"
            or not (posting["valid_from"] <= today <= posting["valid_to"])
        ):
            raise DomainError(
                409, "POSTING_NOT_ACTIVE", "Tin tuyển hoặc liên kết không còn hiệu lực"
            )
        used = db.scalar(
            text(
                """SELECT count(*) FROM internship_applications
                WHERE posting_id=:pid
                  AND (status IN ('STUDENT_CONFIRMED','CONFIRMED_BY_FACULTY')
                       OR (status='RESERVED' AND reserved_until > now()))"""
            ),
            {"pid": before["posting_id"]},
        )
        if used >= posting["quota"]:
            raise DomainError(409, "POSTING_QUOTA_FULL", "Tin tuyển đã hết chỉ tiêu (quota)")
        reserved_until_sql = "now() + interval '72 hours'"

    db.execute(
        text(
            f"""UPDATE internship_applications
               SET status=:status,
                   reserved_until={reserved_until_sql},
                   decided_at=now(),
                   row_version=row_version + 1,
                   updated_at=now()
               WHERE id=:id"""
        ),
        {"id": application_id, "status": payload.status},
    )
    _audit(
        db,
        principal,
        application_id,
        "APPLICATION_DECIDED",
        {"status": before["status"], "row_version": before["row_version"]},
        {"status": payload.status, "note": payload.note},
        payload.note or f"Doanh nghiệp chuyển trạng thái đơn sang {payload.status}",
    )
    result = _row_to_dict(_get_application(db, application_id))
    db.commit()
    return result


def confirm_offer(db, principal, application_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Chỉ sinh viên mới được xác nhận đề nghị thực tập")

    before = _get_application(db, application_id, lock=True)
    if before["student_id"] != principal.user_id:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy đề nghị tiếp nhận")
    if (
        payload.expected_row_version is not None
        and before["row_version"] != payload.expected_row_version
    ):
        raise DomainError(
            409, "STALE_APPLICATION", "Đề nghị đã thay đổi; tải lại trước khi xác nhận"
        )
    if before["status"] != "RESERVED":
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            f"Chỉ xác nhận đề nghị ở trạng thái RESERVED (hiện: {before['status']})",
        )

    # Khóa enrollment để serialize các lần xác nhận của cùng sinh viên
    db.execute(
        text("SELECT id FROM course_enrollments WHERE id=:eid FOR UPDATE"),
        {"eid": before["enrollment_id"]},
    )

    is_expired = db.scalar(
        text("SELECT reserved_until <= now() FROM internship_applications WHERE id=:id"),
        {"id": application_id},
    )
    if is_expired:
        db.execute(
            text(
                "UPDATE internship_applications SET status='EXPIRED', row_version=row_version+1, updated_at=now() WHERE id=:id"
            ),
            {"id": application_id},
        )
        _audit(
            db,
            principal,
            application_id,
            "APPLICATION_EXPIRED",
            {"status": "RESERVED"},
            {"status": "EXPIRED"},
            "Đề nghị giữ chỗ 72h đã hết hạn",
        )
        db.commit()
        raise DomainError(409, "RESERVATION_EXPIRED", "Đề nghị giữ chỗ đã hết hạn 72 giờ")

    if payload.decision == "DECLINE":
        db.execute(
            text(
                """UPDATE internship_applications
                   SET status='STUDENT_DECLINED', row_version=row_version+1, updated_at=now()
                   WHERE id=:id"""
            ),
            {"id": application_id},
        )
        _audit(
            db,
            principal,
            application_id,
            "APPLICATION_DECLINED",
            {"status": "RESERVED"},
            {"status": "STUDENT_DECLINED"},
            "Sinh viên từ chối đề nghị thực tập",
        )
        result = _row_to_dict(_get_application(db, application_id))
        db.commit()
        return result

    # CONFIRM
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM internship_placements WHERE enrollment_id=:eid AND status IN ('ACTIVE','PENDING'))"
        ),
        {"eid": before["enrollment_id"]},
    ):
        raise DomainError(
            409, "PLACEMENT_ALREADY_ACTIVE", "Bạn đã có vị trí thực tập trong đợt này"
        )
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM internship_applications WHERE enrollment_id=:eid AND id<>:id AND status IN ('STUDENT_CONFIRMED','CONFIRMED_BY_FACULTY'))"
        ),
        {"eid": before["enrollment_id"], "id": application_id},
    ):
        raise DomainError(409, "ALREADY_CONFIRMED", "Bạn đã xác nhận một đề nghị thực tập khác")

    db.execute(
        text(
            """UPDATE internship_applications
               SET status='STUDENT_CONFIRMED', student_confirmed_at=now(),
                   row_version=row_version+1, updated_at=now()
               WHERE id=:id"""
        ),
        {"id": application_id},
    )
    # Thu hồi các đề nghị RESERVED khác của cùng enrollment để trả lại quota
    other_ids = db.scalars(
        text(
            """UPDATE internship_applications
               SET status='EXPIRED', row_version=row_version+1, updated_at=now()
               WHERE enrollment_id=:eid AND id<>:id AND status='RESERVED'
               RETURNING id"""
        ),
        {"eid": before["enrollment_id"], "id": application_id},
    ).all()
    for oid in other_ids:
        _audit(
            db,
            principal,
            oid,
            "APPLICATION_SUPERSEDED",
            {"status": "RESERVED"},
            {"status": "EXPIRED"},
            "Tự động hết hiệu lực do sinh viên đã xác nhận nơi thực tập khác",
        )

    _audit(
        db,
        principal,
        application_id,
        "APPLICATION_CONFIRMED",
        {"status": "RESERVED"},
        {"status": "STUDENT_CONFIRMED"},
        "Sinh viên xác nhận tiếp nhận thực tập",
    )
    result = _row_to_dict(_get_application(db, application_id))
    db.commit()
    return result


def faculty_confirm_application(db, principal, application_id, payload=None):
    from app.modules.internships.external_service import faculty_scope

    lock_actor(db, principal)
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa để xác nhận phân công thực tập")

    before = _get_application(db, application_id, lock=True)
    # Kiểm tra scope khoa/offering
    allowed_scope = db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": before["offering_id"], "actor": principal.user_id},
    )
    if not allowed_scope:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy hồ sơ trong phạm vi khoa/đợt được cấp")

    if (
        payload
        and payload.expected_row_version is not None
        and before["row_version"] != payload.expected_row_version
    ):
        raise DomainError(409, "STALE_APPLICATION", "Hồ sơ đã thay đổi; tải lại trước khi xác nhận")
    if before["status"] != "STUDENT_CONFIRMED":
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            f"Chỉ xác nhận hồ sơ đang ở trạng thái STUDENT_CONFIRMED (hiện: {before['status']})",
        )

    # Khóa enrollment và kiểm tra chưa có placement ACTIVE/PENDING
    db.execute(
        text("SELECT id FROM course_enrollments WHERE id=:eid FOR UPDATE"),
        {"eid": before["enrollment_id"]},
    )
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM internship_placements WHERE enrollment_id=:eid AND status IN ('ACTIVE','PENDING'))"
        ),
        {"eid": before["enrollment_id"]},
    ):
        raise DomainError(409, "PLACEMENT_EXISTS", "Sinh viên đã có vị trí thực tập trong đợt này")

    dates = (
        db.execute(
            text(
                """SELECT COALESCE(p.start_date, o.start_at::date) start_date,
                          COALESCE(p.end_date, o.end_at::date) end_date
                   FROM internship_postings p, course_offerings o
                   WHERE p.id=:pid AND o.id=:oid"""
            ),
            {"pid": before["posting_id"], "oid": before["offering_id"]},
        )
        .mappings()
        .one()
    )

    db.execute(
        text(
            """UPDATE internship_applications
               SET status='CONFIRMED_BY_FACULTY', row_version=row_version+1, updated_at=now()
               WHERE id=:id"""
        ),
        {"id": application_id},
    )
    placement_id = uuid4()
    db.execute(
        text(
            """INSERT INTO internship_placements(
                id, enrollment_id, enterprise_id, source, application_id,
                start_date, end_date, status, faculty_approved_by, faculty_approved_at
            ) VALUES (
                :id, :eid, :ent, 'PARTNER', :aid,
                :start_d, :end_d, 'ACTIVE', :actor, now()
            )"""
        ),
        {
            "id": placement_id,
            "eid": before["enrollment_id"],
            "ent": before["enterprise_id"],
            "aid": application_id,
            "start_d": dates["start_date"],
            "end_d": dates["end_date"],
            "actor": principal.user_id,
        },
    )
    reason = (
        payload.reason if payload and payload.reason else None
    ) or "Khoa xác nhận tiếp nhận thực tập đối tác"
    _audit(
        db,
        principal,
        application_id,
        "APPLICATION_FACULTY_CONFIRMED",
        {"status": "STUDENT_CONFIRMED"},
        {"status": "CONFIRMED_BY_FACULTY", "placement_id": str(placement_id)},
        reason,
    )
    db.execute(
        text(
            """INSERT INTO notifications(recipient_id, type, subject, payload_json)
            VALUES(:uid, 'PLACEMENT_CONFIRMED', 'Khoa đã xác nhận vị trí thực tập đối tác', CAST(:payload AS jsonb))"""
        ),
        {
            "uid": before["student_id"],
            "payload": json.dumps(
                {
                    "placement_id": str(placement_id),
                    "application_id": str(application_id),
                    "enterprise_name": before["enterprise_name"],
                }
            ),
        },
    )
    result = _row_to_dict(_get_application(db, application_id))
    result["placement_id"] = str(placement_id)
    db.commit()
    return result
