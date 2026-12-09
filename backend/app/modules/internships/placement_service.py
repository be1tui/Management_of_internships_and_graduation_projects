import json

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.core.security import now
from app.modules.academic.catalog_changes import with_revision
from app.modules.academic.offering_scope import offering_visibility_sql
from app.modules.admin.service import search_pattern
from app.modules.files import service as files
from app.modules.internships.external_service import faculty_scope
from app.modules.internships.grading_protection import assert_source_mutable

JOIN = """FROM internship_placements p JOIN course_enrollments ce ON ce.id=p.enrollment_id
    JOIN course_offerings o ON o.id=ce.offering_id JOIN student_profiles sp ON sp.user_id=ce.student_id
    JOIN student_classes sc ON sc.id=sp.class_id JOIN enterprises e ON e.id=p.enterprise_id
    LEFT JOIN external_company_requests r ON r.id=p.request_id
    LEFT JOIN internship_applications ia ON ia.id=p.application_id
    LEFT JOIN internship_postings ip ON ip.id=ia.posting_id"""
SELECT = """SELECT p.*,ce.student_id,ce.offering_id,ce.status enrollment_status,o.name offering_name,
    o.status offering_status,o.internship_submission_deadline,sp.student_code,sp.full_name student_name,
    sc.code class_code,e.legal_name enterprise_name,COALESCE(r.position_name,ip.position_name) position_name """


def scope_sql(principal, scope):
    if scope == "student" and principal.has_role("STUDENT"):
        return "ce.student_id=:actor"
    if scope == "faculty" and principal.has_role("FACULTY"):
        return faculty_scope()
    if scope == "enterprise" and principal.has_role("ENTERPRISE"):
        return (
            "EXISTS(SELECT 1 FROM enterprise_members em "
            "WHERE em.enterprise_id=p.enterprise_id AND em.user_id=:actor AND em.active=true)"
        )
    raise DomainError(403, "FORBIDDEN", "Không có quyền truy cập lượt thực tập trong chế độ này")


