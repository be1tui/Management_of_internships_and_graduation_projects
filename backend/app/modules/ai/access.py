"""Per-resource permissions for the AI surface. Academic file ACL stays independent."""

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.permissions import lock_actor
from app.modules.ai.corpus import require_qa
from app.modules.ai.document import ParserError
from app.modules.ai.parser import QAParserSettings

DETAIL_ROLES = ("STUDENT", "ADVISOR", "REVIEWER", "FACULTY")
SCOPE = """
SELECT a.id AS assignment_id,e.student_id AS owner_id,a.advisor_id,o.faculty_id,o.id AS offering_id
FROM public.thesis_assignments a
JOIN public.course_enrollments e ON e.id=a.enrollment_id AND e.offering_id=a.offering_id
JOIN public.course_offerings o ON o.id=a.offering_id
"""


def forbidden():
    raise DomainError(403, "FORBIDDEN", "Vai trò hiện tại không có quyền thực hiện thao tác này")


def missing():
    raise DomainError(404, "NOT_FOUND", "Không tìm thấy đối tượng trong phạm vi được cấp")


def require_role(principal, *codes):
    if not any(principal.has_role(code) for code in codes):
        forbidden()


def enabled(db):
    policy = QAParserSettings()
    if not policy.ai_plagiarism_enabled:
        raise DomainError(403, "NOT_ENABLED", "Tính năng kiểm tra tương đồng đang tắt")
    try:
        require_qa(db)
    except ParserError:
        raise DomainError(403, "POLICY_BLOCKED", "Phạm vi xử lý chưa được phê duyệt") from None
    return policy


def assignment(db, assignment_id):
    row = (
        db.execute(text(SCOPE + " WHERE a.id=:id"), {"id": assignment_id}).mappings().one_or_none()
    )
    if not row:
        missing()
    return row


def version_scope(db, version_id):
    row = (
        db.execute(
            text(
                SCOPE
                + """
        JOIN public.thesis_submissions sub ON sub.assignment_id=a.id
        JOIN public.thesis_submission_versions ver ON ver.submission_id=sub.id
        WHERE ver.id=:id
    """
            ),
            {"id": version_id},
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        missing()
    return row


def role_for(db, principal, scope, version_id, *, roles=DETAIL_ROLES):
    require_role(principal, *roles)
    for role in roles:
        if not principal.permits(role, scope["faculty_id"], scope["offering_id"]):
            continue
        if role == "STUDENT" and scope["owner_id"] == principal.user_id:
            return role
        if version_id is None:
            continue
        if role == "FACULTY":
            return role
        if role == "ADVISOR" and scope["advisor_id"] == principal.user_id:
            return role
        if role == "REVIEWER" and db.scalar(
            text("""
            SELECT EXISTS(SELECT 1 FROM public.reviewer_assignments
              WHERE reviewer_id=:actor AND assignment_id=:assignment AND submission_version_id=:version
                AND status IN ('ASSIGNED','IN_REVIEW'))
        """),
            {
                "actor": principal.user_id,
                "assignment": scope["assignment_id"],
                "version": version_id,
            },
        ):
            return role
        if role == "PANEL" and db.scalar(
            text("""
            SELECT EXISTS(SELECT 1 FROM ai.panel_version_bindings bind
                JOIN public.defense_schedules ds ON ds.id=bind.schedule_id
                JOIN public.panel_members pm ON pm.panel_id=ds.panel_id
                WHERE bind.version_id=:version AND ds.assignment_id=:assignment
                    AND pm.staff_id=:actor AND pm.active AND ds.status IN ('SCHEDULED','IN_PROGRESS'))
        """),
            {
                "actor": principal.user_id,
                "assignment": scope["assignment_id"],
                "version": version_id,
            },
        ):
            return role
    missing()


def offering_scope(db, principal, offering_id, roles=("FACULTY",)):
    require_role(principal, *roles)
    faculty = db.scalar(
        text("SELECT faculty_id FROM public.course_offerings WHERE id=:id"), {"id": offering_id}
    )
    if faculty is None or not any(principal.permits(role, faculty, offering_id) for role in roles):
        missing()
    return faculty


def bind_panel_version(db, principal, schedule_id, version_id):
    """Explicit Khoa authorization for one scheduled defense and one version."""
    enabled(db)
    lock_actor(db, principal)
    scope = version_scope(db, version_id)
    role_for(db, principal, scope, version_id, roles=("FACULTY",))
    if not db.scalar(
        text("""
        SELECT EXISTS(SELECT 1 FROM public.defense_schedules ds
          WHERE ds.id=:id AND ds.assignment_id=:assignment AND ds.status IN ('SCHEDULED','IN_PROGRESS'))
    """),
        {"id": schedule_id, "assignment": scope["assignment_id"]},
    ):
        missing()
    db.execute(
        text("""
        INSERT INTO ai.panel_version_bindings(schedule_id,version_id,bound_by)
        VALUES (:schedule,:version,:actor)
        ON CONFLICT(schedule_id) DO UPDATE SET version_id=EXCLUDED.version_id,bound_by=EXCLUDED.bound_by
    """),
        {"schedule": schedule_id, "version": version_id, "actor": principal.user_id},
    )
