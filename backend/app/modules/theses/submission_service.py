"""Service cho Thesis Submissions, Advisor Evaluations & Reviewer Assignments (Phase 5C)."""

import json
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.ai.corpus import require_qa
from app.modules.ai.document import ParserError
from app.modules.ai.operations import maybe_enqueue_submission, maybe_index_verified_submission
from app.modules.ai.parser import QAParserSettings
from app.modules.ai.reports import require_verify
from app.modules.internships.external_service import faculty_scope
from app.modules.theses.assignment_service import _notify, get_assignment

SELECT_SUBMISSION = """
SELECT ts.*,
    v.revision_no,
    v.report_file_id,
    v.slide_file_id,
    v.product_url,
    v.github_url,
    v.commit_sha,
    v.submitted_at,
    rf.original_name report_file_name,
    rf.size_bytes report_size_bytes,
    sf.original_name slide_file_name
FROM thesis_submissions ts
LEFT JOIN thesis_submission_versions v ON v.id = ts.current_version_id
LEFT JOIN files rf ON rf.id = v.report_file_id
LEFT JOIN files sf ON sf.id = v.slide_file_id
"""


def _check_submission_read(db, principal, assignment):
    if principal.has_role("STUDENT") and assignment["student_id"] == principal.user_id:
        return
    if principal.has_role("ADVISOR") and assignment["advisor_id"] == principal.user_id:
        return
    if principal.has_role("FACULTY") and db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": assignment["offering_id"], "actor": principal.user_id},
    ):
        return
    if principal.has_role("REVIEWER") and db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM reviewer_assignments WHERE assignment_id=:aid AND reviewer_id=:uid AND status<>'CANCELLED')"
        ),
        {"aid": assignment["id"], "uid": principal.user_id},
    ):
        return
    raise DomainError(404, "NOT_FOUND", "Không tìm thấy bài nộp trong phạm vi của bạn")


def get_thesis_submission(db, principal, assignment_id):
    assignment = get_assignment(db, assignment_id)
    _check_submission_read(db, principal, assignment)
    row = (
        db.execute(
            text(SELECT_SUBMISSION + " WHERE ts.assignment_id=:aid"),
            {"aid": assignment_id},
        )
        .mappings()
        .first()
    )
    if not row:
        return None
    data = dict(row)
    versions = db.execute(
        text(
            """SELECT v.*, rf.original_name report_file_name, sf.original_name slide_file_name
            FROM thesis_submission_versions v
            JOIN files rf ON rf.id = v.report_file_id
            LEFT JOIN files sf ON sf.id = v.slide_file_id
            WHERE v.submission_id = :sid
            ORDER BY v.revision_no DESC"""
        ),
        {"sid": data["id"]},
    ).mappings()
    data["versions"] = [dict(v) for v in versions]
    return data


