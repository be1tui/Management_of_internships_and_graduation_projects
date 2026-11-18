"""Posting service: tạo, gửi duyệt, kiểm duyệt và liệt kê tin tuyển dụng."""

import json
from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.academic.catalog_changes import with_revision
from app.modules.admin.service import search_pattern

ACTIVE_RESERVATION_STATUSES = (
    "RESERVED",
    "STUDENT_CONFIRMED",
    "CONFIRMED_BY_FACULTY",
)

SELECT_POSTING = """
SELECT p.*,
    ep.enterprise_id,
    e.legal_name enterprise_name,
    e.status enterprise_status,
    ep.status partnership_status,
    ep.valid_from partnership_valid_from,
    ep.valid_to partnership_valid_to,
    COALESCE(al.after_json->'skills', '[]'::jsonb) AS skills,
    al.after_json->>'allowance' AS allowance,
    GREATEST(
        p.quota - (
            SELECT count(*) FROM internship_applications ia
            WHERE ia.posting_id = p.id
              AND ia.status IN ('RESERVED', 'STUDENT_CONFIRMED', 'CONFIRMED_BY_FACULTY')
        ),
        0
    )::int AS remaining_quota
FROM internship_postings p
JOIN enterprise_partnerships ep ON ep.id = p.partnership_id
JOIN enterprises e ON e.id = ep.enterprise_id
LEFT JOIN audit_logs al
    ON al.entity = 'internship_postings'
   AND al.entity_id = p.id
   AND al.action = 'POSTING_CREATED'
"""


def _row_to_dict(row):
    data = with_revision("internship_postings", dict(row))
    if not isinstance(data.get("skills"), list):
        data["skills"] = []
    return data


