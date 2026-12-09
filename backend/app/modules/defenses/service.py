"""Service cho Hội đồng bảo vệ ĐATN (Phase 6)."""

import json
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.academic.offering_scope import ensure_offering_writable, offering_visibility_sql
from app.modules.internships.external_service import faculty_scope
from app.modules.theses.assignment_service import _notify


def _panel_dto(db, row):
    data = dict(row)
    members = db.execute(
        text(
            """SELECT pm.*, sp.full_name, sp.full_name AS staff_name, sp.staff_code
            FROM panel_members pm
            JOIN staff_profiles sp ON sp.user_id = pm.staff_id
            WHERE pm.panel_id = :pid
            ORDER BY CASE pm.role WHEN 'CHAIR' THEN 1 WHEN 'SECRETARY' THEN 2 WHEN 'REVIEWER' THEN 3 ELSE 4 END, sp.full_name"""
        ),
        {"pid": data["id"]},
    ).mappings()
    data["members"] = [dict(m) for m in members]
    return data


def list_offerings(db, principal, *, include_archived: bool = False):
    if not (principal.has_role("FACULTY") or principal.has_role("TRAINING")):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa hoặc Đào tạo")
    params = {"actor": principal.user_id}
    scope_cond = "1=1" if principal.has_role("TRAINING") else faculty_scope("o")
    status_cond = "1=1" if include_archived else "o.status NOT IN ('CLOSED', 'ARCHIVED')"
    rows = db.execute(
        text(
            f"""SELECT o.id, o.name, o.status, o.faculty_id, o.start_at, o.end_at,
                o.reviewer_required, f.name AS faculty_name, t.academic_year, t.semester
            FROM course_offerings o
            JOIN faculties f ON f.id = o.faculty_id
            JOIN academic_terms t ON t.id = o.term_id
            WHERE {scope_cond} AND {status_cond}
            ORDER BY CASE WHEN o.status IN ('OPEN', 'ACTIVE') THEN 0 ELSE 1 END, o.start_at DESC, o.name"""
        ),
        params,
    ).mappings()
    return [dict(r) for r in rows]


