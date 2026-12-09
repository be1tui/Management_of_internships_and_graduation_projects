"""Service cho Topics, Advisors và Topic Proposals -> Thesis Assignment (Phase 5A)."""

import json
from uuid import uuid4

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.academic.catalog_changes import with_revision
from app.modules.academic.offering_scope import ensure_offering_writable, offering_visibility_sql
from app.modules.internships.external_service import faculty_scope
from app.modules.theses.assignment_service import _notify
from app.modules.theses.auto_assign_service import (
    DEFAULT_MAX_SUPERVISIONS,
    resolve_staff_max_supervisions,
)

SELECT_PROPOSAL = """
SELECT tp.*,
    ce.student_id,
    ce.offering_id,
    o.faculty_id,
    o.name offering_name,
    sp.student_code,
    sp.full_name student_name,
    sc.code class_code,
    adv.full_name advisor_name,
    adv.staff_code advisor_code,
    v.revision_no,
    v.proposed_title,
    v.english_title,
    v.problem_statement,
    v.objectives,
    v.scope AS topic_scope,
    v.features,
    v.technology_stack,
    v.keywords,
    v.preliminary_plan,
    v.docx_file_id,
    v.submitted_at,
    f.original_name docx_file_name,
    f.status docx_file_status
FROM topic_proposals tp
JOIN course_enrollments ce ON ce.id = tp.enrollment_id
JOIN course_offerings o ON o.id = ce.offering_id
JOIN student_profiles sp ON sp.user_id = ce.student_id
JOIN student_classes sc ON sc.id = sp.class_id
LEFT JOIN staff_profiles adv ON adv.user_id = tp.advisor_id
LEFT JOIN topic_proposal_versions v ON v.id = tp.current_version_id
LEFT JOIN files f ON f.id = v.docx_file_id
"""


def _row_to_dict(row):
    return with_revision("topic_proposals", dict(row))


def _attach_versions(db, items: list[dict]) -> list[dict]:
    if not items:
        return items
    pids = [item["id"] for item in items]
    ver_rows = (
        db.execute(
            text(
                """SELECT v.id, v.proposal_id, v.revision_no, v.proposed_title,
                          v.english_title, v.problem_statement,
                          v.objectives, v.scope, v.features, v.technology_stack,
                          v.keywords, v.preliminary_plan,
                          v.docx_file_id, v.submitted_at, v.created_at,
                          f.original_name AS docx_file_name, f.status AS docx_file_status
                   FROM topic_proposal_versions v
                   LEFT JOIN files f ON f.id = v.docx_file_id
                   WHERE v.proposal_id = ANY(:pids)
                   ORDER BY v.revision_no ASC, v.created_at ASC"""
            ),
            {"pids": pids},
        )
        .mappings()
        .all()
    )
    by_pid: dict[str, list[dict]] = {}
    for vr in ver_rows:
        d = dict(vr)
        by_pid.setdefault(str(d["proposal_id"]), []).append(d)
    for item in items:
        item["versions"] = by_pid.get(str(item["id"]), [])
    return items


