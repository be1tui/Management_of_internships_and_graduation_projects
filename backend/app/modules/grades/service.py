import json
from datetime import timedelta
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.pagination import Page
from app.core.permissions import Principal, lock_actor
from app.core.security import now
from app.modules.academic.offering_scope import ensure_offering_writable, offering_visibility_sql
from app.modules.auth.service import audit
from app.modules.grades.clo_service import compute_enrollment_clo_scores
from app.modules.grades.schemas import (
    GradeAppealCreate,
    GradeAppealResolve,
    GradeChangeApply,
    GradeRecalculateRequest,
)


def score_to_letter_and_gpa4(display_score: Decimal) -> tuple[str, Decimal]:
    if display_score >= Decimal("8.5"):
        return "A", Decimal("4.00")
    if display_score >= Decimal("8.0"):
        return "B+", Decimal("3.50")
    if display_score >= Decimal("7.0"):
        return "B", Decimal("3.00")
    if display_score >= Decimal("6.5"):
        return "C+", Decimal("2.50")
    if display_score >= Decimal("5.5"):
        return "C", Decimal("2.00")
    if display_score >= Decimal("5.0"):
        return "D+", Decimal("1.50")
    if display_score >= Decimal("4.0"):
        return "D", Decimal("1.00")
    return "F", Decimal("0.00")


def _evaluate_passed(grade: dict, policy_snapshot: dict) -> bool:
    digits = int(policy_snapshot.get("digits", 1))
    quantum = Decimal("10") ** (-digits)
    rounding = _round_mode(policy_snapshot.get("round_mode"))
    threshold = Decimal(str(policy_snapshot["min_pass_final"]))
    score = Decimal(str(grade["final_display_score"]))
    if score < threshold:
        return False

    checks = [
        ("tt_score", "min_pass_tt"),
        ("datn_score", "min_pass_datn"),
        ("council_score", "min_pass_council"),
    ]
    for score_key, min_key in checks:
        raw_val = grade.get(score_key)
        min_val = policy_snapshot.get(min_key)
        if raw_val is not None and min_val is not None:
            disp = Decimal(str(raw_val)).quantize(quantum, rounding=rounding)
            if disp < Decimal(str(min_val)):
                return False
    return True


def _published_grade_read(row):
    grade = dict(row)
    snapshot = grade["policy_snapshot"]
    policy_json = snapshot.get("policy_json") if isinstance(snapshot, dict) else None
    if not isinstance(snapshot, dict) or (
        policy_json is not None and not isinstance(policy_json, dict)
    ):
        raise DomainError(
            409, "GRADE_POLICY_SNAPSHOT_INVALID", "Bản chụp chính sách điểm không hợp lệ"
        )

    policy_snapshot = dict(policy_json or {})
    policy_snapshot.update({key: value for key, value in snapshot.items() if key != "policy_json"})
    threshold = policy_snapshot.get("min_pass_final")
    score = grade["final_display_score"]
    try:
        threshold = Decimal(str(threshold))
        score = Decimal(str(score))
    except InvalidOperation as exc:
        raise DomainError(
            409, "GRADE_POLICY_SNAPSHOT_INVALID", "Ngưỡng đạt của bảng điểm không hợp lệ"
        ) from exc
    if not threshold.is_finite() or not score.is_finite():
        raise DomainError(
            409, "GRADE_POLICY_SNAPSHOT_INVALID", "Ngưỡng đạt của bảng điểm không hợp lệ"
        )

    if not grade.get("letter_grade") or grade.get("gpa_4") is None:
        letter, gpa4 = score_to_letter_and_gpa4(score)
        grade["letter_grade"] = letter
        grade["gpa_4"] = float(gpa4)
    grade["policy_snapshot"] = policy_snapshot
    grade["passed"] = _evaluate_passed(grade, policy_snapshot)
    return grade


def my_grades(db: Session, principal: Principal):
    enrollment_id = db.scalar(
        text(
            """SELECT e.id
            FROM course_enrollments e
            JOIN final_grades g ON g.enrollment_id=e.id
            JOIN course_offerings o ON o.id=e.offering_id
            WHERE e.student_id=:student_id
            ORDER BY o.start_at DESC,e.attempt_no DESC,e.enrolled_at DESC,e.id DESC
            LIMIT 1"""
        ),
        {"student_id": principal.user_id},
    )
    if enrollment_id is None:
        return {"current": None, "history": [], "appeals": []}

    rows = db.execute(
        text(
            """SELECT g.*,e.student_id,e.offering_id,sp.student_code,
                sp.full_name AS student_name,c.code AS class_code
            FROM final_grades g
            JOIN course_enrollments e ON e.id=g.enrollment_id
            JOIN student_profiles sp ON sp.user_id=e.student_id
            JOIN student_classes c ON c.id=sp.class_id
            WHERE e.id=:enrollment_id AND e.student_id=:student_id
                AND g.grade_status='PUBLISHED'
            ORDER BY g.is_current DESC,g.version DESC"""
        ),
        {"enrollment_id": enrollment_id, "student_id": principal.user_id},
    ).mappings()
    published = [_published_grade_read(row) for row in rows]
    current = next((grade for grade in published if grade["is_current"]), None)
    history = [grade for grade in published if not grade["is_current"]]

    appeals = [
        dict(row)
        for row in db.execute(
            text(
                """SELECT a.*,sp.student_code,sp.full_name AS student_name
                FROM grade_appeals a
                JOIN course_enrollments e ON e.id=a.enrollment_id
                JOIN student_profiles sp ON sp.user_id=e.student_id
                WHERE a.enrollment_id=:enrollment_id AND e.student_id=:student_id
                ORDER BY a.requested_at DESC,a.id DESC"""
            ),
            {"enrollment_id": enrollment_id, "student_id": principal.user_id},
        ).mappings()
    ]
    return {"current": current, "history": history, "appeals": appeals}


