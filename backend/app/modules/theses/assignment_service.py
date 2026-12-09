"""Service cho Thesis Assignments (Phase 5B)."""

import json
from io import BytesIO
from uuid import UUID

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.permissions import Principal, lock_actor
from app.modules.academic.catalog_changes import with_revision
from app.modules.academic.offering_scope import ensure_offering_writable, offering_visibility_sql
from app.modules.internships.external_service import faculty_scope
from app.modules.theses.auto_assign_service import classify_gpa_tier, resolve_staff_max_supervisions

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
    data = with_revision("thesis_assignments", dict(row))
    if "gpa" in data:
        gpa_val = float(data["gpa"]) if data["gpa"] is not None else None
        tier, tier_label = classify_gpa_tier(gpa_val)
        data["gpa"] = gpa_val
        data["gpa_tier"] = tier
        data["gpa_tier_label"] = tier_label
    return data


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


def list_assignments(db, principal, scope, page, offering_id=None, include_archived=False):
    params = {"actor": principal.user_id, "offset": page.offset, "limit": page.page_size}
    if scope == "student":
        if not principal.has_role("STUDENT"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Sinh viên")
        cond = "ce.student_id = :actor"
    elif scope == "advisor":
        if not principal.has_role("ADVISOR"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên hướng dẫn")
        cond = "ta.advisor_id = :actor AND " + offering_visibility_sql(
            "o", offering_id=offering_id, include_archived=include_archived
        )
        if offering_id is not None:
            params["offering_id"] = offering_id
    elif scope == "faculty":
        if not principal.has_role("FACULTY"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa")
        cond = faculty_scope("o") + " AND " + offering_visibility_sql(
            "o", offering_id=offering_id, include_archived=include_archived
        )
        if offering_id is not None:
            params["offering_id"] = offering_id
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
    offering_status = db.scalar(
        text("SELECT status FROM course_offerings WHERE id=:oid"),
        {"oid": before["offering_id"]},
    )
    if offering_status not in {"OPEN", "ACTIVE"}:
        raise DomainError(
            409,
            "OFFERING_NOT_ACTIVE",
            "Chỉ điều chỉnh GVHD cho đợt học phần đang ở trạng thái OPEN hoặc ACTIVE",
        )

    advisor = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.faculty_id, sp.max_supervisions, u.status user_status
                FROM staff_profiles sp JOIN users u ON u.id = sp.user_id
                WHERE sp.user_id=:aid FOR NO KEY UPDATE OF sp"""
            ),
            {"aid": payload.advisor_id},
        )
        .mappings()
        .first()
    )
    if not advisor or advisor["user_status"] != "ACTIVE":
        raise DomainError(404, "ADVISOR_NOT_FOUND", "Không tìm thấy giảng viên hợp lệ")
    if advisor["faculty_id"] != before["faculty_id"]:
        raise DomainError(
            409,
            "ADVISOR_WRONG_FACULTY",
            "Giảng viên hướng dẫn không thuộc cùng Khoa với đợt học phần",
        )
    if not db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id=:aid AND r.code='ADVISOR'
                  AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                  AND (ur.valid_to IS NULL OR ur.valid_to > now())
                  AND (ur.faculty_id IS NULL OR ur.faculty_id = :fid)
                  AND (ur.offering_id IS NULL OR ur.offering_id = :oid)
            )"""
        ),
        {
            "aid": payload.advisor_id,
            "fid": before["faculty_id"],
            "oid": before["offering_id"],
        },
    ):
        raise DomainError(409, "ADVISOR_ROLE_INVALID", "Cán bộ không có vai trò GVHD còn hiệu lực trong phạm vi Khoa/đợt này")
    if payload.advisor_id != before["advisor_id"]:
        _assert_advisor_change_allowed(db, before["enrollment_id"], is_unassign=False)
        effective_reason = _require_change_reason(payload.reason, "đổi GVHD")
        staff_max = resolve_staff_max_supervisions(advisor["max_supervisions"])
        active_cnt = db.scalar(
            text(
                """SELECT count(*) FROM course_enrollments ce
                   JOIN course_offerings o2 ON o2.id = ce.offering_id
                   WHERE ce.assigned_advisor_id=:aid
                     AND ce.status='ACTIVE'
                     AND o2.status IN ('OPEN', 'ACTIVE')
                     AND ce.id<>:eid"""
            ),
            {"aid": payload.advisor_id, "eid": before["enrollment_id"]},
        )
        if active_cnt >= staff_max:
            raise DomainError(
                409, "ADVISOR_CAPACITY_FULL", "Giảng viên đã đủ số lượng hướng dẫn tối đa"
            )
    else:
        effective_reason = _clean_reason(payload.reason) or "Xác nhận lại giảng viên hướng dẫn"

    old_adv = _fetch_advisor_brief(db, before["advisor_id"])
    new_adv = _fetch_advisor_brief(db, payload.advisor_id)

    if payload.advisor_id != before["advisor_id"]:
        db.execute(
            text(
                """UPDATE thesis_assignments
                   SET advisor_id=:aid,
                       defense_eligibility = CASE WHEN defense_eligibility = 'NOT_READY' THEN 'PENDING' ELSE defense_eligibility END,
                       eligibility_reason = CASE WHEN defense_eligibility = 'NOT_READY' THEN NULL ELSE eligibility_reason END,
                       eligibility_decided_by = CASE WHEN defense_eligibility = 'NOT_READY' THEN NULL ELSE eligibility_decided_by END,
                       eligibility_decided_at = CASE WHEN defense_eligibility = 'NOT_READY' THEN NULL ELSE eligibility_decided_at END,
                       updated_at=now()
                   WHERE id=:id"""
            ),
            {"id": assignment_id, "aid": payload.advisor_id},
        )
        db.execute(
            text("UPDATE course_enrollments SET assigned_advisor_id=:aid, updated_at=now() WHERE id=:eid"),
            {"eid": before["enrollment_id"], "aid": payload.advisor_id},
        )
        db.execute(
            text(
                """UPDATE topic_proposals
                   SET advisor_id=:aid,
                       status = CASE WHEN status = 'ADVISOR_APPROVED' THEN 'SUBMITTED' ELSE status END,
                       advisor_feedback = CASE
                           WHEN status = 'CHANGES_REQUESTED'
                                AND NULLIF(BTRIM(advisor_feedback), '') IS NOT NULL
                                AND advisor_feedback NOT LIKE '[Góp ý từ GVHD trước]:%'
                           THEN '[Góp ý từ GVHD trước]: ' || advisor_feedback
                           ELSE advisor_feedback
                       END,
                       updated_at=now()
                   WHERE enrollment_id=:eid AND status NOT IN ('APPROVED','REJECTED','WITHDRAWN')"""
            ),
            {"eid": before["enrollment_id"], "aid": payload.advisor_id},
        )
        old_name = old_adv["full_name"] if old_adv else "GVHD trước"
        new_name = new_adv["full_name"] if new_adv else "GVHD mới"
        _notify(
            db,
            before["advisor_id"],
            "ADVISOR_UNASSIGNED",
            f"Khoa đã chuyển hướng dẫn ĐATN của sinh viên {before['student_name']} ({before['student_code']}) sang GVHD khác ({new_name}). Lý do: {effective_reason}",
            {
                "assignment_id": str(assignment_id),
                "enrollment_id": str(before["enrollment_id"]),
                "new_advisor_id": str(payload.advisor_id),
                "reason": effective_reason,
            },
        )
        _notify(
            db,
            payload.advisor_id,
            "ADVISOR_ASSIGNED",
            f"Bạn được phân công hướng dẫn ĐATN cho sinh viên {before['student_name']} ({before['student_code']}) (chuyển từ {old_name}). Lý do: {effective_reason}",
            {
                "assignment_id": str(assignment_id),
                "enrollment_id": str(before["enrollment_id"]),
                "previous_advisor_id": str(before["advisor_id"]),
                "reason": effective_reason,
            },
        )
        _notify(
            db,
            before["student_id"],
            "ENROLLMENT_ADVISOR_REASSIGNED",
            f"Khoa đã đổi Giảng viên hướng dẫn từ {old_name} sang {new_name}. Lý do: {effective_reason}",
            {
                "assignment_id": str(assignment_id),
                "enrollment_id": str(before["enrollment_id"]),
                "previous_advisor_id": str(before["advisor_id"]),
                "advisor_id": str(payload.advisor_id),
                "reason": effective_reason,
            },
        )
        _write_enrollment_advisor_audit(
            db,
            principal.user_id,
            before["enrollment_id"],
            "ENROLLMENT_ADVISOR_REASSIGNED",
            old_adv,
            new_adv,
            effective_reason,
            "ASSIGNMENT_REASSIGN",
        )
    _audit(
        db,
        principal,
        assignment_id,
        "THESIS_ADVISOR_REASSIGNED",
        {"advisor_id": str(before["advisor_id"])},
        {"advisor_id": str(payload.advisor_id)},
        effective_reason,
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
    ensure_offering_writable(db, before["offering_id"])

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
                          (SELECT count(*)
                           FROM reviewer_assignments ra
                           JOIN thesis_assignments ta ON ta.id = ra.assignment_id
                           JOIN course_offerings o ON o.id = ta.offering_id
                           WHERE ra.reviewer_id = sp.user_id
                             AND ra.status IN ('ASSIGNED', 'IN_REVIEW', 'COMPLETED')
                             AND o.status IN ('OPEN', 'ACTIVE')) AS current_reviews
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
                          COALESCE(lra.reviewer_id, ce.assigned_reviewer_id) AS effective_reviewer_id,
                          COALESCE(rsp.full_name, ru.username::text) AS reviewer_name,
                          ru.email AS reviewer_email,
                          COALESCE(rsp.phone, ru.phone) AS reviewer_phone,
                          rsp.staff_code AS reviewer_staff_code, rsp.title AS reviewer_title, rsp.expertise AS reviewer_expertise
                   FROM course_enrollments ce
                   JOIN course_offerings o ON o.id = ce.offering_id
                   LEFT JOIN users au ON au.id = ce.assigned_advisor_id
                   LEFT JOIN staff_profiles asp ON asp.user_id = ce.assigned_advisor_id
                   LEFT JOIN thesis_assignments ta ON ta.enrollment_id = ce.id AND ta.status = 'ACTIVE'
                   LEFT JOIN LATERAL (
                       SELECT ra.reviewer_id
                       FROM reviewer_assignments ra
                       WHERE ra.assignment_id = ta.id AND ra.status <> 'CANCELLED'
                       ORDER BY ra.assigned_at DESC, ra.id DESC
                       LIMIT 1
                   ) lra ON TRUE
                   LEFT JOIN users ru ON ru.id = COALESCE(lra.reviewer_id, ce.assigned_reviewer_id)
                   LEFT JOIN staff_profiles rsp ON rsp.user_id = COALESCE(lra.reviewer_id, ce.assigned_reviewer_id)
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
                "user_id": str(row["effective_reviewer_id"]),
                "full_name": row["reviewer_name"],
                "email": row["reviewer_email"],
                "phone": row["reviewer_phone"],
                "staff_code": row["reviewer_staff_code"],
                "title": row["reviewer_title"],
                "expertise": row["reviewer_expertise"],
            }
            if row["effective_reviewer_id"]
            else None
        ),
    }


