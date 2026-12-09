"""Service cho Weekly Reports, Versions, Evidences & Reviews (Phase 5B)."""

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.internships.external_service import faculty_scope
from app.modules.theses.assignment_service import _notify, get_assignment

SELECT_WEEKLY = """
SELECT wr.*,
    ta.advisor_id,
    ta.offering_id,
    ce.student_id,
    sp.student_code,
    sp.full_name student_name,
    t.title topic_title,
    v.revision_no,
    v.status version_status,
    v.completed_tasks,
    v.issues,
    v.next_plan,
    v.progress_percent,
    v.submitted_at,
    v.effective_due_at,
    v.is_late
FROM weekly_reports wr
JOIN thesis_assignments ta ON ta.id = wr.assignment_id
JOIN course_enrollments ce ON ce.id = ta.enrollment_id
JOIN student_profiles sp ON sp.user_id = ce.student_id
JOIN thesis_topics t ON t.id = ta.topic_id
LEFT JOIN weekly_report_versions v ON v.id = wr.current_version_id
"""


def _enrich_version_children(db, version_id):
    evs = db.execute(
        text(
            """SELECT ev.*, f.original_name file_name, f.size_bytes
            FROM weekly_report_evidences ev
            LEFT JOIN files f ON f.id = ev.file_id
            WHERE ev.report_version_id = :vid
            ORDER BY ev.created_at"""
        ),
        {"vid": version_id},
    ).mappings()
    evidences = []
    for e in evs:
        item = dict(e)
        item["type"] = "FILE" if item.get("file_id") else "GITHUB"
        evidences.append(item)
    revs = db.execute(
        text(
            """SELECT r.*, sp.full_name reviewer_name
            FROM weekly_reviews r
            JOIN staff_profiles sp ON sp.user_id = r.reviewer_id
            WHERE r.report_version_id = :vid
            ORDER BY r.reviewed_at DESC"""
        ),
        {"vid": version_id},
    ).mappings()
    return evidences, [dict(r) for r in revs]


def _enrich_report(db, row):
    data = dict(row)
    if data.get("due_at"):
        data["week_end"] = data["due_at"]
        data["week_start"] = data["due_at"] - timedelta(days=6)
    ver_rows = db.execute(
        text(
            """SELECT * FROM weekly_report_versions
               WHERE report_id = :wrid
               ORDER BY revision_no ASC, created_at ASC"""
        ),
        {"wrid": data["id"]},
    ).mappings()
    versions = []
    for vr in ver_rows:
        vd = dict(vr)
        v_evs, v_revs = _enrich_version_children(db, vd["id"])
        vd["evidences"] = v_evs
        vd["reviews"] = v_revs
        versions.append(vd)
    data["versions"] = versions
    if data.get("current_version_id"):
        cur = next((v for v in versions if v["id"] == data["current_version_id"]), None)
        if cur:
            data["evidences"] = cur["evidences"]
            data["reviews"] = cur["reviews"]
        else:
            evs, revs = _enrich_version_children(db, data["current_version_id"])
            data["evidences"] = evs
            data["reviews"] = revs
    else:
        data["evidences"] = []
        data["reviews"] = []
    return data


def _check_assignment_read(db, principal, assignment):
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
    raise DomainError(404, "NOT_FOUND", "Không tìm thấy phân công ĐATN trong phạm vi của bạn")


def get_weekly_calendar(db, principal, assignment_id):
    assignment = get_assignment(db, assignment_id)
    _check_assignment_read(db, principal, assignment)
    rows = db.execute(
        text(SELECT_WEEKLY + " WHERE wr.assignment_id=:aid ORDER BY wr.week_no ASC"),
        {"aid": assignment_id},
    ).mappings()
    return [_enrich_report(db, r) for r in rows]


