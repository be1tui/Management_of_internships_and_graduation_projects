import hashlib
import json
import logging
from datetime import timedelta
from uuid import uuid4

import jwt
from sqlalchemy import text

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.core.security import now
from app.modules.files import scanner, storage
from app.modules.files.validation import validate_file

PUBLIC_FIELDS = "id,owner_id,sha256,original_name,mime_type,size_bytes,status,visibility,scanned_at,created_at,updated_at"
logger = logging.getLogger("datn.files")


def owned(db, principal, file_id, lock=False):
    row = (
        db.execute(
            text(
                "SELECT * FROM files WHERE id=:id AND owner_id=:owner"
                + (" FOR UPDATE" if lock else "")
            ),
            {"id": file_id, "owner": principal.user_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy file trong phạm vi được cấp")
    return dict(row)


def dto(row):
    return {key: row[key] for key in PUBLIC_FIELDS.split(",")}


def readable(db, principal, file_id):
    """Owner, or scoped FACULTY through an exact external/submission file reference."""
    row = db.execute(text("SELECT * FROM files WHERE id=:id"), {"id": file_id}).mappings().first()
    if row and row["owner_id"] == principal.user_id:
        return dict(row)
    from app.modules.internships.external_service import faculty_scope

    if row and db.scalar(
        text(
            """SELECT EXISTS(SELECT 1 FROM external_company_requests r
        JOIN course_enrollments ce ON ce.id=r.enrollment_id JOIN course_offerings o ON o.id=ce.offering_id
        WHERE r.evidence_file_id=:id AND ce.student_id=:owner AND """
            + faculty_scope()
            + ")"
        ),
        {"id": file_id, "owner": row["owner_id"], "actor": principal.user_id},
    ):
        return dict(row)
    if row and db.scalar(
        text(
            """SELECT EXISTS(SELECT 1 FROM internship_placements p
        JOIN course_enrollments ce ON ce.id=p.enrollment_id JOIN course_offerings o ON o.id=ce.offering_id
        JOIN internship_submissions s ON s.placement_id=p.id
        WHERE ce.student_id=:owner AND (s.report_file_id=:id OR EXISTS(
            SELECT 1 FROM internship_evidences ev WHERE ev.submission_id=s.id AND ev.file_id=:id)
            OR EXISTS(SELECT 1 FROM audit_logs a JOIN company_evaluations c ON c.id=(a.after_json->>'evaluation_id')::uuid
                WHERE a.entity='internship_submissions' AND a.entity_id=s.id AND a.action='INTERNSHIP_SUBMITTED'
                AND c.placement_id=p.id AND c.signed_file_id=:id)) AND """
            + faculty_scope()
            + ")"
        ),
        {"id": file_id, "owner": row["owner_id"], "actor": principal.user_id},
    ):
        return dict(row)
    if row and db.scalar(
        text(
            """SELECT EXISTS(SELECT 1 FROM internship_placements p
        JOIN course_enrollments ce ON ce.id=p.enrollment_id JOIN course_offerings o ON o.id=ce.offering_id
        JOIN company_evaluations c ON c.placement_id=p.id
        WHERE c.signed_file_id=:id AND (ce.student_id=:actor OR """
            + faculty_scope()
            + "))"
        ),
        {"id": file_id, "actor": principal.user_id},
    ):
        return dict(row)
    if (
        row
        and principal.has_role("ENTERPRISE")
        and db.scalar(
            text(
                """SELECT EXISTS(
                    SELECT 1 FROM internship_applications ia
                    JOIN student_cvs cv ON cv.id=ia.cv_id
                    JOIN internship_postings p ON p.id=ia.posting_id
                    JOIN enterprise_partnerships ep ON ep.id=p.partnership_id
                    JOIN enterprise_members em ON em.enterprise_id=ep.enterprise_id
                    WHERE cv.file_id=:id AND cv.student_id=:owner
                      AND em.user_id=:actor AND em.active=true
                )"""
            ),
            {"id": file_id, "owner": row["owner_id"], "actor": principal.user_id},
        )
    ):
        return dict(row)
    if row and db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM student_cvs cv
                JOIN course_enrollments ce ON ce.student_id = cv.student_id AND ce.status = 'ACTIVE'
                JOIN course_offerings o ON o.id = ce.offering_id
                WHERE cv.file_id = :id AND cv.student_id = :owner
                  AND (
                    (ce.assigned_advisor_id = :actor AND EXISTS(
                        SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                        WHERE ur.user_id = :actor AND r.code = 'ADVISOR'
                          AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                          AND (ur.valid_to IS NULL OR ur.valid_to > now())
                    ))
                    OR """
            + faculty_scope()
            + """
                  )
            )"""
        ),
        {"id": file_id, "owner": row["owner_id"], "actor": principal.user_id},
    ):
        return dict(row)
    if row and db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM topic_proposal_versions tpv
                JOIN topic_proposals tp ON tp.id=tpv.proposal_id
                JOIN course_enrollments ce ON ce.id=tp.enrollment_id
                JOIN course_offerings o ON o.id=ce.offering_id
                WHERE tpv.docx_file_id=:id AND ce.student_id=:owner
                  AND ((tp.advisor_id=:actor AND EXISTS(
                          SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                          WHERE ur.user_id=:actor AND r.code='ADVISOR'
                            AND (ur.valid_from IS NULL OR ur.valid_from<=now())
                            AND (ur.valid_to IS NULL OR ur.valid_to>now())))
                       OR """
            + faculty_scope()
            + ")"
            + ")"
        ),
        {"id": file_id, "owner": row["owner_id"], "actor": principal.user_id},
    ):
        return dict(row)
    if row and db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM weekly_report_evidences we
                JOIN weekly_report_versions wrv ON wrv.id=we.report_version_id
                JOIN weekly_reports wr ON wr.id=wrv.report_id
                JOIN thesis_assignments ta ON ta.id=wr.assignment_id
                JOIN course_enrollments ce ON ce.id=ta.enrollment_id
                JOIN course_offerings o ON o.id=ce.offering_id
                WHERE we.file_id=:id AND ce.student_id=:owner
                  AND ((ta.advisor_id=:actor AND EXISTS(
                          SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                          WHERE ur.user_id=:actor AND r.code='ADVISOR'
                            AND (ur.valid_from IS NULL OR ur.valid_from<=now())
                            AND (ur.valid_to IS NULL OR ur.valid_to>now())))
                       OR """
            + faculty_scope()
            + ")"
            + ")"
        ),
        {"id": file_id, "owner": row["owner_id"], "actor": principal.user_id},
    ):
        return dict(row)
    if row and db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM thesis_submission_versions tsv
                JOIN thesis_submissions ts ON ts.id=tsv.submission_id
                JOIN thesis_assignments ta ON ta.id=ts.assignment_id
                JOIN course_enrollments ce ON ce.id=ta.enrollment_id
                JOIN course_offerings o ON o.id=ce.offering_id
                WHERE (tsv.report_file_id=:id OR tsv.slide_file_id=:id) AND ce.student_id=:owner
                  AND ((ta.advisor_id=:actor AND EXISTS(
                          SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                          WHERE ur.user_id=:actor AND r.code='ADVISOR'
                            AND (ur.valid_from IS NULL OR ur.valid_from<=now())
                            AND (ur.valid_to IS NULL OR ur.valid_to>now())))
                       OR EXISTS(
                          SELECT 1 FROM reviewer_assignments ra
                          JOIN user_roles ur ON ur.user_id=ra.reviewer_id
                          JOIN roles r ON r.id=ur.role_id
                          WHERE ra.assignment_id=ta.id AND ra.reviewer_id=:actor AND ra.status<>'CANCELLED'
                            AND r.code='REVIEWER'
                            AND (ur.valid_from IS NULL OR ur.valid_from<=now())
                            AND (ur.valid_to IS NULL OR ur.valid_to>now()))
                       OR """
            + faculty_scope()
            + ")"
            + ")"
        ),
        {"id": file_id, "owner": row["owner_id"], "actor": principal.user_id},
    ):
        return dict(row)
    if row and db.scalar(
        text(
            """SELECT EXISTS(
                SELECT 1 FROM defense_minutes dm
                JOIN defense_schedules ds ON ds.id=dm.schedule_id
                JOIN defense_panels dp ON dp.id=ds.panel_id
                JOIN course_offerings o ON o.id=dp.offering_id
                JOIN thesis_assignments ta ON ta.id=ds.assignment_id
                JOIN course_enrollments ce ON ce.id=ta.enrollment_id
                WHERE dm.signed_file_id=:id
                  AND (ce.student_id=:actor
                       OR EXISTS(SELECT 1 FROM panel_members pm WHERE pm.panel_id=dp.id AND pm.staff_id=:actor AND pm.active=true)
                       OR """
            + faculty_scope()
            + ")"
            + ")"
        ),
        {"id": file_id, "actor": principal.user_id},
    ):
        return dict(row)
    raise DomainError(404, "NOT_FOUND", "Không tìm thấy file trong phạm vi được cấp")


