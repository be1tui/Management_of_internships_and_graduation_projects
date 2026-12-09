"""Service xuất báo cáo CSV UTF-8 BOM theo phạm vi khoa/đào tạo (UC-33, UC-35)."""

import csv
import io

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.academic.offering_scope import offering_visibility_sql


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


def export_internships_csv(db, principal, offering_id=None, include_archived=False):
    scope = _scope_clause(principal)
    vis_sql = offering_visibility_sql(
        "o", offering_id=offering_id, include_archived=include_archived
    )
    params: dict = {"actor": principal.user_id}
    if offering_id is not None:
        params["offering_id"] = offering_id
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
                WHERE {scope} AND {vis_sql}
                ORDER BY o.name, sc.code, sp.student_code"""
        ),
        params,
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


def export_thesis_progress_csv(db, principal, offering_id=None, include_archived=False):
    scope = _scope_clause(principal)
    vis_sql = offering_visibility_sql(
        "o", offering_id=offering_id, include_archived=include_archived
    )
    params: dict = {"actor": principal.user_id}
    if offering_id is not None:
        params["offering_id"] = offering_id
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
                WHERE ta.status = 'ACTIVE' AND {scope} AND {vis_sql}
                GROUP BY sp.student_code, sp.full_name, sc.code, o.name,
                         t.title, adv.full_name, ta.defense_eligibility
                ORDER BY o.name, sc.code, sp.student_code"""
        ),
        params,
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


def export_grades_csv(db, principal, offering_id=None, include_archived=False):
    scope = _scope_clause(principal)
    vis_sql = offering_visibility_sql(
        "o", offering_id=offering_id, include_archived=include_archived
    )
    params: dict = {"actor": principal.user_id}
    if offering_id is not None:
        params["offering_id"] = offering_id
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
                WHERE fg.is_current = true AND {scope} AND {vis_sql}
                ORDER BY o.name, sc.code, sp.student_code"""
        ),
        params,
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


def get_clo_plo_report(db, principal, offering_id=None, include_archived=False):
    scope = _scope_clause(principal)
    params: dict = {"actor": principal.user_id}
    off_filter = " AND " + offering_visibility_sql(
        "o", offering_id=offering_id, include_archived=include_archived
    )
    if offering_id is not None:
        params["offering_id"] = offering_id

    rows = (
        db.execute(
            text(
                f"""SELECT sp.student_code, sp.full_name AS student_name, sc.code AS class_code,
                           o.id AS offering_id, o.name AS offering_name,
                           fg.final_display_score, fg.letter_grade, fg.gpa_4,
                           fg.grade_status, fg.clo_scores_json, ce.status AS enrollment_status
                    FROM final_grades fg
                    JOIN course_enrollments ce ON ce.id = fg.enrollment_id
                    JOIN course_offerings o ON o.id = ce.offering_id
                    JOIN student_profiles sp ON sp.user_id = ce.student_id
                    JOIN student_classes sc ON sc.id = sp.class_id
                    WHERE fg.is_current = true AND {scope} {off_filter}
                    ORDER BY o.name, sc.code, sp.student_code"""
            ),
            params,
        )
        .mappings()
        .all()
    )

    students = []
    clo_totals: dict[str, dict] = {}
    plo_totals: dict[str, dict] = {}
    for r in rows:
        clo_json = r["clo_scores_json"] if isinstance(r["clo_scores_json"], dict) else {}
        clos = clo_json.get("clos") if isinstance(clo_json.get("clos"), dict) else {}
        overall_pct = clo_json.get("overall_attainment_pct", 0.0)
        students.append(
            {
                "student_code": r["student_code"],
                "student_name": r["student_name"],
                "class_code": r["class_code"],
                "offering_id": str(r["offering_id"]),
                "offering_name": r["offering_name"],
                "final_display_score": float(r["final_display_score"])
                if r["final_display_score"] is not None
                else None,
                "letter_grade": r["letter_grade"],
                "gpa_4": float(r["gpa_4"]) if r["gpa_4"] is not None else None,
                "grade_status": r["grade_status"],
                "enrollment_status": r["enrollment_status"],
                "overall_attainment_pct": overall_pct,
                "clos": clos,
            }
        )
        for clo_code, cdata in clos.items():
            if not isinstance(cdata, dict):
                continue
            ct = clo_totals.setdefault(
                clo_code,
                {
                    "clo": clo_code,
                    "plo": cdata.get("plo", "PLO_OTHER"),
                    "label": cdata.get("label", clo_code),
                    "sum_pct": 0.0,
                    "count": 0,
                    "achieved_count": 0,
                },
            )
            pct = float(cdata.get("attainment_pct", 0.0))
            ct["sum_pct"] += pct
            ct["count"] += 1
            if cdata.get("achieved"):
                ct["achieved_count"] += 1

            plo = cdata.get("plo", "PLO_OTHER")
            pt = plo_totals.setdefault(plo, {"plo": plo, "sum_pct": 0.0, "count": 0, "achieved_count": 0})
            pt["sum_pct"] += pct
            pt["count"] += 1
            if cdata.get("achieved"):
                pt["achieved_count"] += 1

    clo_summary = [
        {
            "clo": v["clo"],
            "plo": v["plo"],
            "label": v["label"],
            "avg_attainment_pct": round(v["sum_pct"] / v["count"], 2) if v["count"] else 0.0,
            "student_count": v["count"],
            "achieved_count": v["achieved_count"],
        }
        for v in sorted(clo_totals.values(), key=lambda x: x["clo"])
    ]
    plo_summary = [
        {
            "plo": v["plo"],
            "avg_attainment_pct": round(v["sum_pct"] / v["count"], 2) if v["count"] else 0.0,
            "sample_count": v["count"],
            "achieved_count": v["achieved_count"],
        }
        for v in sorted(plo_totals.values(), key=lambda x: x["plo"])
    ]
    return {
        "total_students": len(students),
        "students": students,
        "clo_summary": clo_summary,
        "plo_summary": plo_summary,
    }


def export_clo_plo_csv(db, principal, offering_id=None, include_archived=False):
    report = get_clo_plo_report(
        db, principal, offering_id=offering_id, include_archived=include_archived
    )
    rows = []
    for st in report["students"]:
        clo_details = "; ".join(
            f"{code}: {info.get('attainment_pct', 0)}% ({info.get('plo', '')})"
            for code, info in sorted(st["clos"].items())
        )
        rows.append(
            [
                st["student_code"],
                st["student_name"],
                st["class_code"],
                st["offering_name"],
                st["final_display_score"] if st["final_display_score"] is not None else "",
                st["letter_grade"] or "",
                st["enrollment_status"],
                st["overall_attainment_pct"],
                clo_details,
            ]
        )
    return _to_csv_bytes(
        [
            "Mã SV",
            "Họ tên",
            "Lớp",
            "Đợt học phần",
            "Điểm tổng kết",
            "Điểm chữ",
            "Trạng thái HP",
            "Tỷ lệ đạt CLO (%)",
            "Chi tiết từng CLO",
        ],
        rows,
    )
