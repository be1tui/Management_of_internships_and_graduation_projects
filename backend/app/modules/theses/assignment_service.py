"""Service cho Thesis Assignments (Phase 5B)."""

import json
from io import BytesIO
from uuid import UUID, uuid4

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.permissions import Principal, lock_actor
from app.modules.academic.catalog_changes import with_revision
from app.modules.internships.external_service import faculty_scope

SELECT_ASSIGNMENT = """
SELECT ta.*,
    ce.student_id,
    o.faculty_id,
    o.name offering_name,
    o.start_at offering_start_at,
    o.end_at offering_end_at,
    sp.student_code,
    sp.full_name student_name,
    sc.code class_code,
    t.title topic_title,
    adv.full_name advisor_name,
    adv.staff_code advisor_code
FROM thesis_assignments ta
JOIN course_enrollments ce ON ce.id = ta.enrollment_id
JOIN course_offerings o ON o.id = ta.offering_id
JOIN student_profiles sp ON sp.user_id = ce.student_id
JOIN student_classes sc ON sc.id = sp.class_id
JOIN thesis_topics t ON t.id = ta.topic_id
JOIN staff_profiles adv ON adv.user_id = ta.advisor_id
"""


def _row_to_dict(row):
    return with_revision("thesis_assignments", dict(row))