def submit_thesis_final(db, principal, assignment_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Chỉ sinh viên mới được nộp bài ĐATN cuối kỳ")

    assignment = get_assignment(db, assignment_id, lock=True)
    if assignment["student_id"] != principal.user_id:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phân công ĐATN của bạn")
    if assignment["status"] != "ACTIVE":
        raise DomainError(409, "INVALID_STATUS", "Chỉ nộp bài cho phân công đang ACTIVE")

    def _check_ready_file(fid, allowed_mimes, label):
        f = (
            db.execute(
                text(
                    "SELECT status, scanned_at, mime_type FROM files WHERE id=:fid AND owner_id=:uid"
                ),
                {"fid": fid, "uid": principal.user_id},
            )
            .mappings()
            .first()
        )
        if not f:
            raise DomainError(404, "FILE_NOT_FOUND", f"Không tìm thấy {label} của bạn")
        if f["status"] != "READY" or f["scanned_at"] is None:
            raise DomainError(409, "FILE_NOT_READY", f"{label} chưa quét đạt an toàn")
        if f["mime_type"] not in allowed_mimes:
            raise DomainError(422, "DOC_TYPE", f"Định dạng {label} không hợp lệ")

    _check_ready_file(
        payload.report_file_id,
        {
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        },
        "file báo cáo",
    )
    if payload.slide_file_id:
        _check_ready_file(
            payload.slide_file_id,
            {
                "application/pdf",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            },
            "file slide",
        )

    sub = (
        db.execute(
            text("SELECT * FROM thesis_submissions WHERE assignment_id=:aid FOR UPDATE"),
            {"aid": assignment_id},
        )
        .mappings()
        .first()
    )
    if not sub:
        sub_id = uuid4()
        db.execute(
            text(
                "INSERT INTO thesis_submissions(id, assignment_id, current_version_id, status) VALUES(:id, :aid, NULL, 'SUBMITTED')"
            ),
            {"id": sub_id, "aid": assignment_id},
        )
    else:
        sub_id = sub["id"]
        if sub["status"] in {"VERIFIED", "CLOSED"}:
            raise DomainError(
                409, "SUBMISSION_LOCKED", "Bài nộp đã được xác minh/đóng, không thể nộp lại"
            )

    next_rev = (
        db.scalar(
            text(
                "SELECT COALESCE(MAX(revision_no), 0) + 1 FROM thesis_submission_versions WHERE submission_id=:sid"
            ),
            {"sid": sub_id},
        )
        or 1
    )
    ver_id = uuid4()
    db.execute(
        text(
            """INSERT INTO thesis_submission_versions(
                id, submission_id, revision_no, report_file_id, slide_file_id,
                product_url, github_url, commit_sha, submitted_at
            ) VALUES (
                :vid, :sid, :rev, :rfid, :sfid,
                :purl, :gurl, :sha, now()
            )"""
        ),
        {
            "vid": ver_id,
            "sid": sub_id,
            "rev": next_rev,
            "rfid": payload.report_file_id,
            "sfid": payload.slide_file_id,
            "purl": payload.product_url,
            "gurl": payload.github_url,
            "sha": payload.commit_sha,
        },
    )
    db.execute(
        text(
            """UPDATE thesis_submissions
               SET current_version_id=:vid, status='SUBMITTED', updated_at=now()
               WHERE id=:sid"""
        ),
        {"sid": sub_id, "vid": ver_id},
    )
    pre_rev = (
        db.execute(
            text(
                """SELECT ce.assigned_reviewer_id, ta.advisor_id
                FROM thesis_assignments ta
                JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                WHERE ta.id = :aid"""
            ),
            {"aid": assignment_id},
        )
        .mappings()
        .first()
    )
    if (
        pre_rev
        and pre_rev["assigned_reviewer_id"] is not None
        and pre_rev["assigned_reviewer_id"] != pre_rev["advisor_id"]
        and not db.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM reviewer_assignments WHERE assignment_id=:aid AND submission_version_id=:vid)"
            ),
            {"aid": assignment_id, "vid": ver_id},
        )
    ):
        db.execute(
            text(
                """INSERT INTO reviewer_assignments(id, assignment_id, reviewer_id, submission_version_id, status)
                VALUES (:id, :aid, :rid, :vid, 'ASSIGNED')"""
            ),
            {
                "id": uuid4(),
                "aid": assignment_id,
                "rid": pre_rev["assigned_reviewer_id"],
                "vid": ver_id,
            },
        )
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
            VALUES(:actor,'thesis_submissions',:id,'THESIS_SUBMITTED',CAST(:after AS jsonb))"""
        ),
        {
            "actor": principal.user_id,
            "id": sub_id,
            "after": json.dumps({"revision_no": next_rev, "version_id": str(ver_id)}),
        },
    )
    similarity = maybe_enqueue_submission(db, principal, ver_id, payload.report_file_id)
    result = get_thesis_submission(db, principal, assignment_id)
    if similarity:
        result["similarity"] = similarity
    _notify(
        db,
        assignment["advisor_id"],
        "THESIS_SUBMISSION_SUBMITTED",
        f"Sinh viên {assignment['student_name']} ({assignment['student_code']}) đã nộp quyển ĐATN cuối kỳ (v{next_rev})",
        {"assignment_id": str(assignment_id), "submission_id": str(sub_id), "version_id": str(ver_id)},
    )
    if pre_rev and pre_rev["assigned_reviewer_id"] and pre_rev["assigned_reviewer_id"] != pre_rev["advisor_id"]:
        _notify(
            db,
            pre_rev["assigned_reviewer_id"],
            "REVIEWER_ASSIGNED",
            f"Sinh viên {assignment['student_name']} ({assignment['student_code']}) đã nộp quyển ĐATN — mời bạn phản biện",
            {"assignment_id": str(assignment_id), "submission_version_id": str(ver_id)},
        )
    db.commit()
    return result


def verify_thesis_submission(db, principal, submission_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa mới được xác minh hồ sơ nộp bài ĐATN")

    sub = (
        db.execute(
            text(
                """SELECT ts.*, ta.offering_id, ce.student_id
                FROM thesis_submissions ts
                JOIN thesis_assignments ta ON ta.id = ts.assignment_id
                JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                WHERE ts.id = :sid FOR UPDATE OF ts"""
            ),
            {"sid": submission_id},
        )
        .mappings()
        .first()
    )
    if not sub:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy bài nộp ĐATN")
    allowed = db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": sub["offering_id"], "actor": principal.user_id},
    )
    if not allowed:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy bài nộp trong phạm vi khoa/đợt")
    if sub["status"] != "SUBMITTED":
        raise DomainError(409, "INVALID_STATUS", "Chỉ xác minh bài nộp đang ở trạng thái SUBMITTED")

    ai_report = None
    policy = QAParserSettings()
    if (
        payload.decision == "VERIFIED"
        and policy.ai_plagiarism_enabled
        and policy.ai_require_review_before_verify
    ):
        try:
            require_qa(db)
        except ParserError:
            pass
        else:
            digest = db.scalar(
                text("""
                SELECT f.sha256 FROM public.thesis_submission_versions v
                JOIN public.files f ON f.id=v.report_file_id WHERE v.id=:id
            """),
                {"id": sub["current_version_id"]},
            )
            if policy.ai_allow_all_dev_files or digest in policy.ai_parser_qa_checksums:
                ai_report = require_verify(db, principal, sub["current_version_id"], payload)

    db.execute(
        text(
            """UPDATE thesis_submissions
               SET status=:status, verified_by=:actor, verified_at=now(), updated_at=now()
               WHERE id=:sid"""
        ),
        {"sid": submission_id, "status": payload.decision, "actor": principal.user_id},
    )
    db.execute(
        text(
            """INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
            VALUES('thesis_submissions',:id,'THESIS_SUBMISSION_VERIFIED',:actor,:reason,
                   CAST(:before AS jsonb),CAST(:after AS jsonb))"""
        ),
        {
            "id": submission_id,
            "actor": principal.user_id,
            "reason": payload.reason,
            "before": json.dumps({"status": "SUBMITTED"}),
            "after": json.dumps(
                {
                    "status": payload.decision,
                    **({"similarity_report_id": str(ai_report)} if ai_report else {}),
                }
            ),
        },
    )
    corpus_index = None
    if payload.decision == "VERIFIED":
        corpus_index = maybe_index_verified_submission(db, principal, sub["current_version_id"])
    result = get_thesis_submission(db, principal, sub["assignment_id"])
    if corpus_index:
        result["corpus_index"] = corpus_index
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Advisor Evaluations
# ---------------------------------------------------------------------------


def list_advisor_evaluations(db, principal, page):
    params = {"actor": principal.user_id, "offset": page.offset, "limit": page.page_size}
    if principal.has_role("ADVISOR"):
        cond = "ae.evaluator_id = :actor"
    elif principal.has_role("FACULTY"):
        cond = faculty_scope("o")
    else:
        raise DomainError(403, "FORBIDDEN", "Cần vai trò GVHD hoặc Khoa")

    total = db.scalar(
        text(
            "SELECT count(*) FROM advisor_evaluations ae "
            "JOIN thesis_assignments ta ON ta.id = ae.assignment_id "
            "JOIN course_offerings o ON o.id = ta.offering_id WHERE " + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            """SELECT ae.*, sp.full_name student_name, sp.student_code, t.title topic_title,
                      adv.full_name evaluator_name
               FROM advisor_evaluations ae
               JOIN thesis_assignments ta ON ta.id = ae.assignment_id
               JOIN course_enrollments ce ON ce.id = ta.enrollment_id
               JOIN course_offerings o ON o.id = ta.offering_id
               JOIN student_profiles sp ON sp.user_id = ce.student_id
               JOIN thesis_topics t ON t.id = ta.topic_id
               JOIN staff_profiles adv ON adv.user_id = ae.evaluator_id
               WHERE """
            + cond
            + " ORDER BY ae.created_at DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [dict(r) for r in rows], total


def submit_advisor_evaluation(db, principal, assignment_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("ADVISOR"):
        raise DomainError(403, "FORBIDDEN", "Chỉ GVHD mới được đánh giá sinh viên")

    assignment = get_assignment(db, assignment_id, lock=True)
    if assignment["advisor_id"] != principal.user_id:
        raise DomainError(
            404, "NOT_FOUND", "Không tìm thấy phân công trong danh sách hướng dẫn của bạn"
        )
    if assignment["status"] != "ACTIVE":
        raise DomainError(409, "INVALID_STATUS", "Phân công không ở trạng thái ACTIVE")

    total_score = Decimal(str(round(sum(i.score for i in payload.rubric_items), 2)))
    if total_score < 0 or total_score > 10:
        raise DomainError(422, "INVALID_SCORE", "Tổng điểm đánh giá phải nằm trong khoảng 0..10")

    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM advisor_evaluations WHERE assignment_id=:aid AND evaluator_id=:uid)"
        ),
        {"aid": assignment_id, "uid": principal.user_id},
    ):
        raise DomainError(409, "ALREADY_EVALUATED", "Bạn đã nộp phiếu đánh giá cho phân công này")

    rubric_json = {
        "comments": payload.comments,
        "items": [i.model_dump() for i in payload.rubric_items],
    }
    eval_id = uuid4()
    db.execute(
        text(
            """INSERT INTO advisor_evaluations(
                id, assignment_id, evaluator_id, score, rubric_json,
                defense_recommendation, status, submitted_at
            ) VALUES (
                :id, :aid, :uid, :score, CAST(:rubric AS jsonb),
                :rec, 'SUBMITTED', now()
            )"""
        ),
        {
            "id": eval_id,
            "aid": assignment_id,
            "uid": principal.user_id,
            "score": total_score,
            "rubric": json.dumps(rubric_json),
            "rec": payload.defense_recommendation,
        },
    )
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
            VALUES(:actor,'advisor_evaluations',:id,'ADVISOR_EVALUATION_SUBMITTED',CAST(:after AS jsonb))"""
        ),
        {
            "actor": principal.user_id,
            "id": eval_id,
            "after": json.dumps(
                {
                    "assignment_id": str(assignment_id),
                    "score": str(total_score),
                    "defense_recommendation": payload.defense_recommendation,
                }
            ),
        },
    )
    row = (
        db.execute(
            text("SELECT * FROM advisor_evaluations WHERE id=:id"),
            {"id": eval_id},
        )
        .mappings()
        .one()
    )
    db.commit()
    return dict(row)


