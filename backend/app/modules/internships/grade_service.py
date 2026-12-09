import json

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.academic.catalog_changes import with_revision
from app.modules.academic.offering_scope import ensure_offering_writable
from app.modules.files import service as files
from app.modules.internships import placement_service as placements
from app.modules.internships.grading_protection import assert_source_mutable
from app.modules.internships.submission_schemas import InternshipGradeCorrection


def active_policy(db, offering_id, lock=False):
    row = (
        db.execute(
            text(
                "SELECT * FROM grading_policies WHERE offering_id=:id AND status='ACTIVE'"
                + (" FOR UPDATE" if lock else "")
            ),
            {"id": offering_id},
        )
        .mappings()
        .first()
    )
    return with_revision("grading_policies", row) if row else None


def approve(db, principal, placement_id, payload):
    lock_actor(db, principal)
    initial = placements.placement(db, principal, placement_id, "faculty")
    if initial["student_id"] == principal.user_id:
        raise DomainError(403, "SELF_GRADING_FORBIDDEN", "Không tự phê duyệt điểm của chính mình")
    db.execute(
        text("SELECT id FROM users WHERE id=:id FOR KEY SHARE"), {"id": initial["student_id"]}
    )
    parent = placements.placement(db, principal, placement_id, "faculty", lock=True)
    ensure_offering_writable(db, parent["offering_id"])
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM internship_grades WHERE placement_id=:id AND status='APPROVED')"
        ),
        {"id": placement_id},
    ):
        raise DomainError(
            409,
            "GRADE_ALREADY_APPROVED",
            "Lượt thực tập đã có điểm được duyệt; cần quy trình đính chính riêng",
        )
    assert_source_mutable(db, placement_id, parent["enrollment_id"])
    policy = active_policy(db, parent["offering_id"], lock=True)
    if policy is None:
        raise DomainError(409, "POLICY_REQUIRED", "Đợt chưa có chính sách điểm ACTIVE để phê duyệt")
    if policy["effective_at"] is None:
        raise DomainError(409, "POLICY_REQUIRED", "Chính sách chưa có thời điểm hiệu lực")
    from app.core.security import now

    if policy["effective_at"] > now():
        raise DomainError(409, "POLICY_NOT_EFFECTIVE", "Chính sách chưa đến thời điểm hiệu lực")
    if policy["revision"] != payload.expected_policy_revision:
        raise DomainError(
            409, "STALE_POLICY", "Chính sách đã thay đổi; tải lại trước khi chấm điểm"
        )
    current = placements.enriched(db, parent, "faculty")
    if current["revision"] != payload.expected_revision:
        raise DomainError(
            409,
            "STALE_PLACEMENT",
            "Lượt thực tập hoặc nguồn điểm đã thay đổi; tải lại trước khi duyệt",
        )
    if (
        parent["source"] not in {"EXTERNAL", "PARTNER"}
        or parent["status"] != "ACTIVE"
        or parent["enrollment_status"] != "ACTIVE"
        or parent["offering_status"] not in {"OPEN", "ACTIVE"}
    ):
        raise DomainError(
            409, "GRADE_STATE", "Lượt thực tập không còn cho phép phê duyệt điểm"
        )
    submission = current["submission"]
    evaluation = current["company_evaluation"]
    eval_valid = (
        evaluation is not None
        and evaluation["score"] is not None
        and evaluation["status"] == "VERIFIED"
        and evaluation["verified_by"] is not None
        and evaluation["verified_at"] is not None
    )
    if (
        not submission
        or submission["status"] != "VERIFIED"
        or not submission["evidences"]
        or not eval_valid
    ):
        raise DomainError(
            409,
            "GRADE_SOURCE_INCOMPLETE",
            "Báo cáo và phiếu DN hiện tại phải được xác minh đầy đủ trước khi duyệt điểm TT",
        )
    db.execute(
        text("SELECT id FROM internship_submissions WHERE id=:id FOR UPDATE"),
        {"id": submission["id"]},
    )
    db.execute(
        text("SELECT id FROM company_evaluations WHERE id=:id FOR UPDATE"), {"id": evaluation["id"]}
    )
    file_ids = {submission["report_file_id"], evaluation["signed_file_id"]}
    file_ids.update(ev["file_id"] for ev in submission["evidences"] if ev["file_id"])
    for file_id in sorted(file_ids, key=str):
        row = (
            db.execute(text("SELECT * FROM files WHERE id=:id FOR UPDATE"), {"id": file_id})
            .mappings()
            .one()
        )
        is_enterprise_eval_file = (
            file_id == evaluation["signed_file_id"]
            and row["owner_id"] != parent["student_id"]
            and bool(
                db.scalar(
                    text(
                        "SELECT EXISTS(SELECT 1 FROM enterprise_members em WHERE em.enterprise_id=:eid AND em.user_id=:uid AND em.active=true)"
                    ),
                    {"eid": parent["enterprise_id"], "uid": row["owner_id"]},
                )
            )
        )
        if is_enterprise_eval_file:
            if row["status"] != "READY":
                raise DomainError(
                    409, "FILE_NOT_READY", "Phiếu đánh giá DN không ở trạng thái READY"
                )
        elif (
            row["owner_id"] != parent["student_id"]
            or row["status"] != "READY"
            or row["scanned_at"] is None
        ):
            raise DomainError(
                409, "FILE_NOT_READY", "Tài liệu nguồn không còn chính chủ hoặc chưa quét đạt"
            )
        try:
            files.checked_content(row)
        except Exception as exc:
            raise DomainError(
                503,
                "GRADE_FILE_UNAVAILABLE",
                "Không đọc được đúng bytes/checksum tài liệu nguồn; chưa phê duyệt điểm",
            ) from exc
    grade = dict(
        db.execute(
            text("""INSERT INTO internship_grades(placement_id,company_evaluation_id,score,approver_id,status,approved_at)
        VALUES(:pid,:eid,:score,:actor,'APPROVED',now()) RETURNING *"""),
            {
                "pid": placement_id,
                "eid": evaluation["id"],
                "score": payload.score,
                "actor": principal.user_id,
            },
        )
        .mappings()
        .one()
    )
    snapshot = {
        "grade_id": str(grade["id"]),
        "score": str(grade["score"]),
        "placement_id": str(placement_id),
        "submission_id": str(submission["id"]),
        "submission_version": submission["version"],
        "submission_revision": submission["revision"],
        "evaluation_id": str(evaluation["id"]),
        "evaluation_revision": evaluation["revision"],
        "company_score": str(evaluation["score"]),
        "policy_snapshot": {key: value for key, value in policy.items() if key != "revision"},
        "policy_revision": policy["revision"],
        "reason": payload.reason,
        "status": "APPROVED",
    }
    placements.audit(
        db, principal, "internship_grades", grade["id"], "INTERNSHIP_GRADE_APPROVED", snapshot
    )
    db.execute(
        text("""INSERT INTO approval_events(entity_type,entity_id,entity_version_id,action,actor_id,reason,after_json)
        VALUES('internship_grades',:id,:sid,'APPROVED',:actor,:reason,CAST(:after AS jsonb))"""),
        {
            "id": grade["id"],
            "sid": submission["id"],
            "actor": principal.user_id,
            "reason": payload.reason,
            "after": json.dumps(snapshot, default=str),
        },
    )
    db.execute(
        text("""INSERT INTO notifications(recipient_id,type,subject,payload_json)
        VALUES(:uid,'INTERNSHIP_GRADE_APPROVED','Điểm thực tập đã được phê duyệt nội bộ',CAST(:payload AS jsonb))"""),
        {
            "uid": parent["student_id"],
            "payload": json.dumps(
                {
                    "grade_id": str(grade["id"]),
                    "placement_id": str(placement_id),
                    "status": "APPROVED",
                }
            ),
        },
    )
    result = {**grade, "approval_source": json.loads(json.dumps(snapshot, default=str))}
    db.commit()
    return result