def _audit(db, principal, assignment_id, action, before, after, reason=None):
    params = {
        "actor": principal.user_id,
        "id": assignment_id,
        "action": action,
        "before": json.dumps(before, default=str) if before else None,
        "after": json.dumps(after, default=str),
        "reason": reason,
    }
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
            VALUES(:actor,'thesis_assignments',:id,:action,
                   CAST(:before AS jsonb),CAST(:after AS jsonb))"""
        ),
        params,
    )
    if reason:
        db.execute(
            text(
                """INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
                VALUES('thesis_assignments',:id,:action,:actor,:reason,
                       CAST(:before AS jsonb),CAST(:after AS jsonb))"""
            ),
            params,
        )


def get_assignment(db, assignment_id, lock=False):
    suffix = " FOR UPDATE OF ta" if lock else ""
    row = (
        db.execute(
            text(SELECT_ASSIGNMENT + " WHERE ta.id=:id" + suffix),
            {"id": assignment_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phân công ĐATN")
    return dict(row)


def list_assignments(db, principal, scope, page):
    params = {"actor": principal.user_id, "offset": page.offset, "limit": page.page_size}
    if scope == "student":
        if not principal.has_role("STUDENT"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Sinh viên")
        cond = "ce.student_id = :actor"
    elif scope == "advisor":
        if not principal.has_role("ADVISOR"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên hướng dẫn")
        cond = "ta.advisor_id = :actor"
    elif scope == "faculty":
        if not principal.has_role("FACULTY"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa")
        cond = faculty_scope("o")
    else:
        raise DomainError(422, "INVALID_SCOPE", "Phạm vi không hợp lệ")

    total = db.scalar(
        text(
            "SELECT count(*) FROM thesis_assignments ta "
            "JOIN course_enrollments ce ON ce.id = ta.enrollment_id "
            "JOIN course_offerings o ON o.id = ta.offering_id WHERE " + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            SELECT_ASSIGNMENT
            + " WHERE "
            + cond
            + " ORDER BY ta.created_at DESC, ta.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [_row_to_dict(r) for r in rows], total


def reassign_advisor(db, principal, assignment_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa mới được điều chỉnh giảng viên hướng dẫn")

    before = get_assignment(db, assignment_id, lock=True)
    allowed = db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": before["offering_id"], "actor": principal.user_id},
    )
    if not allowed:
        raise DomainError(
            404, "NOT_FOUND", "Không tìm thấy phân công trong phạm vi khoa/đợt được cấp"
        )
    if before["status"] != "ACTIVE":
        raise DomainError(409, "INVALID_STATUS", "Chỉ đổi GVHD cho phân công đang ACTIVE")

    advisor = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.max_supervisions, u.status user_status
                FROM staff_profiles sp JOIN users u ON u.id = sp.user_id
                WHERE sp.user_id=:aid FOR SHARE OF sp"""
            ),
            {"aid": payload.advisor_id},
        )
        .mappings()
        .first()
    )
    if not advisor or advisor["user_status"] != "ACTIVE":
        raise DomainError(404, "ADVISOR_NOT_FOUND", "Không tìm thấy giảng viên hợp lệ")
    if not db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id=:aid AND r.code='ADVISOR'
                  AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                  AND (ur.valid_to IS NULL OR ur.valid_to > now())
            )"""
        ),
        {"aid": payload.advisor_id},
    ):
        raise DomainError(409, "ADVISOR_ROLE_INVALID", "Cán bộ không có vai trò GVHD còn hiệu lực")
    if payload.advisor_id != before["advisor_id"]:
        assigned_reviewer_id = db.scalar(
            text("SELECT assigned_reviewer_id FROM course_enrollments WHERE id=:eid"),
            {"eid": before["enrollment_id"]},
        )
        if assigned_reviewer_id and payload.advisor_id == assigned_reviewer_id:
            raise DomainError(
                409,
                "INDEPENDENT_REVIEWER_REQUIRED",
                "Giảng viên hướng dẫn không được trùng với Giảng viên phản biện đã phân công",
            )
    if payload.advisor_id != before["advisor_id"] and advisor["max_supervisions"] is not None:
        active_cnt = db.scalar(
            text(
                "SELECT count(*) FROM course_enrollments WHERE assigned_advisor_id=:aid AND status='ACTIVE' AND id<>:eid"
            ),
            {"aid": payload.advisor_id, "eid": before["enrollment_id"]},
        )
        if active_cnt >= advisor["max_supervisions"]:
            raise DomainError(
                409, "ADVISOR_CAPACITY_FULL", "Giảng viên đã đủ số lượng hướng dẫn tối đa"
            )

    db.execute(
        text("UPDATE thesis_assignments SET advisor_id=:aid, updated_at=now() WHERE id=:id"),
        {"id": assignment_id, "aid": payload.advisor_id},
    )
    db.execute(
        text("UPDATE course_enrollments SET assigned_advisor_id=:aid, updated_at=now() WHERE id=:eid"),
        {"eid": before["enrollment_id"], "aid": payload.advisor_id},
    )
    if payload.advisor_id != before["advisor_id"]:
        adv_name = db.scalar(
            text("SELECT full_name FROM staff_profiles WHERE user_id=:aid"),
            {"aid": payload.advisor_id},
        )
        _notify(
            db,
            payload.advisor_id,
            "ADVISOR_ASSIGNED",
            f"Bạn được phân công hướng dẫn ĐATN cho sinh viên {before['student_name']} ({before['student_code']})",
            {"assignment_id": str(assignment_id), "enrollment_id": str(before["enrollment_id"])},
        )
        _notify(
            db,
            before["student_id"],
            "ENROLLMENT_ADVISOR_ASSIGNED",
            f"Khoa đã điều chỉnh Giảng viên hướng dẫn: {adv_name}",
            {"assignment_id": str(assignment_id), "advisor_id": str(payload.advisor_id)},
        )
    _audit(
        db,
        principal,
        assignment_id,
        "THESIS_ADVISOR_REASSIGNED",
        {"advisor_id": str(before["advisor_id"])},
        {"advisor_id": str(payload.advisor_id)},
        payload.reason,
    )
    result = _row_to_dict(get_assignment(db, assignment_id))
    db.commit()
    return result

def set_defense_eligibility(db, principal, assignment_id, payload):
    lock_actor(db, principal)
    before = get_assignment(db, assignment_id, lock=True)

    is_assigned_advisor = (
        principal.has_role("ADVISOR") and before["advisor_id"] == principal.user_id
    )
    is_scoped_faculty = principal.has_role("FACULTY") and db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": before["offering_id"], "actor": principal.user_id},
    )
    if not (is_assigned_advisor or is_scoped_faculty):
        raise DomainError(
            403,
            "FORBIDDEN",
            "Chỉ GVHD được giao hoặc Khoa đúng phạm vi mới được xét điều kiện bảo vệ",
        )

    if before["status"] != "ACTIVE":
        raise DomainError(
            409, "INVALID_STATUS", "Chỉ xét điều kiện bảo vệ cho phân công đang ACTIVE"
        )

    db.execute(
        text(
            """UPDATE thesis_assignments
               SET defense_eligibility=:elig,
                   eligibility_reason=:reason,
                   eligibility_decided_by=:actor,
                   eligibility_decided_at=now(),
                   updated_at=now()
               WHERE id=:id"""
        ),
        {
            "id": assignment_id,
            "elig": payload.defense_eligibility,
            "reason": payload.reason,
            "actor": principal.user_id,
        },
    )
    _audit(
        db,
        principal,
        assignment_id,
        "DEFENSE_ELIGIBILITY_SET",
        {"defense_eligibility": before["defense_eligibility"]},
        {"defense_eligibility": payload.defense_eligibility},
        payload.reason,
    )
    elig_msg = (
        "GVHD đã xác nhận bạn đủ điều kiện bảo vệ ĐATN (READY)"
        if payload.defense_eligibility == "READY"
        else f"GVHD đánh dấu bạn chưa đủ điều kiện bảo vệ (NOT_READY): {payload.reason}"
    )
    _notify(
        db,
        before["student_id"],
        "DEFENSE_ELIGIBILITY_SET",
        elig_msg,
        {
            "assignment_id": str(assignment_id),
            "defense_eligibility": payload.defense_eligibility,
            "reason": payload.reason,
        },
    )
    result = _row_to_dict(get_assignment(db, assignment_id))
    db.commit()
    return result


def list_reviewers(db: Session, principal: Principal) -> list[dict]:
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN") or principal.has_role("ADVISOR")):
        raise DomainError(403, "FORBIDDEN", "Không có quyền xem danh sách giảng viên phản biện")
    rows = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.staff_code, sp.title, sp.expertise, sp.max_supervisions,
                          COALESCE(sp.full_name, u.username::text) AS full_name,
                          u.email, COALESCE(sp.phone, u.phone) AS phone,
                          (SELECT count(*) FROM course_enrollments ce
                           WHERE ce.assigned_reviewer_id = sp.user_id AND ce.status = 'ACTIVE') AS current_reviews
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id
                   WHERE u.status = 'ACTIVE'
                     AND EXISTS (
                       SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                       WHERE ur.user_id = sp.user_id AND r.code = 'REVIEWER'
                         AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                         AND (ur.valid_to IS NULL OR ur.valid_to > now())
                     )
                   ORDER BY full_name"""
            )
        )
        .mappings()
        .all()
    )
    return [_row_to_dict(r) for r in rows]