def audit(db, principal, file_id, action, payload):
    db.execute(
        text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
        VALUES (:actor,'files',:id,:action,CAST(:payload AS jsonb))"""),
        {
            "actor": principal.user_id,
            "id": file_id,
            "action": action,
            "payload": json.dumps(payload),
        },
    )


def upload(db, principal, name, mime, content, category):
    lock_actor(db, principal)
    if not principal.roles:
        raise DomainError(403, "FORBIDDEN", "Cần vai trò còn hiệu lực để tải file lên")
    mime = validate_file(name, mime, content, category)
    file_id = uuid4()
    key = "private/" + str(principal.user_id) + "/" + file_id.hex
    try:
        storage.put(key, content, mime)
    except Exception as exc:
        raise DomainError(
            503, "STORAGE_UNAVAILABLE", "Chưa lưu được bytes file vào kho riêng tư"
        ) from exc
    try:
        db.execute(
            text("""INSERT INTO files(id,owner_id,object_key,sha256,original_name,mime_type,size_bytes,status,visibility)
            VALUES (:id,:owner,:key,:hash,:name,:mime,:size,'QUARANTINED','PRIVATE')"""),
            {
                "id": file_id,
                "owner": principal.user_id,
                "key": key,
                "hash": hashlib.sha256(content).hexdigest(),
                "name": name.strip(),
                "mime": mime,
                "size": len(content),
            },
        )
        audit(
            db,
            principal,
            file_id,
            "FILE_UPLOADED",
            {"status": "QUARANTINED", "category": category, "size_bytes": len(content)},
        )
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.remove(key)
        except Exception:
            logger.error("file_upload_compensation_failed file_id=%s", file_id)
        raise
    return scan_file(db, principal, file_id)


def checked_content(row):
    content = storage.get(row["object_key"])
    if len(content) != row["size_bytes"] or hashlib.sha256(content).hexdigest() != row["sha256"]:
        raise DomainError(
            503, "FILE_INTEGRITY", "Bytes file không khớp checksum đã lưu; tải xuống bị chặn"
        )
    return content


def scan_file(db, principal, file_id):
    lock_actor(db, principal)
    row = owned(db, principal, file_id, lock=True)
    if row["status"] == "READY":
        return dto(row)
    if row["status"] in {"BLOCKED", "DELETED"}:
        raise DomainError(409, "FILE_BLOCKED", "File đã bị chặn hoặc xóa")
    if (
        row["status"] == "SCANNING"
        and (now() - row["updated_at"]).total_seconds()
        < get_settings().scanner_timeout_seconds + 30
    ):
        raise DomainError(409, "SCAN_IN_PROGRESS", "File đang được quét; thử lại sau")
    claim = db.scalar(
        text(
            "UPDATE files SET status='SCANNING',scanned_at=NULL WHERE id=:id RETURNING updated_at"
        ),
        {"id": file_id},
    )
    db.commit()
    status, engine, error = "FAILED", None, None
    try:
        status, engine = scanner.scan(checked_content(row))
    except DomainError as exc:
        error = exc.code
    except Exception:
        error = "STORAGE_UNAVAILABLE"
    # Revalidate the initiating session before publishing any result.
    lock_actor(db, principal)
    current = owned(db, principal, file_id, lock=True)
    if current["status"] != "SCANNING" or current["updated_at"] != claim:
        raise DomainError(
            409, "SCAN_SUPERSEDED", "Lượt quét này đã được thay thế; tải lại trạng thái file"
        )
    db.execute(
        text("UPDATE files SET status=:status,scanned_at=:scanned WHERE id=:id"),
        {
            "id": file_id,
            "status": status,
            "scanned": now() if status in {"READY", "BLOCKED"} else None,
        },
    )
    audit(
        db,
        principal,
        file_id,
        "FILE_SCAN_FINISHED",
        {"status": status, "engine": engine, "error_code": error},
    )
    result = dto(owned(db, principal, file_id))
    db.commit()
    return result


def download_ticket(db, principal, file_id):
    row = readable(db, principal, file_id)
    if row["status"] != "READY" or row["scanned_at"] is None:
        raise DomainError(409, "FILE_NOT_READY", "File chưa quét đạt hoặc đã bị chặn")
    expires = now() + timedelta(seconds=60)
    settings = get_settings()
    token = jwt.encode(
        {
            "sub": str(principal.user_id),
            "sid": str(principal.session_id),
            "file_id": str(file_id),
            "sha256": row["sha256"],
            "authz_version": principal.authz_version,
            "iss": settings.jwt_issuer,
            "aud": "datn-file-content",
            "exp": expires,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return {
        "url": f"/api/v1/files/{file_id}/content?ticket={token}",
        "expires_at": expires,
        "mime_type": row["mime_type"],
        "original_name": row["original_name"],
    }


def content_by_ticket(db, file_id, ticket):
    from uuid import UUID

    from app.core.permissions import Principal, active_roles

    settings = get_settings()
    try:
        claims = jwt.decode(
            ticket,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience="datn-file-content",
            options={"require": ["sub", "sid", "file_id", "sha256", "authz_version", "exp"]},
        )
        if claims["file_id"] != str(file_id):
            raise ValueError("Wrong file")
        uid, sid = UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise DomainError(
            401, "DOWNLOAD_EXPIRED", "Liên kết không hợp lệ hoặc đã hết hạn; cần lấy liên kết mới"
        ) from exc
    session = (
        db.execute(
            text(
                "SELECT u.status,u.authz_version,s.revoked_at,s.expires_at FROM users u JOIN auth_sessions s ON s.user_id=u.id WHERE u.id=:uid AND s.id=:sid"
            ),
            {"uid": uid, "sid": sid},
        )
        .mappings()
        .first()
    )
    if (
        not session
        or session["status"] != "ACTIVE"
        or session["revoked_at"] is not None
        or session["expires_at"] <= now()
        or session["authz_version"] != claims["authz_version"]
    ):
        raise DomainError(401, "SESSION_REVOKED", "Phiên cấp liên kết đã bị thu hồi")
    principal = Principal(uid, sid, session["authz_version"], active_roles(db, uid))
    row = readable(db, principal, file_id)
    if row["status"] != "READY" or row["scanned_at"] is None or row["sha256"] != claims["sha256"]:
        raise DomainError(409, "FILE_NOT_READY", "File hiện không được phép tải xuống")
    try:
        content = checked_content(row)
    except Exception as exc:
        db.execute(
            text("UPDATE files SET status='FAILED',scanned_at=NULL WHERE id=:id"), {"id": file_id}
        )
        audit(db, principal, file_id, "FILE_INTEGRITY_FAILED", {"status": "FAILED"})
        db.commit()
        raise DomainError(
            503, "FILE_UNAVAILABLE", "Không đọc được bytes đúng checksum; file đã bị chặn"
        ) from exc
    return row, content
