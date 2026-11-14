import json
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.academic.catalog_changes import with_revision
from app.modules.files import service as files
from app.modules.internships.schemas import PRIVACY_VERSION


def faculty_scope(offering="o"):
    return f"""EXISTS(SELECT 1 FROM user_roles ur JOIN roles role ON role.id=ur.role_id
        WHERE ur.user_id=:actor AND role.code='FACULTY'
        AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now())
        AND (ur.faculty_id IS NULL OR ur.faculty_id={offering}.faculty_id)
        AND (ur.offering_id IS NULL OR ur.offering_id={offering}.id))"""


SELECT = """SELECT r.*,ce.student_id,ce.offering_id,ce.status enrollment_status,o.faculty_id,o.name offering_name,
    sp.student_code,sp.full_name student_name,sc.code class_code,
    e.legal_name company_name,e.tax_code,e.address,e.website,
    f.original_name evidence_file_name,f.mime_type evidence_mime_type,f.size_bytes evidence_size_bytes,f.status evidence_status,
    a.after_json->'form'->>'contact_position' contact_position,
    a.after_json->'form'->>'work_mode' work_mode,
    a.after_json->'form'->>'privacy_notice_version' privacy_notice_version,
    a.created_at privacy_consent_at,
    (a.after_json->>'matched_existing_enterprise_id')::uuid matched_existing_enterprise_id
    FROM external_company_requests r JOIN course_enrollments ce ON ce.id=r.enrollment_id
    JOIN course_offerings o ON o.id=ce.offering_id JOIN student_profiles sp ON sp.user_id=ce.student_id
    JOIN student_classes sc ON sc.id=sp.class_id JOIN enterprises e ON e.id=r.enterprise_id
    JOIN files f ON f.id=r.evidence_file_id
    LEFT JOIN audit_logs a ON a.entity_id=r.id AND a.entity='external_company_requests' AND a.action='EXTERNAL_SUBMITTED'"""


