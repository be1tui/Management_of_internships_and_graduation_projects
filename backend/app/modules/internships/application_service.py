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
            "JOIN course_enrollments ce ON ce.id = ia.enrollment_id WHERE " + where
        ),
        params,
    )
    rows = db.execute(
        text(
            SELECT_APPLICATION
            + " WHERE "
            + where
            + " ORDER BY ia.applied_at DESC, ia.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [_row_to_dict(r) for r in rows], total