def get_student_my_staff(db: Session, principal: Principal) -> dict | None:
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Sinh viên")
    row = (
        db.execute(
            text(
                """SELECT ce.id AS enrollment_id, ce.offering_id,
                          o.name AS offering_name,
                          ce.assigned_advisor_id,
                          COALESCE(asp.full_name, au.username::text) AS advisor_name,
                          au.email AS advisor_email,
                          COALESCE(asp.phone, au.phone) AS advisor_phone,
                          asp.staff_code AS advisor_staff_code, asp.title AS advisor_title, asp.expertise AS advisor_expertise,
                          ce.assigned_reviewer_id,
                          COALESCE(rsp.full_name, ru.username::text) AS reviewer_name,
                          ru.email AS reviewer_email,
                          COALESCE(rsp.phone, ru.phone) AS reviewer_phone,
                          rsp.staff_code AS reviewer_staff_code, rsp.title AS reviewer_title, rsp.expertise AS reviewer_expertise
                   FROM course_enrollments ce
                   JOIN course_offerings o ON o.id = ce.offering_id
                   LEFT JOIN users au ON au.id = ce.assigned_advisor_id
                   LEFT JOIN staff_profiles asp ON asp.user_id = ce.assigned_advisor_id
                   LEFT JOIN users ru ON ru.id = ce.assigned_reviewer_id
                   LEFT JOIN staff_profiles rsp ON rsp.user_id = ce.assigned_reviewer_id
                   WHERE ce.student_id = :sid AND ce.status = 'ACTIVE' AND o.status IN ('OPEN', 'ACTIVE')
                   ORDER BY o.created_at DESC
                   LIMIT 1"""
            ),
            {"sid": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not row:
        return None
    return {
        "enrollment_id": str(row["enrollment_id"]),
        "offering_id": str(row["offering_id"]),
        "offering_name": row["offering_name"],
        "assigned_advisor": (
            {
                "user_id": str(row["assigned_advisor_id"]),
                "full_name": row["advisor_name"],
                "email": row["advisor_email"],
                "phone": row["advisor_phone"],
                "staff_code": row["advisor_staff_code"],
                "title": row["advisor_title"],
                "expertise": row["advisor_expertise"],
            }
            if row["assigned_advisor_id"]
            else None
        ),
        "assigned_reviewer": (
            {
                "user_id": str(row["assigned_reviewer_id"]),
                "full_name": row["reviewer_name"],
                "email": row["reviewer_email"],
                "phone": row["reviewer_phone"],
                "staff_code": row["reviewer_staff_code"],
                "title": row["reviewer_title"],
                "expertise": row["reviewer_expertise"],
            }
            if row["assigned_reviewer_id"]
            else None
        ),
    }


def list_advisor_students(db: Session, principal: Principal) -> list[dict]:
    if not principal.has_role("ADVISOR"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên hướng dẫn")
    rows = (
        db.execute(
            text(
                """SELECT ce.id AS enrollment_id, ce.offering_id,
                          o.name AS offering_name,
                          ce.student_id, sp.full_name AS student_name, su.email AS student_email,
                          sp.student_code, sc.code AS class_code,
                          ce.assigned_advisor_id, ce.assigned_reviewer_id,
                          COALESCE(rsp.full_name, ru.username::text) AS reviewer_name,
                          lp.proposal_id, lp.proposal_status, lp.proposed_title,
                          ta.id AS assignment_id, t.title AS topic_title,
                          ta.defense_eligibility, ta.eligibility_reason
                   FROM course_enrollments ce
                   JOIN course_offerings o ON o.id = ce.offering_id
                   JOIN users su ON su.id = ce.student_id
                   JOIN student_profiles sp ON sp.user_id = ce.student_id
                   JOIN student_classes sc ON sc.id = sp.class_id
                   LEFT JOIN users ru ON ru.id = ce.assigned_reviewer_id
                   LEFT JOIN staff_profiles rsp ON rsp.user_id = ce.assigned_reviewer_id
                   LEFT JOIN LATERAL (
                       SELECT tp.id AS proposal_id, tp.status AS proposal_status, tpv.proposed_title
                       FROM topic_proposals tp
                       LEFT JOIN topic_proposal_versions tpv ON tpv.id = tp.current_version_id
                       WHERE tp.enrollment_id = ce.id
                       ORDER BY tp.created_at DESC
                       LIMIT 1
                   ) lp ON TRUE
                   LEFT JOIN thesis_assignments ta ON ta.enrollment_id = ce.id AND ta.status = 'ACTIVE'
                   LEFT JOIN thesis_topics t ON t.id = ta.topic_id
                   WHERE ce.assigned_advisor_id = :aid
                     AND ce.status = 'ACTIVE'
                     AND o.status IN ('OPEN', 'ACTIVE')
                   ORDER BY sp.student_code ASC"""
            ),
            {"aid": principal.user_id},
        )
        .mappings()
        .all()
    )
    return [_row_to_dict(r) for r in rows]


def list_reviewer_students(db: Session, principal: Principal) -> list[dict]:
    if not principal.has_role("REVIEWER"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên phản biện")
    rows = (
        db.execute(
            text(
                """SELECT ce.id AS enrollment_id, ce.offering_id,
                          o.name AS offering_name,
                          ce.student_id, sp.full_name AS student_name, su.email AS student_email,
                          sp.student_code, sc.code AS class_code,
                          ce.assigned_advisor_id,
                          COALESCE(asp.full_name, au.username::text) AS advisor_name,
                          ta.id AS assignment_id, t.title AS topic_title,
                          ts.status AS submission_status,
                          ra.id AS reviewer_assignment_id, ra.status AS review_status
                   FROM course_enrollments ce
                   JOIN course_offerings o ON o.id = ce.offering_id
                   JOIN users su ON su.id = ce.student_id
                   JOIN student_profiles sp ON sp.user_id = ce.student_id
                   JOIN student_classes sc ON sc.id = sp.class_id
                   LEFT JOIN users au ON au.id = ce.assigned_advisor_id
                   LEFT JOIN staff_profiles asp ON asp.user_id = ce.assigned_advisor_id
                   LEFT JOIN thesis_assignments ta ON ta.enrollment_id = ce.id AND ta.status = 'ACTIVE'
                   LEFT JOIN thesis_topics t ON t.id = ta.topic_id
                   LEFT JOIN thesis_submissions ts ON ts.assignment_id = ta.id
                   LEFT JOIN reviewer_assignments ra
                     ON ra.assignment_id = ta.id AND ra.submission_version_id = ts.current_version_id
                    AND ra.reviewer_id = :rid
                   WHERE ce.assigned_reviewer_id = :rid
                     AND ce.status = 'ACTIVE'
                     AND o.status IN ('OPEN', 'ACTIVE')
                   ORDER BY sp.student_code ASC"""
            ),
            {"rid": principal.user_id},
        )
        .mappings()
        .all()
    )
    return [_row_to_dict(r) for r in rows]


_ENROLLMENT_SELECT = """
    SELECT ce.id AS enrollment_id, ce.offering_id, ce.student_id,
           o.name AS offering_name,
           sp.full_name AS student_name, su.email AS student_email,
           sp.student_code, sc.code AS class_code,
           ce.assigned_advisor_id,
           COALESCE(asp.full_name, au.username::text) AS advisor_name, asp.title AS advisor_title,
           ce.assigned_reviewer_id,
           COALESCE(rsp.full_name, ru.username::text) AS reviewer_name, rsp.title AS reviewer_title,
           lp.proposal_id, lp.proposal_status, lp.proposed_title,
           ta.id AS assignment_id, t.title AS topic_title,
           ta.defense_eligibility
    FROM course_enrollments ce
    JOIN course_offerings o ON o.id = ce.offering_id
    JOIN users su ON su.id = ce.student_id
    JOIN student_profiles sp ON sp.user_id = ce.student_id
    JOIN student_classes sc ON sc.id = sp.class_id
    LEFT JOIN users au ON au.id = ce.assigned_advisor_id
    LEFT JOIN staff_profiles asp ON asp.user_id = ce.assigned_advisor_id
    LEFT JOIN users ru ON ru.id = ce.assigned_reviewer_id
    LEFT JOIN staff_profiles rsp ON rsp.user_id = ce.assigned_reviewer_id
    LEFT JOIN LATERAL (
        SELECT tp.id AS proposal_id, tp.status AS proposal_status, tpv.proposed_title
        FROM topic_proposals tp
        LEFT JOIN topic_proposal_versions tpv ON tpv.id = tp.current_version_id
        WHERE tp.enrollment_id = ce.id
        ORDER BY tp.created_at DESC
        LIMIT 1
    ) lp ON TRUE
    LEFT JOIN thesis_assignments ta ON ta.enrollment_id = ce.id AND ta.status = 'ACTIVE'
    LEFT JOIN thesis_topics t ON t.id = ta.topic_id
"""


def list_faculty_enrollments(
    db: Session, principal: Principal, offering_id: UUID | None = None
) -> list[dict]:
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN")):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa hoặc Quản trị viên mới được xem danh sách phân công")
    scope_cond = "TRUE" if principal.has_role("ADMIN") else faculty_scope("o")
    offering_cond = "AND o.id = :offering_id" if offering_id else ""
    params: dict = {"actor": principal.user_id}
    if offering_id:
        params["offering_id"] = offering_id
    rows = (
        db.execute(
            text(
                _ENROLLMENT_SELECT
                + f" WHERE ce.status = 'ACTIVE' AND o.status IN ('OPEN', 'ACTIVE') AND {scope_cond} {offering_cond} "
                + " ORDER BY o.created_at DESC, sp.student_code ASC"
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [_row_to_dict(r) for r in rows]


def _validate_staff_role(db: Session, user_id: UUID, role_code: str):
    row = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.max_supervisions,
                          COALESCE(sp.full_name, u.username::text) AS full_name,
                          u.status AS user_status
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id
                   WHERE sp.user_id = :uid"""
            ),
            {"uid": user_id},
        )
        .mappings()
        .first()
    )
    if not row or row["user_status"] != "ACTIVE":
        raise DomainError(404, "STAFF_NOT_FOUND", "Không tìm thấy giảng viên đang hoạt động")
    has_role = db.execute(
        text(
            """SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
               WHERE ur.user_id = :uid AND r.code = :rc
                 AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                 AND (ur.valid_to IS NULL OR ur.valid_to > now())"""
        ),
        {"uid": user_id, "rc": role_code},
    ).first()
    if not has_role:
        label = "GVHD" if role_code == "ADVISOR" else "GVPB"
        raise DomainError(409, "STAFF_ROLE_INVALID", f"Cán bộ {row['full_name']} không có vai trò {label} còn hiệu lực")
    return row


def _notify(db: Session, recipient_id: UUID, notif_type: str, subject: str, payload: dict):
    db.execute(
        text(
            """INSERT INTO notifications(recipient_id, type, subject, payload_json)
               VALUES (:uid, :ntype, :subject, CAST(:payload AS jsonb))"""
        ),
        {
            "uid": recipient_id,
            "ntype": notif_type,
            "subject": subject,
            "payload": json.dumps(payload),
        },
    )


def _assign_single_enrollment_staff(
    db: Session,
    principal: Principal,
    enrollment_id: UUID,
    advisor_id: UUID | None,
    reviewer_id: UUID | None,
    reason: str | None = None,
) -> dict:
    scope_cond = "TRUE" if principal.has_role("ADMIN") else faculty_scope("o")
    ce = (
        db.execute(
            text(
                f"""SELECT ce.id, ce.offering_id, ce.student_id, ce.status,
                           ce.assigned_advisor_id, ce.assigned_reviewer_id,
                           sp.full_name AS student_name, sp.student_code
                    FROM course_enrollments ce
                    JOIN course_offerings o ON o.id = ce.offering_id
                    JOIN student_profiles sp ON sp.user_id = ce.student_id
                    WHERE ce.id = :eid AND {scope_cond}"""
            ),
            {"eid": enrollment_id, "actor": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not ce:
        raise DomainError(404, "ENROLLMENT_NOT_FOUND", "Không tìm thấy sinh viên ghi danh trong phạm vi Khoa")
    if ce["status"] != "ACTIVE":
        raise DomainError(409, "INVALID_STATUS", "Chỉ phân công cho sinh viên ghi danh đang ACTIVE")

    target_advisor_id = advisor_id if advisor_id is not None else ce["assigned_advisor_id"]
    target_reviewer_id = reviewer_id if reviewer_id is not None else ce["assigned_reviewer_id"]
    if target_advisor_id and target_reviewer_id and str(target_advisor_id) == str(target_reviewer_id):
        raise DomainError(
            409,
            "INDEPENDENT_REVIEWER_REQUIRED",
            "Giảng viên phản biện phải khác Giảng viên hướng dẫn",
        )

    if advisor_id is not None and str(advisor_id) != str(ce["assigned_advisor_id"] or ""):
        adv = _validate_staff_role(db, advisor_id, "ADVISOR")
        current_count = db.execute(
            text(
                """SELECT count(*) FROM course_enrollments
                   WHERE assigned_advisor_id = :aid AND status = 'ACTIVE' AND id <> :eid"""
            ),
            {"aid": advisor_id, "eid": enrollment_id},
        ).scalar() or 0
        if adv["max_supervisions"] is not None and current_count >= adv["max_supervisions"]:
            raise DomainError(
                409,
                "ADVISOR_QUOTA_EXCEEDED",
                f"Giảng viên {adv['full_name']} đã đạt hạn mức {adv['max_supervisions']} sinh viên",
            )
        db.execute(
            text("UPDATE course_enrollments SET assigned_advisor_id = :aid WHERE id = :eid"),
            {"aid": advisor_id, "eid": enrollment_id},
        )
        db.execute(
            text(
                """UPDATE topic_proposals SET advisor_id = :aid, updated_at = now()
                   WHERE enrollment_id = :eid AND status NOT IN ('FACULTY_APPROVED', 'REJECTED', 'WITHDRAWN')"""
            ),
            {"aid": advisor_id, "eid": enrollment_id},
        )
        db.execute(
            text(
                """UPDATE thesis_assignments SET advisor_id = :aid, updated_at = now()
                   WHERE enrollment_id = :eid AND status = 'ACTIVE'"""
            ),
            {"aid": advisor_id, "eid": enrollment_id},
        )
        _notify(
            db,
            advisor_id,
            "ADVISOR_ASSIGNED",
            f"Bạn được Khoa phân công hướng dẫn sinh viên {ce['student_name']} ({ce['student_code']})",
            {"enrollment_id": str(enrollment_id), "student_id": str(ce["student_id"])},
        )
        _notify(
            db,
            ce["student_id"],
            "ENROLLMENT_ADVISOR_ASSIGNED",
            f"Khoa đã phân công Giảng viên hướng dẫn: {adv['full_name']}",
            {"enrollment_id": str(enrollment_id), "advisor_id": str(advisor_id)},
        )

    if reviewer_id is not None and str(reviewer_id) != str(ce["assigned_reviewer_id"] or ""):
        rev = _validate_staff_role(db, reviewer_id, "REVIEWER")
        db.execute(
            text("UPDATE course_enrollments SET assigned_reviewer_id = :rid WHERE id = :eid"),
            {"rid": reviewer_id, "eid": enrollment_id},
        )
        sub_row = (
            db.execute(
                text(
                    """SELECT ta.id AS assignment_id, ts.current_version_id
                       FROM thesis_assignments ta
                       JOIN thesis_submissions ts ON ts.assignment_id = ta.id
                       WHERE ta.enrollment_id = :eid AND ta.status = 'ACTIVE' AND ts.current_version_id IS NOT NULL
                       LIMIT 1"""
                ),
                {"eid": enrollment_id},
            )
            .mappings()
            .first()
        )
        if sub_row:
            existing_ra = db.execute(
                text(
                    """SELECT id FROM reviewer_assignments
                       WHERE assignment_id = :taid AND submission_version_id = :svid"""
                ),
                {"taid": sub_row["assignment_id"], "svid": sub_row["current_version_id"]},
            ).scalar()
            if existing_ra:
                db.execute(
                    text(
                        """UPDATE reviewer_assignments
                           SET reviewer_id = :rid, assigned_at = now(), updated_at = now()
                           WHERE id = :raid"""
                    ),
                    {"rid": reviewer_id, "raid": existing_ra},
                )
            else:
                db.execute(
                    text(
                        """INSERT INTO reviewer_assignments(id, assignment_id, reviewer_id, submission_version_id, status)
                           VALUES (:raid, :taid, :rid, :svid, 'ASSIGNED')"""
                    ),
                    {
                        "raid": uuid4(),
                        "taid": sub_row["assignment_id"],
                        "rid": reviewer_id,
                        "svid": sub_row["current_version_id"],
                    },
                )
        _notify(
            db,
            reviewer_id,
            "REVIEWER_ASSIGNED",
            f"Bạn được Khoa phân công phản biện sinh viên {ce['student_name']} ({ce['student_code']})",
            {"enrollment_id": str(enrollment_id), "student_id": str(ce["student_id"])},
        )
        _notify(
            db,
            ce["student_id"],
            "ENROLLMENT_REVIEWER_ASSIGNED",
            f"Khoa đã phân công Giảng viên phản biện: {rev['full_name']}",
            {"enrollment_id": str(enrollment_id), "reviewer_id": str(reviewer_id)},
        )

    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id, entity, entity_id, action, before_json, after_json)
               VALUES (:actor, 'course_enrollments', :eid, 'ENROLLMENT_STAFF_ASSIGNED',
                       CAST(:before AS jsonb), CAST(:after AS jsonb))"""
        ),
        {
            "actor": principal.user_id,
            "eid": enrollment_id,
            "before": json.dumps(
                {
                    "assigned_advisor_id": str(ce["assigned_advisor_id"]) if ce["assigned_advisor_id"] else None,
                    "assigned_reviewer_id": str(ce["assigned_reviewer_id"]) if ce["assigned_reviewer_id"] else None,
                }
            ),
            "after": json.dumps(
                {
                    "assigned_advisor_id": str(target_advisor_id) if target_advisor_id else None,
                    "assigned_reviewer_id": str(target_reviewer_id) if target_reviewer_id else None,
                    "reason": reason,
                }
            ),
        },
    )

    updated = (
        db.execute(
            text(_ENROLLMENT_SELECT + " WHERE ce.id = :eid"),
            {"eid": enrollment_id},
        )
        .mappings()
        .first()
    )
    return _row_to_dict(updated)


def assign_enrollment_staff(
    db: Session, principal: Principal, enrollment_id: UUID, payload
) -> dict:
    lock_actor(db, principal)
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN")):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa hoặc Quản trị viên mới được phân công giảng viên")
    result = _assign_single_enrollment_staff(
        db,
        principal,
        enrollment_id,
        payload.advisor_id,
        payload.reviewer_id,
        payload.reason,
    )
    db.commit()
    return result


def bulk_assign_enrollment_staff(db: Session, principal: Principal, payload) -> list[dict]:
    lock_actor(db, principal)
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN")):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa hoặc Quản trị viên mới được phân công hàng loạt")
    results = []
    for eid in payload.enrollment_ids:
        results.append(
            _assign_single_enrollment_staff(
                db,
                principal,
                eid,
                payload.advisor_id,
                payload.reviewer_id,
                payload.reason,
            )
        )
    db.commit()
    return results


def export_enrollment_staff_template(
    db: Session, principal: Principal, offering_id: UUID | None = None
) -> bytes:
    enrollments = list_faculty_enrollments(db, principal, offering_id)
    staff_rows = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.staff_code, sp.full_name, sp.title, sp.expertise, sp.max_supervisions,
                          (SELECT count(*) FROM course_enrollments ce
                           WHERE ce.assigned_advisor_id = sp.user_id AND ce.status = 'ACTIVE')::int AS current_supervisions,
                          EXISTS (
                            SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                            WHERE ur.user_id = sp.user_id AND r.code = 'ADVISOR'
                              AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                              AND (ur.valid_to IS NULL OR ur.valid_to > now())
                          ) AS is_advisor,
                          EXISTS (
                            SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                            WHERE ur.user_id = sp.user_id AND r.code = 'REVIEWER'
                              AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                              AND (ur.valid_to IS NULL OR ur.valid_to > now())
                          ) AS is_reviewer
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id
                   WHERE u.status = 'ACTIVE'
                   ORDER BY sp.staff_code"""
            )
        )
        .mappings()
        .all()
    )
    code_by_uid = {str(s["user_id"]): s["staff_code"] for s in staff_rows}

    wb = Workbook()
    ws = wb.active
    ws.title = "PhanCongGV"
    ws.append(
        [
            "student_code",
            "student_name",
            "class_code",
            "offering_name",
            "advisor_staff_code",
            "advisor_name",
            "reviewer_staff_code",
            "reviewer_name",
            "reason",
        ]
    )
    for row in enrollments:
        adv_id = str(row["assigned_advisor_id"]) if row.get("assigned_advisor_id") else ""
        rev_id = str(row["assigned_reviewer_id"]) if row.get("assigned_reviewer_id") else ""
        ws.append(
            [
                row.get("student_code") or "",
                row.get("student_name") or "",
                row.get("class_code") or "",
                row.get("offering_name") or "",
                code_by_uid.get(adv_id, ""),
                row.get("advisor_name") or "",
                code_by_uid.get(rev_id, ""),
                row.get("reviewer_name") or "",
                "",
            ]
        )

    ws_staff = wb.create_sheet("DanhSachGiangVien")
    ws_staff.append(
        [
            "staff_code",
            "full_name",
            "title",
            "roles",
            "current_supervisions",
            "max_supervisions",
            "expertise",
        ]
    )
    for s in staff_rows:
        roles = []
        if s["is_advisor"]:
            roles.append("ADVISOR")
        if s["is_reviewer"]:
            roles.append("REVIEWER")
        if not roles:
            continue
        ws_staff.append(
            [
                s["staff_code"],
                s["full_name"] or "",
                s["title"] or "",
                ", ".join(roles),
                s["current_supervisions"],
                s["max_supervisions"] if s["max_supervisions"] is not None else "",
                s["expertise"] or "",
            ]
        )

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cell_str(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def import_enrollment_staff_excel(
    db: Session,
    principal: Principal,
    filename: str,
    content: bytes,
    offering_id: UUID | None = None,
) -> dict:
    lock_actor(db, principal)
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN")):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa hoặc Quản trị viên mới được import phân công")
    if not filename.lower().endswith(".xlsx"):
        raise DomainError(422, "INVALID_FILE_TYPE", "Chỉ hỗ trợ định dạng tệp Excel .xlsx")
    if len(content) > 2 * 1024 * 1024:
        raise DomainError(422, "FILE_TOO_LARGE", "Kích thước tệp vượt quá giới hạn 2MB")

    try:
        wb = load_workbook(BytesIO(content), data_only=True)
    except (InvalidFileException, Exception) as exc:
        raise DomainError(422, "INVALID_EXCEL", f"Không thể đọc tệp Excel: {exc}") from exc

    ws = wb["PhanCongGV"] if "PhanCongGV" in wb.sheetnames else wb.active
    rows_iter = ws.iter_rows(values_only=True)
    header_raw = next(rows_iter, None)
    if not header_raw:
        raise DomainError(422, "EMPTY_FILE", "Tệp Excel trống, không có tiêu đề cột")

    headers = [_cell_str(h).lower() for h in header_raw]
    col_idx = {h: i for i, h in enumerate(headers) if h}
    if "student_code" not in col_idx:
        raise DomainError(422, "MISSING_COLUMNS", "Thiếu cột bắt buộc 'student_code' trong file Excel")

    enrollments = list_faculty_enrollments(db, principal, offering_id)
    by_student_code: dict[str, list[dict]] = {}
    for e in enrollments:
        by_student_code.setdefault((e["student_code"] or "").strip().lower(), []).append(e)

    staff_rows = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.staff_code, sp.full_name, sp.max_supervisions, u.status AS user_status,
                          EXISTS (
                            SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                            WHERE ur.user_id = sp.user_id AND r.code = 'ADVISOR'
                              AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                              AND (ur.valid_to IS NULL OR ur.valid_to > now())
                          ) AS is_advisor,
                          EXISTS (
                            SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                            WHERE ur.user_id = sp.user_id AND r.code = 'REVIEWER'
                              AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                              AND (ur.valid_to IS NULL OR ur.valid_to > now())
                          ) AS is_reviewer
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id"""
            )
        )
        .mappings()
        .all()
    )
    staff_by_code = {(s["staff_code"] or "").strip().lower(): s for s in staff_rows}

    # Precompute current advisor load across all active enrollments so we can validate cumulative quota
    advisor_enrollments: dict[str, set[str]] = {}
    load_rows = db.execute(
        text(
            """SELECT id, assigned_advisor_id FROM course_enrollments
               WHERE status = 'ACTIVE' AND assigned_advisor_id IS NOT NULL"""
        )
    ).mappings()
    for lr in load_rows:
        advisor_enrollments.setdefault(str(lr["assigned_advisor_id"]), set()).add(str(lr["id"]))

    errors: list[dict] = []
    planned: list[tuple[UUID, UUID | None, UUID | None, str | None]] = []

    def _get(r, key: str) -> str:
        idx = col_idx.get(key)
        if idx is None or idx >= len(r):
            return ""
        return _cell_str(r[idx])

    for line_no, raw_row in enumerate(rows_iter, start=2):
        if not raw_row or all(_cell_str(v) == "" for v in raw_row):
            continue
        scode = _get(raw_row, "student_code")
        adv_code = _get(raw_row, "advisor_staff_code")
        rev_code = _get(raw_row, "reviewer_staff_code")
        off_name = _get(raw_row, "offering_name")
        reason = _get(raw_row, "reason") or "Import phân công từ Excel"

        if not scode:
            errors.append({"row": line_no, "student_code": "", "message": "Thiếu student_code"})
            continue
        if not adv_code and not rev_code:
            continue

        matches = by_student_code.get(scode.lower(), [])
        if off_name and len(matches) > 1:
            matches = [m for m in matches if (m.get("offering_name") or "").strip().lower() == off_name.lower()]
        if not matches:
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": "Không tìm thấy sinh viên ghi danh ACTIVE trong phạm vi Khoa/đợt",
                }
            )
            continue
        if len(matches) > 1:
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": "Sinh viên ghi danh ở nhiều đợt; vui lòng lọc theo đợt hoặc điền cột offering_name",
                }
            )
            continue

        ce_row = matches[0]
        eid_str = str(ce_row["enrollment_id"])
        target_adv_id: UUID | None = None
        target_rev_id: UUID | None = None

        if adv_code:
            adv = staff_by_code.get(adv_code.lower())
            if not adv or adv["user_status"] != "ACTIVE":
                errors.append(
                    {
                        "row": line_no,
                        "student_code": scode,
                        "message": f"Mã GVHD '{adv_code}' không tồn tại hoặc chưa kích hoạt",
                    }
                )
                continue
            if not adv["is_advisor"]:
                errors.append(
                    {
                        "row": line_no,
                        "student_code": scode,
                        "message": f"Cán bộ '{adv_code}' không có vai trò GVHD còn hiệu lực",
                    }
                )
                continue
            target_adv_id = adv["user_id"]

        if rev_code:
            rev = staff_by_code.get(rev_code.lower())
            if not rev or rev["user_status"] != "ACTIVE":
                errors.append(
                    {
                        "row": line_no,
                        "student_code": scode,
                        "message": f"Mã GVPB '{rev_code}' không tồn tại hoặc chưa kích hoạt",
                    }
                )
                continue
            if not rev["is_reviewer"]:
                errors.append(
                    {
                        "row": line_no,
                        "student_code": scode,
                        "message": f"Cán bộ '{rev_code}' không có vai trò GVPB còn hiệu lực",
                    }
                )
                continue
            target_rev_id = rev["user_id"]

        effective_adv = str(target_adv_id) if target_adv_id else (str(ce_row["assigned_advisor_id"]) if ce_row.get("assigned_advisor_id") else None)
        effective_rev = str(target_rev_id) if target_rev_id else (str(ce_row["assigned_reviewer_id"]) if ce_row.get("assigned_reviewer_id") else None)
        if effective_adv and effective_rev and effective_adv == effective_rev:
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": "Giảng viên phản biện không được trùng với Giảng viên hướng dẫn",
                }
            )
            continue

        if target_adv_id:
            adv_key = str(target_adv_id)
            old_adv_key = str(ce_row["assigned_advisor_id"]) if ce_row.get("assigned_advisor_id") else None
            if old_adv_key and old_adv_key != adv_key and old_adv_key in advisor_enrollments:
                advisor_enrollments[old_adv_key].discard(eid_str)
            current_set = advisor_enrollments.setdefault(adv_key, set())
            adv_info = staff_by_code[adv_code.lower()]
            if adv_info["max_supervisions"] is not None and eid_str not in current_set and len(current_set) >= adv_info["max_supervisions"]:
                errors.append(
                    {
                        "row": line_no,
                        "student_code": scode,
                        "message": f"GVHD '{adv_code}' vượt quá hạn mức {adv_info['max_supervisions']} sinh viên",
                    }
                )
                continue
            current_set.add(eid_str)

        planned.append((UUID(eid_str), target_adv_id, target_rev_id, reason))

    if errors:
        raise DomainError(
            422,
            "IMPORT_VALIDATION_FAILED",
            f"Tệp Excel có {len(errors)} dòng không hợp lệ; chưa lưu thay đổi nào.",
            details={"errors": errors[:50]},
        )

    if not planned:
        raise DomainError(422, "EMPTY_IMPORT", "Không có dòng nào có dữ liệu phân công GVHD/GVPB để cập nhật")

    updated = []
    for eid, adv_id, rev_id, reason in planned:
        updated.append(
            _assign_single_enrollment_staff(db, principal, eid, adv_id, rev_id, reason)
        )
    db.commit()
    return {"updated_count": len(updated), "items": updated}
