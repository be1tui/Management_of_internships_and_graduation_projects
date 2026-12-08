"""Định dạng Biên bản chấm ĐATN chính thức Mẫu 17 ĐH Vinh & chuyển điểm sang chữ."""

from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.permissions import Principal
from app.modules.internships.external_service import faculty_scope

_DIGIT_WORDS = [
    "không",
    "một",
    "hai",
    "ba",
    "bốn",
    "năm",
    "sáu",
    "bảy",
    "tám",
    "chín",
]


def score_to_vietnamese_words(value: float | Decimal | str | None) -> str:
    """Chuyển đổi điểm số hệ 10 (0.0..10.0) sang chuỗi chữ tiếng Việt chuẩn biên bản."""
    if value is None:
        return "Chưa có điểm"
    dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if dec < 0 or dec > 10:
        raise ValueError("Điểm phải nằm trong khoảng 0..10")

    normalized = f"{dec:.2f}".rstrip("0").rstrip(".")
    if "." not in normalized:
        int_part = int(normalized)
        word = "Mười" if int_part == 10 else _DIGIT_WORDS[int_part].capitalize()
        return word

    int_str, frac_str = normalized.split(".", 1)
    int_val = int(int_str)
    prefix = "Mười" if int_val == 10 else _DIGIT_WORDS[int_val].capitalize()
    frac_words: list[str] = []
    for idx, ch in enumerate(frac_str):
        d = int(ch)
        if idx > 0 and d == 5 and int(frac_str[idx - 1]) >= 1:
            frac_words.append("lăm")
        else:
            frac_words.append(_DIGIT_WORDS[d])
    return f"{prefix} phẩy {' '.join(frac_words)}"


