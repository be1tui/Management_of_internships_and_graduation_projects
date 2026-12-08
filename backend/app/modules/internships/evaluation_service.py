import json

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.core.security import now
from app.modules.internships import placement_service as placements
from app.modules.internships.grading_protection import assert_source_mutable


def verify(db, principal, evaluation_id, payload):
    lock_actor(db, principal)
    pid = db.scalar(
        text("SELECT placement_id FROM company_evaluations WHERE id=:id"), {"id": evaluation_id}
    )
    if pid is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phiếu đánh giá")
    initial = placements.placement(db, principal, pid, "faculty")
    db.execute(
        text("SELECT id FROM users WHERE id=:id FOR KEY SHARE"), {"id": initial["student_id"]}
    )
    parent = placements.placement(db, principal, pid, "faculty", lock=True)
    assert_source_mutable(db, pid, parent["enrollment_id"])
    if (
        parent["source"] not in {"EXTERNAL", "PARTNER"}
        or parent["status"] != "ACTIVE"
        or parent["enrollment_status"] != "ACTIVE"
        or parent["offering_status"] not in {"OPEN", "ACTIVE"}
    ):
        raise DomainError(
            409, "EVALUATION_STATE", "Phiếu không nằm trong lượt thực tập đang được xử lý"
        )
    sid = db.scalar(
        text(
            "SELECT id FROM internship_submissions WHERE placement_id=:id ORDER BY version DESC LIMIT 1"
        ),
        {"id": pid},
    )
    if sid is None:
        raise DomainError(409, "SUBMISSION_REQUIRED", "Cần bộ hồ sơ cuối kỳ gắn với phiếu này")
    before = placements.submission(db, sid, "faculty")
    evaluation = before["company_evaluation"]
    if (
        not evaluation
        or evaluation["id"] != evaluation_id
        or evaluation["revision"] != payload.expected_revision
        or before["revision"] != payload.expected_submission_revision
    ):
        raise DomainError(
            409,
            "STALE_EVALUATION",
            "Phiếu hoặc phiên bản hồ sơ đã thay đổi; tải lại trước khi xác minh",
        )
    db.execute(
        text("SELECT id FROM company_evaluations WHERE id=:id FOR UPDATE"), {"id": evaluation_id}
    )
    if before["status"] != "VERIFIED" or evaluation["status"] not in {"PENDING", "SUBMITTED"}:
        raise DomainError(
            409,
            "EVALUATION_STATE",
            "Chỉ đối chiếu phiếu chờ xác minh của bộ hồ sơ đã đạt; phiếu đã kết luận không được ghi đè",
        )
    signed = (
        db.execute(
            text("SELECT * FROM files WHERE id=:id FOR UPDATE"),
            {"id": evaluation["signed_file_id"]},
        )
        .mappings()
        .one()
    )
    if payload.decision == "VERIFIED":
        is_enterprise_owner = bool(
            db.scalar(
                text(
                    "SELECT EXISTS(SELECT 1 FROM enterprise_members em WHERE em.enterprise_id=:eid AND em.user_id=:uid AND em.active=true)"
                ),
                {"eid": parent["enterprise_id"], "uid": signed["owner_id"]},
            )
        )
        if signed["owner_id"] == parent["student_id"]:
            if signed["status"] != "READY" or signed["scanned_at"] is None:
                raise DomainError(
                    409, "FILE_NOT_READY", "Phiếu ký không còn chính chủ hoặc chưa quét đạt"
                )
        elif not is_enterprise_owner or signed["status"] != "READY":
            raise DomainError(
                409, "FILE_NOT_READY", "Phiếu ký không còn chính chủ hoặc chưa quét đạt"
            )
        if (
            signed["mime_type"]
            not in {
                "application/pdf",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "image/png",
                "image/jpeg",
            }
            or signed["size_bytes"] > 15 * 1024 * 1024
        ):
            raise DomainError(
                422, "EVALUATION_FILE_TYPE", "Phiếu ký phải đúng định dạng và tối đa15MiB"
            )
    verify_rubric = None
    if payload.rubric_json is not None or payload.rubric_items is not None:
        verify_rubric = dict(payload.rubric_json or {})
        if payload.rubric_items is not None:
            verify_rubric["items"] = [i.model_dump() for i in payload.rubric_items]
    db.execute(
        text("""UPDATE company_evaluations SET status=:status,score=:score,evaluator_name=:name,
        verified_by=:actor,verified_at=:verified_at,
        rubric_json=COALESCE(CAST(:rubric AS jsonb), rubric_json) WHERE id=:id"""),
        {
            "id": evaluation_id,
            "status": payload.decision,
            "score": payload.score if payload.decision == "VERIFIED" else None,
            "name": payload.evaluator_name if payload.decision == "VERIFIED" else None,
            "actor": principal.user_id if payload.decision == "VERIFIED" else None,
            "verified_at": now() if payload.decision == "VERIFIED" else None,
            "rubric": json.dumps(verify_rubric) if verify_rubric is not None else None,
        },
    )
    after = {
        "status": payload.decision,
        "score": str(payload.score) if payload.score is not None else None,
        "evaluator_name": payload.evaluator_name,
        "submission_id": str(sid),
    }
    params = {
        "id": evaluation_id,
        "action": payload.decision,
        "actor": principal.user_id,
        "reason": payload.reason,
        "before": json.dumps(
            {"status": evaluation["status"], "score": evaluation["score"]}, default=str
        ),
        "after": json.dumps(after),
    }
    db.execute(
        text("""INSERT INTO approval_events(entity_type,entity_id,entity_version_id,action,actor_id,reason,before_json,after_json)
        VALUES('company_evaluations',:id,:sid,:action,:actor,:reason,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {**params, "sid": sid},
    )
    placements.audit(
        db,
        principal,
        "company_evaluations",
        evaluation_id,
        "COMPANY_FORM_REVIEWED",
        {**after, "reason": payload.reason, "before_status": evaluation["status"]},
    )
    if payload.decision == "CHANGES_REQUESTED":
        db.execute(
            text(
                "UPDATE internship_submissions SET status='CHANGES_REQUESTED',review_note=:reason,reviewed_by=:actor,reviewed_at=now() WHERE id=:id"
            ),
            {"id": sid, "reason": payload.reason, "actor": principal.user_id},
        )
        db.execute(
            text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
            VALUES('internship_submissions',:sid,'CHANGES_REQUESTED',:actor,:reason,'{"status":"VERIFIED"}'::jsonb,'{"status":"CHANGES_REQUESTED"}'::jsonb)"""),
            {"sid": sid, "actor": principal.user_id, "reason": payload.reason},
        )
        placements.audit(
            db,
            principal,
            "internship_submissions",
            sid,
            "COMPANY_FORM_REVISION_REQUIRED",
            {
                "status": "CHANGES_REQUESTED",
                "evaluation_id": str(evaluation_id),
                "reason": payload.reason,
            },
        )
    db.execute(
        text("""INSERT INTO notifications(recipient_id,type,subject,payload_json)
        VALUES(:uid,'COMPANY_FORM_REVIEWED','Phiếu đánh giá doanh nghiệp đã được đối chiếu',CAST(:payload AS jsonb))"""),
        {
            "uid": parent["student_id"],
            "payload": json.dumps(
                {
                    "evaluation_id": str(evaluation_id),
                    "submission_id": str(sid),
                    "status": payload.decision,
                }
            ),
        },
    )
    result = placements.submission(db, sid, "faculty")["company_evaluation"]
    db.commit()
    return result


