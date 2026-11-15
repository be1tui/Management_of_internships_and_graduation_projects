"""Service xuất báo cáo CSV UTF-8 BOM theo phạm vi khoa/đào tạo (UC-33, UC-35)."""

import csv
import io

from sqlalchemy import text

from app.core.exceptions import DomainError


def _scope_clause(principal):
    if principal.has_role("TRAINING"):
        role_code = "TRAINING"
    elif principal.has_role("FACULTY"):
        role_code = "FACULTY"
    else:
        raise DomainError(403, "FORBIDDEN", "Bạn không có quyền xuất báo cáo học vụ")
    return f"""EXISTS(
        SELECT 1 FROM user_roles ur JOIN roles role ON role.id=ur.role_id
        WHERE ur.user_id=:actor AND role.code='{role_code}'
          AND (ur.valid_from IS NULL OR ur.valid_from<=now())
          AND (ur.valid_to IS NULL OR ur.valid_to>now())
          AND (ur.faculty_id IS NULL OR ur.faculty_id=o.faculty_id)
          AND (ur.offering_id IS NULL OR ur.offering_id=o.id)
    )"""


def _safe_cell(val):
    if val is None:
        return ""
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _to_csv_bytes(headers, rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_safe_cell(v) for v in row])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_internships_csv(db, principal):
    scope = _scope_clause(principal)
    rows = db.execute(
        text(
            f"""SELECT sp.student_code, sp.full_name, sc.code class_code,
                       o.name offering_name, e.legal_name enterprise_name,
                       ip.source, ip.status placement_status,
                       ip.start_date, ip.end_date,
                       ig.score internship_score, ig.status grade_status
                FROM internship_placements ip
                JOIN course_enrollments ce ON ce.id = ip.enrollment_id
                JOIN course_offerings o ON o.id = ce.offering_id
                JOIN student_profiles sp ON sp.user_id = ce.student_id
                JOIN student_classes sc ON sc.id = sp.class_id
                JOIN enterprises e ON e.id = ip.enterprise_id
                LEFT JOIN internship_grades ig
                  ON ig.placement_id = ip.id AND ig.status != 'SUPERSEDED'
                WHERE {scope}
                ORDER BY o.name, sc.code, sp.student_code"""
        ),
        {"actor": principal.user_id},
    ).all()
    return _to_csv_bytes(
        [
            "Mã SV",
            "Họ tên",
            "Lớp",
            "Đợt học phần",
            "Doanh nghiệp",
            "Nguồn",
            "Trạng thái TT",
            "Ngày bắt đầu",
            "Ngày kết thúc",
            "Điểm TT",
            "Trạng thái điểm",
        ],
        rows,
    )


def export_thesis_progress_csv(db, principal):
    scope = _scope_clause(principal)
    rows = db.execute(
        text(
            f"""SELECT sp.student_code, sp.full_name, sc.code class_code,
                       o.name offering_name, t.title topic_title,
                       adv.full_name advisor_name, ta.defense_eligibility,
                       count(wr.id) total_weeks,
                       count(CASE WHEN wr.status = 'REVIEWED' THEN 1 END) reviewed_weeks,
                       count(CASE WHEN COALESCE(v.is_late, false) = true THEN 1 END) late_weeks
                FROM thesis_assignments ta
                JOIN thesis_topics t ON t.id = ta.topic_id
                JOIN staff_profiles adv ON adv.user_id = ta.advisor_id
                JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                JOIN course_offerings o ON o.id = ce.offering_id
                JOIN student_profiles sp ON sp.user_id = ce.student_id
                JOIN student_classes sc ON sc.id = sp.class_id
                LEFT JOIN weekly_reports wr ON wr.assignment_id = ta.id
                LEFT JOIN weekly_report_versions v ON v.id = wr.current_version_id
                WHERE ta.status = 'ACTIVE' AND {scope}
                GROUP BY sp.student_code, sp.full_name, sc.code, o.name,
                         t.title, adv.full_name, ta.defense_eligibility
                ORDER BY o.name, sc.code, sp.student_code"""
        ),
        {"actor": principal.user_id},
    ).all()
    return _to_csv_bytes(
        [
            "Mã SV",
            "Họ tên",
            "Lớp",
            "Đợt học phần",
            "Đề tài",
            "GVHD",
            "Điều kiện bảo vệ",
            "Tổng số tuần",
            "Số tuần đã duyệt",
            "Số tuần nộp trễ",
        ],
        rows,
    )


def export_grades_csv(db, principal):
    scope = _scope_clause(principal)
    rows = db.execute(
        text(
            f"""SELECT sp.student_code, sp.full_name, sc.code class_code,
                       o.name offering_name, fg.tt_score, fg.advisor_score,
                       fg.council_score, fg.datn_score, fg.final_score,
                       fg.final_display_score, fg.grade_status, fg.version
                FROM final_grades fg
                JOIN course_enrollments ce ON ce.id = fg.enrollment_id
                JOIN course_offerings o ON o.id = ce.offering_id
                JOIN student_profiles sp ON sp.user_id = ce.student_id
                JOIN student_classes sc ON sc.id = sp.class_id
                WHERE fg.is_current = true AND {scope}
                ORDER BY o.name, sc.code, sp.student_code"""
        ),
        {"actor": principal.user_id},
    ).all()
    return _to_csv_bytes(
        [
            "Mã SV",
            "Họ tên",
            "Lớp",
            "Đợt học phần",
            "Điểm TT",
            "Điểm GVHD",
            "Điểm HĐ",
            "Điểm ĐATN",
            "Điểm tổng hợp",
            "Điểm hiển thị",
            "Trạng thái",
            "Phiên bản",
        ],
        rows,
    )