def _get_posting(db, posting_id, lock=False):
    suffix = " FOR UPDATE OF p" if lock else ""
    row = (
        db.execute(
            text(SELECT_POSTING + " WHERE p.id=:id" + suffix),
            {"id": posting_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy tin tuyển dụng")
    return dict(row)


def _require_enterprise_member(db, principal, roles=("ADMIN", "RECRUITER", "SUPERVISOR", "VIEWER")):
    if not principal.has_role("ENTERPRISE"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Doanh nghiệp")
    member = (
        db.execute(
            text(
                """SELECT em.*, e.status enterprise_status
                FROM enterprise_members em
                JOIN enterprises e ON e.id = em.enterprise_id
                WHERE em.user_id=:uid AND em.active=true"""
            ),
            {"uid": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not member:
        raise DomainError(
            403, "ENTERPRISE_MEMBER_INACTIVE", "Tài khoản chưa được kích hoạt tại doanh nghiệp"
        )
    if member["enterprise_status"] != "ACTIVE":
        raise DomainError(403, "ENTERPRISE_INACTIVE", "Doanh nghiệp không còn hoạt động")
    if member["member_role"] not in roles:
        raise DomainError(403, "FORBIDDEN", "Vai trò thành viên doanh nghiệp không đủ quyền")
    return dict(member)


def _require_faculty(principal):
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa để kiểm duyệt tin tuyển dụng")


def _audit(db, principal, posting_id, action, before, after, reason=None):
    params = {
        "actor": principal.user_id,
        "id": posting_id,
        "action": action,
        "before": json.dumps(before, default=str) if before else None,
        "after": json.dumps(after, default=str),
        "reason": reason,
    }
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
            VALUES(:actor,'internship_postings',:id,:action,
                   CAST(:before AS jsonb),CAST(:after AS jsonb))"""
        ),
        params,
    )
    if reason:
        db.execute(
            text(
                """INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
                VALUES('internship_postings',:id,:action,:actor,:reason,
                       CAST(:before AS jsonb),CAST(:after AS jsonb))"""
            ),
            params,
        )


def list_postings(db, principal, scope, page, search=None, work_mode=None, status=None):
    conds = ["1=1"]
    params = {
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "work_mode": work_mode,
        "status": status,
        "offset": page.offset,
        "limit": page.page_size,
    }

    if scope == "enterprise":
        member = _require_enterprise_member(db, principal)
        conds.append("ep.enterprise_id = :eid")
        params["eid"] = member["enterprise_id"]
    elif scope == "faculty":
        _require_faculty(principal)
    elif scope == "student":
        if not principal.has_role("STUDENT"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Sinh viên")
        conds.append("p.status = 'PUBLISHED'")
        conds.append("p.due_at >= now()")
        conds.append("ep.status = 'ACTIVE'")
        conds.append("CURRENT_DATE BETWEEN ep.valid_from AND ep.valid_to")
    else:
        raise DomainError(422, "INVALID_SCOPE", "Phạm vi không hợp lệ")

    if params["search"] is not None:
        conds.append(
            "(p.title ILIKE :pattern OR e.legal_name ILIKE :pattern OR p.position_name ILIKE :pattern)"
        )
    if work_mode:
        conds.append("p.work_mode = :work_mode")
    if status and scope != "student":
        conds.append("p.status = :status")

    where = " AND ".join(conds)
    total = db.scalar(
        text(
            "SELECT count(*) FROM internship_postings p "
            "JOIN enterprise_partnerships ep ON ep.id = p.partnership_id "
            "JOIN enterprises e ON e.id = ep.enterprise_id WHERE " + where
        ),
        params,
    )
    rows = db.execute(
        text(
            SELECT_POSTING
            + " WHERE "
            + where
            + " ORDER BY p.created_at DESC, p.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [_row_to_dict(r) for r in rows], total


def create_posting(db, principal, payload):
    lock_actor(db, principal)
    member = _require_enterprise_member(db, principal, roles=("ADMIN", "RECRUITER"))

    if payload.due_at.tzinfo is None:
        due_at = payload.due_at.replace(tzinfo=timezone.utc)
    else:
        due_at = payload.due_at
    if due_at <= datetime.now(timezone.utc):
        raise DomainError(422, "INVALID_DUE_DATE", "Hạn nộp hồ sơ phải ở tương lai")

    if payload.partnership_id:
        partnership = (
            db.execute(
                text(
                    """SELECT * FROM enterprise_partnerships
                    WHERE id=:pid AND enterprise_id=:eid FOR SHARE"""
                ),
                {"pid": payload.partnership_id, "eid": member["enterprise_id"]},
            )
            .mappings()
            .first()
        )
    else:
        partnership = (
            db.execute(
                text(
                    """SELECT * FROM enterprise_partnerships
                    WHERE enterprise_id=:eid AND status='ACTIVE'
                      AND CURRENT_DATE BETWEEN valid_from AND valid_to
                    ORDER BY valid_to DESC, created_at DESC LIMIT 1 FOR SHARE"""
                ),
                {"eid": member["enterprise_id"]},
            )
            .mappings()
            .first()
        )

    if not partnership:
        raise DomainError(
            403,
            "PARTNERSHIP_NOT_ACTIVE",
            "Doanh nghiệp chưa có liên kết ACTIVE còn hiệu lực để tạo tin tuyển",
        )
    today = date.today()
    if partnership["status"] != "ACTIVE" or not (
        partnership["valid_from"] <= today <= partnership["valid_to"]
    ):
        raise DomainError(
            409,
            "PARTNERSHIP_NOT_ACTIVE",
            "Liên kết doanh nghiệp không còn hiệu lực",
        )

    posting_id = uuid4()
    skills = [s.strip() for s in (payload.skills or []) if s and s.strip()]
    db.execute(
        text(
            """INSERT INTO internship_postings(
                id, partnership_id, title, description, requirements, position_name,
                location, work_mode, quota, due_at, start_date, end_date, status
            ) VALUES (
                :id, :pid, :title, :desc, :req, :pos,
                :loc, :mode, :quota, :due, :start_d, :end_d, 'DRAFT'
            )"""
        ),
        {
            "id": posting_id,
            "pid": partnership["id"],
            "title": payload.title,
            "desc": payload.description,
            "req": payload.requirements,
            "pos": payload.position_name or payload.title,
            "loc": payload.location,
            "mode": payload.work_mode,
            "quota": payload.quota,
            "due": due_at,
            "start_d": payload.start_date,
            "end_d": payload.end_date,
        },
    )
    _audit(
        db,
        principal,
        posting_id,
        "POSTING_CREATED",
        None,
        {
            "status": "DRAFT",
            "partnership_id": str(partnership["id"]),
            "title": payload.title,
            "quota": payload.quota,
            "skills": skills,
            "allowance": payload.allowance,
        },
    )
    result = _row_to_dict(_get_posting(db, posting_id))
    db.commit()
    return result


def submit_posting(db, principal, posting_id, payload=None):
    lock_actor(db, principal)
    member = _require_enterprise_member(db, principal, roles=("ADMIN", "RECRUITER"))
    before = _get_posting(db, posting_id, lock=True)
    if before["enterprise_id"] != member["enterprise_id"]:
        raise DomainError(403, "FORBIDDEN", "Tin tuyển dụng không thuộc doanh nghiệp của bạn")
    if payload and payload.expected_revision:
        if _row_to_dict(before)["revision"] != payload.expected_revision:
            raise DomainError(
                409, "STALE_POSTING", "Tin tuyển dụng đã thay đổi; tải lại trước khi gửi"
            )
    if before["status"] not in {"DRAFT", "REJECTED"}:
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            f"Chỉ gửi duyệt tin ở trạng thái DRAFT hoặc REJECTED (hiện: {before['status']})",
        )
    today = date.today()
    if before["partnership_status"] != "ACTIVE" or not (
        before["partnership_valid_from"] <= today <= before["partnership_valid_to"]
    ):
        raise DomainError(409, "PARTNERSHIP_NOT_ACTIVE", "Liên kết doanh nghiệp không còn hiệu lực")

    db.execute(
        text(
            "UPDATE internship_postings SET status='PENDING_REVIEW', updated_at=now() WHERE id=:id"
        ),
        {"id": posting_id},
    )
    _audit(
        db,
        principal,
        posting_id,
        "POSTING_SUBMITTED",
        {"status": before["status"]},
        {"status": "PENDING_REVIEW"},
    )
    result = _row_to_dict(_get_posting(db, posting_id))
    db.commit()
    return result


def moderate_posting(db, principal, posting_id, payload):
    lock_actor(db, principal)
    _require_faculty(principal)
    before = _get_posting(db, posting_id, lock=True)
    if payload.expected_revision:
        if _row_to_dict(before)["revision"] != payload.expected_revision:
            raise DomainError(
                409, "STALE_POSTING", "Tin tuyển dụng đã thay đổi; tải lại trước khi duyệt"
            )
    if before["status"] != "PENDING_REVIEW":
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            f"Chỉ kiểm duyệt tin ở trạng thái PENDING_REVIEW (hiện: {before['status']})",
        )

    if payload.decision == "APPROVE":
        today = date.today()
        if (
            before["partnership_status"] != "ACTIVE"
            or before["enterprise_status"] != "ACTIVE"
            or not (before["partnership_valid_from"] <= today <= before["partnership_valid_to"])
        ):
            raise DomainError(
                409,
                "PARTNERSHIP_NOT_ACTIVE",
                "Liên kết doanh nghiệp không còn hiệu lực để công bố tin",
            )
        new_status = "PUBLISHED"
        action = "POSTING_PUBLISHED"
    else:
        new_status = "REJECTED"
        action = "POSTING_REJECTED"

    db.execute(
        text(
            """UPDATE internship_postings
               SET status=:status,
                   moderated_by=:actor,
                   moderation_note=:note,
                   updated_at=now()
               WHERE id=:id"""
        ),
        {
            "id": posting_id,
            "status": new_status,
            "actor": principal.user_id,
            "note": payload.reason,
        },
    )
    _audit(
        db,
        principal,
        posting_id,
        action,
        {"status": "PENDING_REVIEW"},
        {"status": new_status, "moderated_by": str(principal.user_id)},
        payload.reason or "Kiểm duyệt công bố tin tuyển dụng",
    )
    result = _row_to_dict(_get_posting(db, posting_id))
    db.commit()
    return result