def history(db, principal, placement_id, page):
    placements.placement(db, principal, placement_id, "faculty")
    total = db.scalar(
        text("SELECT count(*) FROM internship_grades WHERE placement_id=:id"), {"id": placement_id}
    )
    rows = db.execute(
        text("""SELECT g.*,COALESCE(st.full_name,u.username::text) approver_name,a.after_json approval_source FROM internship_grades g
        LEFT JOIN users u ON u.id=g.approver_id LEFT JOIN staff_profiles st ON st.user_id=g.approver_id
        LEFT JOIN audit_logs a ON a.entity='internship_grades' AND a.entity_id=g.id
            AND a.action IN ('INTERNSHIP_GRADE_APPROVED','INTERNSHIP_GRADE_CORRECTED')
        WHERE g.placement_id=:id ORDER BY g.created_at DESC,g.id DESC OFFSET :offset LIMIT :limit"""),
        {"id": placement_id, "offset": page.offset, "limit": page.page_size},
    ).mappings()
    return [dict(row) for row in rows], total


def correct(db, principal, placement_id, payload: InternshipGradeCorrection):
    lock_actor(db, principal)
    initial = placements.placement(db, principal, placement_id, "faculty")
    if initial["student_id"] == principal.user_id:
        raise DomainError(403, "SELF_GRADING_FORBIDDEN", "Không tự phê duyệt điểm của chính mình")
    db.execute(
        text("SELECT id FROM users WHERE id=:id FOR KEY SHARE"), {"id": initial["student_id"]}
    )
    parent = placements.placement(db, principal, placement_id, "faculty", lock=True)
    ensure_offering_writable(db, parent["offering_id"])
    current = placements.enriched(db, parent, "faculty")
    if current["revision"] != payload.expected_revision:
        raise DomainError(
            409,
            "STALE_PLACEMENT",
            "Điểm thực tập hoặc nguồn dữ liệu đã thay đổi; tải lại trước khi đính chính",
        )
    if (
        parent["source"] not in {"EXTERNAL", "PARTNER"}
        or parent["status"] != "ACTIVE"
        or parent["enrollment_status"] != "ACTIVE"
        or parent["offering_status"] not in {"OPEN", "ACTIVE"}
    ):
        raise DomainError(
            409, "GRADE_STATE", "Lượt thực tập không còn cho phép đính chính điểm"
        )
    grade = (
        db.execute(
            text(
                "SELECT * FROM internship_grades WHERE placement_id=:id AND status='APPROVED' FOR UPDATE"
            ),
            {"id": placement_id},
        )
        .mappings()
        .first()
    )
    if grade is None:
        raise DomainError(409, "GRADE_NOT_APPROVED", "Chưa có điểm thực tập được duyệt để đính chính")
    if grade["score"] == payload.score:
        raise DomainError(409, "GRADE_UNCHANGED", "Điểm đính chính phải khác điểm đã duyệt")
    if db.scalar(
        text(
            """SELECT EXISTS(SELECT 1 FROM final_grades
            WHERE enrollment_id=:id AND grade_status IN ('CALCULATED','APPROVED','LOCKED','PUBLISHED'))"""
        ),
        {"id": parent["enrollment_id"]},
    ):
        raise DomainError(
            409,
            "FINAL_GRADE_WORKFLOW_REQUIRED",
            "Bảng điểm tổng kết đã được tính hoặc duyệt; cần quy trình đính chính bảng điểm",
        )
    evaluation = (
        db.execute(
            text(
                """SELECT id,status FROM company_evaluations
                WHERE id=:id AND placement_id=:placement_id FOR UPDATE"""
            ),
            {"id": grade["company_evaluation_id"], "placement_id": placement_id},
        )
        .mappings()
        .first()
    )
    if evaluation is None or evaluation["status"] != "VERIFIED":
        raise DomainError(
            409,
            "GRADE_SOURCE_INCOMPLETE",
            "Phiếu doanh nghiệp của điểm hiện tại không còn VERIFIED",
        )
    approved_event = db.execute(
        text(
            """SELECT after_json FROM audit_logs
            WHERE entity='internship_grades' AND entity_id=:id
                AND action IN ('INTERNSHIP_GRADE_APPROVED','INTERNSHIP_GRADE_CORRECTED')
            ORDER BY created_at DESC,id DESC LIMIT 1"""
        ),
        {"id": grade["id"]},
    ).scalar_one_or_none()
    if (
        not isinstance(approved_event, dict)
        or approved_event.get("grade_id") != str(grade["id"])
        or approved_event.get("evaluation_id") != str(evaluation["id"])
    ):
        raise DomainError(
            409,
            "GRADE_SOURCE_SNAPSHOT_MISSING",
            "Không có snapshot phê duyệt gốc đầy đủ; không thể đính chính an toàn",
        )
    old_grade = dict(grade)
    superseded = db.execute(
        text(
            """UPDATE internship_grades SET status='SUPERSEDED'
            WHERE id=:id AND status='APPROVED' RETURNING id"""
        ),
        {"id": grade["id"]},
    ).first()
    if superseded is None:
        raise DomainError(409, "STALE_GRADE", "Điểm đã được thay đổi; tải lại trước khi đính chính")
    corrected = dict(
        db.execute(
            text(
                """INSERT INTO internship_grades
                (placement_id,company_evaluation_id,score,approver_id,status,approved_at)
                VALUES(:pid,:eid,:score,:actor,'APPROVED',now()) RETURNING *"""
            ),
            {
                "pid": placement_id,
                "eid": evaluation["id"],
                "score": payload.score,
                "actor": principal.user_id,
            },
        )
        .mappings()
        .one()
    )
    snapshot = {
        **approved_event,
        "grade_id": str(corrected["id"]),
        "previous_grade_id": str(old_grade["id"]),
        "previous_score": str(old_grade["score"]),
        "score": str(corrected["score"]),
        "correction_reason": payload.reason,
        "status": "APPROVED",
    }
    superseded_event = {
        "grade_id": str(old_grade["id"]),
        "placement_id": str(placement_id),
        "status": "SUPERSEDED",
        "score": str(old_grade["score"]),
        "superseded_by": str(corrected["id"]),
        "reason": payload.reason,
    }
    placements.audit(
        db,
        principal,
        "internship_grades",
        old_grade["id"],
        "INTERNSHIP_GRADE_SUPERSEDED",
        superseded_event,
    )
    placements.audit(
        db,
        principal,
        "internship_grades",
        corrected["id"],
        "INTERNSHIP_GRADE_CORRECTED",
        snapshot,
    )
    db.execute(
        text(
            """INSERT INTO approval_events
            (entity_type,entity_id,entity_version_id,action,actor_id,reason,before_json,after_json)
            VALUES('internship_grades',:id,:version,'SUPERSEDED',:actor,:reason,
                CAST(:before AS jsonb),CAST(:after AS jsonb))"""
        ),
        {
            "id": old_grade["id"],
            "version": old_grade["id"],
            "actor": principal.user_id,
            "reason": payload.reason,
            "before": json.dumps(approved_event, default=str),
            "after": json.dumps(superseded_event, default=str),
        },
    )
    db.execute(
        text(
            """INSERT INTO approval_events
            (entity_type,entity_id,entity_version_id,action,actor_id,reason,after_json)
            VALUES('internship_grades',:id,:version,'CORRECTED',:actor,:reason,CAST(:after AS jsonb))"""
        ),
        {
            "id": corrected["id"],
            "version": old_grade["id"],
            "actor": principal.user_id,
            "reason": payload.reason,
            "after": json.dumps(snapshot, default=str),
        },
    )
    db.execute(
        text(
            """INSERT INTO notifications(recipient_id,type,subject,payload_json)
            VALUES(:uid,'INTERNSHIP_GRADE_CORRECTED','Điểm thực tập đã được đính chính',CAST(:payload AS jsonb))"""
        ),
        {
            "uid": parent["student_id"],
            "payload": json.dumps(
                {
                    "grade_id": str(corrected["id"]),
                    "placement_id": str(placement_id),
                    "status": "APPROVED",
                }
            ),
        },
    )
    result = {**corrected, "approval_source": json.loads(json.dumps(snapshot, default=str))}
    db.commit()
    return result