def list_weekly_reports(db, principal, scope, page, offering_id=None, include_archived=False):
    params = {"actor": principal.user_id, "offset": page.offset, "limit": page.page_size}
    if scope == "advisor":
        if not principal.has_role("ADVISOR"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên hướng dẫn")
        cond = "ta.advisor_id = :actor"
    elif scope == "faculty":
        if not principal.has_role("FACULTY"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa")
        cond = faculty_scope("o")
    else:
        raise DomainError(422, "INVALID_SCOPE", "Phạm vi không hợp lệ")

    from app.modules.academic.offering_scope import offering_visibility_sql

    cond = cond + " AND " + offering_visibility_sql(
        "o", offering_id=offering_id, include_archived=include_archived
    )
    if offering_id is not None:
        params["offering_id"] = offering_id

    total = db.scalar(
        text(
            "SELECT count(*) FROM weekly_reports wr "
            "JOIN thesis_assignments ta ON ta.id = wr.assignment_id "
            "JOIN course_offerings o ON o.id = ta.offering_id WHERE " + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            SELECT_WEEKLY.replace(
                "JOIN thesis_topics t ON t.id = ta.topic_id",
                "JOIN thesis_topics t ON t.id = ta.topic_id JOIN course_offerings o ON o.id = ta.offering_id",
            )
            + " WHERE "
            + cond
            + " ORDER BY wr.updated_at DESC, wr.week_no DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [_enrich_report(db, r) for r in rows], total


def create_weekly_version(db, principal, assignment_id, week_no, payload):
    lock_actor(db, principal)
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Chỉ sinh viên mới được nộp báo cáo tuần")
    if week_no < 1 or week_no > 7:
        raise DomainError(422, "INVALID_WEEK", "Báo cáo tuần ĐATN gồm 7 tuần (Tuần 1..7)")

    assignment = get_assignment(db, assignment_id, lock=True)
    if assignment["student_id"] != principal.user_id:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phân công ĐATN của bạn")
    if assignment["status"] != "ACTIVE":
        raise DomainError(409, "INVALID_STATUS", "Chỉ nộp báo cáo cho phân công đang ACTIVE")

    # Kiểm tra các file minh chứng phải thuộc sở hữu sinh viên và READY
    for ev in payload.evidences:
        if ev.type == "FILE":
            f = (
                db.execute(
                    text("SELECT status, scanned_at FROM files WHERE id=:fid AND owner_id=:uid"),
                    {"fid": ev.file_id, "uid": principal.user_id},
                )
                .mappings()
                .first()
            )
            if not f:
                raise DomainError(404, "FILE_NOT_FOUND", "Không tìm thấy file minh chứng của bạn")
            if f["status"] != "READY" or f["scanned_at"] is None:
                raise DomainError(409, "FILE_NOT_READY", "File minh chứng chưa quét đạt an toàn")

    # Tìm hoặc tạo weekly_reports cho tuần week_no
    report = (
        db.execute(
            text("SELECT * FROM weekly_reports WHERE assignment_id=:aid AND week_no=:w FOR UPDATE"),
            {"aid": assignment_id, "w": week_no},
        )
        .mappings()
        .first()
    )
    if not report:
        base_start = assignment.get("created_at") or assignment["start_at"] or datetime.now(timezone.utc)
        due_at = base_start + timedelta(days=7 * week_no)
        report_id = uuid4()
        db.execute(
            text(
                """INSERT INTO weekly_reports(id, assignment_id, week_no, due_at, status)
                VALUES(:id, :aid, :w, :due, 'DRAFT')"""
            ),
            {"id": report_id, "aid": assignment_id, "w": week_no, "due": due_at},
        )
    else:
        report_id = report["id"]
        due_at = report["due_at"]
        if report["status"] in {"REVIEWED", "CLOSED"}:
            raise DomainError(
                409,
                "WEEK_LOCKED",
                f"Báo cáo tuần {week_no} đã ở trạng thái {report['status']}, không thể nộp lại",
            )

    next_rev = (
        db.scalar(
            text(
                "SELECT COALESCE(MAX(revision_no), 0) + 1 FROM weekly_report_versions WHERE report_id=:rid"
            ),
            {"rid": report_id},
        )
        or 1
    )
    now_ts = db.scalar(text("SELECT now()"))
    ver_status = "SUBMITTED" if payload.submit_now else "DRAFT"
    report_status = "SUBMITTED" if payload.submit_now else "DRAFT"
    is_late = bool(payload.submit_now and now_ts > due_at)
    version_id = uuid4()

    db.execute(
        text(
            """INSERT INTO weekly_report_versions(
                id, report_id, revision_no, status, completed_tasks, issues,
                next_plan, progress_percent, submitted_at, effective_due_at, is_late
            ) VALUES (
                :vid, :rid, :rev, :status, :done, :issues,
                :next_p, :pct, :sub_at, :due, :late
            )"""
        ),
        {
            "vid": version_id,
            "rid": report_id,
            "rev": next_rev,
            "status": ver_status,
            "done": payload.completed_tasks,
            "issues": payload.issues,
            "next_p": payload.next_plan,
            "pct": payload.progress_percent,
            "sub_at": now_ts if payload.submit_now else None,
            "due": due_at,
            "late": is_late,
        },
    )

    for ev in payload.evidences:
        db.execute(
            text(
                """INSERT INTO weekly_report_evidences(
                    report_version_id, file_id, github_url, branch, commit_sha, pull_request_url, evidence_note
                ) VALUES (:vid, :fid, :gh, :br, :sha, :pr, :note)"""
            ),
            {
                "vid": version_id,
                "fid": ev.file_id if ev.type == "FILE" else None,
                "gh": ev.github_url if ev.type == "GITHUB" else None,
                "br": ev.branch,
                "sha": ev.commit_sha,
                "pr": ev.pull_request_url if ev.type == "GITHUB" else None,
                "note": ev.evidence_note,
            },
        )

    db.execute(
        text(
            """UPDATE weekly_reports
               SET current_version_id=:vid, status=:status, updated_at=now()
               WHERE id=:rid"""
        ),
        {"rid": report_id, "vid": version_id, "status": report_status},
    )
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
            VALUES(:actor,'weekly_reports',:id,'WEEKLY_VERSION_CREATED',CAST(:after AS jsonb))"""
        ),
        {
            "actor": principal.user_id,
            "id": report_id,
            "after": json.dumps(
                {
                    "week_no": week_no,
                    "revision_no": next_rev,
                    "status": report_status,
                    "is_late": is_late,
                }
            ),
        },
    )
    row = db.execute(text(SELECT_WEEKLY + " WHERE wr.id=:rid"), {"rid": report_id}).mappings().one()
    result = _enrich_report(db, row)
    if payload.submit_now:
        _notify(
            db,
            assignment["advisor_id"],
            "WEEKLY_REPORT_SUBMITTED",
            f"Sinh viên {assignment['student_name']} ({assignment['student_code']}) đã nộp báo cáo Tuần {week_no}",
            {"assignment_id": str(assignment_id), "report_id": str(report_id), "week_no": week_no},
        )
    db.commit()
    return result


def review_weekly_version(db, principal, version_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("ADVISOR"):
        raise DomainError(403, "FORBIDDEN", "Chỉ Giảng viên hướng dẫn mới được duyệt báo cáo tuần")

    ver = (
        db.execute(
            text(
                """SELECT rv.*, wr.id report_id, wr.current_version_id, wr.assignment_id,
                          ta.advisor_id, ce.student_id
                   FROM weekly_report_versions rv
                   JOIN weekly_reports wr ON wr.id = rv.report_id
                   JOIN thesis_assignments ta ON ta.id = wr.assignment_id
                   JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                   WHERE rv.id = :vid FOR UPDATE OF wr"""
            ),
            {"vid": version_id},
        )
        .mappings()
        .first()
    )
    if not ver or ver["advisor_id"] != principal.user_id:
        raise DomainError(
            404, "NOT_FOUND", "Không tìm thấy phiên bản báo cáo tuần trong phạm vi hướng dẫn"
        )
    if ver["current_version_id"] != version_id or ver["status"] != "SUBMITTED":
        raise DomainError(
            409, "INVALID_STATUS", "Chỉ nhận xét phiên bản hiện tại đang ở trạng thái SUBMITTED"
        )

    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM weekly_reviews WHERE report_version_id=:vid AND reviewer_id=:uid)"
        ),
        {"vid": version_id, "uid": principal.user_id},
    ):
        raise DomainError(409, "ALREADY_REVIEWED", "Bạn đã nhận xét phiên bản báo cáo này")

    db.execute(
        text(
            """INSERT INTO weekly_reviews(report_version_id, reviewer_id, decision, comment)
            VALUES(:vid, :uid, :dec, :comment)"""
        ),
        {
            "vid": version_id,
            "uid": principal.user_id,
            "dec": payload.decision,
            "comment": payload.comment,
        },
    )
    new_report_status = "REVIEWED" if payload.decision == "APPROVED" else "NEEDS_REVISION"
    db.execute(
        text("UPDATE weekly_reports SET status=:status, updated_at=now() WHERE id=:rid"),
        {"rid": ver["report_id"], "status": new_report_status},
    )
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
            VALUES(:actor,'weekly_reports',:id,'WEEKLY_REVIEWED',CAST(:after AS jsonb))"""
        ),
        {
            "actor": principal.user_id,
            "id": ver["report_id"],
            "after": json.dumps({"decision": payload.decision, "status": new_report_status}),
        },
    )
    db.execute(
        text(
            """INSERT INTO notifications(recipient_id, type, subject, payload_json)
            VALUES(:uid, 'WEEKLY_REPORT_REVIEWED', 'GVHD đã nhận xét báo cáo tuần', CAST(:payload AS jsonb))"""
        ),
        {
            "uid": ver["student_id"],
            "payload": json.dumps(
                {
                    "report_id": str(ver["report_id"]),
                    "decision": payload.decision,
                    "status": new_report_status,
                }
            ),
        },
    )
    row = (
        db.execute(text(SELECT_WEEKLY + " WHERE wr.id=:rid"), {"rid": ver["report_id"]})
        .mappings()
        .one()
    )
    result = _enrich_report(db, row)
    db.commit()
    return result