def submit_appeal(db: Session, principal: Principal, grade_id: UUID, payload: GradeAppealCreate):
    lock_actor(db, principal)
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Cần quyền sinh viên")

    owned_grade = (
        db.execute(
            text(
                """SELECT g.enrollment_id
                FROM final_grades g
                JOIN course_enrollments e ON e.id=g.enrollment_id
                WHERE g.id=:grade_id AND e.student_id=:student_id"""
            ),
            {"grade_id": grade_id, "student_id": principal.user_id},
        )
        .mappings()
        .first()
    )
    if owned_grade is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy bảng điểm của sinh viên")

    enrollment_id = owned_grade["enrollment_id"]
    enrollment = db.execute(
        text(
            """SELECT id FROM course_enrollments
            WHERE id=:id AND student_id=:student_id FOR UPDATE"""
        ),
        {"id": enrollment_id, "student_id": principal.user_id},
    ).first()
    if enrollment is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy bảng điểm của sinh viên")

    grade = (
        db.execute(
            text(
                """SELECT * FROM final_grades
                WHERE id=:grade_id AND enrollment_id=:enrollment_id FOR UPDATE"""
            ),
            {"grade_id": grade_id, "enrollment_id": enrollment_id},
        )
        .mappings()
        .first()
    )
    if grade is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy bảng điểm của sinh viên")
    if not grade["is_current"]:
        raise DomainError(409, "GRADE_NOT_CURRENT", "Chỉ được phúc khảo phiên bản điểm hiện tại")
    if grade["grade_status"] != "PUBLISHED":
        raise DomainError(409, "GRADE_NOT_PUBLISHED", "Chỉ được phúc khảo bảng điểm đã công bố")

    policy_snapshot = grade["policy_snapshot"]
    policy_json = policy_snapshot.get("policy_json") if isinstance(policy_snapshot, dict) else None
    appeal_window_days = (
        policy_json.get("appeal_window_days") if isinstance(policy_json, dict) else None
    )
    if (
        not isinstance(appeal_window_days, int)
        or isinstance(appeal_window_days, bool)
        or appeal_window_days < 1
        or grade["published_at"] is None
    ):
        raise DomainError(
            409,
            "APPEAL_WINDOW_NOT_CONFIGURED",
            "Bảng điểm chưa lưu cấu hình thời hạn phúc khảo hợp lệ",
        )
    if now() > grade["published_at"] + timedelta(days=appeal_window_days):
        raise DomainError(409, "APPEAL_DEADLINE_PASSED", "Đã hết thời hạn phúc khảo")

    if db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM grade_appeals
                WHERE enrollment_id=:enrollment_id AND grade_type=:grade_type
                    AND status IN ('SUBMITTED','IN_REVIEW')
            )"""
        ),
        {"enrollment_id": enrollment_id, "grade_type": payload.grade_type},
    ):
        raise DomainError(409, "GRADE_APPEAL_PENDING", "Đã có yêu cầu phúc khảo đang được xử lý")
    if db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM approval_events ev
                JOIN grade_appeals a ON a.id=ev.entity_id
                WHERE ev.entity_type='grade_appeals' AND ev.entity_version_id=:grade_id
                    AND ev.action='SUBMITTED' AND a.grade_type=:grade_type
            )"""
        ),
        {"grade_id": grade_id, "grade_type": payload.grade_type},
    ):
        raise DomainError(409, "GRADE_APPEAL_EXISTS", "Bảng điểm này đã được phúc khảo")

    appeal = dict(
        db.execute(
            text(
                """INSERT INTO grade_appeals(enrollment_id,grade_type,reason)
                VALUES(:enrollment_id,:grade_type,:reason) RETURNING *"""
            ),
            {
                "enrollment_id": enrollment_id,
                "grade_type": payload.grade_type,
                "reason": payload.reason,
            },
        )
        .mappings()
        .one()
    )
    after = {
        "appeal_id": str(appeal["id"]),
        "grade_id": str(grade_id),
        "enrollment_id": str(enrollment_id),
        "grade_type": payload.grade_type,
        "status": appeal["status"],
        "requested_at": appeal["requested_at"].isoformat(),
    }
    audit(db, principal.user_id, "GRADE_APPEAL_SUBMITTED", appeal["id"], entity="grade_appeals")
    db.execute(
        text(
            """INSERT INTO approval_events
            (entity_type,entity_id,entity_version_id,action,actor_id,reason,after_json)
            VALUES('grade_appeals',:appeal_id,:grade_id,'SUBMITTED',:actor,:reason,CAST(:after AS jsonb))"""
        ),
        {
            "appeal_id": appeal["id"],
            "grade_id": grade_id,
            "actor": principal.user_id,
            "reason": payload.reason,
            "after": json.dumps(after),
        },
    )
    db.commit()
    return {**appeal, "grade_id": grade_id}


def _require_grade_manager(principal: Principal) -> None:
    if not (principal.has_role("TRAINING") or principal.has_role("FACULTY")):
        raise DomainError(403, "FORBIDDEN", "Cần quyền Đào tạo hoặc Khoa")


def _can_manage_grade(principal: Principal, faculty_id, offering_id) -> bool:
    return principal.permits("TRAINING", faculty_id=faculty_id, offering_id=offering_id) or (
        principal.permits("FACULTY", faculty_id=faculty_id, offering_id=offering_id)
    )


def _grade_read(row):
    grade = dict(row)
    if grade.get("final_display_score") is not None:
        return _published_grade_read(grade)
    snapshot = grade.get("policy_snapshot")
    if isinstance(snapshot, dict):
        policy_json = snapshot.get("policy_json")
        flat = dict(policy_json or {}) if isinstance(policy_json, dict) else {}
        flat.update({k: v for k, v in snapshot.items() if k != "policy_json"})
        grade["policy_snapshot"] = flat
    grade["passed"] = False
    return grade


def _round_mode(name: str | None):
    if name == "ROUND_HALF_EVEN":
        return ROUND_HALF_EVEN
    return ROUND_HALF_UP


def list_grades(
    db: Session,
    principal: Principal,
    page: Page,
    offering_id: UUID | None = None,
    grade_status: str | None = None,
    is_current: bool | None = None,
    include_archived: bool = False,
):
    _require_grade_manager(principal)
    conditions = [
        """EXISTS (
            SELECT 1 FROM user_roles ur
            JOIN roles r ON r.id=ur.role_id
            WHERE ur.user_id=:actor_id
              AND (ur.valid_from IS NULL OR ur.valid_from <= now())
              AND (ur.valid_to IS NULL OR ur.valid_to >= now())
              AND r.code IN ('TRAINING','FACULTY')
              AND (ur.faculty_id IS NULL OR ur.faculty_id=o.faculty_id)
              AND (ur.offering_id IS NULL OR ur.offering_id=o.id)
        )"""
    ]
    params: dict = {"actor_id": principal.user_id}
    conditions.append(
        offering_visibility_sql("o", offering_id=offering_id, include_archived=include_archived)
    )
    if offering_id is not None:
        params["offering_id"] = offering_id
    if grade_status is not None:
        conditions.append("g.grade_status=:grade_status")
        params["grade_status"] = grade_status
    if is_current is not None:
        conditions.append("g.is_current=:is_current")
        params["is_current"] = is_current

    where_sql = " AND ".join(conditions)
    total = db.scalar(
        text(
            f"""SELECT count(*)
            FROM final_grades g
            JOIN course_enrollments e ON e.id=g.enrollment_id
            JOIN course_offerings o ON o.id=e.offering_id
            WHERE {where_sql}"""
        ),
        params,
    )
    rows = (
        db.execute(
            text(
                f"""SELECT g.*, e.offering_id, e.student_id,
                    COALESCE(sp.full_name, u.username) AS student_name, sp.student_code,
                    o.name AS offering_name
                FROM final_grades g
                JOIN course_enrollments e ON e.id=g.enrollment_id
                JOIN course_offerings o ON o.id=e.offering_id
                JOIN users u ON u.id=e.student_id
                LEFT JOIN student_profiles sp ON sp.user_id=e.student_id
                WHERE {where_sql}
                ORDER BY g.created_at DESC, g.version DESC
                LIMIT :limit OFFSET :offset"""
            ),
            {**params, "limit": page.page_size, "offset": page.offset},
        )
        .mappings()
        .all()
    )
    return [_grade_read(row) for row in rows], int(total or 0)