def list_advisor_students(
    db: Session,
    principal: Principal,
    offering_id: UUID | None = None,
    include_archived: bool = False,
) -> list[dict]:
    if not principal.has_role("ADVISOR"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên hướng dẫn")
    vis_sql = offering_visibility_sql("o", offering_id=offering_id, include_archived=include_archived)
    params: dict = {"aid": principal.user_id}
    if offering_id is not None:
        params["offering_id"] = offering_id
    rows = (
        db.execute(
            text(
                f"""SELECT ce.id AS enrollment_id, ce.offering_id,
                          o.name AS offering_name,
                          ce.student_id, sp.full_name AS student_name, su.email AS student_email,
                          sp.student_code, sp.gpa, sp.skills, sc.code AS class_code,
                          prog.name AS program_name,
                          ce.assigned_advisor_id,
                          lcv.file_id AS latest_cv_file_id,
                          lcv.original_name AS latest_cv_file_name,
                          lp.proposal_id, lp.proposal_status, lp.proposed_title,
                          ta.id AS assignment_id, t.title AS topic_title,
                          ta.defense_eligibility, ta.eligibility_reason
                   FROM course_enrollments ce
                   JOIN course_offerings o ON o.id = ce.offering_id
                   JOIN users su ON su.id = ce.student_id
                   JOIN student_profiles sp ON sp.user_id = ce.student_id
                   JOIN student_classes sc ON sc.id = sp.class_id
                   JOIN programs prog ON prog.id = sc.program_id
                   LEFT JOIN LATERAL (
                       SELECT cv.file_id, f.original_name
                       FROM student_cvs cv
                       JOIN files f ON f.id = cv.file_id
                       WHERE cv.student_id = ce.student_id AND f.status = 'READY'
                       ORDER BY cv.version DESC
                       LIMIT 1
                   ) lcv ON TRUE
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
                     AND o.status <> 'DRAFT'
                     AND {vis_sql}
                   ORDER BY sp.student_code ASC"""
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [_row_to_dict(r) for r in rows]


def list_reviewer_students(
    db: Session,
    principal: Principal,
    offering_id: UUID | None = None,
    include_archived: bool = False,
) -> list[dict]:
    if not principal.has_role("REVIEWER"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên phản biện")
    vis_sql = offering_visibility_sql("o", offering_id=offering_id, include_archived=include_archived)
    params: dict = {"rid": principal.user_id}
    if offering_id is not None:
        params["offering_id"] = offering_id
    rows = (
        db.execute(
            text(
                f"""SELECT ra.id AS reviewer_assignment_id,
                          ta.id AS assignment_id,
                          ce.id AS enrollment_id,
                          ce.offering_id,
                          o.name AS offering_name,
                          ce.student_id,
                          sp.full_name AS student_name,
                          su.email AS student_email,
                          sp.student_code,
                          sc.code AS class_code,
                          t.title AS topic_title,
                          COALESCE(adv.full_name, '') AS advisor_name,
                          ra.status AS reviewer_status,
                          re.conclusion,
                          re.score,
                          ra.assigned_at
                   FROM reviewer_assignments ra
                   JOIN thesis_assignments ta ON ta.id = ra.assignment_id
                   JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                   JOIN course_offerings o ON o.id = ta.offering_id
                   JOIN student_profiles sp ON sp.user_id = ce.student_id
                   JOIN users su ON su.id = ce.student_id
                   JOIN student_classes sc ON sc.id = sp.class_id
                   JOIN thesis_topics t ON t.id = ta.topic_id
                   LEFT JOIN staff_profiles adv ON adv.user_id = ta.advisor_id
                   LEFT JOIN reviewer_evaluations re ON re.reviewer_assignment_id = ra.id
                   WHERE ra.reviewer_id = :rid
                     AND ra.status <> 'CANCELLED'
                     AND {vis_sql}
                   ORDER BY ra.assigned_at DESC, ra.id DESC"""
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [_row_to_dict(r) for r in rows]


_ENROLLMENT_SELECT = """
    SELECT ce.id AS enrollment_id, ce.offering_id, ce.student_id,
           o.name AS offering_name, o.faculty_id,
           sp.full_name AS student_name, su.email AS student_email,
           sp.student_code, sp.gpa, sp.skills, sc.code AS class_code,
           prog.name AS program_name,
           lcv.file_id AS latest_cv_file_id,
           lcv.original_name AS latest_cv_file_name,
           lcv.version AS latest_cv_version,
           ce.assigned_advisor_id,
           COALESCE(asp.full_name, au.username::text) AS advisor_name, asp.title AS advisor_title,
           lp.proposal_id, lp.proposal_status, lp.proposed_title,
           ta.id AS assignment_id, t.title AS topic_title,
           ta.defense_eligibility
    FROM course_enrollments ce
    JOIN course_offerings o ON o.id = ce.offering_id
    JOIN users su ON su.id = ce.student_id
    JOIN student_profiles sp ON sp.user_id = ce.student_id
    JOIN student_classes sc ON sc.id = sp.class_id
    JOIN programs prog ON prog.id = sc.program_id
    LEFT JOIN users au ON au.id = ce.assigned_advisor_id
    LEFT JOIN staff_profiles asp ON asp.user_id = ce.assigned_advisor_id
    LEFT JOIN LATERAL (
        SELECT cv.file_id, cv.version, f.original_name
        FROM student_cvs cv
        JOIN files f ON f.id = cv.file_id
        WHERE cv.student_id = ce.student_id AND f.status = 'READY'
        ORDER BY cv.version DESC
        LIMIT 1
    ) lcv ON TRUE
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
    db: Session,
    principal: Principal,
    offering_id: UUID | None = None,
    include_archived: bool = False,
) -> list[dict]:
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN")):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa hoặc Quản trị viên mới được xem danh sách phân công")
    scope_cond = "TRUE" if principal.has_role("ADMIN") else faculty_scope("o")
    vis_sql = offering_visibility_sql("o", offering_id=offering_id, include_archived=include_archived)
    params: dict = {"actor": principal.user_id}
    if offering_id is not None:
        params["offering_id"] = offering_id
    rows = (
        db.execute(
            text(
                _ENROLLMENT_SELECT
                + f" WHERE ce.status = 'ACTIVE' AND o.status <> 'DRAFT' AND {scope_cond} AND {vis_sql} "
                + " ORDER BY o.created_at DESC, sp.student_code ASC"
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [_row_to_dict(r) for r in rows]


def _validate_staff_role(
    db: Session,
    user_id: UUID,
    role_code: str,
    faculty_id: UUID | None = None,
    offering_id: UUID | None = None,
):
    row = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.faculty_id, sp.staff_code, sp.max_supervisions,
                          COALESCE(sp.full_name, u.username::text) AS full_name,
                          u.status AS user_status
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id
                   WHERE sp.user_id = :uid FOR NO KEY UPDATE OF sp"""
            ),
            {"uid": user_id},
        )
        .mappings()
        .first()
    )
    if not row or row["user_status"] != "ACTIVE":
        raise DomainError(404, "STAFF_NOT_FOUND", "Không tìm thấy giảng viên đang hoạt động")
    if faculty_id is not None and row["faculty_id"] != faculty_id:
        raise DomainError(
            409,
            "ADVISOR_WRONG_FACULTY",
            "Giảng viên hướng dẫn không thuộc cùng Khoa với đợt học phần",
        )
    has_role = db.execute(
        text(
            """SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
               WHERE ur.user_id = :uid AND r.code = :rc
                 AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                 AND (ur.valid_to IS NULL OR ur.valid_to > now())
                 AND (CAST(:fid AS uuid) IS NULL OR ur.faculty_id IS NULL OR ur.faculty_id = :fid)
                 AND (CAST(:oid AS uuid) IS NULL OR ur.offering_id IS NULL OR ur.offering_id = :oid)"""
        ),
        {"uid": user_id, "rc": role_code, "fid": faculty_id, "oid": offering_id},
    ).first()
    if not has_role:
        label = "GVHD" if role_code == "ADVISOR" else "GVPB"
        raise DomainError(409, "STAFF_ROLE_INVALID", f"Cán bộ {row['full_name']} không có vai trò {label} còn hiệu lực trong phạm vi Khoa/đợt này")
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


MIN_CHANGE_REASON_LEN = 5
ADVISOR_HISTORY_ACTIONS = (
    "ENROLLMENT_ADVISOR_ASSIGNED",
    "ENROLLMENT_ADVISOR_REASSIGNED",
    "ENROLLMENT_ADVISOR_UNASSIGNED",
    "ENROLLMENT_STAFF_ASSIGNED",
)


def _clean_reason(reason: str | None) -> str | None:
    if not reason:
        return None
    cleaned = reason.strip()
    return cleaned or None


def _require_change_reason(reason: str | None, action_label: str) -> str:
    cleaned = _clean_reason(reason)
    if not cleaned or len(cleaned) < MIN_CHANGE_REASON_LEN:
        raise DomainError(
            422,
            "REASON_REQUIRED",
            f"Bắt buộc nhập lý do (tối thiểu {MIN_CHANGE_REASON_LEN} ký tự) khi {action_label}",
        )
    return cleaned


def _fetch_advisor_brief(db: Session, advisor_id: UUID | None) -> dict | None:
    if advisor_id is None:
        return None
    row = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.staff_code,
                          COALESCE(sp.full_name, u.username::text) AS full_name
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id
                   WHERE sp.user_id = :aid"""
            ),
            {"aid": advisor_id},
        )
        .mappings()
        .first()
    )
    if not row:
        return {"user_id": advisor_id, "staff_code": None, "full_name": str(advisor_id)}
    return dict(row)


def _write_enrollment_advisor_audit(
    db: Session,
    actor_id: UUID,
    enrollment_id: UUID,
    action: str,
    old_adv: dict | None,
    new_adv: dict | None,
    reason: str,
    source: str,
):
    before_payload = {
        "assigned_advisor_id": str(old_adv["user_id"]) if old_adv else None,
        "advisor_name": old_adv["full_name"] if old_adv else None,
        "advisor_staff_code": old_adv["staff_code"] if old_adv else None,
    }
    after_payload = {
        "assigned_advisor_id": str(new_adv["user_id"]) if new_adv else None,
        "advisor_name": new_adv["full_name"] if new_adv else None,
        "advisor_staff_code": new_adv["staff_code"] if new_adv else None,
        "reason": reason,
        "source": source,
    }
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id, entity, entity_id, action, before_json, after_json, created_at)
               VALUES (:actor, 'course_enrollments', :eid, :action,
                       CAST(:before AS jsonb), CAST(:after AS jsonb), clock_timestamp())"""
        ),
        {
            "actor": actor_id,
            "eid": enrollment_id,
            "action": action,
            "before": json.dumps(before_payload),
            "after": json.dumps(after_payload),
        },
    )
    if action in ("ENROLLMENT_ADVISOR_REASSIGNED", "ENROLLMENT_ADVISOR_UNASSIGNED"):
        db.execute(
            text(
                """INSERT INTO approval_events(entity_type, entity_id, action, actor_id, reason, before_json, after_json, created_at)
                   VALUES ('course_enrollments', :eid, :action, :actor, :reason,
                           CAST(:before AS jsonb), CAST(:after AS jsonb), clock_timestamp())"""
            ),
            {
                "eid": enrollment_id,
                "action": action,
                "actor": actor_id,
                "reason": reason,
                "before": json.dumps(before_payload),
                "after": json.dumps(after_payload),
            },
        )


def _assert_advisor_change_allowed(db: Session, enrollment_id: UUID, is_unassign: bool) -> None:
    """Kiểm tra trạng thái đồ án/đánh giá/bài nộp/điểm tổng kết/lịch bảo vệ trước khi đổi hoặc gỡ GVHD."""
    active_ta = (
        db.execute(
            text(
                """SELECT id, defense_eligibility
                   FROM thesis_assignments
                   WHERE enrollment_id = :eid AND status = 'ACTIVE'
                   LIMIT 1"""
            ),
            {"eid": enrollment_id},
        )
        .mappings()
        .first()
    )
    if active_ta:
        if is_unassign:
            raise DomainError(
                409,
                "CANNOT_UNASSIGN_ACTIVE_THESIS",
                "Sinh viên đã có đề tài ĐATN chính thức; vui lòng điều chỉnh sang GVHD khác thay vì gỡ",
            )
        if db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM advisor_evaluations
                    WHERE assignment_id = :aid AND status IN ('SUBMITTED', 'APPROVED', 'CONFIRMED')
                )"""
            ),
            {"aid": active_ta["id"]},
        ):
            raise DomainError(
                409,
                "ADVISOR_EVALUATION_LOCKED",
                "GVHD hiện tại đã nộp đánh giá đồ án cho sinh viên; không thể đổi GVHD",
            )
        if db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM thesis_submissions
                    WHERE assignment_id = :aid AND status IN ('VERIFIED', 'CLOSED')
                )"""
            ),
            {"aid": active_ta["id"]},
        ):
            raise DomainError(
                409,
                "SUBMISSION_VERIFIED_LOCKED",
                "Bài nộp ĐATN cuối kỳ đã được xác minh/đóng; không thể đổi GVHD",
            )
        if db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM defense_schedules
                    WHERE assignment_id = :aid AND status <> 'CANCELLED'
                )"""
            ),
            {"aid": active_ta["id"]},
        ):
            raise DomainError(
                409,
                "DEFENSE_SCHEDULED_LOCKED",
                "Sinh viên đã có lịch bảo vệ hội đồng; không thể đổi GVHD",
            )
        if active_ta["defense_eligibility"] == "READY":
            raise DomainError(
                409,
                "DEFENSE_ALREADY_READY",
                "Sinh viên đã được chốt đủ điều kiện bảo vệ; không thể đổi GVHD",
            )
    if db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM final_grades
                WHERE enrollment_id = :eid AND grade_status IN ('LOCKED', 'PUBLISHED')
            )"""
        ),
        {"eid": enrollment_id},
    ):
        raise DomainError(
            409,
            "FINAL_GRADE_LOCKED",
            "Bảng điểm tổng kết của sinh viên đã khóa/công bố; không thể đổi GVHD",
        )
    if not active_ta and is_unassign:
        if db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM topic_proposals
                    WHERE enrollment_id = :eid AND status IN ('SUBMITTED', 'ADVISOR_APPROVED')
                )"""
            ),
            {"eid": enrollment_id},
        ):
            raise DomainError(
                409,
                "PROPOSAL_IN_REVIEW_LOCKED",
                "Sinh viên đang có đề xuất đề tài chờ duyệt; vui lòng chuyển sang GVHD khác thay vì gỡ phân công",
            )


def _assign_single_enrollment_staff(
    db: Session,
    principal: Principal,
    enrollment_id: UUID,
    advisor_id: UUID | None,
    unassign_advisor: bool = False,
    reason: str | None = None,
    source: str = "MANUAL",
) -> dict:
    scope_cond = "TRUE" if principal.has_role("ADMIN") else faculty_scope("o")
    ce = (
        db.execute(
            text(
                f"""SELECT ce.id, ce.offering_id, ce.student_id, ce.status,
                           ce.assigned_advisor_id,
                           o.faculty_id, o.status AS offering_status,
                           sp.full_name AS student_name, sp.student_code
                    FROM course_enrollments ce
                    JOIN course_offerings o ON o.id = ce.offering_id
                    JOIN student_profiles sp ON sp.user_id = ce.student_id
                    WHERE ce.id = :eid AND {scope_cond}
                    FOR UPDATE OF ce"""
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
    if ce["offering_status"] not in {"OPEN", "ACTIVE"}:
        raise DomainError(
            409,
            "OFFERING_NOT_ACTIVE",
            "Chỉ phân công hoặc điều chỉnh GVHD cho đợt học phần đang ở trạng thái OPEN hoặc ACTIVE",
        )

    old_adv_id: UUID | None = ce["assigned_advisor_id"]

    if unassign_advisor:
        _assert_advisor_change_allowed(db, enrollment_id, is_unassign=True)
        if old_adv_id is not None:
            effective_reason = _require_change_reason(reason, "gỡ phân công GVHD")
            old_adv = _fetch_advisor_brief(db, old_adv_id)
            db.execute(
                text("UPDATE course_enrollments SET assigned_advisor_id = NULL, updated_at = now() WHERE id = :eid"),
                {"eid": enrollment_id},
            )
            db.execute(
                text(
                    """UPDATE topic_proposals
                       SET advisor_id = NULL,
                           status = CASE WHEN status = 'CHANGES_REQUESTED' THEN 'DRAFT' ELSE status END,
                           advisor_feedback = CASE WHEN status = 'CHANGES_REQUESTED' THEN NULL ELSE advisor_feedback END,
                           updated_at = now()
                       WHERE enrollment_id = :eid AND status IN ('DRAFT', 'CHANGES_REQUESTED')"""
                ),
                {"eid": enrollment_id},
            )
            _write_enrollment_advisor_audit(
                db,
                principal.user_id,
                enrollment_id,
                "ENROLLMENT_ADVISOR_UNASSIGNED",
                old_adv,
                None,
                effective_reason,
                source,
            )
            old_name = old_adv["full_name"] if old_adv else "GVHD trước"
            _notify(
                db,
                old_adv_id,
                "ADVISOR_UNASSIGNED",
                f"Khoa đã gỡ phân công hướng dẫn sinh viên {ce['student_name']} ({ce['student_code']}). Lý do: {effective_reason}",
                {
                    "enrollment_id": str(enrollment_id),
                    "student_id": str(ce["student_id"]),
                    "reason": effective_reason,
                },
            )
            _notify(
                db,
                ce["student_id"],
                "ENROLLMENT_ADVISOR_UNASSIGNED",
                f"Khoa đã gỡ phân công Giảng viên hướng dẫn ({old_name}). Lý do: {effective_reason}",
                {
                    "enrollment_id": str(enrollment_id),
                    "previous_advisor_id": str(old_adv_id),
                    "reason": effective_reason,
                },
            )
    elif advisor_id is not None and str(advisor_id) != str(old_adv_id or ""):
        is_reassign = old_adv_id is not None
        if is_reassign:
            _assert_advisor_change_allowed(db, enrollment_id, is_unassign=False)
            effective_reason = _require_change_reason(reason, "đổi GVHD")
        else:
            default_assign_reason = (
                "Import phân công GVHD từ Excel"
                if source == "EXCEL"
                else "Khoa phân công GVHD hàng loạt"
                if source == "BULK"
                else "Khoa phân công giảng viên hướng dẫn"
            )
            effective_reason = _clean_reason(reason) or default_assign_reason

        adv = _validate_staff_role(
            db,
            advisor_id,
            "ADVISOR",
            faculty_id=ce["faculty_id"],
            offering_id=ce["offering_id"],
        )
        if adv["faculty_id"] != ce["faculty_id"]:
            raise DomainError(
                409,
                "ADVISOR_WRONG_FACULTY",
                "Giảng viên hướng dẫn không thuộc cùng Khoa với đợt học phần",
            )
        current_count = db.execute(
            text(
                """SELECT count(*) FROM course_enrollments ce
                   JOIN course_offerings o2 ON o2.id = ce.offering_id
                   WHERE ce.assigned_advisor_id = :aid
                     AND ce.status = 'ACTIVE'
                     AND o2.status IN ('OPEN', 'ACTIVE')
                     AND ce.id <> :eid"""
            ),
            {"aid": advisor_id, "eid": enrollment_id},
        ).scalar() or 0
        staff_max = resolve_staff_max_supervisions(adv["max_supervisions"])
        if current_count >= staff_max:
            raise DomainError(
                409,
                "ADVISOR_QUOTA_EXCEEDED",
                f"Giảng viên {adv['full_name']} đã đạt hạn mức {staff_max} sinh viên",
            )

        old_adv = _fetch_advisor_brief(db, old_adv_id)
        new_adv = {
            "user_id": advisor_id,
            "full_name": adv["full_name"],
            "staff_code": adv["staff_code"],
        }

        db.execute(
            text("UPDATE course_enrollments SET assigned_advisor_id = :aid, updated_at = now() WHERE id = :eid"),
            {"aid": advisor_id, "eid": enrollment_id},
        )
        db.execute(
            text(
                """UPDATE topic_proposals
                   SET advisor_id = :aid,
                       status = CASE WHEN status = 'ADVISOR_APPROVED' THEN 'SUBMITTED' ELSE status END,
                       advisor_feedback = CASE
                           WHEN status = 'CHANGES_REQUESTED'
                                AND NULLIF(BTRIM(advisor_feedback), '') IS NOT NULL
                                AND advisor_feedback NOT LIKE '[Góp ý từ GVHD trước]:%'
                           THEN '[Góp ý từ GVHD trước]: ' || advisor_feedback
                           ELSE advisor_feedback
                       END,
                       updated_at = now()
                   WHERE enrollment_id = :eid AND status NOT IN ('APPROVED', 'REJECTED', 'WITHDRAWN')"""
            ),
            {"aid": advisor_id, "eid": enrollment_id},
        )
        db.execute(
            text(
                """UPDATE thesis_assignments
                   SET advisor_id = :aid,
                       defense_eligibility = CASE WHEN defense_eligibility = 'NOT_READY' THEN 'PENDING' ELSE defense_eligibility END,
                       eligibility_reason = CASE WHEN defense_eligibility = 'NOT_READY' THEN NULL ELSE eligibility_reason END,
                       eligibility_decided_by = CASE WHEN defense_eligibility = 'NOT_READY' THEN NULL ELSE eligibility_decided_by END,
                       eligibility_decided_at = CASE WHEN defense_eligibility = 'NOT_READY' THEN NULL ELSE eligibility_decided_at END,
                       updated_at = now()
                   WHERE enrollment_id = :eid AND status = 'ACTIVE'"""
            ),
            {"aid": advisor_id, "eid": enrollment_id},
        )

        audit_action = (
            "ENROLLMENT_ADVISOR_REASSIGNED" if is_reassign else "ENROLLMENT_ADVISOR_ASSIGNED"
        )
        _write_enrollment_advisor_audit(
            db,
            principal.user_id,
            enrollment_id,
            audit_action,
            old_adv,
            new_adv,
            effective_reason,
            source,
        )

        if is_reassign and old_adv_id is not None:
            old_name = old_adv["full_name"] if old_adv else "GVHD trước"
            _notify(
                db,
                old_adv_id,
                "ADVISOR_UNASSIGNED",
                f"Khoa đã chuyển sinh viên {ce['student_name']} ({ce['student_code']}) sang GVHD khác ({adv['full_name']}). Lý do: {effective_reason}",
                {
                    "enrollment_id": str(enrollment_id),
                    "student_id": str(ce["student_id"]),
                    "new_advisor_id": str(advisor_id),
                    "reason": effective_reason,
                },
            )
            _notify(
                db,
                advisor_id,
                "ADVISOR_ASSIGNED",
                f"Bạn được Khoa phân công hướng dẫn sinh viên {ce['student_name']} ({ce['student_code']}) (chuyển từ {old_name}). Lý do: {effective_reason}",
                {
                    "enrollment_id": str(enrollment_id),
                    "student_id": str(ce["student_id"]),
                    "previous_advisor_id": str(old_adv_id),
                    "reason": effective_reason,
                },
            )
            _notify(
                db,
                ce["student_id"],
                "ENROLLMENT_ADVISOR_REASSIGNED",
                f"Khoa đã đổi Giảng viên hướng dẫn từ {old_name} sang {adv['full_name']}. Lý do: {effective_reason}",
                {
                    "enrollment_id": str(enrollment_id),
                    "previous_advisor_id": str(old_adv_id),
                    "advisor_id": str(advisor_id),
                    "reason": effective_reason,
                },
            )
        else:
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
        payload.unassign_advisor,
        payload.reason,
        source="MANUAL",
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
                False,
                payload.reason,
                source="BULK",
            )
        )
    db.commit()
    return results


def rollback_offering_advisors(db: Session, principal: Principal, payload) -> dict:
    """Hoàn tác phân công GVHD theo đợt để Khoa có thể chia lại từ đầu."""
    lock_actor(db, principal)
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN")):
        raise DomainError(
            403, "FORBIDDEN", "Chỉ Khoa hoặc Quản trị viên mới được hoàn tác phân công GVHD"
        )

    scope_cond = "TRUE" if principal.has_role("ADMIN") else faculty_scope("o")
    offering = (
        db.execute(
            text(
                f"""SELECT o.id, o.name, o.faculty_id, o.status
                    FROM course_offerings o
                    WHERE o.id = :oid AND {scope_cond}"""
            ),
            {"oid": payload.offering_id, "actor": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not offering:
        raise DomainError(
            404, "OFFERING_NOT_FOUND", "Không tìm thấy đợt học phần trong phạm vi Khoa"
        )
    if offering["status"] not in {"OPEN", "ACTIVE"}:
        raise DomainError(
            409,
            "OFFERING_NOT_ACTIVE",
            "Chỉ hoàn tác phân công GVHD cho đợt học phần đang ở trạng thái OPEN hoặc ACTIVE",
        )

    effective_reason = _require_change_reason(payload.reason, "hoàn tác phân công GVHD")

    conds = [
        "ce.offering_id = :oid",
        "ce.status = 'ACTIVE'",
        "ce.assigned_advisor_id IS NOT NULL",
    ]
    params: dict = {"oid": payload.offering_id}
    if payload.enrollment_ids:
        conds.append("ce.id = ANY(:eids)")
        params["eids"] = payload.enrollment_ids

    rows = (
        db.execute(
            text(
                f"""SELECT ce.id, ce.student_id, ce.assigned_advisor_id,
                           sp.student_code, sp.full_name AS student_name
                    FROM course_enrollments ce
                    JOIN student_profiles sp ON sp.user_id = ce.student_id
                    WHERE {' AND '.join(conds)}
                    ORDER BY ce.id ASC
                    FOR UPDATE OF ce"""
            ),
            params,
        )
        .mappings()
        .all()
    )
    if not rows:
        raise DomainError(
            409,
            "NO_ASSIGNED_STUDENTS",
            "Đợt học phần hiện chưa có sinh viên nào được phân công GVHD để hoàn tác",
        )

    reverted_ids: list[str] = []
    skipped: list[dict] = []
    advisor_cache: dict[str, dict | None] = {}
    removed_by_advisor: dict[str, list[dict]] = {}

    for ce in rows:
        eid: UUID = ce["id"]
        try:
            _assert_advisor_change_allowed(db, eid, is_unassign=True)
        except DomainError as exc:
            skipped.append(
                {
                    "enrollment_id": str(eid),
                    "student_code": ce["student_code"],
                    "student_name": ce["student_name"],
                    "code": exc.code,
                    "reason": exc.message,
                }
            )
            continue

        old_adv_id: UUID = ce["assigned_advisor_id"]
        old_adv_key = str(old_adv_id)
        if old_adv_key not in advisor_cache:
            advisor_cache[old_adv_key] = _fetch_advisor_brief(db, old_adv_id)
        old_adv = advisor_cache[old_adv_key]
        old_name = old_adv["full_name"] if old_adv else "GVHD trước"

        db.execute(
            text(
                "UPDATE course_enrollments SET assigned_advisor_id = NULL, updated_at = now() WHERE id = :eid"
            ),
            {"eid": eid},
        )
        db.execute(
            text(
                """UPDATE topic_proposals
                   SET advisor_id = NULL,
                       status = CASE WHEN status = 'CHANGES_REQUESTED' THEN 'DRAFT' ELSE status END,
                       advisor_feedback = CASE WHEN status = 'CHANGES_REQUESTED' THEN NULL ELSE advisor_feedback END,
                       updated_at = now()
                   WHERE enrollment_id = :eid AND status IN ('DRAFT', 'CHANGES_REQUESTED')"""
            ),
            {"eid": eid},
        )
        _write_enrollment_advisor_audit(
            db,
            principal.user_id,
            eid,
            "ENROLLMENT_ADVISOR_UNASSIGNED",
            old_adv,
            None,
            effective_reason,
            "ROLLBACK",
        )
        _notify(
            db,
            ce["student_id"],
            "ENROLLMENT_ADVISOR_UNASSIGNED",
            f"Khoa đã hoàn tác phân công Giảng viên hướng dẫn ({old_name}) để phân công lại. Lý do: {effective_reason}",
            {
                "enrollment_id": str(eid),
                "offering_id": str(offering["id"]),
                "previous_advisor_id": old_adv_key,
                "reason": effective_reason,
                "source": "ROLLBACK",
            },
        )
        removed_by_advisor.setdefault(old_adv_key, []).append(
            {"student_code": ce["student_code"], "student_name": ce["student_name"]}
        )
        reverted_ids.append(str(eid))

    if not reverted_ids:
        db.rollback()
        raise DomainError(
            409,
            "ALL_STUDENTS_LOCKED",
            "Không thể hoàn tác vì tất cả sinh viên đã có đề tài ĐATN chính thức, đề xuất đang chờ duyệt hoặc bảng điểm đã khóa",
            details={"skipped": skipped},
        )

    for adv_key, students in removed_by_advisor.items():
        preview_names = ", ".join(
            f"{s['student_name']} ({s['student_code']})" for s in students[:3]
        )
        if len(students) > 3:
            preview_names += f" và {len(students) - 3} SV khác"
        _notify(
            db,
            UUID(adv_key),
            "ADVISOR_UNASSIGNED",
            f"Khoa đã hoàn tác phân công hướng dẫn {len(students)} sinh viên ({offering['name']}): {preview_names}. Lý do: {effective_reason}",
            {
                "offering_id": str(offering["id"]),
                "reverted_count": len(students),
                "reason": effective_reason,
                "source": "ROLLBACK",
            },
        )

    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id, entity, entity_id, action, after_json)
               VALUES (:actor, 'course_offerings', :oid, 'ROLLBACK_ADVISOR_ASSIGNMENTS', CAST(:after AS jsonb))"""
        ),
        {
            "actor": principal.user_id,
            "oid": offering["id"],
            "after": json.dumps(
                {
                    "reverted_count": len(reverted_ids),
                    "skipped_count": len(skipped),
                    "reason": effective_reason,
                }
            ),
        },
    )
    db.commit()
    return {
        "offering_id": str(offering["id"]),
        "offering_name": offering["name"],
        "reverted_count": len(reverted_ids),
        "skipped_count": len(skipped),
        "reverted_enrollment_ids": reverted_ids,
        "skipped": skipped,
    }


