import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.permissions import Principal, lock_actor
from app.core.security import now
from app.modules.auth.service import audit
from app.modules.grades.schemas import GradeAppealCreate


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

    grade["policy_snapshot"] = policy_snapshot
    grade["passed"] = score >= threshold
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