def list_panels(db, principal, page, *, offering_id=None, include_archived: bool = False):
    if not principal.roles:
        raise DomainError(403, "FORBIDDEN", "Cần vai trò hợp lệ")
    params = {"actor": principal.user_id, "offset": page.offset, "limit": page.page_size}
    if offering_id is not None:
        params["offering_id"] = offering_id
    vis = offering_visibility_sql("o", offering_id=offering_id, include_archived=include_archived)
    if principal.has_role("FACULTY"):
        cond = f"{faculty_scope('o')} AND {vis}"
    elif principal.has_role("PANEL"):
        cond = (
            "EXISTS(SELECT 1 FROM panel_members pm WHERE pm.panel_id=dp.id AND pm.staff_id=:actor AND pm.active=true)"
            f" AND {vis}"
        )
    elif principal.has_role("STUDENT"):
        cond = """EXISTS(
            SELECT 1 FROM defense_schedules ds
            JOIN thesis_assignments ta ON ta.id=ds.assignment_id
            JOIN course_enrollments ce ON ce.id=ta.enrollment_id
            WHERE ds.panel_id=dp.id AND ce.student_id=:actor
        )"""
    else:
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa, Thành viên hội đồng hoặc Sinh viên")

    total = db.scalar(
        text(
            "SELECT count(*) FROM defense_panels dp JOIN course_offerings o ON o.id=dp.offering_id WHERE "
            + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            """SELECT dp.*, o.name offering_name, o.faculty_id
            FROM defense_panels dp
            JOIN course_offerings o ON o.id = dp.offering_id
            WHERE """
            + cond
            + " ORDER BY dp.session_at DESC, dp.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [_panel_dto(db, r) for r in rows], total


def create_panel(db, principal, payload):
    lock_actor(db, principal)
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa mới được thành lập hội đồng bảo vệ")

    if payload.offering_id:
        offering = (
            db.execute(
                text("SELECT * FROM course_offerings o WHERE o.id=:oid AND " + faculty_scope("o")),
                {"oid": payload.offering_id, "actor": principal.user_id},
            )
            .mappings()
            .first()
        )
    else:
        offering = (
            db.execute(
                text(
                    "SELECT * FROM course_offerings o WHERE o.status IN ('OPEN','ACTIVE') AND "
                    + faculty_scope("o")
                    + " ORDER BY o.start_at DESC LIMIT 1"
                ),
                {"actor": principal.user_id},
            )
            .mappings()
            .first()
        )
    if not offering:
        raise DomainError(
            404, "OFFERING_NOT_FOUND", "Không tìm thấy đợt học phần trong phạm vi khoa"
        )
    ensure_offering_writable(db, offering["id"])

    # Kiểm tra từng thành viên phải có staff_profiles ACTIVE và vai trò PANEL còn hiệu lực
    for m in payload.member_ids:
        staff = (
            db.execute(
                text(
                    "SELECT sp.user_id, u.status FROM staff_profiles sp JOIN users u ON u.id=sp.user_id WHERE sp.user_id=:uid"
                ),
                {"uid": m.staff_id},
            )
            .mappings()
            .first()
        )
        if not staff or staff["status"] != "ACTIVE":
            raise DomainError(404, "STAFF_NOT_FOUND", "Không tìm thấy hồ sơ cán bộ hội đồng hợp lệ")
        has_panel_role = db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                    WHERE ur.user_id=:uid AND r.code='PANEL'
                      AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                      AND (ur.valid_to IS NULL OR ur.valid_to > now())
                )"""
            ),
            {"uid": m.staff_id},
        )
        if not has_panel_role:
            raise DomainError(
                409,
                "PANEL_ROLE_REQUIRED",
                "Cán bộ chưa có vai trò Thành viên hội đồng còn hiệu lực",
            )

    panel_id = uuid4()
    db.execute(
        text(
            """INSERT INTO defense_panels(id, offering_id, name, location, session_at, status)
            VALUES(:id, :oid, :name, :loc, :sat, 'CONFIRMED')"""
        ),
        {
            "id": panel_id,
            "oid": offering["id"],
            "name": payload.name,
            "loc": payload.location,
            "sat": payload.session_at,
        },
    )
    for m in payload.member_ids:
        db.execute(
            text(
                """INSERT INTO panel_members(panel_id, staff_id, role, required_flag, active)
                VALUES(:pid, :sid, :role, true, true)"""
            ),
            {"pid": panel_id, "sid": m.staff_id, "role": m.role},
        )

    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
            VALUES(:actor,'defense_panels',:id,'PANEL_CREATED',CAST(:after AS jsonb))"""
        ),
        {
            "actor": principal.user_id,
            "id": panel_id,
            "after": json.dumps({"name": payload.name, "members": len(payload.member_ids)}),
        },
    )
    row = (
        db.execute(
            text(
                "SELECT dp.*, o.name offering_name, o.faculty_id FROM defense_panels dp JOIN course_offerings o ON o.id=dp.offering_id WHERE dp.id=:id"
            ),
            {"id": panel_id},
        )
        .mappings()
        .one()
    )
    result = _panel_dto(db, row)
    db.commit()
    return result