def export_enrollment_staff_template(
    db: Session, principal: Principal, offering_id: UUID | None = None
) -> bytes:
    enrollments = list_faculty_enrollments(db, principal, offering_id)
    offering_faculty_id = None
    if offering_id:
        if principal.has_role("FACULTY") and not principal.has_role("ADMIN"):
            offering_faculty_id = db.scalar(
                text(
                    "SELECT o.faculty_id FROM course_offerings o WHERE o.id = :oid AND "
                    + faculty_scope("o")
                ),
                {"oid": offering_id, "actor": principal.user_id},
            )
            if not offering_faculty_id:
                raise DomainError(404, "OFFERING_NOT_FOUND", "Không tìm thấy đợt học phần trong phạm vi Khoa")
        else:
            offering_faculty_id = db.scalar(
                text("SELECT faculty_id FROM course_offerings WHERE id = :oid"),
                {"oid": offering_id},
            )

    staff_conds = [
        "u.status = 'ACTIVE'",
        """EXISTS (
             SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
             WHERE ur.user_id = sp.user_id AND r.code = 'ADVISOR'
               AND (ur.valid_from IS NULL OR ur.valid_from <= now())
               AND (ur.valid_to IS NULL OR ur.valid_to > now())
               AND (ur.faculty_id IS NULL OR ur.faculty_id = sp.faculty_id)
               AND (
                   CASE
                       WHEN CAST(:oid AS uuid) IS NOT NULL THEN (ur.offering_id IS NULL OR ur.offering_id = :oid)
                       ELSE (
                           ur.offering_id IS NULL OR EXISTS (
                               SELECT 1 FROM course_offerings o_r
                               WHERE o_r.id = ur.offering_id
                                 AND o_r.faculty_id = sp.faculty_id
                                 AND o_r.status IN ('OPEN', 'ACTIVE')
                           )
                       )
                   END
               )
           )""",
    ]
    staff_params: dict = {"oid": offering_id}
    if offering_faculty_id:
        staff_conds.append("sp.faculty_id = :fid")
        staff_params["fid"] = offering_faculty_id
    elif principal.has_role("FACULTY") and not principal.has_role("ADMIN"):
        staff_params["actor"] = principal.user_id
        staff_conds.append(
            """EXISTS (
                SELECT 1 FROM user_roles ur_f JOIN roles r_f ON r_f.id = ur_f.role_id
                LEFT JOIN course_offerings o_f ON o_f.id = ur_f.offering_id
                WHERE ur_f.user_id = :actor AND r_f.code = 'FACULTY'
                  AND (ur_f.valid_from IS NULL OR ur_f.valid_from <= now())
                  AND (ur_f.valid_to IS NULL OR ur_f.valid_to > now())
                  AND (ur_f.faculty_id IS NULL OR ur_f.faculty_id = sp.faculty_id)
                  AND (ur_f.offering_id IS NULL OR o_f.faculty_id = sp.faculty_id)
            )"""
        )

    staff_rows = (
        db.execute(
            text(
                f"""SELECT sp.user_id, sp.staff_code, sp.full_name, sp.title, sp.expertise, sp.max_supervisions,
                          (SELECT count(*) FROM course_enrollments ce
                           JOIN course_offerings o2 ON o2.id = ce.offering_id
                           WHERE ce.assigned_advisor_id = sp.user_id
                             AND ce.status = 'ACTIVE'
                             AND o2.status IN ('OPEN', 'ACTIVE'))::int AS current_supervisions
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id
                   WHERE {' AND '.join(staff_conds)}
                   ORDER BY sp.staff_code"""
            ),
            staff_params,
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
            "gpa",
            "gpa_tier",
            "advisor_staff_code",
            "advisor_name",
            "reason",
        ]
    )
    for row in enrollments:
        adv_id = str(row["assigned_advisor_id"]) if row.get("assigned_advisor_id") else ""
        ws.append(
            [
                row.get("student_code") or "",
                row.get("student_name") or "",
                row.get("class_code") or "",
                row.get("offering_name") or "",
                row.get("gpa") if row.get("gpa") is not None else "",
                row.get("gpa_tier_label") or "",
                code_by_uid.get(adv_id, ""),
                row.get("advisor_name") or "",
                "",
            ]
        )

    ws_staff = wb.create_sheet("DanhSachGiangVien")
    ws_staff.append(
        [
            "staff_code",
            "full_name",
            "title",
            "role",
            "current_supervisions",
            "max_supervisions",
            "expertise",
        ]
    )
    for s in staff_rows:
        ws_staff.append(
            [
                s["staff_code"],
                s["full_name"] or "",
                s["title"] or "",
                "ADVISOR",
                s["current_supervisions"],
                resolve_staff_max_supervisions(s["max_supervisions"]),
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
                """SELECT sp.user_id, sp.faculty_id, sp.staff_code, sp.full_name, sp.max_supervisions, u.status AS user_status
                   FROM staff_profiles sp
                   JOIN users u ON u.id = sp.user_id"""
            )
        )
        .mappings()
        .all()
    )
    staff_by_code = {(s["staff_code"] or "").strip().lower(): s for s in staff_rows}

    advisor_role_scopes: dict[str, list[dict]] = {}
    role_rows = db.execute(
        text(
            """SELECT ur.user_id, ur.faculty_id, ur.offering_id
               FROM user_roles ur
               JOIN roles r ON r.id = ur.role_id
               WHERE r.code = 'ADVISOR'
                 AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                 AND (ur.valid_to IS NULL OR ur.valid_to > now())"""
        )
    ).mappings()
    for rr in role_rows:
        advisor_role_scopes.setdefault(str(rr["user_id"]), []).append(dict(rr))

    advisor_enrollments: dict[str, set[str]] = {}
    load_rows = db.execute(
        text(
            """SELECT ce.id, ce.assigned_advisor_id
               FROM course_enrollments ce
               JOIN course_offerings o2 ON o2.id = ce.offering_id
               WHERE ce.status = 'ACTIVE'
                 AND ce.assigned_advisor_id IS NOT NULL
                 AND o2.status IN ('OPEN', 'ACTIVE')"""
        )
    ).mappings()
    for lr in load_rows:
        advisor_enrollments.setdefault(str(lr["assigned_advisor_id"]), set()).add(str(lr["id"]))

    errors: list[dict] = []
    planned: list[tuple[UUID, UUID, str | None]] = []
    seen_eids: set[str] = set()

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
        off_name = _get(raw_row, "offering_name")
        raw_reason = _get(raw_row, "reason")

        if not scode:
            errors.append({"row": line_no, "student_code": "", "message": "Thiếu student_code"})
            continue
        if not adv_code:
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
        if eid_str in seen_eids:
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": "Sinh viên bị lặp lại nhiều dòng trong file Excel",
                }
            )
            continue
        seen_eids.add(eid_str)

        adv = staff_by_code.get(adv_code.lower())
        old_adv_key = str(ce_row["assigned_advisor_id"]) if ce_row.get("assigned_advisor_id") else None
        if adv and old_adv_key and str(adv["user_id"]) == old_adv_key:
            continue

        if not adv or adv["user_status"] != "ACTIVE":
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": f"Mã GVHD '{adv_code}' không tồn tại hoặc chưa kích hoạt",
                }
            )
            continue
        has_scoped_role = any(
            (rr["faculty_id"] is None or str(rr["faculty_id"]) == str(ce_row["faculty_id"]))
            and (rr["offering_id"] is None or str(rr["offering_id"]) == str(ce_row["offering_id"]))
            for rr in advisor_role_scopes.get(str(adv["user_id"]), [])
        )
        if not has_scoped_role:
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": f"Cán bộ '{adv_code}' không có vai trò GVHD còn hiệu lực trong phạm vi Khoa/đợt này",
                }
            )
            continue
        if str(adv["faculty_id"]) != str(ce_row["faculty_id"]):
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": f"GVHD '{adv_code}' không thuộc cùng Khoa với đợt học phần",
                }
            )
            continue
        target_adv_id: UUID = adv["user_id"]

        adv_key = str(target_adv_id)
        if old_adv_key and old_adv_key != adv_key:
            try:
                _assert_advisor_change_allowed(db, UUID(eid_str), is_unassign=False)
            except DomainError as exc:
                errors.append(
                    {
                        "row": line_no,
                        "student_code": scode,
                        "message": exc.message,
                    }
                )
                continue
        if old_adv_key and old_adv_key != adv_key and len(raw_reason.strip()) < MIN_CHANGE_REASON_LEN:
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": f"Đổi GVHD bắt buộc nhập cột reason (tối thiểu {MIN_CHANGE_REASON_LEN} ký tự)",
                }
            )
            continue
        if old_adv_key and old_adv_key != adv_key and old_adv_key in advisor_enrollments:
            advisor_enrollments[old_adv_key].discard(eid_str)
        current_set = advisor_enrollments.setdefault(adv_key, set())
        staff_max = resolve_staff_max_supervisions(adv["max_supervisions"])
        if eid_str not in current_set and len(current_set) >= staff_max:
            errors.append(
                {
                    "row": line_no,
                    "student_code": scode,
                    "message": f"GVHD '{adv_code}' vượt quá hạn mức {staff_max} sinh viên",
                }
            )
            continue
        current_set.add(eid_str)

        planned.append((UUID(eid_str), target_adv_id, raw_reason or None))

    if errors:
        raise DomainError(
            422,
            "IMPORT_VALIDATION_FAILED",
            f"Tệp Excel có {len(errors)} dòng không hợp lệ; chưa lưu thay đổi nào.",
            details={"errors": errors[:50]},
        )

    if not planned:
        raise DomainError(422, "EMPTY_IMPORT", "Không có thay đổi phân công GVHD nào cần cập nhật")

    target_advisor_uuids = sorted({adv_id for _, adv_id, _ in planned})
    if target_advisor_uuids:
        db.execute(
            text("SELECT user_id FROM staff_profiles WHERE user_id = ANY(:aids) ORDER BY user_id FOR NO KEY UPDATE"),
            {"aids": target_advisor_uuids},
        ).all()

    updated = []
    for eid, adv_id, row_reason in planned:
        updated.append(
            _assign_single_enrollment_staff(db, principal, eid, adv_id, False, row_reason, source="EXCEL")
        )
    db.commit()
    return {"updated_count": len(updated), "items": updated}