def permitted(db, principal, request_id, scope, lock=False):
    if scope == "student":
        if not principal.has_role("STUDENT"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò sinh viên")
        condition = "ce.student_id=:actor"
    else:
        if not principal.has_role("FACULTY"):
            raise DomainError(403, "FORBIDDEN", "Cần vai trò Khoa")
        condition = faculty_scope()
    row = (
        db.execute(
            text(
                SELECT + " WHERE r.id=:id AND " + condition + (" FOR UPDATE OF r" if lock else "")
            ),
            {"id": request_id, "actor": principal.user_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy hồ sơ trong phạm vi được cấp")
    return with_revision("external_company_requests", row)


def list_requests(db, principal, scope, page, search=None):
    if scope == "student" and principal.has_role("STUDENT"):
        condition = "ce.student_id=:actor"
    elif scope == "faculty" and principal.has_role("FACULTY"):
        condition = faculty_scope()
    else:
        raise DomainError(403, "FORBIDDEN", "Không có quyền xem danh sách này")
    from app.modules.admin.service import search_pattern

    condition += " AND (CAST(:search AS text) IS NULL OR sp.student_code ILIKE :pattern OR sp.full_name ILIKE :pattern OR e.legal_name ILIKE :pattern OR e.tax_code ILIKE :pattern)"
    params = {
        "actor": principal.user_id,
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "offset": page.offset,
        "limit": page.page_size,
    }
    total = db.scalar(
        text("SELECT count(*) FROM (" + SELECT + " WHERE " + condition + ") q"), params
    )
    rows = db.execute(
        text(
            SELECT
            + " WHERE "
            + condition
            + " ORDER BY r.created_at DESC,r.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [with_revision("external_company_requests", row) for row in rows], total


def event(db, principal, request_id, action, before, after, reason=None):
    params = {
        "actor": principal.user_id,
        "id": request_id,
        "action": action,
        "before": json.dumps(before, default=str) if before else None,
        "after": json.dumps(after, default=str),
        "reason": reason,
    }
    db.execute(
        text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
        VALUES(:actor,'external_company_requests',:id,:action,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        params,
    )
    if reason:
        db.execute(
            text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
            VALUES('external_company_requests',:id,:action,:actor,:reason,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
            params,
        )


def notify(db, uid, request_id, status):
    db.execute(
        text("""INSERT INTO notifications(recipient_id,type,subject,payload_json)
        VALUES(:uid,'EXTERNAL_REQUEST_CHANGED','Hồ sơ doanh nghiệp tự tìm đã có cập nhật',CAST(:payload AS jsonb))"""),
        {"uid": uid, "payload": json.dumps({"request_id": str(request_id), "status": status})},
    )


def locked_enrollment(db, principal, enrollment_id, student=False):
    row = (
        db.execute(
            text("""SELECT ce.*,o.faculty_id,o.status offering_status,o.start_at,o.end_at
        FROM course_enrollments ce JOIN course_offerings o ON o.id=ce.offering_id
        WHERE ce.id=:id FOR UPDATE OF ce,o"""),
            {"id": enrollment_id},
        )
        .mappings()
        .first()
    )
    if not row or (student and row["student_id"] != principal.user_id):
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy lượt học của bạn")
    if row["status"] != "ACTIVE" or row["offering_status"] not in {"OPEN", "ACTIVE"}:
        raise DomainError(409, "ENROLLMENT_INACTIVE", "Lượt học hoặc đợt không còn nhận hồ sơ")
    if not db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM student_eligibility_checks WHERE offering_id=:oid AND student_id=:uid AND status IN ('APPROVED','OVERRIDDEN'))"
        ),
        {"oid": row["offering_id"], "uid": row["student_id"]},
    ):
        raise DomainError(409, "ELIGIBILITY_REQUIRED", "Lượt học chưa có xác nhận đủ điều kiện")
    return dict(row)


def ready_evidence(db, principal, file_id):
    file = files.owned(db, principal, file_id, lock=True)
    return check_evidence(file)


def check_evidence(file):
    if file["status"] != "READY" or file["scanned_at"] is None:
        raise DomainError(409, "FILE_NOT_READY", "Giấy tiếp nhận chưa quét đạt")
    if file["size_bytes"] > 15 * 1024 * 1024 or file["mime_type"] not in {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "image/png",
        "image/jpeg",
    }:
        raise DomainError(
            422, "EVIDENCE_TYPE", "Giấy tiếp nhận phải là PDF/DOCX/PNG/JPEG tối đa 15 MiB"
        )
    return file


def create(db, principal, payload):
    lock_actor(db, principal)
    if not principal.has_role("STUDENT"):
        raise DomainError(403, "FORBIDDEN", "Chỉ sinh viên gửi hồ sơ cá nhân")
    enrollment = locked_enrollment(db, principal, payload.enrollment_id, student=True)
    if (
        not enrollment["start_at"].astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date()
        <= payload.start_date
        <= payload.end_date
        <= enrollment["end_at"].astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    ):
        raise DomainError(422, "REQUEST_DATES", "Thời gian thực tập phải nằm trong đợt học phần")
    ready_evidence(db, principal, payload.evidence_file_id)
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM internship_placements WHERE enrollment_id=:id AND status IN ('ACTIVE','PENDING'))"
        ),
        {"id": payload.enrollment_id},
    ):
        raise DomainError(
            409, "PLACEMENT_EXISTS", "Lượt học đã có vị trí thực tập; cần quy trình chuyển nơi"
        )
    if payload.replaces_request_id:
        old = permitted(db, principal, payload.replaces_request_id, "student", lock=True)
        if old["enrollment_id"] != payload.enrollment_id or old["status"] != "CHANGES_REQUESTED":
            raise DomainError(
                409,
                "INVALID_REPLACEMENT",
                "Chỉ bổ sung hồ sơ cùng lượt học đang được yêu cầu bổ sung",
            )
        db.execute(
            text("UPDATE external_company_requests SET status='WITHDRAWN' WHERE id=:id"),
            {"id": payload.replaces_request_id},
        )
        event(
            db,
            principal,
            payload.replaces_request_id,
            "EXTERNAL_REPLACED",
            {"status": old["status"]},
            {"status": "WITHDRAWN"},
            "Sinh viên gửi hồ sơ bổ sung mới, giữ hồ sơ và quyết định cũ",
        )
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM external_company_requests WHERE enrollment_id=:id AND status IN ('DRAFT','SUBMITTED','VERIFYING','CHANGES_REQUESTED','APPROVED'))"
        ),
        {"id": payload.enrollment_id},
    ):
        raise DomainError(
            409, "REQUEST_EXISTS", "Đã có hồ sơ đang xử lý; bổ sung đúng hồ sơ được yêu cầu"
        )
    # Serialize tax-code reuse without modifying an existing enterprise's identity/contact data.
    if payload.tax_code:
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": "external-tax:" + payload.tax_code.upper()},
        )
    enterprise = (
        db.execute(
            text("SELECT * FROM enterprises WHERE tax_code=:tax FOR UPDATE"),
            {"tax": payload.tax_code.upper() if payload.tax_code else None},
        )
        .mappings()
        .first()
    )
    matched = None
    if enterprise:
        if (
            enterprise["legal_name"].strip().casefold() != payload.company_name.casefold()
            or enterprise["address"].strip().casefold() != payload.address.casefold()
            or enterprise["status"] != "ACTIVE"
        ):
            raise DomainError(
                409,
                "ENTERPRISE_IDENTITY",
                "Mã số thuế đã có thông tin khác hoặc đơn vị không hoạt động; cần Khoa đối chiếu",
            )
        enterprise_id = matched = enterprise["id"]
    else:
        enterprise_id = db.scalar(
            text("""INSERT INTO enterprises(tax_code,legal_name,address,website,email,phone,contact_person)
            VALUES(:tax,:name,:address,:website,:email,:phone,:contact) RETURNING id"""),
            {
                "tax": payload.tax_code.upper() if payload.tax_code else None,
                "name": payload.company_name,
                "address": payload.address,
                "website": str(payload.website) if payload.website else None,
                "email": str(payload.contact_email),
                "phone": payload.contact_phone,
                "contact": payload.contact_name,
            },
        )
    request_id = uuid4()
    values = payload.model_dump(
        exclude={
            "company_name",
            "tax_code",
            "website",
            "address",
            "contact_position",
            "work_mode",
            "privacy_consent",
            "privacy_notice_version",
            "replaces_request_id",
        }
    )
    values.update(id=request_id, enterprise_id=enterprise_id)
    columns = ",".join(values)
    db.execute(
        text(
            f"INSERT INTO external_company_requests({columns},status) VALUES({','.join(':' + k for k in values)},'SUBMITTED')"
        ),
        values,
    )
    form = payload.model_dump(
        mode="json",
        include={
            "work_mode",
            "contact_position",
            "privacy_notice_version",
            "privacy_consent",
            "replaces_request_id",
        },
    )
    event(
        db,
        principal,
        request_id,
        "EXTERNAL_SUBMITTED",
        None,
        {
            "status": "SUBMITTED",
            "evidence_file_id": str(payload.evidence_file_id),
            "form": form,
            "matched_existing_enterprise_id": str(matched) if matched else None,
        },
    )
    result = permitted(db, principal, request_id, "student")
    db.commit()
    return result