def _audit(db, principal, entity_id, action, before, after, reason=None):
    params = {
        "actor": principal.user_id,
        "id": entity_id,
        "action": action,
        "before": json.dumps(before, default=str) if before else None,
        "after": json.dumps(after, default=str),
        "reason": reason,
    }
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
            VALUES(:actor,'topic_proposals',:id,:action,
                   CAST(:before AS jsonb),CAST(:after AS jsonb))"""
        ),
        params,
    )
    if reason:
        db.execute(
            text(
                """INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
                VALUES('topic_proposals',:id,:action,:actor,:reason,
                       CAST(:before AS jsonb),CAST(:after AS jsonb))"""
            ),
            params,
        )


def _get_proposal(db, proposal_id, lock=False):
    suffix = " FOR UPDATE OF tp" if lock else ""
    row = (
        db.execute(
            text(SELECT_PROPOSAL + " WHERE tp.id=:id" + suffix),
            {"id": proposal_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy đề xuất đề tài")
    return dict(row)


def list_topics(db, principal, page):
    if not principal.roles:
        raise DomainError(403, "FORBIDDEN", "Cần vai trò hợp lệ")
    cond = "t.status IN ('AVAILABLE','RESERVED','APPROVED')"
    params = {"offset": page.offset, "limit": page.page_size}
    if principal.has_role("FACULTY"):
        cond = faculty_scope("o")
        params["actor"] = principal.user_id
    total = db.scalar(
        text(
            "SELECT count(*) FROM thesis_topics t JOIN course_offerings o ON o.id=t.offering_id WHERE "
            + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            """SELECT t.*, o.name offering_name, u.username creator_username
            FROM thesis_topics t
            JOIN course_offerings o ON o.id = t.offering_id
            JOIN users u ON u.id = t.creator_id
            WHERE """
            + cond
            + " ORDER BY t.created_at DESC, t.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [dict(r) for r in rows], total


def list_advisors(db, principal, offering_id=None, faculty_id=None):
    if not principal.roles:
        raise DomainError(403, "FORBIDDEN", "Cần vai trò hợp lệ")
    target_faculty_id = faculty_id
    params: dict = {}
    if offering_id is not None:
        off_row = (
            db.execute(
                text("SELECT id, faculty_id FROM course_offerings WHERE id = :oid"),
                {"oid": offering_id},
            )
            .mappings()
            .first()
        )
        if not off_row:
            raise DomainError(404, "OFFERING_NOT_FOUND", "Không tìm thấy đợt học phần")
        if principal.has_role("FACULTY") and not principal.has_role("ADMIN"):
            allowed = db.scalar(
                text(
                    "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
                    + faculty_scope("o")
                    + ")"
                ),
                {"oid": offering_id, "actor": principal.user_id},
            )
            if not allowed:
                raise DomainError(404, "OFFERING_NOT_FOUND", "Không tìm thấy đợt học phần trong phạm vi Khoa")
        target_faculty_id = off_row["faculty_id"]

    conds = [
        "u.status = 'ACTIVE'",
        """EXISTS(
            SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
            WHERE ur.user_id = sp.user_id AND r.code = 'ADVISOR'
              AND (ur.valid_from IS NULL OR ur.valid_from <= now())
              AND (ur.valid_to IS NULL OR ur.valid_to > now())
              AND (ur.faculty_id IS NULL OR ur.faculty_id = sp.faculty_id)
              AND (
                  CASE
                      WHEN CAST(:oid AS uuid) IS NOT NULL THEN (ur.offering_id IS NULL OR ur.offering_id = :oid)
                      ELSE (
                          ur.offering_id IS NULL OR EXISTS (
                              SELECT 1 FROM course_offerings o_r
                              WHERE o_r.id = ur.offering_id
                                AND o_r.faculty_id = sp.faculty_id
                                AND o_r.status IN ('OPEN', 'ACTIVE')
                          )
                      )
                  END
              )
        )""",
    ]
    if target_faculty_id is not None:
        conds.append("sp.faculty_id = :fid")
        params["fid"] = target_faculty_id
    elif principal.has_role("FACULTY") and not principal.has_role("ADMIN"):
        params["actor"] = principal.user_id
        conds.append(
            """EXISTS (
                SELECT 1 FROM user_roles ur_f JOIN roles r_f ON r_f.id = ur_f.role_id
                LEFT JOIN course_offerings o_f ON o_f.id = ur_f.offering_id
                WHERE ur_f.user_id = :actor AND r_f.code = 'FACULTY'
                  AND (ur_f.valid_from IS NULL OR ur_f.valid_from <= now())
                  AND (ur_f.valid_to IS NULL OR ur_f.valid_to > now())
                  AND (ur_f.faculty_id IS NULL OR ur_f.faculty_id = sp.faculty_id)
                  AND (ur_f.offering_id IS NULL OR o_f.faculty_id = sp.faculty_id)
            )"""
        )

    offering_count_sql = (
        """(SELECT count(*) FROM course_enrollments ce
            JOIN course_offerings o2 ON o2.id = ce.offering_id
            WHERE ce.assigned_advisor_id = sp.user_id
              AND ce.status = 'ACTIVE'
              AND o2.status IN ('OPEN', 'ACTIVE')
              AND ce.offering_id = :oid)::int"""
        if offering_id is not None
        else "0::int"
    )
    params["oid"] = offering_id
    params["default_max"] = DEFAULT_MAX_SUPERVISIONS

    rows = db.execute(
        text(
            f"""SELECT sp.user_id, sp.staff_code, sp.full_name, sp.faculty_id, sp.title,
                      sp.expertise, COALESCE(sp.max_supervisions, :default_max)::int AS max_supervisions,
                      f.name faculty_name,
                      (SELECT count(*) FROM course_enrollments ce
                       JOIN course_offerings o2 ON o2.id = ce.offering_id
                       WHERE ce.assigned_advisor_id = sp.user_id
                         AND ce.status = 'ACTIVE'
                         AND o2.status IN ('OPEN', 'ACTIVE'))::int active_supervisions,
                      (SELECT count(*) FROM course_enrollments ce
                       JOIN course_offerings o2 ON o2.id = ce.offering_id
                       WHERE ce.assigned_advisor_id = sp.user_id
                         AND ce.status = 'ACTIVE'
                         AND o2.status IN ('OPEN', 'ACTIVE'))::int current_supervisions,
                      {offering_count_sql} AS offering_supervisions
            FROM staff_profiles sp
            JOIN faculties f ON f.id = sp.faculty_id
            JOIN users u ON u.id = sp.user_id
            WHERE {" AND ".join(conds)}
            ORDER BY sp.full_name, sp.staff_code"""
        ),
        params,
    ).mappings()
    return [dict(r) for r in rows]


def list_proposals(db, principal, scope, page, offering_id=None, include_archived=False):
    params = {"actor": principal.user_id, "offset": page.offset, "limit": page.page_size}
    if scope == "student":
        if not principal.has_role("STUDENT"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Sinh viên")
        cond = "ce.student_id = :actor"
    elif scope == "advisor":
        if not principal.has_role("ADVISOR"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên hướng dẫn")
        cond = "tp.advisor_id = :actor AND " + offering_visibility_sql(
            "o", offering_id=offering_id, include_archived=include_archived
        )
        if offering_id is not None:
            params["offering_id"] = offering_id
    elif scope == "faculty":
        if not principal.has_role("FACULTY"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa")
        cond = faculty_scope("o") + " AND " + offering_visibility_sql(
            "o", offering_id=offering_id, include_archived=include_archived
        )
        if offering_id is not None:
            params["offering_id"] = offering_id
    else:
        raise DomainError(422, "INVALID_SCOPE", "Phạm vi không hợp lệ")

    total = db.scalar(
        text(
            "SELECT count(*) FROM topic_proposals tp "
            "JOIN course_enrollments ce ON ce.id = tp.enrollment_id "
            "JOIN course_offerings o ON o.id = ce.offering_id WHERE " + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            SELECT_PROPOSAL
            + " WHERE "
            + cond
            + " ORDER BY tp.created_at DESC, tp.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    items = [_row_to_dict(r) for r in rows]
    return _attach_versions(db, items), total


def create_proposal(db, principal, payload):
    lock_actor(db, principal)
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Chỉ sinh viên mới được nộp đề xuất đề tài")

    # Tìm enrollment ACTIVE
    if payload.enrollment_id:
        enrollment = (
            db.execute(
                text(
                    """SELECT ce.*, o.status offering_status, o.faculty_id
                    FROM course_enrollments ce
                    JOIN course_offerings o ON o.id = ce.offering_id
                    WHERE ce.id=:eid AND ce.student_id=:uid FOR UPDATE OF ce"""
                ),
                {"eid": payload.enrollment_id, "uid": principal.user_id},
            )
            .mappings()
            .first()
        )
    else:
        enrollment = (
            db.execute(
                text(
                    """SELECT ce.*, o.status offering_status, o.faculty_id
                    FROM course_enrollments ce
                    JOIN course_offerings o ON o.id = ce.offering_id
                    WHERE ce.student_id=:uid AND ce.status='ACTIVE' AND o.status IN ('OPEN','ACTIVE')
                    ORDER BY o.start_at DESC, ce.id LIMIT 1 FOR UPDATE OF ce"""
                ),
                {"uid": principal.user_id},
            )
            .mappings()
            .first()
        )
    if (
        not enrollment
        or enrollment["status"] != "ACTIVE"
        or enrollment["offering_status"] not in {"OPEN", "ACTIVE"}
    ):
        raise DomainError(
            409,
            "ENROLLMENT_NOT_ACTIVE",
            "Sinh viên chưa có lượt ghi danh đang hoạt động trong đợt mở",
        )

    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM thesis_assignments WHERE enrollment_id=:eid AND status='ACTIVE')"
        ),
        {"eid": enrollment["id"]},
    ):
        raise DomainError(
            409, "ASSIGNMENT_EXISTS", "Bạn đã có đề tài ĐATN đang thực hiện trong đợt này"
        )

    assigned_advisor_id = enrollment["assigned_advisor_id"]
    if assigned_advisor_id is None:
        raise DomainError(
            409,
            "ADVISOR_NOT_ASSIGNED",
            "Khoa chưa phân công Giảng viên hướng dẫn cho bạn trong đợt này",
        )
    if payload.advisor_id is not None and payload.advisor_id != assigned_advisor_id:
        raise DomainError(
            409,
            "ADVISOR_LOCKED_BY_FACULTY",
            "Không thể tự chọn GVHD khác với giảng viên đã được Khoa phân công",
        )

    # Kiểm tra advisor có hồ sơ staff ACTIVE + vai trò ADVISOR + còn hạn mức hướng dẫn
    advisor = (
        db.execute(
            text(
                """SELECT sp.user_id, sp.max_supervisions, u.status user_status
                FROM staff_profiles sp
                JOIN users u ON u.id = sp.user_id
                WHERE sp.user_id = :aid FOR SHARE OF sp"""
            ),
            {"aid": assigned_advisor_id},
        )
        .mappings()
        .first()
    )
    if not advisor or advisor["user_status"] != "ACTIVE":
        raise DomainError(404, "ADVISOR_NOT_FOUND", "Không tìm thấy giảng viên hướng dẫn hợp lệ")
    has_advisor_role = db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                WHERE ur.user_id = :aid AND r.code = 'ADVISOR'
                  AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                  AND (ur.valid_to IS NULL OR ur.valid_to > now())
            )"""
        ),
        {"aid": assigned_advisor_id},
    )
    if not has_advisor_role:
        raise DomainError(
            409, "ADVISOR_ROLE_INVALID", "Cán bộ được chọn không có vai trò GVHD còn hiệu lực"
        )
    staff_max = resolve_staff_max_supervisions(advisor["max_supervisions"])
    active_cnt = db.scalar(
        text(
            """SELECT count(*) FROM thesis_assignments ta
               JOIN course_offerings o2 ON o2.id = ta.offering_id
               WHERE ta.advisor_id=:aid AND ta.status='ACTIVE'
                 AND o2.status IN ('OPEN', 'ACTIVE')"""
        ),
        {"aid": assigned_advisor_id},
    )
    if active_cnt >= staff_max:
        raise DomainError(
            409, "ADVISOR_CAPACITY_FULL", "Giảng viên đã đủ số lượng hướng dẫn tối đa"
        )

    # Kiểm tra file DOCX chính chủ và READY
    docx = (
        db.execute(
            text("SELECT * FROM files WHERE id=:fid AND owner_id=:uid FOR SHARE"),
            {"fid": payload.docx_file_id, "uid": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not docx:
        raise DomainError(404, "FILE_NOT_FOUND", "Không tìm thấy file thuyết minh đề tài của bạn")
    if docx["status"] != "READY" or docx["scanned_at"] is None:
        raise DomainError(409, "FILE_NOT_READY", "File thuyết minh chưa quét đạt an toàn")
    if docx["mime_type"] not in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/pdf",
    }:
        raise DomainError(422, "DOC_TYPE", "File thuyết minh đề tài phải là DOCX hoặc PDF")

    new_status = "SUBMITTED" if payload.submit_now else "DRAFT"

    if payload.proposal_id:
        # Tạo phiên bản mới cho đề xuất đang DRAFT hoặc CHANGES_REQUESTED
        existing = _get_proposal(db, payload.proposal_id, lock=True)
        if existing["student_id"] != principal.user_id:
            raise DomainError(404, "NOT_FOUND", "Không tìm thấy đề xuất đề tài")
        if existing["status"] not in {"DRAFT", "CHANGES_REQUESTED"}:
            raise DomainError(
                409,
                "INVALID_TRANSITION",
                f"Chỉ bổ sung đề xuất ở trạng thái DRAFT hoặc CHANGES_REQUESTED (hiện: {existing['status']})",
            )
        proposal_id = payload.proposal_id
        next_rev = (
            db.scalar(
                text(
                    "SELECT COALESCE(MAX(revision_no), 0) + 1 FROM topic_proposal_versions WHERE proposal_id=:pid"
                ),
                {"pid": proposal_id},
            )
            or 1
        )
        version_id = uuid4()
        db.execute(
            text(
                """INSERT INTO topic_proposal_versions(
                    id, proposal_id, revision_no, proposed_title, english_title, problem_statement,
                    objectives, scope, features, technology_stack, keywords, preliminary_plan,
                    docx_file_id, created_by, submitted_at
                ) VALUES (
                    :vid, :pid, :rev, :title, :eng_title, :prob,
                    :obj, :scope, :feat, :tech, :kw, :plan,
                    :fid, :actor, :sub_at
                )"""
            ),
            {
                "vid": version_id,
                "pid": proposal_id,
                "rev": next_rev,
                "title": payload.proposed_title,
                "eng_title": payload.english_title,
                "prob": payload.problem_statement,
                "obj": payload.objectives,
                "scope": payload.scope,
                "feat": payload.features,
                "tech": payload.technology_stack,
                "kw": payload.keywords,
                "plan": payload.preliminary_plan,
                "fid": payload.docx_file_id,
                "actor": principal.user_id,
                "sub_at": db.scalar(text("SELECT now()")) if payload.submit_now else None,
            },
        )
        db.execute(
            text(
                """UPDATE topic_proposals
                   SET advisor_id=:aid, current_version_id=:vid, status=:status, updated_at=now()
                   WHERE id=:pid"""
            ),
            {
                "pid": proposal_id,
                "aid": assigned_advisor_id,
                "vid": version_id,
                "status": new_status,
            },
        )
        _audit(
            db,
            principal,
            proposal_id,
            "PROPOSAL_VERSION_CREATED",
            {"status": existing["status"], "revision_no": existing["revision_no"]},
            {"status": new_status, "revision_no": next_rev},
        )
    else:
        if db.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM topic_proposals WHERE enrollment_id=:eid AND status IN ('DRAFT','SUBMITTED','ADVISOR_APPROVED','CHANGES_REQUESTED','APPROVED'))"
            ),
            {"eid": enrollment["id"]},
        ):
            raise DomainError(
                409,
                "PROPOSAL_EXISTS",
                "Đã có đề xuất đề tài đang xử lý; vui lòng cập nhật phiên bản trên đề xuất đó",
            )
        proposal_id = uuid4()
        version_id = uuid4()
        db.execute(
            text(
                """INSERT INTO topic_proposals(
                    id, enrollment_id, advisor_id, current_version_id, status
                ) VALUES (:pid, :eid, :aid, NULL, :status)"""
            ),
            {
                "pid": proposal_id,
                "eid": enrollment["id"],
                "aid": assigned_advisor_id,
                "status": new_status,
            },
        )
        db.execute(
            text(
                """INSERT INTO topic_proposal_versions(
                    id, proposal_id, revision_no, proposed_title, english_title, problem_statement,
                    objectives, scope, features, technology_stack, keywords, preliminary_plan,
                    docx_file_id, created_by, submitted_at
                ) VALUES (
                    :vid, :pid, 1, :title, :eng_title, :prob,
                    :obj, :scope, :feat, :tech, :kw, :plan,
                    :fid, :actor, :sub_at
                )"""
            ),
            {
                "vid": version_id,
                "pid": proposal_id,
                "title": payload.proposed_title,
                "eng_title": payload.english_title,
                "prob": payload.problem_statement,
                "obj": payload.objectives,
                "scope": payload.scope,
                "feat": payload.features,
                "tech": payload.technology_stack,
                "kw": payload.keywords,
                "plan": payload.preliminary_plan,
                "fid": payload.docx_file_id,
                "actor": principal.user_id,
                "sub_at": db.scalar(text("SELECT now()")) if payload.submit_now else None,
            },
        )
        db.execute(
            text("UPDATE topic_proposals SET current_version_id=:vid WHERE id=:pid"),
            {"pid": proposal_id, "vid": version_id},
        )
        _audit(
            db,
            principal,
            proposal_id,
            "PROPOSAL_CREATED",
            None,
            {"status": new_status, "revision_no": 1, "proposed_title": payload.proposed_title},
        )

    result = _attach_versions(db, [_row_to_dict(_get_proposal(db, proposal_id))])[0]
    if payload.submit_now:
        _notify(
            db,
            assigned_advisor_id,
            "THESIS_PROPOSAL_SUBMITTED",
            f"Sinh viên {result['student_name']} ({result['student_code']}) đã nộp đề xuất đề tài: {payload.proposed_title}",
            {"proposal_id": str(proposal_id), "revision_no": result.get("revision_no")},
        )
    db.commit()
    return result