def list_advisor_assignment_history(
    db: Session,
    principal: Principal,
    offering_id: UUID | None = None,
    enrollment_id: UUID | None = None,
    action: str | None = None,
    source: str | None = None,
    advisor_id: UUID | None = None,
    limit: int = 100,
) -> list[dict]:
    if not (principal.has_role("FACULTY") or principal.has_role("ADMIN")):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa hoặc Quản trị viên mới được xem lịch sử phân công GVHD")

    scope_cond = "TRUE" if principal.has_role("ADMIN") else faculty_scope("o")
    conds = [
        "a.entity = 'course_enrollments'",
        "a.action IN ('ENROLLMENT_ADVISOR_ASSIGNED', 'ENROLLMENT_ADVISOR_REASSIGNED', 'ENROLLMENT_ADVISOR_UNASSIGNED', 'ENROLLMENT_STAFF_ASSIGNED')",
        scope_cond,
    ]
    params: dict = {"actor": principal.user_id, "limit": limit}

    if offering_id is not None:
        conds.append("ce.offering_id = :oid")
        params["oid"] = offering_id
    if enrollment_id is not None:
        conds.append("a.entity_id = :eid")
        params["eid"] = enrollment_id
    if action == "ENROLLMENT_ADVISOR_ASSIGNED":
        conds.append(
            "(a.action = 'ENROLLMENT_ADVISOR_ASSIGNED' OR (a.action = 'ENROLLMENT_STAFF_ASSIGNED' AND NULLIF(a.before_json->>'assigned_advisor_id', '') IS NULL))"
        )
    elif action == "ENROLLMENT_ADVISOR_REASSIGNED":
        conds.append(
            "(a.action = 'ENROLLMENT_ADVISOR_REASSIGNED' OR (a.action = 'ENROLLMENT_STAFF_ASSIGNED' AND NULLIF(a.before_json->>'assigned_advisor_id', '') IS NOT NULL))"
        )
    elif action == "ENROLLMENT_ADVISOR_UNASSIGNED":
        conds.append("a.action = 'ENROLLMENT_ADVISOR_UNASSIGNED'")
    if source is not None:
        if source == "MANUAL":
            conds.append(
                "(a.after_json->>'source' = 'MANUAL' OR NULLIF(a.after_json->>'source', '') IS NULL)"
            )
        else:
            conds.append("a.after_json->>'source' = :source")
            params["source"] = source
    if advisor_id is not None:
        conds.append(
            "(a.before_json->>'assigned_advisor_id' = :adv_id_str OR a.after_json->>'assigned_advisor_id' = :adv_id_str)"
        )
        params["adv_id_str"] = str(advisor_id)

    rows = (
        db.execute(
            text(
                f"""SELECT a.id, a.created_at, a.action, a.entity_id AS enrollment_id,
                           a.actor_id, a.before_json, a.after_json,
                           ce.offering_id, o.name AS offering_name,
                           ce.student_id, sp.student_code, sp.full_name AS student_name,
                           COALESCE(st_actor.full_name, u_actor.username::text) AS actor_name
                    FROM audit_logs a
                    JOIN course_enrollments ce ON ce.id = a.entity_id
                    JOIN course_offerings o ON o.id = ce.offering_id
                    JOIN student_profiles sp ON sp.user_id = ce.student_id
                    LEFT JOIN users u_actor ON u_actor.id = a.actor_id
                    LEFT JOIN staff_profiles st_actor ON st_actor.user_id = a.actor_id
                    WHERE {' AND '.join(conds)}
                    ORDER BY a.created_at DESC, a.id DESC
                    LIMIT :limit"""
            ),
            params,
        )
        .mappings()
        .all()
    )

    missing_adv_ids: set[UUID] = set()
    parsed: list[dict] = []
    for r in rows:
        before_j = r["before_json"] if isinstance(r["before_json"], dict) else {}
        after_j = r["after_json"] if isinstance(r["after_json"], dict) else {}
        from_id = before_j.get("assigned_advisor_id")
        to_id = after_j.get("assigned_advisor_id")
        if from_id and not before_j.get("advisor_name"):
            try:
                missing_adv_ids.add(UUID(str(from_id)))
            except ValueError:
                pass
        if to_id and not after_j.get("advisor_name"):
            try:
                missing_adv_ids.add(UUID(str(to_id)))
            except ValueError:
                pass
        parsed.append({"row": r, "before": before_j, "after": after_j, "from_id": from_id, "to_id": to_id})

    adv_lookup: dict[str, dict] = {}
    if missing_adv_ids:
        adv_rows = (
            db.execute(
                text(
                    """SELECT sp.user_id, sp.staff_code, COALESCE(sp.full_name, u.username::text) AS full_name
                       FROM staff_profiles sp
                       JOIN users u ON u.id = sp.user_id
                       WHERE sp.user_id = ANY(:ids)"""
                ),
                {"ids": list(missing_adv_ids)},
            )
            .mappings()
            .all()
        )
        adv_lookup = {str(ar["user_id"]): dict(ar) for ar in adv_rows}

    history: list[dict] = []
    for item in parsed:
        r = item["row"]
        before_j = item["before"]
        after_j = item["after"]
        from_id = item["from_id"]
        to_id = item["to_id"]

        raw_action = r["action"]
        if raw_action == "ENROLLMENT_STAFF_ASSIGNED":
            norm_action = "ENROLLMENT_ADVISOR_REASSIGNED" if from_id else "ENROLLMENT_ADVISOR_ASSIGNED"
        else:
            norm_action = raw_action

        from_info = adv_lookup.get(str(from_id), {}) if from_id else {}
        to_info = adv_lookup.get(str(to_id), {}) if to_id else {}

        history.append(
            {
                "id": str(r["id"]),
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "action": norm_action,
                "source": after_j.get("source") or "MANUAL",
                "enrollment_id": str(r["enrollment_id"]),
                "offering_id": str(r["offering_id"]),
                "offering_name": r["offering_name"],
                "student_id": str(r["student_id"]),
                "student_code": r["student_code"],
                "student_name": r["student_name"],
                "actor_id": str(r["actor_id"]) if r["actor_id"] else None,
                "actor_name": r["actor_name"],
                "from_advisor_id": str(from_id) if from_id else None,
                "from_advisor_name": before_j.get("advisor_name") or from_info.get("full_name"),
                "from_advisor_code": before_j.get("advisor_staff_code") or from_info.get("staff_code"),
                "to_advisor_id": str(to_id) if to_id else None,
                "to_advisor_name": after_j.get("advisor_name") or to_info.get("full_name"),
                "to_advisor_code": after_j.get("advisor_staff_code") or to_info.get("staff_code"),
                "reason": after_j.get("reason"),
            }
        )
    return history