def placement(db, principal, placement_id, scope, lock=False):
    condition = scope_sql(principal, scope)
    row = (
        db.execute(
            text(
                SELECT
                + JOIN
                + " WHERE p.id=:id AND "
                + condition
                + (" FOR UPDATE OF ce,p,o" if lock else "")
            ),
            {"id": placement_id, "actor": principal.user_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy lượt thực tập trong phạm vi được cấp")
    return dict(row)


def _latest_company_evaluation(db, placement_id, scope, evaluation_id=None):
    where_clause = "c.id=:id" if evaluation_id else "c.placement_id=:pid ORDER BY c.created_at DESC, c.id DESC LIMIT 1"
    params = {"id": evaluation_id} if evaluation_id else {"pid": placement_id}
    eval_row = (
        db.execute(
            text(
                f"""SELECT c.*,f.original_name signed_file_name,f.mime_type signed_mime_type,
                f.size_bytes signed_size_bytes,f.status file_status,f.sha256,
                a.after_json->>'self_declared_score' self_declared_score,
                a.after_json->>'uploaded_by_role' uploaded_by_role
                FROM company_evaluations c JOIN files f ON f.id=c.signed_file_id
                LEFT JOIN audit_logs a ON a.entity='company_evaluations' AND a.entity_id=c.id AND a.action='COMPANY_FORM_UPLOADED'
                WHERE {where_clause}"""
            ),
            params,
        )
        .mappings()
        .first()
    )
    if not eval_row:
        return None
    evaluation = dict(eval_row)
    if scope == "student":
        # Official marks are not exposed through a document DTO before publication.
        evaluation["score"] = None
    return with_revision("company_evaluations", evaluation)


def submission(db, submission_id, scope):
    row = (
        db.execute(
            text("""SELECT s.*,f.original_name report_file_name,f.size_bytes report_size_bytes,
        f.mime_type report_mime_type,f.status report_status,f.sha256 report_sha256,
        (a.after_json->>'evaluation_id')::uuid evaluation_id
        FROM internship_submissions s JOIN files f ON f.id=s.report_file_id
        LEFT JOIN audit_logs a ON a.entity='internship_submissions' AND a.entity_id=s.id AND a.action='INTERNSHIP_SUBMITTED'
        WHERE s.id=:id"""),
            {"id": submission_id},
        )
        .mappings()
        .one()
    )
    result = dict(row)
    result["evidences"] = [
        dict(r)
        for r in db.execute(
            text("""SELECT ev.*,f.original_name file_name,f.mime_type,f.size_bytes,f.status file_status,f.sha256
        FROM internship_evidences ev LEFT JOIN files f ON f.id=ev.file_id WHERE ev.submission_id=:id ORDER BY ev.id"""),
            {"id": submission_id},
        ).mappings()
    ]
    result["company_evaluation"] = _latest_company_evaluation(
        db, row["placement_id"], scope, evaluation_id=row["evaluation_id"]
    )
    return with_revision("internship_submissions", result)


def enriched(db, row, scope):
    result = dict(row)
    latest = db.scalar(
        text(
            "SELECT id FROM internship_submissions WHERE placement_id=:id ORDER BY version DESC LIMIT 1"
        ),
        {"id": row["id"]},
    )
    result["submission"] = submission(db, latest, scope) if latest else None
    result["company_evaluation"] = (
        result["submission"]["company_evaluation"]
        if result["submission"] and result["submission"]["company_evaluation"]
        else _latest_company_evaluation(db, row["id"], scope)
    )
    result["internship_grade"] = None
    if scope == "faculty":
        from app.modules.internships.grade_service import active_policy

        result["grading_policy"] = active_policy(db, row["offering_id"])
        grade = (
            db.execute(
                text(
                    "SELECT id,score,status FROM internship_grades WHERE placement_id=:id AND status='APPROVED' ORDER BY approved_at DESC,id LIMIT 1"
                ),
                {"id": row["id"]},
            )
            .mappings()
            .first()
        )
        result["internship_grade"] = dict(grade) if grade else None
    else:
        grade = (
            db.execute(
                text(
                    "SELECT id,tt_score score,grade_status status FROM final_grades WHERE enrollment_id=:id AND is_current AND grade_status='PUBLISHED'"
                ),
                {"id": row["enrollment_id"]},
            )
            .mappings()
            .first()
        )
        result["internship_grade"] = dict(grade) if grade else None
    return with_revision("internship_placements", result)


def listing(db, principal, scope, page, search=None, offering_id=None, include_archived=False):
    condition = (
        scope_sql(principal, scope)
        + " AND (CAST(:search AS text) IS NULL OR sp.student_code ILIKE :pattern OR sp.full_name ILIKE :pattern OR e.legal_name ILIKE :pattern)"
    )
    params: dict = {
        "actor": principal.user_id,
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "offset": page.offset,
        "limit": page.page_size,
    }
    if scope != "student":
        condition = (
            condition
            + " AND "
            + offering_visibility_sql(
                "o", offering_id=offering_id, include_archived=include_archived
            )
        )
        if offering_id is not None:
            params["offering_id"] = offering_id
    total = db.scalar(text("SELECT count(*) " + JOIN + " WHERE " + condition), params)
    rows = (
        db.execute(
            text(
                SELECT
                + JOIN
                + " WHERE "
                + condition
                + " ORDER BY p.created_at DESC,p.id DESC OFFSET :offset LIMIT :limit"
            ),
            params,
        )
        .mappings()
        .all()
    )
    return [enriched(db, r, scope) for r in rows], total


def audit(db, principal, entity, entity_id, action, payload):
    db.execute(
        text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
        VALUES(:actor,:entity,:id,:action,CAST(:payload AS jsonb))"""),
        {
            "actor": principal.user_id,
            "entity": entity,
            "id": entity_id,
            "action": action,
            "payload": json.dumps(payload, default=str),
        },
    )


def ready_file(db, principal, file_id, kind):
    row = files.owned(db, principal, file_id, lock=True)
    if row["status"] != "READY" or row["scanned_at"] is None:
        raise DomainError(409, "FILE_NOT_READY", "Tài liệu chưa quét đạt hoặc đã bị chặn")
    allowed = {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    if kind != "REPORT":
        allowed |= {"image/png", "image/jpeg"}
    if kind == "EVIDENCE":
        allowed |= {"application/zip"}
    limit = (15 if kind == "EVALUATION" else 30) * 1024 * 1024
    if row["mime_type"] not in allowed or row["size_bytes"] > limit:
        raise DomainError(
            422, "SUBMISSION_FILE_TYPE", "Định dạng hoặc kích thước không phù hợp bộ hồ sơ"
        )
    return row


def submit(db, principal, placement_id, payload):
    lock_actor(db, principal)
    row = placement(db, principal, placement_id, "student", lock=True)
    assert_source_mutable(db, placement_id, row["enrollment_id"])
    current = enriched(db, row, "student")
    if current["revision"] != payload.expected_revision:
        raise DomainError(
            409, "STALE_PLACEMENT", "Lượt thực tập hoặc bộ hồ sơ đã thay đổi; tải lại trước khi nộp"
        )
    if (
        row["status"] != "ACTIVE"
        or row["enrollment_status"] != "ACTIVE"
        or row["offering_status"] not in {"OPEN", "ACTIVE"}
    ):
        raise DomainError(409, "PLACEMENT_INACTIVE", "Lượt thực tập không còn nhận hồ sơ")
    if (
        row["internship_submission_deadline"] is not None
        and now() > row["internship_submission_deadline"]
    ):
        raise DomainError(409, "SUBMISSION_DEADLINE", "Đã qua hạn nộp hồ sơ thực tập của đợt")
    previous = current["submission"]
    if previous and previous["status"] != "CHANGES_REQUESTED":
        raise DomainError(
            409,
            "SUBMISSION_EXISTS",
            "Hồ sơ đang xử lý hoặc đã xác minh; chỉ nộp lại khi Khoa yêu cầu",
        )
    if row["source"] not in {"EXTERNAL", "PARTNER"}:
        raise DomainError(
            409,
            "PARTNER_EVALUATION_REQUIRED",
            "Nguồn thực tập không hỗ trợ nộp hồ sơ cuối kỳ",
        )
    # Stable file lock order prevents reciprocal file reuse from deadlocking submissions.
    kinds = {payload.report_file_id: "REPORT"}
    existing_partner_eval_id = None
    if row["source"] == "PARTNER":
        existing_partner_eval_id = db.scalar(
            text(
                """SELECT id FROM company_evaluations
                WHERE placement_id=:pid AND status IN ('SUBMITTED','VERIFIED')
                ORDER BY created_at DESC, id DESC LIMIT 1"""
            ),
            {"pid": placement_id},
        )
    if existing_partner_eval_id is None:
        if payload.evaluation_file_id is None:
            if row["source"] == "PARTNER":
                raise DomainError(
                    409,
                    "PARTNER_EVALUATION_REQUIRED",
                    "Doanh nghiệp liên kết chưa gửi phiếu đánh giá thực tập (hoặc cần tải kèm phiếu đánh giá)",
                )
            raise DomainError(
                422, "EVALUATION_FILE_REQUIRED", "Cần tải lên phiếu đánh giá của doanh nghiệp"
            )
        kinds[payload.evaluation_file_id] = "EVALUATION"
        if len({payload.report_file_id, payload.evaluation_file_id}) != 2:
            raise DomainError(
                422, "DISTINCT_DOCUMENTS", "Báo cáo và phiếu đánh giá phải là hai tài liệu riêng"
            )
    for evidence in payload.evidences:
        if evidence.file_id:
            kinds.setdefault(evidence.file_id, "EVIDENCE")
    for file_id in sorted(kinds, key=str):
        ready_file(db, principal, file_id, kinds[file_id])
    if existing_partner_eval_id is not None:
        eval_id = existing_partner_eval_id
    else:
        eval_id = db.scalar(
            text("""INSERT INTO company_evaluations(placement_id,score,signed_file_id,status)
            VALUES(:pid,NULL,:file,'PENDING') RETURNING id"""),
            {"pid": placement_id, "file": payload.evaluation_file_id},
        )
        audit(
            db,
            principal,
            "company_evaluations",
            eval_id,
            "COMPANY_FORM_UPLOADED",
            {
                "uploaded_by_role": "STUDENT",
                "self_declared_score": str(payload.evaluation_score)
                if payload.evaluation_score is not None
                else None,
                "status": "PENDING",
            },
        )
    sub_id = db.scalar(
        text("""INSERT INTO internship_submissions(placement_id,report_file_id,version,submitted_at,status)
        VALUES(:pid,:file,:version,now(),'SUBMITTED') RETURNING id"""),
        {
            "pid": placement_id,
            "file": payload.report_file_id,
            "version": previous["version"] + 1 if previous else 1,
        },
    )
    for item in payload.evidences:
        db.execute(
            text("""INSERT INTO internship_evidences(submission_id,file_id,url,evidence_type,description)
            VALUES(:sid,:file,:url,:kind,:description)"""),
            {
                "sid": sub_id,
                "file": item.file_id,
                "url": str(item.url) if item.url else None,
                "kind": item.evidence_type,
                "description": item.description,
            },
        )
    audit(
        db,
        principal,
        "internship_submissions",
        sub_id,
        "INTERNSHIP_SUBMITTED",
        {
            "evaluation_id": str(eval_id),
            "version": previous["version"] + 1 if previous else 1,
            "previous_submission_id": str(previous["id"]) if previous else None,
        },
    )
    result = submission(db, sub_id, "student")
    db.commit()
    return result


def review(db, principal, submission_id, payload):
    pid = db.scalar(
        text("SELECT placement_id FROM internship_submissions WHERE id=:id"), {"id": submission_id}
    )
    if pid is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy hồ sơ")
    lock_actor(db, principal)
    initial = placement(db, principal, pid, "faculty")
    db.execute(
        text("SELECT id FROM users WHERE id=:id FOR KEY SHARE"), {"id": initial["student_id"]}
    )
    row = placement(db, principal, pid, "faculty", lock=True)
    assert_source_mutable(db, pid, row["enrollment_id"])
    latest = db.scalar(
        text(
            "SELECT id FROM internship_submissions WHERE placement_id=:id ORDER BY version DESC LIMIT 1"
        ),
        {"id": pid},
    )
    before = submission(db, submission_id, "faculty")
    if latest != submission_id or before["revision"] != payload.expected_revision:
        raise DomainError(
            409, "STALE_SUBMISSION", "Chỉ quyết định phiên bản hiện tại đã đọc; tải lại hồ sơ"
        )
    if (
        before["status"] != "SUBMITTED"
        or row["status"] != "ACTIVE"
        or row["enrollment_status"] != "ACTIVE"
        or row["offering_status"] not in {"OPEN", "ACTIVE"}
    ):
        raise DomainError(
            409, "SUBMISSION_STATE", "Hồ sơ hoặc lượt học hiện không cho quyết định này"
        )
    if payload.decision == "VERIFIED":
        if not before["company_evaluation"] or not before["evidences"]:
            raise DomainError(
                409,
                "INCOMPLETE_SUBMISSION",
                "Cần đủ báo cáo, minh chứng và phiếu đánh giá trước khi xác minh hồ sơ",
            )
        eval_file_id = (
            before["company_evaluation"]["signed_file_id"]
            if before["company_evaluation"]
            else None
        )
        ids = (
            {before["report_file_id"], eval_file_id}
            if eval_file_id
            else {before["report_file_id"]}
        )
        ids.update(item["file_id"] for item in before["evidences"] if item["file_id"])
        for file_id in sorted(ids, key=str):
            file = (
                db.execute(
                    text("SELECT owner_id,status,scanned_at FROM files WHERE id=:id FOR UPDATE"),
                    {"id": file_id},
                )
                .mappings()
                .one()
            )
            is_enterprise_eval_file = (
                file_id == eval_file_id
                and file["owner_id"] != row["student_id"]
                and bool(
                    db.scalar(
                        text(
                            "SELECT EXISTS(SELECT 1 FROM enterprise_members em WHERE em.enterprise_id=:eid AND em.user_id=:uid AND em.active=true)"
                        ),
                        {"eid": row["enterprise_id"], "uid": file["owner_id"]},
                    )
                )
            )
            if is_enterprise_eval_file:
                if file["status"] != "READY":
                    raise DomainError(409, "FILE_NOT_READY", "Phiếu đánh giá DN chưa sẵn sàng")
            elif (
                file["owner_id"] != row["student_id"]
                or file["status"] != "READY"
                or file["scanned_at"] is None
            ):
                raise DomainError(409, "FILE_NOT_READY", "Tài liệu liên quan không còn quét đạt")
    db.execute(
        text(
            "UPDATE internship_submissions SET status=:status,review_note=:reason,reviewed_by=:actor,reviewed_at=now() WHERE id=:id"
        ),
        {
            "id": submission_id,
            "status": payload.decision,
            "reason": payload.reason,
            "actor": principal.user_id,
        },
    )
    audit(
        db,
        principal,
        "internship_submissions",
        submission_id,
        "INTERNSHIP_REVIEWED",
        {"before_status": before["status"], "status": payload.decision, "reason": payload.reason},
    )
    db.execute(
        text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
        VALUES('internship_submissions',:id,:action,:actor,:reason,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {
            "id": submission_id,
            "action": payload.decision,
            "actor": principal.user_id,
            "reason": payload.reason,
            "before": json.dumps({"status": before["status"]}),
            "after": json.dumps({"status": payload.decision}),
        },
    )
    db.execute(
        text("""INSERT INTO notifications(recipient_id,type,subject,payload_json)
        VALUES(:uid,'INTERNSHIP_SUBMISSION_REVIEWED','Hồ sơ thực tập cuối kỳ có kết quả đối chiếu',CAST(:payload AS jsonb))"""),
        {
            "uid": row["student_id"],
            "payload": json.dumps(
                {"submission_id": str(submission_id), "status": payload.decision}
            ),
        },
    )
    result = submission(db, submission_id, "faculty")
    db.commit()
    return result


def transfer(db, principal, placement_id, payload):
    lock_actor(db, principal)
    row = placement(db, principal, placement_id, "faculty", lock=True)
    if row["status"] not in {"ACTIVE", "PENDING"}:
        raise DomainError(
            409,
            "PLACEMENT_NOT_TRANSFERRABLE",
            "Chỉ được chuyển nơi thực tập khi lượt thực tập đang ACTIVE hoặc PENDING",
        )
    if row["enrollment_status"] != "ACTIVE" or row["offering_status"] not in {"OPEN", "ACTIVE"}:
        raise DomainError(
            409,
            "OFFERING_OR_ENROLLMENT_INACTIVE",
            "Đợt học phần hoặc lượt ghi danh không còn ở trạng thái hoạt động",
        )
    ent = (
        db.execute(
            text("SELECT id, legal_name, status FROM enterprises WHERE id=:eid"),
            {"eid": payload.new_enterprise_id},
        )
        .mappings()
        .first()
    )
    if not ent or ent["status"] != "ACTIVE":
        raise DomainError(404, "ENTERPRISE_NOT_FOUND", "Không tìm thấy doanh nghiệp tiếp nhận hợp lệ")

    app_id = payload.application_id if payload.source == "PARTNER" else None
    req_id = payload.request_id if payload.source == "EXTERNAL" else None
    if payload.source == "EXTERNAL":
        if req_id is None:
            raise DomainError(
                422,
                "REQUEST_ID_REQUIRED",
                "Chuyển sang nơi thực tập EXTERNAL cần gắn request_id đã được duyệt cho doanh nghiệp mới",
            )
        valid_req = db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM external_company_requests
                    WHERE id=:rid AND enrollment_id=:eid AND enterprise_id=:ent AND status='APPROVED'
                )"""
            ),
            {"rid": req_id, "eid": row["enrollment_id"], "ent": payload.new_enterprise_id},
        )
        if not valid_req:
            raise DomainError(
                409,
                "EXTERNAL_REQUEST_NOT_APPROVED",
                "Hồ sơ doanh nghiệp tự tìm chưa được duyệt hoặc không khớp doanh nghiệp mới",
            )
    if payload.source == "PARTNER":
        if app_id is None:
            raise DomainError(
                422,
                "APPLICATION_ID_REQUIRED",
                "Chuyển sang nơi thực tập PARTNER cần gắn application_id đã xác nhận cho doanh nghiệp mới",
            )
        valid_app = db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM internship_applications a
                    JOIN internship_postings p ON p.id=a.posting_id
                    JOIN enterprise_partnerships ep ON ep.id=p.partnership_id
                    WHERE a.id=:aid AND a.enrollment_id=:eid AND ep.enterprise_id=:ent
                      AND a.status='CONFIRMED_BY_FACULTY'
                )"""
            ),
            {"aid": app_id, "eid": row["enrollment_id"], "ent": payload.new_enterprise_id},
        )
        if not valid_app:
            raise DomainError(
                409,
                "APPLICATION_NOT_CONFIRMED",
                "Đơn ứng tuyển chưa được Khoa xác nhận cho doanh nghiệp mới",
            )

    db.execute(
        text(
            "UPDATE internship_placements SET status='TRANSFERRED', transfer_reason=:reason, updated_at=now() WHERE id=:id"
        ),
        {"id": placement_id, "reason": payload.reason},
    )
    new_row = (
        db.execute(
            text(
                """INSERT INTO internship_placements(
                    enrollment_id, enterprise_id, source, application_id, request_id,
                    supervisor_name, supervisor_email, start_date, end_date,
                    status, faculty_approved_by, faculty_approved_at
                ) VALUES (
                    :eid, :ent, :source, :app_id, :req_id,
                    :sup_name, :sup_email, :start_date, :end_date,
                    'ACTIVE', :actor, now()
                ) RETURNING id"""
            ),
            {
                "eid": row["enrollment_id"],
                "ent": payload.new_enterprise_id,
                "source": payload.source,
                "app_id": app_id,
                "req_id": req_id,
                "sup_name": payload.supervisor_name,
                "sup_email": payload.supervisor_email,
                "start_date": payload.start_date,
                "end_date": payload.end_date,
                "actor": principal.user_id,
            },
        )
        .mappings()
        .one()
    )
    audit(
        db,
        principal,
        "internship_placements",
        placement_id,
        "PLACEMENT_TRANSFERRED",
        {
            "old_placement_id": str(placement_id),
            "new_placement_id": str(new_row["id"]),
            "new_enterprise_id": str(payload.new_enterprise_id),
            "reason": payload.reason,
        },
    )
    db.execute(
        text(
            """INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
               VALUES('internship_placements',:id,'TRANSFER',:actor,:reason,CAST(:before AS jsonb),CAST(:after AS jsonb))"""
        ),
        {
            "id": placement_id,
            "actor": principal.user_id,
            "reason": payload.reason,
            "before": json.dumps({"status": row["status"], "enterprise_id": str(row["enterprise_id"])}),
            "after": json.dumps(
                {
                    "status": "TRANSFERRED",
                    "new_placement_id": str(new_row["id"]),
                    "new_enterprise_id": str(payload.new_enterprise_id),
                }
            ),
        },
    )
    db.execute(
        text(
            """INSERT INTO notifications(recipient_id,type,subject,payload_json)
               VALUES(:uid,'PLACEMENT_TRANSFERRED','Khoa đã chuyển nơi thực tập cho bạn',CAST(:payload AS jsonb))"""
        ),
        {
            "uid": row["student_id"],
            "payload": json.dumps(
                {
                    "old_placement_id": str(placement_id),
                    "new_placement_id": str(new_row["id"]),
                    "enterprise_name": ent["legal_name"],
                }
            ),
        },
    )
    result = placement(db, principal, new_row["id"], "faculty")
    db.commit()
    return result