SELECT_SCHEDULE = """
SELECT ds.*,
    dp.name panel_name,
    dp.offering_id,
    o.faculty_id,
    ce.student_id,
    sp.student_code,
    sp.full_name student_name,
    t.title topic_title,
    ta.advisor_id,
    ra.reviewer_id,
    rev.full_name reviewer_name,
    dm.id minutes_id,
    dm.created_by minutes_created_by,
    dm.conclusion minutes_conclusion,
    dm.attendance_json minutes_attendance_json,
    dm.notes minutes_notes,
    dm.signed_file_id minutes_signed_file_id,
    dm.confirmed_at minutes_confirmed_at,
    dm.confirmed_by minutes_confirmed_by
FROM defense_schedules ds
JOIN defense_panels dp ON dp.id = ds.panel_id
JOIN course_offerings o ON o.id = dp.offering_id
JOIN thesis_assignments ta ON ta.id = ds.assignment_id
JOIN course_enrollments ce ON ce.id = ta.enrollment_id
JOIN student_profiles sp ON sp.user_id = ce.student_id
JOIN thesis_topics t ON t.id = ta.topic_id
LEFT JOIN LATERAL (
    SELECT ra2.reviewer_id
    FROM reviewer_assignments ra2
    WHERE ra2.assignment_id = ta.id AND ra2.status <> 'CANCELLED'
    ORDER BY ra2.assigned_at DESC, ra2.id DESC
    LIMIT 1
) ra ON TRUE
LEFT JOIN staff_profiles rev ON rev.user_id = ra.reviewer_id
LEFT JOIN defense_minutes dm ON dm.schedule_id = ds.id
"""


def _schedule_dto(db, row):
    data = dict(row)
    scores = [
        dict(s)
        for s in db.execute(
            text(
                """SELECT cs.*, pm.staff_id, pm.role member_role, sp.full_name member_name
                FROM council_scores cs
                JOIN panel_members pm ON pm.id = cs.member_id
                JOIN staff_profiles sp ON sp.user_id = pm.staff_id
                WHERE cs.schedule_id = :sid
                ORDER BY cs.created_at"""
            ),
            {"sid": data["id"]},
        ).mappings()
    ]
    items_by_score: dict = {}
    if scores:
        score_ids = [s["id"] for s in scores]
        item_rows = db.execute(
            text(
                """SELECT council_score_id, criterion_code, raw_score, weight
                FROM council_score_items
                WHERE council_score_id = ANY(:sids)
                ORDER BY created_at, criterion_code"""
            ),
            {"sids": score_ids},
        ).mappings()
        for item in item_rows:
            cid = item["council_score_id"]
            max_sc = round(float(item["weight"]) * 10.0, 2)
            sc_val = float(item["raw_score"])
            items_by_score.setdefault(cid, []).append(
                {
                    "criterion_code": item["criterion_code"],
                    "criterion": item["criterion_code"],
                    "label": item["criterion_code"],
                    "max_score": max_sc,
                    "score": sc_val,
                    "raw_score": sc_val,
                    "weight": float(item["weight"]),
                }
            )
    for s in scores:
        s["rubric_items"] = items_by_score.get(s["id"], [])
    data["scores"] = scores
    if data.get("minutes_id") is not None:
        data["minutes"] = {
            "id": data["minutes_id"],
            "schedule_id": data["id"],
            "created_by": data.get("minutes_created_by"),
            "signed_file_id": data.get("minutes_signed_file_id"),
            "conclusion": data.get("minutes_conclusion"),
            "attendance_json": data.get("minutes_attendance_json") or {},
            "notes": data.get("minutes_notes") or "",
            "confirmed_at": data.get("minutes_confirmed_at"),
            "confirmed_by": data.get("minutes_confirmed_by"),
        }
    else:
        data["minutes"] = None
    return data


