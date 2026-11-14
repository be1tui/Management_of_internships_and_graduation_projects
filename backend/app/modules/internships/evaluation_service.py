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
        parent["source"] != "EXTERNAL"
        or parent["status"] != "ACTIVE"
        or parent["enrollment_status"] != "ACTIVE"
        or parent["offering_status"] not in {"OPEN", "ACTIVE"}
    ):
        raise DomainError(
            409, "EVALUATION_STATE", "Phiếu không nằm trong lượt thực tập tự tìm đang được xử lý"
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
    if before["status"] != "VERIFIED" or evaluation["status"] != "PENDING":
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
        if (
            signed["owner_id"] != parent["student_id"]
            or signed["status"] != "READY"
            or signed["scanned_at"] is None
        ):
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
    db.execute(
        text("""UPDATE company_evaluations SET status=:status,score=:score,evaluator_name=:name,
        verified_by=:actor,verified_at=:verified_at WHERE id=:id"""),
        {
            "id": evaluation_id,
            "status": payload.decision,
            "score": payload.score if payload.decision == "VERIFIED" else None,
            "name": payload.evaluator_name if payload.decision == "VERIFIED" else None,
            "actor": principal.user_id if payload.decision == "VERIFIED" else None,
            "verified_at": now() if payload.decision == "VERIFIED" else None,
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