def review(db, principal, request_id, payload):
    lock_actor(db, principal)
    initial = permitted(db, principal, request_id, "faculty")
    # Match student-user -> enrollment ordering before notification FK locks.
    db.execute(
        text("SELECT id FROM users WHERE id=:uid FOR KEY SHARE"), {"uid": initial["student_id"]}
    )
    enrollment = locked_enrollment(db, principal, initial["enrollment_id"])
    before = permitted(db, principal, request_id, "faculty", lock=True)
    if before["revision"] != payload.expected_revision:
        raise DomainError(409, "STALE_REQUEST", "Hồ sơ đã thay đổi; tải lại trước khi quyết định")
    allowed = {
        "SUBMITTED": {"START_VERIFYING"},
        "VERIFYING": {"APPROVE", "CHANGES_REQUESTED", "REJECT"},
    }
    if payload.decision not in allowed.get(before["status"], set()):
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            "Cần bắt đầu xác minh trước khi kết luận; hồ sơ đã kết luận không được ghi đè",
        )
    status = {
        "START_VERIFYING": "VERIFYING",
        "APPROVE": "APPROVED",
        "REJECT": "REJECTED",
        "CHANGES_REQUESTED": "CHANGES_REQUESTED",
    }[payload.decision]
    if status == "APPROVED":
        if (
            before["privacy_notice_version"] != PRIVACY_VERSION
            or before["privacy_consent_at"] is None
        ):
            raise DomainError(
                409,
                "CONSENT_REQUIRED",
                "Hồ sơ chưa có cam kết theo thông báo quyền riêng tư hiện hành",
            )
        file = (
            db.execute(
                text("SELECT * FROM files WHERE id=:id FOR UPDATE"),
                {"id": before["evidence_file_id"]},
            )
            .mappings()
            .one()
        )
        if (
            file["owner_id"] != enrollment["student_id"]
            or file["status"] != "READY"
            or file["scanned_at"] is None
        ):
            raise DomainError(409, "FILE_NOT_READY", "Minh chứng hiện không còn đủ điều kiện")
        check_evidence(file)
        enterprise_status = db.scalar(
            text("SELECT status FROM enterprises WHERE id=:id FOR UPDATE"),
            {"id": before["enterprise_id"]},
        )
        if enterprise_status != "ACTIVE":
            raise DomainError(
                409, "ENTERPRISE_INACTIVE", "Đơn vị hiện không còn hoạt động; cần xác minh lại"
            )
        if db.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM internship_placements WHERE enrollment_id=:id AND status IN ('ACTIVE','PENDING'))"
            ),
            {"id": before["enrollment_id"]},
        ):
            raise DomainError(
                409, "PLACEMENT_EXISTS", "Lượt học đã có vị trí thực tập; không tạo trùng"
            )
    db.execute(
        text(
            "UPDATE external_company_requests SET status=:status,reviewed_by=:actor,reviewed_at=now(),decision_reason=:reason WHERE id=:id"
        ),
        {"id": request_id, "actor": principal.user_id, "status": status, "reason": payload.reason},
    )
    if status == "APPROVED":
        db.execute(
            text("""INSERT INTO internship_placements(enrollment_id,enterprise_id,source,request_id,supervisor_name,supervisor_email,start_date,end_date,status,faculty_approved_by,faculty_approved_at)
            VALUES(:enrollment,:enterprise,'EXTERNAL',:request,:name,:email,:start,:end,'ACTIVE',:actor,now())"""),
            {
                "enrollment": before["enrollment_id"],
                "enterprise": before["enterprise_id"],
                "request": request_id,
                "name": before["contact_name"],
                "email": before["contact_email"],
                "start": before["start_date"],
                "end": before["end_date"],
                "actor": principal.user_id,
            },
        )
    event(
        db,
        principal,
        request_id,
        "EXTERNAL_REVIEWED",
        {"status": before["status"]},
        {"status": status},
        payload.reason,
    )
    notify(db, enrollment["student_id"], request_id, status)
    result = permitted(db, principal, request_id, "faculty")
    db.commit()
    return result
