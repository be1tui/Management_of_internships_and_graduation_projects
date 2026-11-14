from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.academic.catalog_changes import with_revision


def scope_sql(faculty="o.faculty_id", offering="o.id"):
    # Expressions are constants selected by service code, never client strings.
    return f"""EXISTS (SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
        WHERE ur.user_id=:actor AND r.code='TRAINING'
        AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now())
        AND (ur.faculty_id IS NULL OR ur.faculty_id={faculty})
        AND (ur.offering_id IS NULL OR ur.offering_id={offering}))"""


def get_offering(db, principal, oid, lock=False):
    query = f"SELECT o.* FROM course_offerings o WHERE o.id=:id AND {scope_sql()}"
    if lock:
        query += " FOR UPDATE OF o"
    row = db.execute(text(query), {"id": oid, "actor": principal.user_id}).mappings().first()
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy đợt trong phạm vi được cấp")
    return dict(row)


def eligibility(db, principal, oid, page, search=None, status=None, sort="student_code"):
    from app.modules.admin.service import search_pattern, sort_expression

    get_offering(db, principal, oid)
    joins = """FROM student_eligibility_checks e JOIN student_profiles sp ON sp.user_id=e.student_id
        LEFT JOIN users reviewer ON reviewer.id=e.reviewed_by
        LEFT JOIN staff_profiles staff ON staff.user_id=reviewer.id"""
    condition = """e.offering_id=:oid
        AND (CAST(:search AS text) IS NULL OR sp.student_code ILIKE :pattern OR sp.full_name ILIKE :pattern)
        AND (CAST(:status AS varchar) IS NULL OR e.status=:status)"""
    params = {
        "oid": oid,
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "status": status,
        "offset": page.offset,
        "limit": page.page_size,
    }
    ordering = sort_expression(
        sort,
        {
            "student_code": "sp.student_code",
            "student_name": "sp.full_name",
            "status": "e.status",
            "updated_at": "e.updated_at",
        },
        "e.id",
    )
    total = db.scalar(text(f"SELECT count(*) {joins} WHERE {condition}"), params)
    rows = db.execute(
        text(f"""SELECT e.*,sp.student_code,sp.full_name student_name,
        COALESCE(staff.full_name,reviewer.username::text) reviewer_name {joins}
        WHERE {condition} ORDER BY {ordering} OFFSET :offset LIMIT :limit"""),
        params,
    ).mappings()
    return [dict(row) for row in rows], total


def catalog(db, principal):
    faculty_scope = """EXISTS (SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
        WHERE ur.user_id=:actor AND r.code='TRAINING'
        AND (ur.valid_from IS NULL OR ur.valid_from<=now()) AND (ur.valid_to IS NULL OR ur.valid_to>now())
        AND (ur.faculty_id IS NULL OR ur.faculty_id=f.id)
        AND (ur.offering_id IS NULL OR EXISTS (SELECT 1 FROM course_offerings co WHERE co.id=ur.offering_id AND co.faculty_id=f.id)))"""
    params = {"actor": principal.user_id}
    faculties = db.execute(
        text(f"SELECT f.* FROM faculties f WHERE {faculty_scope} ORDER BY f.code"), params
    ).mappings()
    programs = db.execute(
        text(
            f"SELECT p.* FROM programs p JOIN faculties f ON f.id=p.faculty_id WHERE {faculty_scope} ORDER BY p.code"
        ),
        params,
    ).mappings()
    classes = db.execute(
        text(
            f"SELECT c.*,p.faculty_id FROM student_classes c JOIN programs p ON p.id=c.program_id JOIN faculties f ON f.id=p.faculty_id WHERE {faculty_scope} ORDER BY c.code,c.cohort"
        ),
        params,
    ).mappings()
    terms = db.execute(text("SELECT * FROM academic_terms ORDER BY start_date DESC,id")).mappings()
    return {
        "faculties": [with_revision("faculties", r) for r in faculties],
        "programs": [with_revision("programs", r) for r in programs],
        "classes": [with_revision("student_classes", r) for r in classes],
        "terms": [with_revision("academic_terms", r) for r in terms],
    }


def offerings(db, principal):
    rows = (
        db.execute(
            text(f"""SELECT o.*,f.name faculty_name,t.academic_year,t.semester FROM course_offerings o
        JOIN faculties f ON f.id=o.faculty_id JOIN academic_terms t ON t.id=o.term_id
        WHERE {scope_sql()} ORDER BY o.start_at DESC,o.id"""),
            {"actor": principal.user_id},
        )
        .mappings()
        .all()
    )
    policies = (
        db.execute(
            text(f"""SELECT gp.* FROM grading_policies gp JOIN course_offerings o ON o.id=gp.offering_id
        WHERE {scope_sql()} ORDER BY gp.offering_id,gp.version DESC"""),
            {"actor": principal.user_id},
        )
        .mappings()
        .all()
    )
    terms = (
        db.execute(text("SELECT * FROM academic_terms ORDER BY start_date DESC,id"))
        .mappings()
        .all()
    )
    return {
        "offerings": [dict(r) for r in rows],
        "policies": [dict(r) for r in policies],
        "terms": [dict(r) for r in terms],
    }


def enrollments(db, principal, page, offering_id=None):
    condition = f"{scope_sql()} AND (CAST(:offering AS uuid) IS NULL OR e.offering_id=:offering)"
    joins = """FROM course_enrollments e JOIN course_offerings o ON o.id=e.offering_id
        JOIN student_profiles sp ON sp.user_id=e.student_id JOIN student_classes c ON c.id=sp.class_id
        LEFT JOIN student_eligibility_checks ec ON ec.enrollment_id=e.id"""
    params = {
        "actor": principal.user_id,
        "offering": offering_id,
        "offset": page.offset,
        "limit": page.page_size,
    }
    total = db.scalar(text(f"SELECT count(*) {joins} WHERE {condition}"), params)
    rows = db.execute(
        text(f"""SELECT e.*,sp.full_name student_name,sp.student_code,c.code class_code,o.name offering_name,ec.status eligibility_status
        {joins} WHERE {condition} ORDER BY sp.student_code,e.attempt_no OFFSET :offset LIMIT :limit"""),
        params,
    ).mappings()
    return [dict(r) for r in rows], total