def _get_schedule(db, schedule_id, lock=False):
    suffix = " FOR UPDATE OF ds" if lock else ""
    row = (
        db.execute(
            text(SELECT_SCHEDULE + " WHERE ds.id=:id" + suffix),
            {"id": schedule_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy lịch bảo vệ")
    return dict(row)


def list_schedules(db, principal, scope, page, *, offering_id=None, include_archived: bool = False):
    params = {"actor": principal.user_id, "offset": page.offset, "limit": page.page_size}
    if offering_id is not None:
        params["offering_id"] = offering_id
    vis = offering_visibility_sql("o", offering_id=offering_id, include_archived=include_archived)
    if scope == "student":
        if not principal.has_role("STUDENT"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Sinh viên")
        cond = "ce.student_id = :actor"
    elif scope == "council":
        if not principal.has_role("PANEL"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Thành viên hội đồng")
        cond = (
            "EXISTS(SELECT 1 FROM panel_members pm WHERE pm.panel_id=ds.panel_id AND pm.staff_id=:actor AND pm.active=true)"
            f" AND {vis}"
        )
    elif scope == "faculty":
        if not principal.has_role("FACULTY"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa")
        cond = f"{faculty_scope('o')} AND {vis}"
    else:
        raise DomainError(422, "INVALID_SCOPE", "Phạm vi không hợp lệ")

    total = db.scalar(
        text(
            "SELECT count(*) FROM defense_schedules ds "
            "JOIN defense_panels dp ON dp.id=ds.panel_id "
            "JOIN course_offerings o ON o.id=dp.offering_id "
            "JOIN thesis_assignments ta ON ta.id=ds.assignment_id "
            "JOIN course_enrollments ce ON ce.id=ta.enrollment_id WHERE " + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            SELECT_SCHEDULE
            + " WHERE "
            + cond
            + " ORDER BY ds.start_at ASC, ds.id ASC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [_schedule_dto(db, r) for r in rows], total


def _check_schedule_conflicts(
    db,
    *,
    panel_id,
    assignment_id,
    student_id,
    advisor_id,
    start_at,
    end_at,
    room: str,
    exclude_schedule_id=None,
):
    base_params = {
        "pid": panel_id,
        "aid": assignment_id,
        "sid": student_id,
        "room": room,
        "start_at": start_at,
        "end_at": end_at,
        "excl": exclude_schedule_id,
    }
    if db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM defense_schedules ds
                WHERE ds.room = :room
                  AND ds.status <> 'CANCELLED'
                  AND ds.id IS DISTINCT FROM :excl
                  AND ds.start_at < :end_at AND ds.end_at > :start_at
            )"""
        ),
        base_params,
    ):
        raise DomainError(409, "SCHEDULE_CONFLICT", "Trùng phòng bảo vệ trong khung giờ này")

    if db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM defense_schedules ds
                JOIN thesis_assignments ta ON ta.id = ds.assignment_id
                JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                WHERE ce.student_id = :sid
                  AND ds.status <> 'CANCELLED'
                  AND ds.id IS DISTINCT FROM :excl
                  AND ds.start_at < :end_at AND ds.end_at > :start_at
            )"""
        ),
        base_params,
    ):
        raise DomainError(409, "SCHEDULE_CONFLICT", "Sinh viên đã có lịch bảo vệ trùng khung giờ")

    if db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM defense_schedules ds
                JOIN panel_members pm_other ON pm_other.panel_id = ds.panel_id AND pm_other.active = true
                JOIN panel_members pm_cur ON pm_cur.staff_id = pm_other.staff_id
                     AND pm_cur.panel_id = :pid AND pm_cur.active = true
                WHERE ds.status <> 'CANCELLED'
                  AND ds.id IS DISTINCT FROM :excl
                  AND ds.start_at < :end_at AND ds.end_at > :start_at
            )"""
        ),
        base_params,
    ):
        raise DomainError(
            409, "SCHEDULE_CONFLICT", "Thành viên hội đồng bị trùng lịch bảo vệ khác"
        )

    reviewer_id = db.scalar(
        text(
            """SELECT reviewer_id FROM reviewer_assignments
            WHERE assignment_id = :aid AND status <> 'CANCELLED'
            ORDER BY assigned_at DESC, id DESC LIMIT 1"""
        ),
        {"aid": assignment_id},
    )
    related_staff = [uid for uid in (advisor_id, reviewer_id) if uid is not None]
    if related_staff and db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM defense_schedules ds
                JOIN thesis_assignments ta2 ON ta2.id = ds.assignment_id
                LEFT JOIN reviewer_assignments ra2 ON ra2.assignment_id = ta2.id AND ra2.status <> 'CANCELLED'
                WHERE ds.status <> 'CANCELLED'
                  AND ds.id IS DISTINCT FROM :excl
                  AND ds.start_at < :end_at AND ds.end_at > :start_at
                  AND (
                      ta2.advisor_id = ANY(:sids)
                      OR ra2.reviewer_id = ANY(:sids)
                      OR EXISTS(
                          SELECT 1 FROM panel_members pm2
                          WHERE pm2.panel_id = ds.panel_id AND pm2.active = true AND pm2.staff_id = ANY(:sids)
                      )
                  )
            )"""
        ),
        {**base_params, "sids": related_staff},
    ):
        raise DomainError(
            409, "SCHEDULE_CONFLICT", "GVHD hoặc GVPB của đề tài bị trùng lịch bảo vệ khác"
        )


def create_schedule(db, principal, payload):
    lock_actor(db, principal)
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa mới được xếp lịch bảo vệ")

    panel = (
        db.execute(
            text(
                "SELECT dp.* FROM defense_panels dp JOIN course_offerings o ON o.id=dp.offering_id WHERE dp.id=:pid AND "
                + faculty_scope("o")
            ),
            {"pid": payload.panel_id, "actor": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not panel:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy hội đồng trong phạm vi khoa")
    ensure_offering_writable(db, panel["offering_id"])

    assignment = (
        db.execute(
            text("SELECT * FROM thesis_assignments WHERE id=:aid FOR SHARE"),
            {"aid": payload.assignment_id},
        )
        .mappings()
        .first()
    )
    if not assignment:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phân công ĐATN")
    if assignment["offering_id"] != panel["offering_id"]:
        raise DomainError(
            409, "OFFERING_MISMATCH", "Hội đồng và đề tài không thuộc cùng đợt học phần"
        )
    if assignment["status"] != "ACTIVE" or assignment["defense_eligibility"] != "READY":
        raise DomainError(
            409,
            "NOT_DEFENSE_READY",
            "Đề tài phải ở trạng thái ACTIVE và đủ điều kiện bảo vệ (READY)",
        )

    student_id = db.scalar(
        text("SELECT student_id FROM course_enrollments WHERE id=:eid"),
        {"eid": assignment["enrollment_id"]},
    )
    _check_schedule_conflicts(
        db,
        panel_id=payload.panel_id,
        assignment_id=payload.assignment_id,
        student_id=student_id,
        advisor_id=assignment["advisor_id"],
        start_at=payload.start_at,
        end_at=payload.end_at,
        room=payload.room,
    )

    attempt_no = (
        db.scalar(
            text(
                "SELECT COALESCE(MAX(attempt_no), 0) + 1 FROM defense_schedules WHERE assignment_id=:aid"
            ),
            {"aid": payload.assignment_id},
        )
        or 1
    )
    schedule_id = uuid4()
    try:
        db.execute(
            text(
                """INSERT INTO defense_schedules(
                    id, panel_id, assignment_id, start_at, end_at, room, timezone, attempt_no, status
                ) VALUES (
                    :id, :pid, :aid, :start_at, :end_at, :room, 'Asia/Ho_Chi_Minh', :att, 'SCHEDULED'
                )"""
            ),
            {
                "id": schedule_id,
                "pid": payload.panel_id,
                "aid": payload.assignment_id,
                "start_at": payload.start_at,
                "end_at": payload.end_at,
                "room": payload.room,
                "att": attempt_no,
            },
        )
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError(
            409,
            "SCHEDULE_CONFLICT",
            "Trùng phòng bảo vệ hoặc trùng khung giờ của sinh viên",
        ) from exc

    result = _schedule_dto(db, _get_schedule(db, schedule_id))
    _notify(
        db,
        result["student_id"],
        "DEFENSE_SCHEDULED",
        f"Khoa đã xếp lịch bảo vệ ĐATN tại phòng {payload.room}",
        {"schedule_id": str(schedule_id), "assignment_id": str(payload.assignment_id), "room": payload.room},
    )
    notified_staff = set()
    if result.get("advisor_id"):
        _notify(
            db,
            result["advisor_id"],
            "DEFENSE_SCHEDULED",
            f"Sinh viên {result['student_name']} ({result['student_code']}) đã có lịch bảo vệ tại phòng {payload.room}",
            {"schedule_id": str(schedule_id), "assignment_id": str(payload.assignment_id)},
        )
        notified_staff.add(str(result["advisor_id"]))
    panel_members = db.execute(
        text("SELECT staff_id FROM panel_members WHERE panel_id=:pid"),
        {"pid": payload.panel_id},
    ).scalars()
    for mid in panel_members:
        if str(mid) not in notified_staff:
            _notify(
                db,
                mid,
                "DEFENSE_SCHEDULED",
                f"Bạn có lịch chấm Hội đồng bảo vệ ĐATN cho sinh viên {result['student_name']} ({result['student_code']}) tại phòng {payload.room}",
                {"schedule_id": str(schedule_id), "panel_id": str(payload.panel_id)},
            )
            notified_staff.add(str(mid))
    db.commit()
    return result


def reschedule(db, principal, schedule_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("FACULTY"):
        raise DomainError(403, "FORBIDDEN", "Chỉ Khoa mới được thay đổi trạng thái lịch bảo vệ")

    before = _get_schedule(db, schedule_id, lock=True)
    if not db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": before["offering_id"], "actor": principal.user_id},
    ):
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy lịch bảo vệ trong phạm vi khoa")
    if before["status"] == "COMPLETED":
        raise DomainError(409, "SESSION_CLOSED", "Phiên bảo vệ đã đóng, không thể thay đổi")
    ensure_offering_writable(db, before["offering_id"])

    if payload.status == "SCHEDULED":
        _check_schedule_conflicts(
            db,
            panel_id=before["panel_id"],
            assignment_id=before["assignment_id"],
            student_id=before["student_id"],
            advisor_id=before["advisor_id"],
            start_at=before["start_at"],
            end_at=before["end_at"],
            room=before["room"],
            exclude_schedule_id=schedule_id,
        )

    try:
        db.execute(
            text(
                """UPDATE defense_schedules
                   SET status=:status, status_reason=:reason, updated_at=now()
                   WHERE id=:id"""
            ),
            {"id": schedule_id, "status": payload.status, "reason": payload.reason},
        )
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError(
            409, "SCHEDULE_CONFLICT", "Xung đột phòng hoặc lịch khi khôi phục lịch bảo vệ"
        ) from exc

    result = _schedule_dto(db, _get_schedule(db, schedule_id))
    db.commit()
    return result


def submit_council_score(db, principal, schedule_id, payload):
    lock_actor(db, principal)
    if not principal.has_role("PANEL"):
        raise DomainError(403, "FORBIDDEN", "Chỉ thành viên hội đồng mới được chấm điểm")

    schedule = _get_schedule(db, schedule_id, lock=True)
    ensure_offering_writable(db, schedule["offering_id"])
    if schedule["status"] not in {"SCHEDULED", "IN_PROGRESS"}:
        raise DomainError(
            409, "SESSION_NOT_OPEN", "Phiên bảo vệ không ở trạng thái cho phép chấm điểm"
        )

    member = (
        db.execute(
            text(
                "SELECT * FROM panel_members WHERE panel_id=:pid AND staff_id=:uid AND active=true"
            ),
            {"pid": schedule["panel_id"], "uid": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not member:
        raise DomainError(403, "NOT_PANEL_MEMBER", "Bạn không thuộc hội đồng của phiên bảo vệ này")

    total_score = Decimal(str(round(sum(i.score for i in payload.rubric_items), 2)))
    if total_score < 0 or total_score > 10:
        raise DomainError(422, "INVALID_SCORE", "Tổng điểm hội đồng phải nằm trong khoảng 0..10")

    score_status = "CONFIRMED" if payload.confirm else "SUBMITTED"
    existing = (
        db.execute(
            text(
                "SELECT * FROM council_scores WHERE schedule_id=:sid AND member_id=:mid FOR UPDATE"
            ),
            {"sid": schedule_id, "mid": member["id"]},
        )
        .mappings()
        .first()
    )
    if existing:
        if existing["status"] == "CONFIRMED":
            raise DomainError(
                409, "SCORE_CONFIRMED", "Phiếu điểm của bạn đã được xác nhận, không thể sửa"
            )
        score_id = existing["id"]
        db.execute(
            text("DELETE FROM council_score_items WHERE council_score_id=:cid"),
            {"cid": score_id},
        )
        db.execute(
            text(
                """UPDATE council_scores
                   SET final_score=:score, notes=:notes, status=:status,
                       submitted_at=now(), updated_at=now()
                   WHERE id=:id"""
            ),
            {
                "id": score_id,
                "score": total_score,
                "notes": payload.notes,
                "status": score_status,
            },
        )
    else:
        score_id = uuid4()
        db.execute(
            text(
                """INSERT INTO council_scores(
                    id, schedule_id, member_id, final_score, notes, submitted_at, status
                ) VALUES (
                    :id, :sid, :mid, :score, :notes, now(), :status
                )"""
            ),
            {
                "id": score_id,
                "sid": schedule_id,
                "mid": member["id"],
                "score": total_score,
                "notes": payload.notes,
                "status": score_status,
            },
        )

    used_codes: set[str] = set()
    for idx, item in enumerate(payload.rubric_items, start=1):
        base_code = (item.criterion_code or f"C{idx:02d}").strip()[:40] or f"C{idx:02d}"
        code = base_code
        if code in used_codes:
            code = f"{base_code[:34]}_{idx}"
        used_codes.add(code)
        weight = Decimal(str(round((item.max_score or 10.0) / 10.0, 4)))
        db.execute(
            text(
                """INSERT INTO council_score_items(council_score_id, criterion_code, raw_score, weight)
                VALUES(:cid, :code, :raw, :weight)"""
            ),
            {
                "cid": score_id,
                "code": code,
                "raw": Decimal(str(round(item.score or 0.0, 2))),
                "weight": min(weight, Decimal("1")),
            },
        )

    row = (
        db.execute(
            text(
                """SELECT cs.*, pm.staff_id, pm.role member_role, sp.full_name member_name
                FROM council_scores cs
                JOIN panel_members pm ON pm.id = cs.member_id
                JOIN staff_profiles sp ON sp.user_id = pm.staff_id
                WHERE cs.id = :id"""
            ),
            {"id": score_id},
        )
        .mappings()
        .one()
    )
    db.commit()
    return dict(row)


def save_minutes(db, principal, schedule_id, payload):
    lock_actor(db, principal)
    schedule = _get_schedule(db, schedule_id, lock=True)
    ensure_offering_writable(db, schedule["offering_id"])

    is_officer = db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM panel_members WHERE panel_id=:pid AND staff_id=:uid AND active=true AND role IN ('CHAIR','SECRETARY'))"
        ),
        {"pid": schedule["panel_id"], "uid": principal.user_id},
    )
    is_faculty = principal.has_role("FACULTY") and db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": schedule["offering_id"], "actor": principal.user_id},
    )
    if not (is_officer or is_faculty):
        raise DomainError(
            403, "FORBIDDEN", "Chỉ Chủ tịch/Thư ký hội đồng hoặc Khoa mới được lập biên bản"
        )

    if payload.signed_file_id:
        f = (
            db.execute(
                text("SELECT status, scanned_at FROM files WHERE id=:fid"),
                {"fid": payload.signed_file_id},
            )
            .mappings()
            .first()
        )
        if not f or f["status"] != "READY" or f["scanned_at"] is None:
            raise DomainError(409, "FILE_NOT_READY", "File biên bản chưa quét đạt an toàn")

    existing = db.scalar(
        text("SELECT id FROM defense_minutes WHERE schedule_id=:sid FOR UPDATE"),
        {"sid": schedule_id},
    )
    if existing:
        db.execute(
            text(
                """UPDATE defense_minutes
                   SET conclusion=:conc, notes=:notes,
                       signed_file_id=COALESCE(:fid, signed_file_id),
                       updated_at=now()
                   WHERE id=:id"""
            ),
            {
                "id": existing,
                "conc": payload.conclusion,
                "notes": payload.notes,
                "fid": payload.signed_file_id,
            },
        )
    else:
        db.execute(
            text(
                """INSERT INTO defense_minutes(
                    schedule_id, created_by, signed_file_id, conclusion, attendance_json, notes
                ) VALUES (
                    :sid, :actor, :fid, :conc, '{}'::jsonb, :notes
                )"""
            ),
            {
                "sid": schedule_id,
                "actor": principal.user_id,
                "fid": payload.signed_file_id,
                "conc": payload.conclusion,
                "notes": payload.notes,
            },
        )

    result = _schedule_dto(db, _get_schedule(db, schedule_id))
    db.commit()
    return result


def close_session(db, principal, schedule_id):
    lock_actor(db, principal)
    schedule = _get_schedule(db, schedule_id, lock=True)
    ensure_offering_writable(db, schedule["offering_id"])

    is_chair = db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM panel_members WHERE panel_id=:pid AND staff_id=:uid AND active=true AND role IN ('CHAIR','SECRETARY'))"
        ),
        {"pid": schedule["panel_id"], "uid": principal.user_id},
    )
    is_faculty = principal.has_role("FACULTY") and db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM course_offerings o WHERE o.id=:oid AND "
            + faculty_scope("o")
            + ")"
        ),
        {"oid": schedule["offering_id"], "actor": principal.user_id},
    )
    if not (is_chair or is_faculty):
        raise DomainError(
            403, "FORBIDDEN", "Chỉ Chủ tịch/Thư ký hội đồng hoặc Khoa mới được đóng phiên"
        )
    if schedule["status"] == "COMPLETED":
        raise DomainError(409, "ALREADY_CLOSED", "Phiên bảo vệ đã được đóng trước đó")

    if not schedule["minutes_id"]:
        raise DomainError(409, "MINUTES_REQUIRED", "Cần lưu biên bản bảo vệ trước khi đóng phiên")

    required_members = db.scalar(
        text(
            """SELECT COALESCE((policy_json->>'required_panel_members')::int, 3)
            FROM grading_policies
            WHERE offering_id=:oid AND status='ACTIVE'
            ORDER BY version DESC LIMIT 1"""
        ),
        {"oid": schedule["offering_id"]},
    )
    required_members = max(1, int(required_members or 3))

    confirmed_cnt = int(
        db.scalar(
            text(
                "SELECT count(*) FROM council_scores WHERE schedule_id=:sid AND status='CONFIRMED'"
            ),
            {"sid": schedule_id},
        )
        or 0
    )
    if schedule["minutes_conclusion"] != "POSTPONED" and confirmed_cnt < required_members:
        raise DomainError(
            409,
            "INSUFFICIENT_COUNCIL_SCORES",
            f"Cần tối thiểu {required_members} phiếu điểm hội đồng đã xác nhận (CONFIRMED) trước khi đóng phiên (hiện có {confirmed_cnt})",
        )

    db.execute(
        text(
            "UPDATE defense_minutes SET confirmed_by=:actor, confirmed_at=now(), updated_at=now() WHERE schedule_id=:sid"
        ),
        {"actor": principal.user_id, "sid": schedule_id},
    )
    db.execute(
        text("UPDATE defense_schedules SET status='COMPLETED', updated_at=now() WHERE id=:sid"),
        {"sid": schedule_id},
    )
    result = _schedule_dto(db, _get_schedule(db, schedule_id))
    db.commit()
    return result