def advisor_review_proposal(db, principal, proposal_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("ADVISOR"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Giảng viên hướng dẫn")

    before = _get_proposal(db, proposal_id, lock=True)
    if before["advisor_id"] != principal.user_id:
        raise DomainError(
            404, "NOT_FOUND", "Không tìm thấy đề xuất trong danh sách hướng dẫn của bạn"
        )
    ensure_offering_writable(db, before["offering_id"])
    if payload.expected_revision and _row_to_dict(before)["revision"] != payload.expected_revision:
        raise DomainError(409, "STALE_PROPOSAL", "Đề xuất đã thay đổi; tải lại trước khi duyệt")
    if before["status"] != "SUBMITTED":
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            f"Chỉ nhận xét đề xuất ở trạng thái SUBMITTED (hiện: {before['status']})",
        )

    db.execute(
        text(
            """UPDATE topic_proposals
               SET status=:status, advisor_feedback=:feedback, updated_at=now()
               WHERE id=:id"""
        ),
        {
            "id": proposal_id,
            "status": payload.decision,
            "feedback": payload.reason,
        },
    )
    _audit(
        db,
        principal,
        proposal_id,
        "PROPOSAL_ADVISOR_REVIEWED",
        {"status": "SUBMITTED"},
        {"status": payload.decision},
        payload.reason or "GVHD thông qua đề xuất đề tài",
    )
    result = _attach_versions(db, [_row_to_dict(_get_proposal(db, proposal_id))])[0]
    decision_subjects = {
        "ADVISOR_APPROVED": "GVHD đã duyệt đề xuất đề tài (Cấp 1) và trình Khoa",
        "CHANGES_REQUESTED": "GVHD yêu cầu chỉnh sửa đề xuất đề tài",
        "REJECTED": "GVHD đã từ chối đề xuất đề tài",
    }
    _notify(
        db,
        before["student_id"],
        "THESIS_PROPOSAL_ADVISOR_REVIEWED",
        decision_subjects.get(payload.decision, "GVHD đã thẩm định đề xuất đề tài"),
        {"proposal_id": str(proposal_id), "decision": payload.decision, "reason": payload.reason},
    )
    db.commit()
    return result


def faculty_approve_proposal(db, principal, proposal_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa để phê duyệt đề tài")

    before = _get_proposal(db, proposal_id, lock=True)
    allowed_scope = db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": before["offering_id"], "actor": principal.user_id},
    )
    if not allowed_scope:
        raise DomainError(
            404, "NOT_FOUND", "Không tìm thấy đề xuất trong phạm vi khoa/đợt được cấp"
        )
    ensure_offering_writable(db, before["offering_id"])
    if payload.expected_revision and _row_to_dict(before)["revision"] != payload.expected_revision:
        raise DomainError(409, "STALE_PROPOSAL", "Đề xuất đã thay đổi; tải lại trước khi duyệt")
    if before["status"] != "ADVISOR_APPROVED":
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            f"Chỉ duyệt đề xuất đã được GVHD thông qua (ADVISOR_APPROVED; hiện: {before['status']})",
        )

    if payload.decision == "REJECTED":
        db.execute(
            text(
                """UPDATE topic_proposals
                   SET status='REJECTED', faculty_decision_by=:actor,
                       faculty_decision_at=now(), updated_at=now()
                   WHERE id=:id"""
            ),
            {"id": proposal_id, "actor": principal.user_id},
        )
        _audit(
            db,
            principal,
            proposal_id,
            "PROPOSAL_FACULTY_REJECTED",
            {"status": "ADVISOR_APPROVED"},
            {"status": "REJECTED"},
            payload.reason,
        )
        result = _attach_versions(db, [_row_to_dict(_get_proposal(db, proposal_id))])[0]
        _notify(
            db,
            before["student_id"],
            "THESIS_PROPOSAL_REJECTED",
            "Khoa đã từ chối đề xuất đề tài ĐATN",
            {"proposal_id": str(proposal_id), "reason": payload.reason},
        )
        _notify(
            db,
            before["advisor_id"],
            "THESIS_PROPOSAL_REJECTED",
            f"Khoa đã từ chối đề xuất đề tài của sinh viên {before['student_name']} ({before['student_code']})",
            {"proposal_id": str(proposal_id), "reason": payload.reason},
        )
        db.commit()
        return result

    # FACULTY_APPROVED -> APPROVED + thesis_topics + thesis_assignments
    db.execute(
        text("SELECT id FROM course_enrollments WHERE id=:eid FOR UPDATE"),
        {"eid": before["enrollment_id"]},
    )
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM thesis_assignments WHERE enrollment_id=:eid AND status='ACTIVE')"
        ),
        {"eid": before["enrollment_id"]},
    ):
        raise DomainError(409, "ASSIGNMENT_EXISTS", "Sinh viên đã có phân công ĐATN đang hoạt động")

    topic_id = uuid4()
    db.execute(
        text(
            """INSERT INTO thesis_topics(
                id, offering_id, title, description, creator_id, scope, keywords, status
            ) VALUES (
                :tid, :oid, :title, :desc, :creator, :scope, :tech, 'APPROVED'
            )"""
        ),
        {
            "tid": topic_id,
            "oid": before["offering_id"],
            "title": before["proposed_title"],
            "desc": before["objectives"],
            "creator": before["student_id"],
            "scope": before["topic_scope"],
            "tech": before["keywords"] or before["technology_stack"],
        },
    )
    assignment_id = uuid4()
    db.execute(
        text(
            """INSERT INTO thesis_assignments(
                id, enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility
            ) VALUES (
                :aid, :eid, :oid, :tid, :adv, 'ACTIVE', 'PENDING'
            )"""
        ),
        {
            "aid": assignment_id,
            "eid": before["enrollment_id"],
            "oid": before["offering_id"],
            "tid": topic_id,
            "adv": before["advisor_id"],
        },
    )
    db.execute(
        text(
            """UPDATE topic_proposals
               SET status='APPROVED', faculty_decision_by=:actor,
                   faculty_decision_at=now(), updated_at=now()
               WHERE id=:id"""
        ),
        {"id": proposal_id, "actor": principal.user_id},
    )
    reason = payload.reason or "Khoa phê duyệt đề xuất đề tài và giao nhiệm vụ ĐATN"
    _audit(
        db,
        principal,
        proposal_id,
        "PROPOSAL_FACULTY_APPROVED",
        {"status": "ADVISOR_APPROVED"},
        {"status": "APPROVED", "topic_id": str(topic_id), "assignment_id": str(assignment_id)},
        reason,
    )
    db.execute(
        text(
            """INSERT INTO notifications(recipient_id, type, subject, payload_json)
            VALUES(:uid, 'THESIS_PROPOSAL_APPROVED', 'Khoa đã phê duyệt đề tài ĐATN', CAST(:payload AS jsonb))"""
        ),
        {
            "uid": before["student_id"],
            "payload": json.dumps(
                {
                    "proposal_id": str(proposal_id),
                    "topic_id": str(topic_id),
                    "assignment_id": str(assignment_id),
                }
            ),
        },
    )
    result = _attach_versions(db, [_row_to_dict(_get_proposal(db, proposal_id))])[0]
    result["topic_id"] = str(topic_id)
    result["assignment_id"] = str(assignment_id)
    db.commit()
    return result