# ---------------------------------------------------------------------------
# Reviewer Assignments & Evaluations
# ---------------------------------------------------------------------------

SELECT_REVIEWER_ASSIGNMENT = """
SELECT ra.*,
    ta.advisor_id,
    ta.offering_id,
    ce.student_id,
    sp.student_code,
    sp.full_name student_name,
    t.title topic_title,
    rev.full_name reviewer_name,
    rev.staff_code reviewer_code,
    re.id evaluation_id,
    re.conclusion,
    re.comments evaluation_comments,
    re.rubric_json evaluation_rubric,
    re.submitted_at evaluation_submitted_at
FROM reviewer_assignments ra
JOIN thesis_assignments ta ON ta.id = ra.assignment_id
JOIN course_enrollments ce ON ce.id = ta.enrollment_id
JOIN course_offerings o ON o.id = ta.offering_id
JOIN student_profiles sp ON sp.user_id = ce.student_id
JOIN thesis_topics t ON t.id = ta.topic_id
JOIN staff_profiles rev ON rev.user_id = ra.reviewer_id
LEFT JOIN reviewer_evaluations re ON re.reviewer_assignment_id = ra.id
"""


def list_reviewer_assignments(db, principal, scope, page):
    params = {"actor": principal.user_id, "offset": page.offset, "limit": page.page_size}
    if scope == "me":
        if not principal.has_role("REVIEWER"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên phản biện")
        cond = "ra.reviewer_id = :actor"
    elif scope == "faculty":
        if not principal.has_role("FACULTY"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa")
        cond = faculty_scope("o")
    else:
        raise DomainError(422, "INVALID_SCOPE", "Phạm vi không hợp lệ")

    total = db.scalar(
        text(
            "SELECT count(*) FROM reviewer_assignments ra "
            "JOIN thesis_assignments ta ON ta.id = ra.assignment_id "
            "JOIN course_offerings o ON o.id = ta.offering_id WHERE " + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            SELECT_REVIEWER_ASSIGNMENT
            + " WHERE "
            + cond
            + " ORDER BY ra.assigned_at DESC, ra.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [dict(r) for r in rows], total


def assign_reviewer(db, principal, payload):
    lock_actor(db, principal)
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa mới được phân công giảng viên phản biện")

    assignment = get_assignment(db, payload.assignment_id, lock=True)
    allowed = db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": assignment["offering_id"], "actor": principal.user_id},
    )
    if not allowed:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phân công trong phạm vi khoa/đợt")
    if assignment["status"] != "ACTIVE":
        raise DomainError(409, "INVALID_STATUS", "Phân công không ở trạng thái ACTIVE")

    if payload.reviewer_id == assignment["advisor_id"]:
        raise DomainError(
            409,
            "INDEPENDENT_REVIEWER_REQUIRED",
            "Giảng viên phản biện không được trùng với giảng viên hướng dẫn",
        )

    reviewer = (
        db.execute(
            text(
                "SELECT sp.user_id, u.status FROM staff_profiles sp JOIN users u ON u.id=sp.user_id WHERE sp.user_id=:uid"
            ),
            {"uid": payload.reviewer_id},
        )
        .mappings()
        .first()
    )
    if not reviewer or reviewer["status"] != "ACTIVE":
        raise DomainError(404, "REVIEWER_NOT_FOUND", "Không tìm thấy giảng viên phản biện hợp lệ")
    if not db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id=:uid AND r.code='REVIEWER'
                  AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                  AND (ur.valid_to IS NULL OR ur.valid_to > now())
            )"""
        ),
        {"uid": payload.reviewer_id},
    ):
        raise DomainError(
            409, "REVIEWER_ROLE_INVALID", "Cán bộ không có vai trò Phản biện còn hiệu lực"
        )

    sub = (
        db.execute(
            text(
                "SELECT current_version_id, status FROM thesis_submissions WHERE assignment_id=:aid FOR SHARE"
            ),
            {"aid": payload.assignment_id},
        )
        .mappings()
        .first()
    )
    if not sub or not sub["current_version_id"]:
        raise DomainError(409, "SUBMISSION_REQUIRED", "Sinh viên chưa nộp bài ĐATN để phản biện")

    if db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM reviewer_assignments
                WHERE assignment_id=:aid AND reviewer_id=:rid AND submission_version_id=:vid
            )"""
        ),
        {
            "aid": payload.assignment_id,
            "rid": payload.reviewer_id,
            "vid": sub["current_version_id"],
        },
    ):
        raise DomainError(
            409, "ALREADY_ASSIGNED", "Đã phân công phản biện này cho phiên bản bài nộp hiện tại"
        )

    ra_id = uuid4()
    db.execute(
        text(
            """INSERT INTO reviewer_assignments(
                id, assignment_id, reviewer_id, submission_version_id, status
            ) VALUES (:id, :aid, :rid, :vid, 'ASSIGNED')"""
        ),
        {
            "id": ra_id,
            "aid": payload.assignment_id,
            "rid": payload.reviewer_id,
            "vid": sub["current_version_id"],
        },
    )
    db.execute(
        text(
            """INSERT INTO notifications(recipient_id, type, subject, payload_json)
            VALUES(:uid, 'REVIEWER_ASSIGNED', 'Bạn được phân công phản biện ĐATN', CAST(:payload AS jsonb))"""
        ),
        {
            "uid": payload.reviewer_id,
            "payload": json.dumps(
                {"reviewer_assignment_id": str(ra_id), "assignment_id": str(payload.assignment_id)}
            ),
        },
    )
    row = (
        db.execute(
            text(SELECT_REVIEWER_ASSIGNMENT + " WHERE ra.id=:id"),
            {"id": ra_id},
        )
        .mappings()
        .one()
    )
    db.commit()
    return dict(row)