def _compute_enrollment_scores(
    db: Session,
    enrollment_id: UUID,
    policy: dict,
    reviewer_required: bool = True,
):
    policy_json = dict(policy["policy_json"] or {})
    required_members = max(1, int(policy_json.get("required_panel_members", 3) or 3))

    tt_raw = db.scalar(
        text(
            """SELECT ig.score
            FROM internship_grades ig
            JOIN internship_placements ip ON ip.id=ig.placement_id
            WHERE ip.enrollment_id=:eid AND ig.status='APPROVED'
            ORDER BY ig.approved_at DESC NULLS LAST, ig.created_at DESC
            LIMIT 1"""
        ),
        {"eid": enrollment_id},
    )
    advisor_raw = db.scalar(
        text(
            """SELECT ae.score
            FROM advisor_evaluations ae
            JOIN thesis_assignments ta ON ta.id=ae.assignment_id
            WHERE ta.enrollment_id=:eid AND ta.status <> 'CANCELLED'
              AND ae.status IN ('SUBMITTED','APPROVED','CONFIRMED')
            ORDER BY ae.submitted_at DESC NULLS LAST, ae.created_at DESC
            LIMIT 1"""
        ),
        {"eid": enrollment_id},
    )
    reviewer_raw = db.scalar(
        text(
            """SELECT re.score
            FROM reviewer_evaluations re
            JOIN reviewer_assignments ra ON ra.id=re.reviewer_assignment_id
            JOIN thesis_assignments ta ON ta.id=ra.assignment_id
            WHERE ta.enrollment_id=:eid AND ta.status <> 'CANCELLED'
              AND ra.status='COMPLETED' AND re.score IS NOT NULL
            ORDER BY re.submitted_at DESC NULLS LAST, re.created_at DESC
            LIMIT 1"""
        ),
        {"eid": enrollment_id},
    )
    council_raw = db.scalar(
        text(
            """SELECT AVG(cs.final_score)
            FROM council_scores cs
            WHERE cs.status='CONFIRMED'
              AND cs.schedule_id = (
                  SELECT ds.id
                  FROM defense_schedules ds
                  JOIN thesis_assignments ta ON ta.id=ds.assignment_id
                  WHERE ta.enrollment_id=:eid AND ta.status <> 'CANCELLED'
                    AND ds.status='COMPLETED'
                    AND (
                        SELECT count(*) FROM council_scores cs2
                        WHERE cs2.schedule_id=ds.id AND cs2.status='CONFIRMED'
                    ) >= :req_members
                  ORDER BY ds.attempt_no DESC, ds.created_at DESC
                  LIMIT 1
              )"""
        ),
        {"eid": enrollment_id, "req_members": required_members},
    )

    tt_score = Decimal(str(tt_raw)).quantize(Decimal("0.0001")) if tt_raw is not None else None
    advisor_score = (
        Decimal(str(advisor_raw)).quantize(Decimal("0.0001")) if advisor_raw is not None else None
    )
    reviewer_score = (
        Decimal(str(reviewer_raw)).quantize(Decimal("0.0001"))
        if reviewer_raw is not None
        else None
    )
    council_score = (
        Decimal(str(council_raw)).quantize(Decimal("0.0001")) if council_raw is not None else None
    )
    formula_mode = policy_json.get("formula_mode") or (
        "FOUR_COMPONENT" if policy.get("weight_advisor") is not None else "LEGACY_TWO_STAGE"
    )
    digits = int(policy_json.get("digits", 1))
    quantum = Decimal("10") ** (-digits)
    rounding = _round_mode(policy_json.get("round_mode"))

    a1_score = None
    a2_score = None
    letter_grade = None
    gpa_4 = None

    if formula_mode == "FOUR_COMPONENT":
        w_tt = Decimal(str(policy.get("weight_tt", "0.3000")))
        w_adv = Decimal(
            str(
                policy.get("weight_advisor")
                if policy.get("weight_advisor") is not None
                else "0.2000"
            )
        )
        w_rev = Decimal(
            str(
                policy.get("weight_reviewer")
                if policy.get("weight_reviewer") is not None
                else "0.1000"
            )
        )
        w_cou = Decimal(
            str(
                policy.get("weight_council")
                if policy.get("weight_council") is not None
                else "0.4000"
            )
        )

        needs_reviewer = bool(reviewer_required) and w_rev > Decimal("0")
        w_tt_eff, w_adv_eff, w_rev_eff, w_cou_eff = w_tt, w_adv, w_rev, w_cou
        if not reviewer_required and w_rev > Decimal("0") and reviewer_score is None:
            denom = w_tt + w_adv + w_cou
            if denom > Decimal("0"):
                w_tt_eff = (w_tt / denom).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                w_adv_eff = (w_adv / denom).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                w_cou_eff = (Decimal("1") - w_tt_eff - w_adv_eff).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                )
                w_rev_eff = Decimal("0.0000")

        if tt_score is not None and advisor_score is not None and (w_tt_eff + w_adv_eff) > 0:
            a1_score = (
                (tt_score * w_tt_eff + advisor_score * w_adv_eff) / (w_tt_eff + w_adv_eff)
            ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

        if council_score is not None and (not needs_reviewer or reviewer_score is not None):
            w_a2 = w_rev_eff + w_cou_eff
            if w_a2 > 0:
                rev_part = (
                    reviewer_score * w_rev_eff
                    if (w_rev_eff > 0 and reviewer_score is not None)
                    else Decimal("0")
                )
                a2_score = ((rev_part + council_score * w_cou_eff) / w_a2).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                )

        if (
            advisor_score is not None
            and council_score is not None
            and (not needs_reviewer or reviewer_score is not None)
        ):
            w_datn_eff = w_adv_eff + w_rev_eff + w_cou_eff
            if w_datn_eff > 0:
                rev_part = (
                    reviewer_score * w_rev_eff
                    if (w_rev_eff > 0 and reviewer_score is not None)
                    else Decimal("0")
                )
                datn_score = (
                    (advisor_score * w_adv_eff + rev_part + council_score * w_cou_eff) / w_datn_eff
                ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            else:
                datn_score = council_score
        else:
            datn_score = None

        if (
            tt_score is not None
            and advisor_score is not None
            and council_score is not None
            and (not needs_reviewer or reviewer_score is not None)
        ):
            rev_part = (
                reviewer_score * w_rev_eff
                if (w_rev_eff > 0 and reviewer_score is not None)
                else Decimal("0")
            )
            final_score = (
                tt_score * w_tt_eff
                + advisor_score * w_adv_eff
                + rev_part
                + council_score * w_cou_eff
            ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            final_display_score = final_score.quantize(quantum, rounding=rounding)
            letter_grade, gpa_4 = score_to_letter_and_gpa4(final_display_score)
            grade_status = "CALCULATED"
            calculated_at = now()
        else:
            final_score = None
            final_display_score = None
            grade_status = "INCOMPLETE"
            calculated_at = None
    else:
        if advisor_score is not None and council_score is not None:
            datn_score = (
                advisor_score * Decimal(str(policy["advisor_weight"]))
                + council_score * Decimal(str(policy["council_weight"]))
            ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        else:
            datn_score = None

        if tt_score is not None and datn_score is not None:
            final_score = (
                tt_score * Decimal(str(policy["weight_tt"]))
                + datn_score * Decimal(str(policy["weight_datn"]))
            ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            final_display_score = final_score.quantize(quantum, rounding=rounding)
            letter_grade, gpa_4 = score_to_letter_and_gpa4(final_display_score)
            grade_status = "CALCULATED"
            calculated_at = now()
        else:
            final_score = None
            final_display_score = None
            grade_status = "INCOMPLETE"
            calculated_at = None

    return {
        "tt_score": tt_score,
        "advisor_score": advisor_score,
        "reviewer_score": reviewer_score,
        "council_score": council_score,
        "a1_score": a1_score,
        "a2_score": a2_score,
        "datn_score": datn_score,
        "final_score": final_score,
        "final_display_score": final_display_score,
        "letter_grade": letter_grade,
        "gpa_4": gpa_4,
        "grade_status": grade_status,
        "calculated_at": calculated_at,
    }


def recalculate_grades(
    db: Session,
    principal: Principal,
    payload: GradeRecalculateRequest | None = None,
):
    _require_grade_manager(principal)
    lock_actor(db, principal)
    req = payload or GradeRecalculateRequest()

    conditions = ["e.status NOT IN ('WITHDRAWN','SUSPENDED')"]
    params: dict = {}
    if req.offering_id is not None:
        ensure_offering_writable(db, req.offering_id)
        conditions.append("e.offering_id=:offering_id")
        params["offering_id"] = req.offering_id
    if req.enrollment_id is not None:
        enr_oid = db.scalar(
            text("SELECT offering_id FROM course_enrollments WHERE id=:eid"),
            {"eid": req.enrollment_id},
        )
        ensure_offering_writable(db, enr_oid)
        conditions.append("e.id=:enrollment_id")
        params["enrollment_id"] = req.enrollment_id
    if req.offering_id is None and req.enrollment_id is None:
        conditions.append("o.status NOT IN ('CLOSED', 'ARCHIVED')")

    enrollments = (
        db.execute(
            text(
                f"""SELECT e.id, e.offering_id, e.student_id, o.faculty_id, o.reviewer_required
                FROM course_enrollments e
                JOIN course_offerings o ON o.id=e.offering_id
                WHERE {" AND ".join(conditions)}
                ORDER BY e.enrolled_at ASC, e.id ASC"""
            ),
            params,
        )
        .mappings()
        .all()
    )

    if (req.offering_id is not None or req.enrollment_id is not None) and not enrollments:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy đăng ký học phần phù hợp")

    permitted = [
        e for e in enrollments if _can_manage_grade(principal, e["faculty_id"], e["offering_id"])
    ]
    if enrollments and not permitted:
        raise DomainError(403, "FORBIDDEN", "Không có quyền tính điểm cho học phần này")

    policies_cache: dict[UUID, dict] = {}
    results = []
    for enrollment in permitted:
        offering_id = enrollment["offering_id"]
        if offering_id not in policies_cache:
            policy = (
                db.execute(
                    text(
                        """SELECT * FROM grading_policies
                        WHERE offering_id=:oid AND status IN ('ACTIVE','FROZEN')
                        ORDER BY CASE status WHEN 'ACTIVE' THEN 0 ELSE 1 END, version DESC
                        LIMIT 1"""
                    ),
                    {"oid": offering_id},
                )
                .mappings()
                .first()
            )
            if policy is None:
                raise DomainError(
                    409, "POLICY_NOT_FOUND", "Học phần chưa có chính sách điểm hiệu lực"
                )
            policies_cache[offering_id] = dict(policy)

        policy = policies_cache[offering_id]
        policy_json = dict(policy["policy_json"] or {})
        formula_mode = policy_json.get("formula_mode") or (
            "FOUR_COMPONENT" if policy.get("weight_advisor") is not None else "LEGACY_TWO_STAGE"
        )
        snapshot = {
            "id": str(policy["id"]),
            "version": policy["version"],
            "credits_tt": policy["credits_tt"],
            "credits_datn": policy["credits_datn"],
            "weight_tt": float(policy["weight_tt"]),
            "weight_datn": float(policy["weight_datn"]),
            "advisor_weight": float(policy["advisor_weight"]),
            "council_weight": float(policy["council_weight"]),
            "weight_advisor": float(policy["weight_advisor"])
            if policy.get("weight_advisor") is not None
            else None,
            "weight_reviewer": float(policy["weight_reviewer"])
            if policy.get("weight_reviewer") is not None
            else None,
            "weight_council": float(policy["weight_council"])
            if policy.get("weight_council") is not None
            else None,
            "formula_mode": formula_mode,
            "policy_json": policy_json,
        }

        existing = (
            db.execute(
                text(
                    """SELECT * FROM final_grades
                    WHERE enrollment_id=:eid AND is_current=TRUE
                    FOR UPDATE"""
                ),
                {"eid": enrollment["id"]},
            )
            .mappings()
            .first()
        )
        if existing is not None and existing["grade_status"] in ("LOCKED", "PUBLISHED"):
            results.append(_grade_read(existing))
            continue

        scores = _compute_enrollment_scores(
            db,
            enrollment["id"],
            policy,
            reviewer_required=bool(enrollment.get("reviewer_required", True)),
        )
        clo_scores_json = json.dumps(compute_enrollment_clo_scores(db, enrollment["id"]))
        if existing is None:
            row = (
                db.execute(
                    text(
                        """INSERT INTO final_grades(
                            enrollment_id, policy_version, policy_snapshot,
                            tt_score, advisor_score, reviewer_score, council_score,
                            a1_score, a2_score, datn_score,
                            final_score, final_display_score, letter_grade, gpa_4,
                            clo_scores_json, grade_status, calculated_at
                        ) VALUES(
                            :eid, :policy_version, CAST(:snapshot AS jsonb),
                            :tt_score, :advisor_score, :reviewer_score, :council_score,
                            :a1_score, :a2_score, :datn_score,
                            :final_score, :final_display_score, :letter_grade, :gpa_4,
                            CAST(:clo_scores AS jsonb), :grade_status, :calculated_at
                        ) RETURNING *"""
                    ),
                    {
                        "eid": enrollment["id"],
                        "policy_version": policy["version"],
                        "snapshot": json.dumps(snapshot),
                        "clo_scores": clo_scores_json,
                        **scores,
                    },
                )
                .mappings()
                .one()
            )
        else:
            row = (
                db.execute(
                    text(
                        """UPDATE final_grades
                        SET policy_version=:policy_version,
                            policy_snapshot=CAST(:snapshot AS jsonb),
                            tt_score=:tt_score,
                            advisor_score=:advisor_score,
                            reviewer_score=:reviewer_score,
                            council_score=:council_score,
                            a1_score=:a1_score,
                            a2_score=:a2_score,
                            datn_score=:datn_score,
                            final_score=:final_score,
                            final_display_score=:final_display_score,
                            letter_grade=:letter_grade,
                            gpa_4=:gpa_4,
                            clo_scores_json=CAST(:clo_scores AS jsonb),
                            grade_status=:grade_status,
                            calculated_at=:calculated_at,
                            approved_by=NULL,
                            approved_at=NULL
                        WHERE id=:id
                        RETURNING *"""
                    ),
                    {
                        "id": existing["id"],
                        "policy_version": policy["version"],
                        "snapshot": json.dumps(snapshot),
                        "clo_scores": clo_scores_json,
                        **scores,
                    },
                )
                .mappings()
                .one()
            )

        audit(
            db,
            principal.user_id,
            "FINAL_GRADE_RECALCULATED",
            row["id"],
            entity="final_grades",
        )
        results.append(_grade_read(row))

    db.commit()
    return results


def transition_grade(db: Session, principal: Principal, grade_id: UUID, action: str):
    _require_grade_manager(principal)
    lock_actor(db, principal)
    grade = (
        db.execute(
            text(
                """SELECT g.*, e.offering_id, e.student_id, o.faculty_id
                FROM final_grades g
                JOIN course_enrollments e ON e.id=g.enrollment_id
                JOIN course_offerings o ON o.id=e.offering_id
                WHERE g.id=:gid
                FOR UPDATE OF g"""
            ),
            {"gid": grade_id},
        )
        .mappings()
        .first()
    )
    if grade is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy bảng điểm")
    if not _can_manage_grade(principal, grade["faculty_id"], grade["offering_id"]):
        raise DomainError(403, "FORBIDDEN", "Không có quyền thao tác trên bảng điểm này")
    ensure_offering_writable(db, grade["offering_id"])
    if not grade["is_current"]:
        raise DomainError(
            409, "GRADE_NOT_CURRENT", "Chỉ được thao tác trên phiên bản điểm hiện tại"
        )

    status = grade["grade_status"]
    ts = now()
    if action == "approve":
        if status == "INCOMPLETE":
            raise DomainError(409, "GRADE_INCOMPLETE", "Chưa đủ điểm thành phần để duyệt")
        if status != "CALCULATED":
            raise DomainError(
                409, "INVALID_GRADE_TRANSITION", "Chỉ được duyệt bảng điểm ở trạng thái CALCULATED"
            )
        updated = (
            db.execute(
                text(
                    """UPDATE final_grades
                    SET grade_status='APPROVED', approved_by=:actor, approved_at=:ts
                    WHERE id=:gid RETURNING *"""
                ),
                {"gid": grade_id, "actor": principal.user_id, "ts": ts},
            )
            .mappings()
            .one()
        )
        event_action = "APPROVED"
    elif action == "lock":
        if status != "APPROVED":
            raise DomainError(409, "INVALID_GRADE_TRANSITION", "Chỉ được khóa bảng điểm đã duyệt")
        updated = (
            db.execute(
                text(
                    """UPDATE final_grades
                    SET grade_status='LOCKED', locked_by=:actor, locked_at=:ts
                    WHERE id=:gid RETURNING *"""
                ),
                {"gid": grade_id, "actor": principal.user_id, "ts": ts},
            )
            .mappings()
            .one()
        )
        event_action = "LOCKED"
    elif action == "publish":
        if status != "LOCKED":
            raise DomainError(409, "INVALID_GRADE_TRANSITION", "Chỉ được công bố bảng điểm đã khóa")
        updated = (
            db.execute(
                text(
                    """UPDATE final_grades
                    SET grade_status='PUBLISHED', published_at=:ts
                    WHERE id=:gid RETURNING *"""
                ),
                {"gid": grade_id, "ts": ts},
            )
            .mappings()
            .one()
        )
        event_action = "PUBLISHED"
        _sync_enrollment_grade_outcome(db, grade["enrollment_id"], updated)
        db.execute(
            text(
                """INSERT INTO notifications(recipient_id, type, subject, payload_json)
                VALUES(:recipient, 'GRADE_PUBLISHED', :subject, CAST(:payload AS jsonb))"""
            ),
            {
                "recipient": grade["student_id"],
                "subject": "Đã công bố điểm tổng kết",
                "payload": json.dumps(
                    {
                        "grade_id": str(grade_id),
                        "enrollment_id": str(grade["enrollment_id"]),
                        "final_display_score": str(updated["final_display_score"]),
                    }
                ),
            },
        )
    else:
        raise DomainError(422, "INVALID_ACTION", "Hành động không hợp lệ")

    audit(
        db,
        principal.user_id,
        f"FINAL_GRADE_{event_action}",
        grade_id,
        entity="final_grades",
    )
    db.execute(
        text(
            """INSERT INTO approval_events(entity_type, entity_id, action, actor_id, after_json)
            VALUES('final_grades', :gid, :action, :actor, CAST(:after AS jsonb))"""
        ),
        {
            "gid": grade_id,
            "action": event_action,
            "actor": principal.user_id,
            "after": json.dumps({"grade_status": updated["grade_status"]}),
        },
    )
    db.commit()
    return _grade_read(updated)


def _scope_sql_filter() -> str:
    return """EXISTS (
        SELECT 1 FROM user_roles ur
        JOIN roles r ON r.id=ur.role_id
        WHERE ur.user_id=:actor_id
          AND (ur.valid_from IS NULL OR ur.valid_from <= now())
          AND (ur.valid_to IS NULL OR ur.valid_to >= now())
          AND r.code IN ('TRAINING','FACULTY')
          AND (ur.faculty_id IS NULL OR ur.faculty_id=o.faculty_id)
          AND (ur.offering_id IS NULL OR ur.offering_id=o.id)
    )"""


def _sync_enrollment_grade_outcome(db: Session, enrollment_id: UUID, grade_row: dict):
    parsed = _published_grade_read(grade_row)
    passed = parsed.get("passed")
    if passed is None:
        return
    next_status = "COMPLETED" if passed else "FAILED"
    db.execute(
        text(
            """UPDATE course_enrollments
            SET status=:st, updated_at=now()
            WHERE id=:eid AND status NOT IN ('WITHDRAWN','SUSPENDED')"""
        ),
        {"st": next_status, "eid": enrollment_id},
    )


def list_grade_appeals(
    db: Session,
    principal: Principal,
    page: Page,
    offering_id: UUID | None = None,
    status: str | None = None,
    include_archived: bool = False,
):
    _require_grade_manager(principal)
    conditions = [
        _scope_sql_filter(),
        offering_visibility_sql("o", offering_id=offering_id, include_archived=include_archived),
    ]
    params: dict = {"actor_id": principal.user_id}
    if offering_id is not None:
        params["offering_id"] = offering_id
    if status is not None:
        conditions.append("a.status=:status")
        params["status"] = status
    where_sql = " AND ".join(conditions)

    total = db.scalar(
        text(
            f"""SELECT count(*)
            FROM grade_appeals a
            JOIN course_enrollments e ON e.id=a.enrollment_id
            JOIN course_offerings o ON o.id=e.offering_id
            WHERE {where_sql}"""
        ),
        params,
    )
    rows = (
        db.execute(
            text(
                f"""SELECT a.*, e.offering_id, e.student_id,
                    COALESCE(sp.full_name, u.username) AS student_name, sp.student_code,
                    o.name AS offering_name
                FROM grade_appeals a
                JOIN course_enrollments e ON e.id=a.enrollment_id
                JOIN course_offerings o ON o.id=e.offering_id
                JOIN users u ON u.id=e.student_id
                LEFT JOIN student_profiles sp ON sp.user_id=e.student_id
                WHERE {where_sql}
                ORDER BY a.requested_at DESC
                LIMIT :limit OFFSET :offset"""
            ),
            {**params, "limit": page.page_size, "offset": page.offset},
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows], int(total or 0)


def resolve_grade_appeal(
    db: Session,
    principal: Principal,
    appeal_id: UUID,
    payload: GradeAppealResolve,
):
    _require_grade_manager(principal)
    lock_actor(db, principal)
    appeal = (
        db.execute(
            text(
                """SELECT a.*, e.offering_id, e.student_id, o.faculty_id
                FROM grade_appeals a
                JOIN course_enrollments e ON e.id=a.enrollment_id
                JOIN course_offerings o ON o.id=e.offering_id
                WHERE a.id=:aid
                FOR UPDATE OF a"""
            ),
            {"aid": appeal_id},
        )
        .mappings()
        .first()
    )
    if appeal is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy yêu cầu phúc khảo")
    if not _can_manage_grade(principal, appeal["faculty_id"], appeal["offering_id"]):
        raise DomainError(403, "FORBIDDEN", "Không có quyền xử lý phúc khảo này")
    ensure_offering_writable(db, appeal["offering_id"])
    if appeal["status"] not in ("SUBMITTED", "IN_REVIEW"):
        raise DomainError(409, "APPEAL_ALREADY_RESOLVED", "Yêu cầu phúc khảo đã được xử lý")

    ts = now()
    updated = dict(
        db.execute(
            text(
                """UPDATE grade_appeals
                SET status=:status, decision=:decision, decided_by=:actor, decided_at=:ts
                WHERE id=:aid
                RETURNING *"""
            ),
            {
                "aid": appeal_id,
                "status": payload.status,
                "decision": payload.decision,
                "actor": principal.user_id,
                "ts": ts,
            },
        )
        .mappings()
        .one()
    )

    change_request_id = None
    if payload.status == "ACCEPTED":
        current_grade = (
            db.execute(
                text(
                    """SELECT id FROM final_grades
                    WHERE enrollment_id=:eid AND is_current=TRUE
                    LIMIT 1"""
                ),
                {"eid": appeal["enrollment_id"]},
            )
            .mappings()
            .first()
        )
        if current_grade is None:
            raise DomainError(
                409, "GRADE_NOT_FOUND", "Không tìm thấy bảng điểm hiện tại để điều chỉnh"
            )
        cr = (
            db.execute(
                text(
                    """INSERT INTO grade_change_requests(
                        appeal_id, enrollment_id, old_grade_id, reason,
                        requested_by, approved_by, approved_at, status
                    ) VALUES(
                        :appeal_id, :eid, :old_grade_id, :reason,
                        :actor, :actor, :ts, 'APPROVED'
                    ) RETURNING id"""
                ),
                {
                    "appeal_id": appeal_id,
                    "eid": appeal["enrollment_id"],
                    "old_grade_id": current_grade["id"],
                    "reason": payload.decision,
                    "actor": principal.user_id,
                    "ts": ts,
                },
            )
            .mappings()
            .one()
        )
        change_request_id = cr["id"]

    db.execute(
        text(
            """INSERT INTO notifications(recipient_id, type, subject, payload_json)
            VALUES(:recipient, 'GRADE_APPEAL_RESOLVED', :subject, CAST(:payload AS jsonb))"""
        ),
        {
            "recipient": appeal["student_id"],
            "subject": "Kết quả xử lý phúc khảo điểm",
            "payload": json.dumps(
                {
                    "appeal_id": str(appeal_id),
                    "status": payload.status,
                    "decision": payload.decision,
                    "change_request_id": str(change_request_id) if change_request_id else None,
                }
            ),
        },
    )
    audit(db, principal.user_id, "GRADE_APPEAL_RESOLVED", appeal_id, entity="grade_appeals")
    db.execute(
        text(
            """INSERT INTO approval_events(entity_type, entity_id, action, actor_id, reason, after_json)
            VALUES('grade_appeals', :aid, :action, :actor, :reason, CAST(:after AS jsonb))"""
        ),
        {
            "aid": appeal_id,
            "action": payload.status,
            "actor": principal.user_id,
            "reason": payload.decision,
            "after": json.dumps(
                {
                    "status": payload.status,
                    "change_request_id": str(change_request_id) if change_request_id else None,
                }
            ),
        },
    )
    db.commit()
    return {**updated, "change_request_id": change_request_id}


def list_grade_change_requests(
    db: Session,
    principal: Principal,
    page: Page,
    offering_id: UUID | None = None,
    status: str | None = None,
    include_archived: bool = False,
):
    _require_grade_manager(principal)
    conditions = [
        _scope_sql_filter(),
        offering_visibility_sql("o", offering_id=offering_id, include_archived=include_archived),
    ]
    params: dict = {"actor_id": principal.user_id}
    if offering_id is not None:
        params["offering_id"] = offering_id
    if status is not None:
        conditions.append("cr.status=:status")
        params["status"] = status
    where_sql = " AND ".join(conditions)

    total = db.scalar(
        text(
            f"""SELECT count(*)
            FROM grade_change_requests cr
            JOIN course_enrollments e ON e.id=cr.enrollment_id
            JOIN course_offerings o ON o.id=e.offering_id
            WHERE {where_sql}"""
        ),
        params,
    )
    rows = (
        db.execute(
            text(
                f"""SELECT cr.*, e.offering_id, e.student_id,
                    COALESCE(sp.full_name, u.username) AS student_name, sp.student_code,
                    o.name AS offering_name,
                    og.tt_score AS old_tt_score, og.advisor_score AS old_advisor_score,
                    og.reviewer_score AS old_reviewer_score, og.council_score AS old_council_score,
                    og.final_display_score AS old_final_display_score,
                    ng.tt_score AS new_tt_score, ng.advisor_score AS new_advisor_score,
                    ng.reviewer_score AS new_reviewer_score, ng.council_score AS new_council_score,
                    ng.final_display_score AS new_final_display_score
                FROM grade_change_requests cr
                JOIN course_enrollments e ON e.id=cr.enrollment_id
                JOIN course_offerings o ON o.id=e.offering_id
                JOIN users u ON u.id=e.student_id
                LEFT JOIN student_profiles sp ON sp.user_id=e.student_id
                JOIN final_grades og ON og.id=cr.old_grade_id
                LEFT JOIN final_grades ng ON ng.id=cr.new_grade_id
                WHERE {where_sql}
                ORDER BY cr.approved_at DESC NULLS LAST, cr.id DESC
                LIMIT :limit OFFSET :offset"""
            ),
            {**params, "limit": page.page_size, "offset": page.offset},
        )
        .mappings()
        .all()
    )
    items = []
    for r in rows:
        item = dict(r)
        old_scores = {
            "tt_score": item.pop("old_tt_score", None),
            "advisor_score": item.pop("old_advisor_score", None),
            "reviewer_score": item.pop("old_reviewer_score", None),
            "council_score": item.pop("old_council_score", None),
            "final_display_score": item.pop("old_final_display_score", None),
        }
        proposed_scores = {
            "tt_score": item.pop("new_tt_score", None)
            if item.get("new_grade_id")
            else old_scores["tt_score"],
            "advisor_score": item.pop("new_advisor_score", None)
            if item.get("new_grade_id")
            else old_scores["advisor_score"],
            "reviewer_score": item.pop("new_reviewer_score", None)
            if item.get("new_grade_id")
            else old_scores["reviewer_score"],
            "council_score": item.pop("new_council_score", None)
            if item.get("new_grade_id")
            else old_scores["council_score"],
            "final_display_score": item.pop("new_final_display_score", None)
            if item.get("new_grade_id")
            else old_scores["final_display_score"],
        }
        item["old_scores"] = old_scores
        item["proposed_scores"] = proposed_scores
        items.append(item)
    return items, int(total or 0)


def apply_grade_change_request(
    db: Session,
    principal: Principal,
    request_id: UUID,
    payload: GradeChangeApply | None = None,
):
    _require_grade_manager(principal)
    lock_actor(db, principal)
    req = payload or GradeChangeApply()

    cr = (
        db.execute(
            text(
                """SELECT cr.*, e.offering_id, e.student_id, o.faculty_id
                FROM grade_change_requests cr
                JOIN course_enrollments e ON e.id=cr.enrollment_id
                JOIN course_offerings o ON o.id=e.offering_id
                WHERE cr.id=:crid
                FOR UPDATE OF cr"""
            ),
            {"crid": request_id},
        )
        .mappings()
        .first()
    )
    if cr is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy yêu cầu điều chỉnh điểm")
    if not _can_manage_grade(principal, cr["faculty_id"], cr["offering_id"]):
        raise DomainError(403, "FORBIDDEN", "Không có quyền áp dụng điều chỉnh điểm này")
    ensure_offering_writable(db, cr["offering_id"])
    if cr["status"] != "APPROVED":
        raise DomainError(409, "INVALID_CHANGE_REQUEST_STATUS", "Chỉ được áp dụng yêu cầu đã duyệt")

    db.execute(
        text("SELECT id FROM course_enrollments WHERE id=:eid FOR UPDATE"),
        {"eid": cr["enrollment_id"]},
    )
    old_grade = (
        db.execute(
            text("SELECT * FROM final_grades WHERE id=:gid FOR UPDATE"),
            {"gid": cr["old_grade_id"]},
        )
        .mappings()
        .first()
    )
    if old_grade is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy bảng điểm gốc")
    if not old_grade["is_current"]:
        raise DomainError(409, "GRADE_NOT_CURRENT", "Bảng điểm gốc không còn là phiên bản hiện tại")

    snapshot = dict(old_grade["policy_snapshot"] or {})
    policy_json = dict(snapshot.get("policy_json") or {})
    formula_mode = snapshot.get("formula_mode") or policy_json.get("formula_mode") or (
        "FOUR_COMPONENT" if snapshot.get("weight_advisor") is not None else "LEGACY_TWO_STAGE"
    )
    digits = int(policy_json.get("digits", 1))
    rounding = _round_mode(policy_json.get("round_mode"))

    tt_score = (
        req.tt_score.quantize(Decimal("0.0001"))
        if req.tt_score is not None
        else Decimal(str(old_grade["tt_score"])).quantize(Decimal("0.0001"))
    )
    advisor_score = (
        req.advisor_score.quantize(Decimal("0.0001"))
        if req.advisor_score is not None
        else Decimal(str(old_grade["advisor_score"])).quantize(Decimal("0.0001"))
    )
    reviewer_score = (
        req.reviewer_score.quantize(Decimal("0.0001"))
        if req.reviewer_score is not None
        else (
            Decimal(str(old_grade["reviewer_score"])).quantize(Decimal("0.0001"))
            if old_grade.get("reviewer_score") is not None
            else None
        )
    )
    council_score = (
        req.council_score.quantize(Decimal("0.0001"))
        if req.council_score is not None
        else Decimal(str(old_grade["council_score"])).quantize(Decimal("0.0001"))
    )

    a1_score = None
    a2_score = None
    if formula_mode == "FOUR_COMPONENT":
        w_tt = Decimal(str(snapshot.get("weight_tt", "0.3000")))
        w_adv = Decimal(str(snapshot.get("weight_advisor", "0.2000")))
        w_rev = Decimal(str(snapshot.get("weight_reviewer", "0.1000")))
        w_cou = Decimal(str(snapshot.get("weight_council", "0.4000")))
        w_rev_eff = w_rev if reviewer_score is not None else Decimal("0.0000")
        if reviewer_score is None and w_rev > 0:
            denom = w_tt + w_adv + w_cou
            if denom > 0:
                w_tt = (w_tt / denom).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                w_adv = (w_adv / denom).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                w_cou = (Decimal("1") - w_tt - w_adv).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                )
        if (w_tt + w_adv) > 0:
            a1_score = ((tt_score * w_tt + advisor_score * w_adv) / (w_tt + w_adv)).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
        if (w_rev_eff + w_cou) > 0:
            rev_part = reviewer_score * w_rev_eff if reviewer_score is not None else Decimal("0")
            a2_score = ((rev_part + council_score * w_cou) / (w_rev_eff + w_cou)).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
        w_datn = w_adv + w_rev_eff + w_cou
        rev_part = reviewer_score * w_rev_eff if reviewer_score is not None else Decimal("0")
        datn_score = (
            ((advisor_score * w_adv + rev_part + council_score * w_cou) / w_datn).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
            if w_datn > 0
            else council_score
        )
        final_score = (
            tt_score * w_tt + advisor_score * w_adv + rev_part + council_score * w_cou
        ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    else:
        advisor_w = Decimal(str(snapshot.get("advisor_weight", "0.4")))
        council_w = Decimal(str(snapshot.get("council_weight", "0.6")))
        weight_tt = Decimal(str(snapshot.get("weight_tt", "0.4")))
        weight_datn = Decimal(str(snapshot.get("weight_datn", "0.6")))
        datn_score = (advisor_score * advisor_w + council_score * council_w).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        final_score = (tt_score * weight_tt + datn_score * weight_datn).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

    final_display_score = final_score.quantize(Decimal("10") ** (-digits), rounding=rounding)
    letter_grade, gpa_4 = score_to_letter_and_gpa4(final_display_score)

    ts = now()
    db.execute(
        text("UPDATE final_grades SET is_current=FALSE WHERE id=:old_id"),
        {"old_id": old_grade["id"]},
    )
    new_grade = (
        db.execute(
            text(
                """INSERT INTO final_grades(
                    enrollment_id, policy_version, policy_snapshot,
                    tt_score, advisor_score, reviewer_score, council_score,
                    a1_score, a2_score, datn_score,
                    final_score, final_display_score, letter_grade, gpa_4,
                    clo_scores_json, is_current, version,
                    grade_status, calculated_at, approved_by, approved_at,
                    locked_by, locked_at, published_at
                ) VALUES(
                    :eid, :policy_version, CAST(:snapshot AS jsonb),
                    :tt_score, :advisor_score, :reviewer_score, :council_score,
                    :a1_score, :a2_score, :datn_score,
                    :final_score, :final_display_score, :letter_grade, :gpa_4,
                    CAST(:clo_scores AS jsonb), TRUE, :version,
                    'PUBLISHED', :ts, :actor, :ts, :actor, :ts, :ts
                ) RETURNING *"""
            ),
            {
                "eid": cr["enrollment_id"],
                "policy_version": old_grade["policy_version"],
                "snapshot": json.dumps(snapshot),
                "tt_score": tt_score,
                "advisor_score": advisor_score,
                "reviewer_score": reviewer_score,
                "council_score": council_score,
                "a1_score": a1_score,
                "a2_score": a2_score,
                "datn_score": datn_score,
                "final_score": final_score,
                "final_display_score": final_display_score,
                "letter_grade": letter_grade,
                "gpa_4": gpa_4,
                "clo_scores": json.dumps(old_grade.get("clo_scores_json") or {}),
                "version": int(old_grade["version"]) + 1,
                "ts": ts,
                "actor": principal.user_id,
            },
        )
        .mappings()
        .one()
    )

    updated_cr = dict(
        db.execute(
            text(
                """UPDATE grade_change_requests
                SET new_grade_id=:new_id, status='APPLIED', applied_at=:ts
                WHERE id=:crid
                RETURNING *"""
            ),
            {"new_id": new_grade["id"], "ts": ts, "crid": request_id},
        )
        .mappings()
        .one()
    )
    _sync_enrollment_grade_outcome(db, cr["enrollment_id"], new_grade)

    db.execute(
        text(
            """INSERT INTO notifications(recipient_id, type, subject, payload_json)
            VALUES(:recipient, 'GRADE_CHANGE_APPLIED', :subject, CAST(:payload AS jsonb))"""
        ),
        {
            "recipient": cr["student_id"],
            "subject": "Đã cập nhật phiên bản điểm mới sau phúc khảo",
            "payload": json.dumps(
                {
                    "change_request_id": str(request_id),
                    "old_grade_id": str(old_grade["id"]),
                    "new_grade_id": str(new_grade["id"]),
                    "version": new_grade["version"],
                    "final_display_score": str(new_grade["final_display_score"]),
                }
            ),
        },
    )
    audit(db, principal.user_id, "GRADE_CHANGE_APPLIED", request_id, entity="grade_change_requests")
    db.execute(
        text(
            """INSERT INTO approval_events(entity_type, entity_id, entity_version_id, action, actor_id, after_json)
            VALUES('grade_change_requests', :crid, :new_id, 'APPLIED', :actor, CAST(:after AS jsonb))"""
        ),
        {
            "crid": request_id,
            "new_id": new_grade["id"],
            "actor": principal.user_id,
            "after": json.dumps(
                {"old_grade_id": str(old_grade["id"]), "new_grade_id": str(new_grade["id"])}
            ),
        },
    )
    db.commit()
    return {"change_request": updated_cr, "new_grade": _grade_read(new_grade)}
