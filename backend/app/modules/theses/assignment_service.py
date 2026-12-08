"""Service cho Thesis Assignments (Phase 5B)."""

import json

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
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
    if payload.advisor_id != before["advisor_id"] and advisor["max_supervisions"] is not None:
        active_cnt = db.scalar(
            text(
                "SELECT count(*) FROM thesis_assignments WHERE advisor_id=:aid AND status='ACTIVE'"
            ),
            {"aid": payload.advisor_id},
        )
        if active_cnt >= advisor["max_supervisions"]:
            raise DomainError(
                409, "ADVISOR_CAPACITY_FULL", "Giảng viên đã đủ số lượng hướng dẫn tối đa"
            )

    db.execute(
        text("UPDATE thesis_assignments SET advisor_id=:aid, updated_at=now() WHERE id=:id"),
        {"id": assignment_id, "aid": payload.advisor_id},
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


def evaluate_defense_gate(db, assignment_id, enrollment_id, offering_id):
    internship_approved = bool(
        db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM internship_grades ig
                    JOIN internship_placements ip ON ip.id=ig.placement_id
                    WHERE ip.enrollment_id=:eid AND ig.status='APPROVED'
                )"""
            ),
            {"eid": enrollment_id},
        )
    )
    final_submission_verified = bool(
        db.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM thesis_submissions WHERE assignment_id=:aid AND status='VERIFIED')"
            ),
            {"aid": assignment_id},
        )
    )
    advisor_ready = bool(
        db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM advisor_evaluations
                    WHERE assignment_id=:aid AND status='SUBMITTED' AND defense_recommendation='READY'
                )"""
            ),
            {"aid": assignment_id},
        )
    )
    reviewer_required = bool(
        db.scalar(
            text("SELECT COALESCE(reviewer_required, FALSE) FROM course_offerings WHERE id=:oid"),
            {"oid": offering_id},
        )
    )
    reviewer_accepted = (
        True
        if not reviewer_required
        else bool(
            db.scalar(
                text(
                    """SELECT EXISTS(
                        SELECT 1 FROM reviewer_assignments ra
                        JOIN reviewer_evaluations re ON re.reviewer_assignment_id=ra.id
                        WHERE ra.assignment_id=:aid AND ra.status='COMPLETED' AND re.conclusion='ACCEPT'
                    )"""
                ),
                {"aid": assignment_id},
            )
        )
    )

    missing_reasons: list[str] = []
    if not internship_approved:
        missing_reasons.append("Chưa có điểm Thực tập được Khoa phê duyệt (APPROVED)")
    if not final_submission_verified:
        missing_reasons.append("Chưa xác minh hồ sơ ĐATN cuối kỳ (VERIFIED)")
    if not advisor_ready:
        missing_reasons.append("GVHD chưa nộp phiếu đánh giá A1.2 đồng ý cho bảo vệ (READY)")
    if reviewer_required and not reviewer_accepted:
        missing_reasons.append("GVPB chưa nộp phiếu phản biện A2.1 đồng ý cho bảo vệ (ACCEPT)")

    return {
        "internship_approved": internship_approved,
        "final_submission_verified": final_submission_verified,
        "advisor_ready": advisor_ready,
        "reviewer_required": reviewer_required,
        "reviewer_accepted": reviewer_accepted,
        "all_passed": len(missing_reasons) == 0,
        "missing_reasons": missing_reasons,
    }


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

    if payload.defense_eligibility == "READY":
        gate = evaluate_defense_gate(
            db, assignment_id, before["enrollment_id"], before["offering_id"]
        )
        if not gate["all_passed"]:
            raise DomainError(
                409,
                "DEFENSE_PREREQUISITES_NOT_MET",
                "; ".join(gate["missing_reasons"]),
                details={"gate_checks": gate},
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
    result = _row_to_dict(get_assignment(db, assignment_id))
    db.commit()
    return result