def submit_reviewer_evaluation(db, principal, ra_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("REVIEWER"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên phản biện")

    ra = (
        db.execute(
            text("SELECT * FROM reviewer_assignments WHERE id=:id FOR UPDATE"),
            {"id": ra_id},
        )
        .mappings()
        .first()
    )
    if not ra or ra["reviewer_id"] != principal.user_id:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phân công phản biện của bạn")
    if ra["status"] not in {"ASSIGNED", "IN_REVIEW"}:
        raise DomainError(409, "INVALID_STATUS", "Phân công phản biện đã hoàn thành hoặc bị hủy")

    eval_id = uuid4()
    db.execute(
        text(
            """INSERT INTO reviewer_evaluations(
                id, reviewer_assignment_id, conclusion, comments, rubric_json, submitted_at
            ) VALUES (
                :id, :raid, :conc, :comments, CAST(:rubric AS jsonb), now()
            )"""
        ),
        {
            "id": eval_id,
            "raid": ra_id,
            "conc": payload.conclusion,
            "comments": payload.comments,
            "rubric": json.dumps({"items": [i.model_dump() for i in payload.rubric_items]}),
        },
    )
    db.execute(
        text("UPDATE reviewer_assignments SET status='COMPLETED', updated_at=now() WHERE id=:id"),
        {"id": ra_id},
    )
    row = (
        db.execute(
            text(SELECT_REVIEWER_ASSIGNMENT + " WHERE ra.id=:id"),
            {"id": ra_id},
        )
        .mappings()
        .one()
    )
    db.commit()
    return dict(row)