def get_official_minutes(db: Session, principal: Principal, schedule_id: UUID) -> dict:
    row = (
        db.execute(
            text(
                """SELECT
                    ds.id, ds.panel_id, ds.assignment_id, ds.room, ds.start_at, ds.end_at, ds.status,
                    dp.name AS panel_name, dp.location AS panel_location, dp.offering_id,
                    o.name AS offering_name, o.faculty_id, f.name AS faculty_name,
                    t.academic_year, t.semester,
                    ce.student_id, sp.student_code, sp.full_name AS student_name, sc.code AS class_code,
                    tp.title AS topic_title,
                    ta.advisor_id, adv.full_name AS advisor_name, adv.staff_code AS advisor_code,
                    ae.score AS advisor_score, ae.defense_recommendation AS advisor_recommendation,
                    ae.rubric_json->>'comments' AS advisor_comments,
                    ra.reviewer_id, rev.full_name AS reviewer_name, rev.staff_code AS reviewer_code,
                    re.score AS reviewer_score, re.conclusion AS reviewer_conclusion,
                    re.comments AS reviewer_comments,
                    dm.id AS minutes_id, dm.conclusion AS minutes_conclusion,
                    dm.notes AS minutes_notes, dm.attendance_json, dm.confirmed_at
                FROM defense_schedules ds
                JOIN defense_panels dp ON dp.id = ds.panel_id
                JOIN course_offerings o ON o.id = dp.offering_id
                JOIN faculties f ON f.id = o.faculty_id
                JOIN academic_terms t ON t.id = o.term_id
                JOIN thesis_assignments ta ON ta.id = ds.assignment_id
                JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                JOIN student_profiles sp ON sp.user_id = ce.student_id
                JOIN student_classes sc ON sc.id = sp.class_id
                JOIN thesis_topics tp ON tp.id = ta.topic_id
                JOIN staff_profiles adv ON adv.user_id = ta.advisor_id
                LEFT JOIN advisor_evaluations ae ON ae.assignment_id = ta.id
                LEFT JOIN LATERAL (
                    SELECT ra2.*
                    FROM reviewer_assignments ra2
                    WHERE ra2.assignment_id = ta.id AND ra2.status <> 'CANCELLED'
                    ORDER BY ra2.assigned_at DESC, ra2.id DESC
                    LIMIT 1
                ) ra ON TRUE
                LEFT JOIN staff_profiles rev ON rev.user_id = ra.reviewer_id
                LEFT JOIN reviewer_evaluations re ON re.reviewer_assignment_id = ra.id
                LEFT JOIN defense_minutes dm ON dm.schedule_id = ds.id
                WHERE ds.id = :sid"""
            ),
            {"sid": schedule_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy lịch bảo vệ")

    is_allowed = (
        principal.has_role("TRAINING")
        or (principal.has_role("STUDENT") and row["student_id"] == principal.user_id)
        or (
            principal.has_role("FACULTY")
            and bool(
                db.scalar(
                    text(
                        "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
                        + faculty_scope("o")
                        + ")"
                    ),
                    {"oid": row["offering_id"], "actor": principal.user_id},
                )
            )
        )
        or (
            principal.has_role("PANEL")
            and bool(
                db.scalar(
                    text(
                        "SELECT EXISTS(SELECT 1 FROM panel_members WHERE panel_id=:pid AND staff_id=:uid AND active=true)"
                    ),
                    {"pid": row["panel_id"], "uid": principal.user_id},
                )
            )
        )
    )
    if not is_allowed:
        raise DomainError(403, "FORBIDDEN", "Không có quyền truy cập biên bản bảo vệ này")

    members = [
        dict(m)
        for m in db.execute(
            text(
                """SELECT pm.id, pm.staff_id, pm.role, sp.full_name, sp.staff_code
                FROM panel_members pm
                JOIN staff_profiles sp ON sp.user_id = pm.staff_id
                WHERE pm.panel_id = :pid AND pm.active = true
                ORDER BY CASE pm.role
                    WHEN 'CHAIR' THEN 1
                    WHEN 'SECRETARY' THEN 2
                    WHEN 'REVIEWER' THEN 3
                    ELSE 4
                END, sp.full_name"""
            ),
            {"pid": row["panel_id"]},
        ).mappings()
    ]

    scores = [
        dict(s)
        for s in db.execute(
            text(
                """SELECT cs.id, cs.member_id, cs.final_score, cs.status, cs.notes, cs.submitted_at,
                    pm.staff_id, pm.role AS member_role, sp.full_name AS member_name, sp.staff_code
                FROM council_scores cs
                JOIN panel_members pm ON pm.id = cs.member_id
                JOIN staff_profiles sp ON sp.user_id = pm.staff_id
                WHERE cs.schedule_id = :sid
                ORDER BY CASE pm.role
                    WHEN 'CHAIR' THEN 1
                    WHEN 'SECRETARY' THEN 2
                    WHEN 'REVIEWER' THEN 3
                    ELSE 4
                END, sp.full_name"""
            ),
            {"sid": schedule_id},
        ).mappings()
    ]

    confirmed_vals = [
        Decimal(str(s["final_score"])) for s in scores if s["status"] == "CONFIRMED" and s["final_score"] is not None
    ]
    if not confirmed_vals:
        confirmed_vals = [Decimal(str(s["final_score"])) for s in scores if s["final_score"] is not None]
    avg_score = None
    if confirmed_vals:
        avg_score = (sum(confirmed_vals) / Decimal(len(confirmed_vals))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    return {
        "template_code": "MAU_17_DHV",
        "institution_name": "TRƯỜNG ĐẠI HỌC VINH",
        "course_name": "Thực tập và Đồ án tốt nghiệp (12 tín chỉ · SWE30021 / INFa73328)",
        "schedule_id": row["id"],
        "offering_name": row["offering_name"],
        "faculty_name": row["faculty_name"],
        "academic_year": row["academic_year"],
        "semester": row["semester"],
        "panel_name": row["panel_name"],
        "location": row["panel_location"],
        "room": row["room"],
        "start_at": row["start_at"],
        "end_at": row["end_at"],
        "schedule_status": row["status"],
        "student": {
            "student_code": row["student_code"],
            "full_name": row["student_name"],
            "class_code": row["class_code"],
        },
        "topic_title": row["topic_title"],
        "advisor": {
            "full_name": row["advisor_name"],
            "staff_code": row["advisor_code"],
            "score": float(row["advisor_score"]) if row["advisor_score"] is not None else None,
            "recommendation": row["advisor_recommendation"],
            "comments": row["advisor_comments"],
        },
        "reviewer": (
            {
                "full_name": row["reviewer_name"],
                "staff_code": row["reviewer_code"],
                "score": float(row["reviewer_score"]) if row["reviewer_score"] is not None else None,
                "conclusion": row["reviewer_conclusion"],
                "comments": row["reviewer_comments"],
            }
            if row["reviewer_id"]
            else None
        ),
        "members": members,
        "scores": [
            {
                **s,
                "final_score": float(s["final_score"]) if s["final_score"] is not None else None,
            }
            for s in scores
        ],
        "average_score": float(avg_score) if avg_score is not None else None,
        "average_score_words": score_to_vietnamese_words(avg_score),
        "minutes": (
            {
                "id": row["minutes_id"],
                "conclusion": row["minutes_conclusion"],
                "notes": row["minutes_notes"],
                "attendance_json": row["attendance_json"] or {},
                "confirmed_at": row["confirmed_at"],
            }
            if row["minutes_id"]
            else None
        ),
        "signatures": [
            {"role": "CHAIR", "title": "CHỦ TỊCH HỘI ĐỒNG"},
            {"role": "SECRETARY", "title": "THƯ KÝ HỘI ĐỒNG"},
            {"role": "ADVISOR", "title": "GIẢNG VIÊN HƯỚNG DẪN"},
            {"role": "REVIEWER", "title": "GIẢNG VIÊN PHẢN BIỆN"},
        ],
    }