def list_staff_by_role(db, principal, role: str):
    if not (principal.has_role("FACULTY") or principal.has_role("TRAINING")):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa hoặc Đào tạo mới được tra cứu danh sách cán bộ")
    params = {"role": role, "actor": principal.user_id}
    scope_cond = ""
    if not principal.has_role("TRAINING"):
        scope_cond = """ AND EXISTS(
            SELECT 1 FROM user_roles f_ur
            JOIN roles f_role ON f_role.id = f_ur.role_id
            WHERE f_ur.user_id = :actor
              AND f_role.code = 'FACULTY'
              AND (f_ur.valid_from IS NULL OR f_ur.valid_from <= now())
              AND (f_ur.valid_to IS NULL OR f_ur.valid_to > now())
              AND (f_ur.faculty_id IS NULL OR f_ur.faculty_id = sp.faculty_id)
        )"""
    rows = db.execute(
        text(
            f"""SELECT DISTINCT sp.user_id AS id, sp.staff_code, sp.full_name, sp.faculty_id, u.email
            FROM staff_profiles sp
            JOIN users u ON u.id = sp.user_id
            JOIN user_roles ur ON ur.user_id = sp.user_id
            JOIN roles r ON r.id = ur.role_id
            WHERE u.status = 'ACTIVE'
              AND r.code = :role
              AND (ur.valid_from IS NULL OR ur.valid_from <= now())
              AND (ur.valid_to IS NULL OR ur.valid_to >= now())
              {scope_cond}
            ORDER BY sp.full_name, sp.staff_code"""
        ),
        params,
    ).mappings()
    return [dict(r) for r in rows]
