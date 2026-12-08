"""Service tổng hợp số liệu Dashboard SQL thật theo từng vai trò."""

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.grades.service import _published_grade_read
from app.modules.internships.external_service import faculty_scope


def _student_dashboard(db, principal):
    enrollment = (
        db.execute(
            text(
                """SELECT ce.*, sp.student_code, sp.full_name student_name,
                          sc.code class_code, co.name offering_name
                   FROM course_enrollments ce
                   JOIN student_profiles sp ON sp.user_id = ce.student_id
                   JOIN student_classes sc ON sc.id = sp.class_id
                   JOIN course_offerings co ON co.id = ce.offering_id
                   WHERE ce.student_id = :uid
                   ORDER BY (ce.status = 'ACTIVE') DESC, ce.created_at DESC
                   LIMIT 1"""
            ),
            {"uid": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not enrollment:
        return {
            "offering": None,
            "enrollment": None,
            "internship": {
                "placement": None,
                "submission": None,
                "company_evaluation": None,
                "internship_grade": None,
            },
            "thesis": {
                "proposal": None,
                "assignment": None,
                "weekly_reports": [],
                "defense_schedule": None,
            },
            "grade": None,
        }

    eid = enrollment["id"]
    oid = enrollment["offering_id"]
    offering = (
        db.execute(
            text(
                """SELECT co.*, at.academic_year, at.semester, f.name faculty_name
                   FROM course_offerings co
                   JOIN academic_terms at ON at.id = co.term_id
                   JOIN faculties f ON f.id = co.faculty_id
                   WHERE co.id = :oid"""
            ),
            {"oid": oid},
        )
        .mappings()
        .first()
    )

    placement = (
        db.execute(
            text(
                """SELECT ip.*, e.legal_name enterprise_name
                   FROM internship_placements ip
                   JOIN enterprises e ON e.id = ip.enterprise_id
                   WHERE ip.enrollment_id = :eid
                   ORDER BY (ip.status = 'ACTIVE') DESC, ip.created_at DESC
                   LIMIT 1"""
            ),
            {"eid": eid},
        )
        .mappings()
        .first()
    )
    submission = None
    company_evaluation = None
    if placement:
        submission = (
            db.execute(
                text(
                    """SELECT * FROM internship_submissions
                       WHERE placement_id = :pid
                       ORDER BY version DESC
                       LIMIT 1"""
                ),
                {"pid": placement["id"]},
            )
            .mappings()
            .first()
        )
        raw_eval = (
            db.execute(
                text(
                    """SELECT c.id, c.placement_id,
                              a.after_json->>'uploaded_by_role' uploaded_by_role,
                              c.status, c.evaluator_name, c.signed_file_id,
                              c.verified_at, c.created_at
                       FROM company_evaluations c
                       LEFT JOIN audit_logs a
                              ON a.entity = 'company_evaluations'
                             AND a.entity_id = c.id
                             AND a.action = 'COMPANY_FORM_UPLOADED'
                       WHERE c.placement_id = :pid
                       ORDER BY c.created_at DESC
                       LIMIT 1"""
                ),
                {"pid": placement["id"]},
            )
            .mappings()
            .first()
        )
        if raw_eval:
            company_evaluation = dict(raw_eval)

    # Điểm tổng kết chỉ trả nếu đã PUBLISHED (is_current=true)
    published_grade = (
        db.execute(
            text(
                """SELECT * FROM final_grades
                   WHERE enrollment_id = :eid AND is_current = true AND grade_status = 'PUBLISHED'
                   LIMIT 1"""
            ),
            {"eid": eid},
        )
        .mappings()
        .first()
    )
    internship_grade = None
    if published_grade and published_grade["tt_score"] is not None:
        internship_grade = {
            "id": str(published_grade["id"]),
            "score": float(published_grade["tt_score"]),
            "status": "APPROVED",
        }
    elif placement:
        ig_row = (
            db.execute(
                text(
                    """SELECT id, status FROM internship_grades
                       WHERE placement_id = :pid AND status != 'SUPERSEDED'
                       ORDER BY created_at DESC LIMIT 1"""
                ),
                {"pid": placement["id"]},
            )
            .mappings()
            .first()
        )
        if ig_row:
            internship_grade = {"id": str(ig_row["id"]), "score": None, "status": ig_row["status"]}

    proposal = (
        db.execute(
            text(
                """SELECT tp.*, sp.full_name advisor_name
                   FROM topic_proposals tp
                   LEFT JOIN staff_profiles sp ON sp.user_id = tp.advisor_id
                   WHERE tp.enrollment_id = :eid
                   ORDER BY tp.created_at DESC
                   LIMIT 1"""
            ),
            {"eid": eid},
        )
        .mappings()
        .first()
    )
    assignment = (
        db.execute(
            text(
                """SELECT ta.*, t.title topic_title, sp.full_name advisor_name
                   FROM thesis_assignments ta
                   JOIN thesis_topics t ON t.id = ta.topic_id
                   JOIN staff_profiles sp ON sp.user_id = ta.advisor_id
                   WHERE ta.enrollment_id = :eid AND ta.status = 'ACTIVE'
                   LIMIT 1"""
            ),
            {"eid": eid},
        )
        .mappings()
        .first()
    )

    weekly_reports = []
    defense_schedule = None
    if assignment:
        aid = assignment["id"]
        wr_rows = (
            db.execute(
                text(
                    """SELECT wr.*, v.is_late
                       FROM weekly_reports wr
                       LEFT JOIN weekly_report_versions v ON v.id = wr.current_version_id
                       WHERE wr.assignment_id = :aid
                       ORDER BY wr.week_no"""
                ),
                {"aid": aid},
            )
            .mappings()
            .all()
        )
        for wr in wr_rows:
            wr_dict = dict(wr)
            wr_dict["is_late"] = bool(wr_dict.get("is_late"))
            versions = (
                db.execute(
                    text(
                        """SELECT * FROM weekly_report_versions
                           WHERE report_id = :rid
                           ORDER BY revision_no"""
                    ),
                    {"rid": wr["id"]},
                )
                .mappings()
                .all()
            )
            v_list = []
            for v in versions:
                v_dict = dict(v)
                revs = (
                    db.execute(
                        text(
                            """SELECT r.*, sp.full_name reviewer_name
                               FROM weekly_reviews r
                               JOIN staff_profiles sp ON sp.user_id = r.reviewer_id
                               WHERE r.report_version_id = :vid
                               ORDER BY r.reviewed_at"""
                        ),
                        {"vid": v["id"]},
                    )
                    .mappings()
                    .all()
                )
                v_dict["reviews"] = [dict(r) for r in revs]
                v_list.append(v_dict)
            wr_dict["versions"] = v_list
            weekly_reports.append(wr_dict)

        defense_schedule = (
            db.execute(
                text(
                    """SELECT ds.*, dp.name panel_name
                       FROM defense_schedules ds
                       JOIN defense_panels dp ON dp.id = ds.panel_id
                       WHERE ds.assignment_id = :aid
                       ORDER BY ds.start_at DESC
                       LIMIT 1"""
                ),
                {"aid": aid},
            )
            .mappings()
            .first()
        )

    return {
        "offering": dict(offering) if offering else None,
        "enrollment": dict(enrollment),
        "internship": {
            "placement": dict(placement) if placement else None,
            "submission": dict(submission) if submission else None,
            "company_evaluation": company_evaluation,
            "internship_grade": internship_grade,
        },
        "thesis": {
            "proposal": dict(proposal) if proposal else None,
            "assignment": dict(assignment) if assignment else None,
            "weekly_reports": weekly_reports,
            "defense_schedule": dict(defense_schedule) if defense_schedule else None,
        },
        "grade": _published_grade_read(published_grade) if published_grade else None,
    }


def _faculty_dashboard(db, principal):
    scope_sql = faculty_scope("o")
    params = {"actor": principal.user_id}

    external_requests = db.scalar(
        text(
            f"""SELECT count(*)
                FROM external_company_requests r
                JOIN course_enrollments ce ON ce.id = r.enrollment_id
                JOIN course_offerings o ON o.id = ce.offering_id
                WHERE r.status IN ('SUBMITTED', 'VERIFYING') AND {scope_sql}"""
        ),
        params,
    )
    postings_moderation = db.scalar(
        text(
            """SELECT count(*) FROM internship_postings
               WHERE status = 'PENDING_REVIEW'"""
        )
    )
    proposals_approval = db.scalar(
        text(
            f"""SELECT count(*)
                FROM topic_proposals tp
                JOIN course_enrollments ce ON ce.id = tp.enrollment_id
                JOIN course_offerings o ON o.id = ce.offering_id
                WHERE tp.status = 'ADVISOR_APPROVED' AND {scope_sql}"""
        ),
        params,
    )
    internship_verifications = db.scalar(
        text(
            f"""SELECT count(*)
                FROM internship_submissions s
                JOIN internship_placements ip ON ip.id = s.placement_id
                JOIN course_enrollments ce ON ce.id = ip.enrollment_id
                JOIN course_offerings o ON o.id = ce.offering_id
                WHERE s.status = 'SUBMITTED'
                  AND NOT EXISTS (
                      SELECT 1 FROM internship_submissions s2
                      WHERE s2.placement_id = s.placement_id AND s2.version > s.version
                  )
                  AND {scope_sql}"""
        ),
        params,
    )

    progress_rows = (
        db.execute(
            text(
                f"""SELECT sc.code class_code,
                           count(DISTINCT ce.id) total,
                           count(DISTINCT CASE WHEN ip.status = 'ACTIVE' THEN ce.id END) has_placement,
                           count(DISTINCT CASE WHEN ta.status = 'ACTIVE' THEN ce.id END) has_topic,
                           count(DISTINCT CASE WHEN ta.status = 'ACTIVE'
                               AND ta.defense_eligibility = 'READY' THEN ce.id END) ready_defense
                    FROM course_enrollments ce
                    JOIN course_offerings o ON o.id = ce.offering_id
                    JOIN student_profiles sp ON sp.user_id = ce.student_id
                    JOIN student_classes sc ON sc.id = sp.class_id
                    LEFT JOIN internship_placements ip ON ip.enrollment_id = ce.id AND ip.status = 'ACTIVE'
                    LEFT JOIN thesis_assignments ta ON ta.enrollment_id = ce.id AND ta.status = 'ACTIVE'
                    WHERE ce.status = 'ACTIVE' AND {scope_sql}
                    GROUP BY sc.code
                    ORDER BY sc.code"""
            ),
            params,
        )
        .mappings()
        .all()
    )

    overdue_rows = (
        db.execute(
            text(
                f"""SELECT wr.id, wr.assignment_id, wr.week_no, wr.status, wr.due_at,
                           sp.full_name student_name, sp.student_code, t.title topic_title,
                           COALESCE(v.is_late, wr.due_at < now()) is_late
                    FROM weekly_reports wr
                    JOIN thesis_assignments ta ON ta.id = wr.assignment_id
                    JOIN thesis_topics t ON t.id = ta.topic_id
                    JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                    JOIN course_offerings o ON o.id = ce.offering_id
                    JOIN student_profiles sp ON sp.user_id = ce.student_id
                    LEFT JOIN weekly_report_versions v ON v.id = wr.current_version_id
                    WHERE ta.status = 'ACTIVE'
                      AND {scope_sql}
                      AND (COALESCE(v.is_late, false) = true
                           OR (wr.status IN ('DRAFT', 'NEEDS_REVISION') AND wr.due_at < now()))
                    ORDER BY wr.due_at DESC
                    LIMIT 10"""
            ),
            params,
        )
        .mappings()
        .all()
    )

    return {
        "queues": {
            "external_requests": int(external_requests or 0),
            "postings_moderation": int(postings_moderation or 0),
            "proposals_approval": int(proposals_approval or 0),
            "internship_verifications": int(internship_verifications or 0),
        },
        "progress_by_class": [dict(r) for r in progress_rows],
        "overdue_alerts": [dict(r) for r in overdue_rows],
    }


def _advisor_dashboard(db, principal):
    params = {"uid": principal.user_id}
    supervised_students = db.scalar(
        text("SELECT count(*) FROM thesis_assignments WHERE advisor_id = :uid AND status = 'ACTIVE'"),
        params,
    )
    pending_proposals = db.scalar(
        text("SELECT count(*) FROM topic_proposals WHERE advisor_id = :uid AND status = 'SUBMITTED'"),
        params,
    )
    pending_weekly_reviews = db.scalar(
        text(
            """SELECT count(*)
               FROM weekly_reports wr
               JOIN thesis_assignments ta ON ta.id = wr.assignment_id
               WHERE ta.advisor_id = :uid AND ta.status = 'ACTIVE' AND wr.status = 'SUBMITTED'"""
        ),
        params,
    )
    late_reports = db.scalar(
        text(
            """SELECT count(*)
               FROM weekly_reports wr
               JOIN thesis_assignments ta ON ta.id = wr.assignment_id
               LEFT JOIN weekly_report_versions v ON v.id = wr.current_version_id
               WHERE ta.advisor_id = :uid AND ta.status = 'ACTIVE'
                 AND COALESCE(v.is_late, false) = true"""
        ),
        params,
    )
    pending_final_reviews = db.scalar(
        text(
            """SELECT count(*)
               FROM thesis_assignments ta
               WHERE ta.advisor_id = :uid AND ta.status = 'ACTIVE'
                 AND NOT EXISTS (
                     SELECT 1 FROM advisor_evaluations ae WHERE ae.assignment_id = ta.id
                 )"""
        ),
        params,
    )

    assignments = (
        db.execute(
            text(
                """SELECT ta.id, ta.defense_eligibility, ta.status,
                          sp.full_name student_name, sp.student_code, t.title topic_title
                   FROM thesis_assignments ta
                   JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                   JOIN student_profiles sp ON sp.user_id = ce.student_id
                   JOIN thesis_topics t ON t.id = ta.topic_id
                   WHERE ta.advisor_id = :uid AND ta.status = 'ACTIVE'
                   ORDER BY ta.created_at DESC
                   LIMIT 10"""
            ),
            params,
        )
        .mappings()
        .all()
    )

    weekly_reports = (
        db.execute(
            text(
                """SELECT wr.id, wr.assignment_id, wr.week_no, wr.status,
                          sp.full_name student_name, sp.student_code, t.title topic_title,
                          COALESCE(v.is_late, false) is_late
                   FROM weekly_reports wr
                   JOIN thesis_assignments ta ON ta.id = wr.assignment_id
                   JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                   JOIN student_profiles sp ON sp.user_id = ce.student_id
                   JOIN thesis_topics t ON t.id = ta.topic_id
                   LEFT JOIN weekly_report_versions v ON v.id = wr.current_version_id
                   WHERE ta.advisor_id = :uid AND ta.status = 'ACTIVE'
                   ORDER BY (wr.status = 'SUBMITTED') DESC, wr.updated_at DESC
                   LIMIT 10"""
            ),
            params,
        )
        .mappings()
        .all()
    )

    return {
        "stats": {
            "supervised_students": int(supervised_students or 0),
            "pending_proposals": int(pending_proposals or 0),
            "pending_weekly_reviews": int(pending_weekly_reviews or 0),
            "late_reports": int(late_reports or 0),
            "pending_final_reviews": int(pending_final_reviews or 0),
        },
        "assignments": [dict(r) for r in assignments],
        "weekly_reports": [dict(r) for r in weekly_reports],
    }


def _enterprise_dashboard(db, principal):
    member = (
        db.execute(
            text(
                """SELECT enterprise_id FROM enterprise_members
                   WHERE user_id = :uid AND active = true
                   ORDER BY created_at DESC LIMIT 1"""
            ),
            {"uid": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not member:
        return {
            "partnership": None,
            "stats": {
                "published_postings": 0,
                "new_applicants": 0,
                "reserved_waiting": 0,
                "active_interns": 0,
                "pending_evaluations": 0,
            },
        }

    eid = member["enterprise_id"]
    partnership = (
        db.execute(
            text(
                """SELECT * FROM enterprise_partnerships
                   WHERE enterprise_id = :eid
                   ORDER BY (status = 'ACTIVE') DESC, created_at DESC
                   LIMIT 1"""
            ),
            {"eid": eid},
        )
        .mappings()
        .first()
    )
    published_postings = db.scalar(
        text(
            """SELECT count(*)
               FROM internship_postings ip
               JOIN enterprise_partnerships ep ON ep.id = ip.partnership_id
               WHERE ep.enterprise_id = :eid AND ip.status = 'PUBLISHED'"""
        ),
        {"eid": eid},
    )
    new_applicants = db.scalar(
        text(
            """SELECT count(*)
               FROM internship_applications ia
               JOIN internship_postings ip ON ip.id = ia.posting_id
               JOIN enterprise_partnerships ep ON ep.id = ip.partnership_id
               WHERE ep.enterprise_id = :eid AND ia.status IN ('APPLIED', 'IN_REVIEW')"""
        ),
        {"eid": eid},
    )
    reserved_waiting = db.scalar(
        text(
            """SELECT count(*)
               FROM internship_applications ia
               JOIN internship_postings ip ON ip.id = ia.posting_id
               JOIN enterprise_partnerships ep ON ep.id = ip.partnership_id
               WHERE ep.enterprise_id = :eid AND ia.status = 'RESERVED'
                 AND ia.reserved_until > now()"""
        ),
        {"eid": eid},
    )
    active_interns = db.scalar(
        text(
            "SELECT count(*) FROM internship_placements WHERE enterprise_id = :eid AND status = 'ACTIVE'"
        ),
        {"eid": eid},
    )
    pending_evaluations = db.scalar(
        text(
            """SELECT count(*)
               FROM internship_placements ip
               WHERE ip.enterprise_id = :eid AND ip.status = 'ACTIVE'
                 AND NOT EXISTS (
                     SELECT 1 FROM company_evaluations ce WHERE ce.placement_id = ip.id
                 )"""
        ),
        {"eid": eid},
    )

    return {
        "partnership": dict(partnership) if partnership else None,
        "stats": {
            "published_postings": int(published_postings or 0),
            "new_applicants": int(new_applicants or 0),
            "reserved_waiting": int(reserved_waiting or 0),
            "active_interns": int(active_interns or 0),
            "pending_evaluations": int(pending_evaluations or 0),
        },
    }


def _generic_staff_dashboard(db, principal, role_code):
    if role_code == "ADMIN":
        if not principal.permits("ADMIN"):
            raise DomainError(403, "FORBIDDEN", "Bạn không có quyền truy cập dashboard quản trị")
        return {
            "stats": {
                "total_users": int(db.scalar(text("SELECT count(*) FROM users")) or 0),
                "active_users": int(
                    db.scalar(text("SELECT count(*) FROM users WHERE status = 'ACTIVE'")) or 0
                ),
                "invited_users": int(
                    db.scalar(text("SELECT count(*) FROM users WHERE status = 'INVITED'")) or 0
                ),
            }
        }
    if role_code == "TRAINING":
        return {
            "stats": {
                "active_offerings": int(
                    db.scalar(
                        text("SELECT count(*) FROM course_offerings WHERE status IN ('OPEN', 'ACTIVE')")
                    )
                    or 0
                ),
                "pending_appeals": int(
                    db.scalar(
                        text(
                            "SELECT count(*) FROM grade_appeals WHERE status IN ('SUBMITTED', 'IN_REVIEW')"
                        )
                    )
                    or 0
                ),
            }
        }
    if role_code in {"REVIEWER", "PANEL"}:
        return {
            "stats": {
                "pending_reviewer_assignments": int(
                    db.scalar(
                        text(
                            """SELECT count(*) FROM reviewer_assignments ra
                               WHERE ra.reviewer_id = :uid AND ra.status = 'ASSIGNED'"""
                        ),
                        {"uid": principal.user_id},
                    )
                    or 0
                ),
                "upcoming_defenses": int(
                    db.scalar(
                        text(
                            """SELECT count(*) FROM defense_schedules ds
                               JOIN panel_members pm ON pm.panel_id = ds.panel_id
                               WHERE pm.staff_id = :uid AND pm.active = true AND ds.status = 'SCHEDULED'"""
                        ),
                        {"uid": principal.user_id},
                    )
                    or 0
                ),
            }
        }
    raise DomainError(404, "NOT_FOUND", "Không hỗ trợ dashboard cho vai trò này")


def get_dashboard(db, principal, role: str):
    role_code = role.strip().upper()
    if not principal.has_role(role_code):
        raise DomainError(403, "FORBIDDEN", "Bạn không có quyền truy cập dashboard của vai trò này")
    if role_code == "STUDENT":
        return _student_dashboard(db, principal)
    if role_code == "FACULTY":
        return _faculty_dashboard(db, principal)
    if role_code == "ADVISOR":
        return _advisor_dashboard(db, principal)
    if role_code == "ENTERPRISE":
        return _enterprise_dashboard(db, principal)
    return _generic_staff_dashboard(db, principal, role_code)