def submit_company_evaluation(db, principal, placement_id, payload):
    lock_actor(db, principal)
    placement = (
        db.execute(
            text(
                """SELECT p.*, e.student_id, e.offering_id, e.status AS enrollment_status
                FROM internship_placements p
                JOIN course_enrollments e ON e.id=p.enrollment_id
                WHERE p.id=:pid
                FOR UPDATE OF p"""
            ),
            {"pid": placement_id},
        )
        .mappings()
        .first()
    )
    if placement is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy lượt thực tập")

    member = (
        db.execute(
            text(
                """SELECT em.id, em.member_role, u.username
                FROM enterprise_members em
                JOIN users u ON u.id=em.user_id
                WHERE em.enterprise_id=:eid AND em.user_id=:uid AND em.active=TRUE"""
            ),
            {"eid": placement["enterprise_id"], "uid": principal.user_id},
        )
        .mappings()
        .first()
    )
    if member is None or member["member_role"] == "VIEWER":
        raise DomainError(403, "FORBIDDEN", "Bạn không có quyền nộp đánh giá cho doanh nghiệp này")
    if placement["status"] != "ACTIVE":
        raise DomainError(409, "PLACEMENT_NOT_ACTIVE", "Lượt thực tập không ở trạng thái ACTIVE")

    if db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM company_evaluations
                WHERE placement_id=:pid AND status IN ('SUBMITTED','VERIFIED')
            )"""
        ),
        {"pid": placement_id},
    ):
        raise DomainError(
            409,
            "EVALUATION_ALREADY_SUBMITTED",
            "Doanh nghiệp đã nộp phiếu đánh giá cho lượt thực tập này",
        )

    signed_file_id = payload.signed_file_id
    if signed_file_id is None:
        raise DomainError(
            422, "EVALUATION_FILE_REQUIRED", "Cần cung cấp signed_file_id hợp lệ ở trạng thái READY"
        )
    f = (
        db.execute(
            text(
                """SELECT id, owner_id, status, mime_type, size_bytes
                FROM files WHERE id=:fid"""
            ),
            {"fid": signed_file_id},
        )
        .mappings()
        .first()
    )
    if f is None or f["status"] != "READY":
        raise DomainError(422, "EVALUATION_FILE_NOT_READY", "Tệp phiếu đánh giá chưa sẵn sàng")
    if f["owner_id"] not in (principal.user_id, placement["student_id"]):
        raise DomainError(403, "FORBIDDEN", "Không có quyền dùng tệp phiếu đánh giá này")

    rubric_data = dict(payload.rubric_json or {})
    if payload.rubric_items is not None:
        rubric_data["items"] = [i.model_dump() for i in payload.rubric_items]
    if payload.outstanding_achievements is not None:
        rubric_data["outstanding_achievements"] = payload.outstanding_achievements
    if payload.limitations is not None:
        rubric_data["limitations"] = payload.limitations

    row = dict(
        db.execute(
            text(
                """INSERT INTO company_evaluations(
                    placement_id, score, signed_file_id, evaluator_name, evaluator_notes, rubric_json, status
                ) VALUES(
                    :pid, :score, :fid, :name, :notes, CAST(:rubric AS jsonb), 'SUBMITTED'
                ) RETURNING *"""
            ),
            {
                "pid": placement_id,
                "score": payload.score,
                "fid": signed_file_id,
                "name": member["username"],
                "notes": payload.evaluator_notes,
                "rubric": json.dumps(rubric_data),
            },
        )
        .mappings()
        .one()
    )
    placements.audit(
        db,
        principal,
        "company_evaluations",
        row["id"],
        "COMPANY_EVALUATION_SUBMITTED",
        {"placement_id": str(placement_id), "score": str(payload.score)},
    )
    db.execute(
        text(
            """INSERT INTO notifications(recipient_id, type, subject, payload_json)
            VALUES(:uid, 'COMPANY_EVALUATION_SUBMITTED', 'Doanh nghiệp đã gửi đánh giá thực tập', CAST(:payload AS jsonb))"""
        ),
        {
            "uid": placement["student_id"],
            "payload": json.dumps(
                {"placement_id": str(placement_id), "evaluation_id": str(row["id"])}
            ),
        },
    )
    db.commit()
    return row
