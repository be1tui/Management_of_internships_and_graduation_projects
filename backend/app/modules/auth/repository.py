from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.permissions import active_roles

USER_FIELDS = """u.id,u.email,u.username,COALESCE(sp.full_name,st.full_name,emp.contact_person,emp.legal_name,u.username::text) full_name,
    u.status,u.authz_version,u.email_verified_at,u.password_changed_at,u.last_login_at,
    u.avatar_file_id,u.phone,u.alternate_email,u.contact_address,u.bio,u.created_at,u.updated_at"""
USER_JOIN = """FROM users u LEFT JOIN student_profiles sp ON sp.user_id=u.id
    LEFT JOIN staff_profiles st ON st.user_id=u.id
    LEFT JOIN LATERAL (
        SELECT NULLIF(BTRIM(ent.contact_person), '') contact_person,
               NULLIF(BTRIM(ent.legal_name), '') legal_name
        FROM enterprise_members em
        JOIN enterprises ent ON ent.id=em.enterprise_id
        WHERE em.user_id=u.id
        ORDER BY em.active DESC, em.created_at DESC
        LIMIT 1
    ) emp ON TRUE"""


def user_read(db: Session, uid: UUID):
    return dict(
        db.execute(text(f"SELECT {USER_FIELDS} {USER_JOIN} WHERE u.id=:uid"), {"uid": uid})
        .mappings()
        .one()
    )


def settings_read(db: Session, uid: UUID):
    return dict(
        db.execute(
            text(
                "SELECT user_id,theme,preferred_language,timezone,email_notifications,security_notifications,updated_at FROM user_settings WHERE user_id=:uid"
            ),
            {"uid": uid},
        )
        .mappings()
        .one()
    )


def me_read(db: Session, uid: UUID):
    student = (
        db.execute(
            text("""SELECT sp.*,cl.code class_code,cl.cohort,p.name program_name,
        p.faculty_id,f.name faculty_name FROM student_profiles sp
        JOIN student_classes cl ON cl.id=sp.class_id JOIN programs p ON p.id=cl.program_id
        JOIN faculties f ON f.id=p.faculty_id WHERE sp.user_id=:uid"""),
            {"uid": uid},
        )
        .mappings()
        .first()
    )
    staff = (
        db.execute(
            text("""SELECT st.*,f.name faculty_name,u.email,
        (SELECT count(*) FROM thesis_assignments a WHERE a.advisor_id=st.user_id AND a.status='ACTIVE') current_supervisions
        FROM staff_profiles st JOIN faculties f ON f.id=st.faculty_id JOIN users u ON u.id=st.user_id
        WHERE st.user_id=:uid"""),
            {"uid": uid},
        )
        .mappings()
        .first()
    )
    enterprise = (
        db.execute(
            text("""SELECT e.id enterprise_id,e.legal_name enterprise_name,e.tax_code,em.member_role,
        ep.status partnership_status,ep.valid_to partnership_valid_to
        FROM enterprise_members em JOIN enterprises e ON e.id=em.enterprise_id
        JOIN LATERAL (SELECT status,valid_to FROM enterprise_partnerships WHERE enterprise_id=e.id
            ORDER BY (status='ACTIVE' AND CURRENT_DATE BETWEEN valid_from AND valid_to) DESC,valid_to DESC,id LIMIT 1) ep ON true
        WHERE em.user_id=:uid AND em.active ORDER BY e.id LIMIT 1"""),
            {"uid": uid},
        )
        .mappings()
        .first()
    )
    editable = ["phone", "alternate_email", "contact_address", "bio"]
    if student:
        editable.append("skills")
    student_dict = dict(student) if student else None
    if student_dict and student_dict.get("gpa") is not None:
        student_dict["gpa"] = float(student_dict["gpa"])
    return {
        "user": user_read(db, uid),
        "roles": active_roles(db, uid),
        "field_editable": editable,
        "student_profile": student_dict,
        "staff_profile": dict(staff) if staff else None,
        "enterprise_profile": dict(enterprise) if enterprise else None,
        "settings": settings_read(db, uid),
    }
