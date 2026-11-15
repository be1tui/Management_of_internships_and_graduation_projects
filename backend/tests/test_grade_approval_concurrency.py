"""Real committed race in the dedicated archive; never drop append-only evidence."""

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.permissions import Principal, active_roles
from app.modules.internships import grade_service, placement_service
from app.modules.internships.submission_schemas import (
    InternshipGradeApprove,
    InternshipGradeCorrection,
)
from tests.test_catalog_changes import concurrency_engine as concurrency_engine_fixture  # noqa: F401
from tests.test_internship_grade_approval import (  # noqa: F401
    context_fixture,
    file_services_fixture,
    placement_context_fixture,
    school_fixture,
    verified_context_fixture,
)
from tests.test_internship_grade_approval import grade_context as grade_context_fixture  # noqa: F401


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


def insert_row(connection, table, row):
    values = dict(row)
    binds = []
    for column, value in values.items():
        if isinstance(value, (dict, list)):
            values[column] = json.dumps(value, default=str)
            binds.append(f"CAST(:{column} AS jsonb)")
        else:
            binds.append(":" + column)
    columns = ",".join('"' + key + '"' for key in values)
    connection.execute(text(f'INSERT INTO "{table}"({columns}) VALUES({",".join(binds)})'), values)


def test_two_faculty_connections_commit_only_one_approved_grade(request, db):
    c = request.getfixturevalue("grade_context_fixture")
    engine = request.getfixturevalue("concurrency_engine_fixture")
    assert engine.url.database == "datn_catalog_concurrency" and engine.url.username == "datn_test"
    prefix = uuid4().hex[:12]
    faculty_uid = c["faculty"]["id"]
    student_uid = c["student"]["user_id"]
    user_ids = [c["trainer"]["id"], faculty_uid, student_uid]
    file_ids = []
    actors = []
    pid = c["current"]["id"]

    def row(table, key):
        return dict(
            db.execute(text(f'SELECT * FROM "{table}" WHERE id=:id'), {"id": key}).mappings().one()
        )

    try:
        with engine.begin() as connection:
            # Copy only this test's API-produced data, with unique fixture catalog codes.
            for index, uid in enumerate(user_ids):
                value = row("users", uid)
                value.update(
                    username=f"gcc_{prefix}_{index}", email=f"gcc_{prefix}_{index}@example.org"
                )
                insert_row(connection, "users", value)
            faculty = row("faculties", c["faculties"][0]["id"])
            faculty["code"] = "GCC_" + prefix
            insert_row(connection, "faculties", faculty)
            program = row("programs", c["program"]["id"])
            program["code"] = "GCC_" + prefix
            insert_row(connection, "programs", program)
            cls = row("student_classes", c["class"]["id"])
            cls["code"] = "GCC_" + prefix
            insert_row(connection, "student_classes", cls)
            profile = dict(
                db.execute(
                    text("SELECT * FROM student_profiles WHERE user_id=:id"), {"id": student_uid}
                )
                .mappings()
                .one()
            )
            profile["student_code"] = "GCC_" + prefix
            insert_row(connection, "student_profiles", profile)
            term = row("academic_terms", c["term"]["id"])
            term["academic_year"] = prefix
            insert_row(connection, "academic_terms", term)
            insert_row(connection, "course_offerings", row("course_offerings", c["offering"]["id"]))
            eligibility_rows = list(
                db.execute(
                    text("SELECT * FROM student_eligibility_checks WHERE student_id=:id"),
                    {"id": student_uid},
                ).mappings()
            )
            for eligible in eligibility_rows:
                # The real enrollment import also links eligibility after ACTIVE enrollment exists.
                insert_row(
                    connection, "student_eligibility_checks", {**eligible, "enrollment_id": None}
                )
            insert_row(
                connection, "course_enrollments", row("course_enrollments", c["enrollment"]["id"])
            )
            for eligible in eligibility_rows:
                connection.execute(
                    text(
                        "UPDATE student_eligibility_checks SET enrollment_id=:enrollment WHERE id=:id"
                    ),
                    {"id": eligible["id"], "enrollment": eligible["enrollment_id"]},
                )
            enterprise = row("enterprises", c["current"]["enterprise_id"])
            enterprise["tax_code"] = "GCC-" + prefix
            insert_row(connection, "enterprises", enterprise)
            for file in db.execute(
                text("SELECT * FROM files WHERE owner_id=:id"), {"id": student_uid}
            ).mappings():
                file_ids.append(file["id"])
                insert_row(connection, "files", file)
            insert_row(
                connection,
                "external_company_requests",
                row("external_company_requests", c["current"]["request_id"]),
            )
            insert_row(connection, "internship_placements", row("internship_placements", pid))
            evaluation_id = c["current"]["company_evaluation"]["id"]
            submission_id = c["current"]["submission"]["id"]
            insert_row(connection, "company_evaluations", row("company_evaluations", evaluation_id))
            insert_row(
                connection, "internship_submissions", row("internship_submissions", submission_id)
            )
            for evidence in db.execute(
                text("SELECT * FROM internship_evidences WHERE submission_id=:id"),
                {"id": submission_id},
            ).mappings():
                insert_row(connection, "internship_evidences", evidence)
            insert_row(connection, "grading_policies", row("grading_policies", c["policy"]["id"]))
            for entity_id, action in [
                (evaluation_id, "COMPANY_FORM_UPLOADED"),
                (submission_id, "INTERNSHIP_SUBMITTED"),
            ]:
                event = (
                    db.execute(
                        text("SELECT * FROM audit_logs WHERE entity_id=:id AND action=:action"),
                        {"id": entity_id, "action": action},
                    )
                    .mappings()
                    .one()
                )
                insert_row(connection, "audit_logs", event)
            second_uid = uuid4()
            second = row("users", faculty_uid)
            second.update(
                id=second_uid,
                username=f"gcc_{prefix}_second",
                email=f"gcc_{prefix}_second@example.org",
            )
            user_ids.append(second_uid)
            insert_row(connection, "users", second)
            for uid in [faculty_uid, second_uid]:
                connection.execute(
                    text(
                        "INSERT INTO user_roles(user_id,role_id,faculty_id,offering_id) SELECT :uid,id,:fid,:oid FROM roles WHERE code='FACULTY'"
                    ),
                    {"uid": uid, "fid": faculty["id"], "oid": c["offering"]["id"]},
                )
                sid = connection.scalar(
                    text(
                        "INSERT INTO auth_sessions(user_id,refresh_token_hash,expires_at) VALUES(:uid,:hash,now()+interval '1 hour') RETURNING id"
                    ),
                    {"uid": uid, "hash": hashlib.sha256(uuid4().bytes).hexdigest()},
                )
                authz = connection.scalar(
                    text("SELECT authz_version FROM users WHERE id=:id"), {"id": uid}
                )
                actors.append((uid, sid, authz))
        with Session(engine) as session:
            principal = Principal(*actors[0], [])
            principal.roles = active_roles(session, principal.user_id)
            current = placement_service.enriched(
                session, placement_service.placement(session, principal, pid, "faculty"), "faculty"
            )
            expected = current["revision"]
            policy_revision = current["grading_policy"]["revision"]
        barrier = threading.Barrier(2)

        def execute(index):
            with Session(engine) as session:
                session.execute(text("SET LOCAL lock_timeout='10s'"))
                barrier.wait(timeout=15)
                try:
                    grade_service.approve(
                        session,
                        Principal(*actors[index], []),
                        pid,
                        InternshipGradeApprove(
                            score="8.25",
                            reason="Hai Khoa đồng thời phê duyệt cùng nguồn điểm kiểm thử",
                            expected_revision=expected,
                            expected_policy_revision=policy_revision,
                        ),
                    )
                    return 201
                except DomainError as exc:
                    session.rollback()
                    assert exc.code == "GRADE_ALREADY_APPROVED"
                    return exc.status

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(execute, range(2)))
        assert sorted(results) == [201, 409]
        with engine.connect() as connection:
            assert (
                connection.scalar(
                    text(
                        "SELECT count(*) FROM internship_grades WHERE placement_id=:id AND status='APPROVED'"
                    ),
                    {"id": pid},
                )
                == 1
            )
        with Session(engine) as session:
            principal = Principal(*actors[0], [])
            principal.roles = active_roles(session, principal.user_id)
            current = placement_service.enriched(
                session, placement_service.placement(session, principal, pid, "faculty"), "faculty"
            )
            expected = current["revision"]
        barrier = threading.Barrier(2)

        def correct(index):
            with Session(engine) as session:
                session.execute(text("SET LOCAL lock_timeout='10s'"))
                barrier.wait(timeout=15)
                try:
                    grade_service.correct(
                        session,
                        Principal(*actors[index], []),
                        pid,
                        InternshipGradeCorrection(
                            score="9.00" if index == 0 else "9.50",
                            reason="Hai Khoa đồng thời đính chính cùng phiên bản điểm kiểm thử",
                            expected_revision=expected,
                        ),
                    )
                    return 201
                except DomainError as exc:
                    session.rollback()
                    assert exc.code == "STALE_PLACEMENT"
                    return exc.status

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(correct, range(2)))
        assert sorted(results) == [201, 409]
        with engine.connect() as connection:
            assert (
                connection.scalar(
                    text(
                        "SELECT count(*) FROM internship_grades WHERE placement_id=:id AND status='APPROVED'"
                    ),
                    {"id": pid},
                )
                == 1
            )
            assert (
                connection.scalar(
                    text(
                        "SELECT count(*) FROM internship_grades WHERE placement_id=:id AND status='SUPERSEDED'"
                    ),
                    {"id": pid},
                )
                == 1
            )
            assert (
                connection.scalar(
                    text(
                        """SELECT count(*) FROM approval_events a
                        JOIN internship_grades g ON g.id=a.entity_id
                        WHERE a.entity_type='internship_grades' AND g.placement_id=:id"""
                    ),
                    {"id": pid},
                )
                == 3
            )
            assert (
                connection.scalar(
                    text(
                        "SELECT count(*) FROM notifications WHERE type IN ('INTERNSHIP_GRADE_APPROVED','INTERNSHIP_GRADE_CORRECTED') AND payload_json->>'placement_id'=:id"
                    ),
                    {"id": str(pid)},
                )
                == 2
            )
            assert (
                connection.scalar(
                    text(
                        "SELECT count(*) FROM audit_logs WHERE entity='internship_grades' AND after_json->>'placement_id'=:id"
                    ),
                    {"id": str(pid)},
                )
                == 3
            )
            assert (
                connection.scalar(
                    text(
                        "SELECT count(*) FROM notifications WHERE type='INTERNSHIP_GRADE_APPROVED' AND payload_json->>'placement_id'=:id"
                    ),
                    {"id": str(pid)},
                )
                == 1
            )

    finally:
        # Preserve committed evidence; disable every copied test actor and revoke sessions.
        with engine.begin() as connection:
            for uid in user_ids:
                connection.execute(
                    text("UPDATE users SET status='DISABLED' WHERE id=:id"), {"id": uid}
                )
                connection.execute(
                    text(
                        "UPDATE auth_sessions SET revoked_at=COALESCE(revoked_at,now()) WHERE user_id=:id"
                    ),
                    {"id": uid},
                )
                connection.execute(text("DELETE FROM user_roles WHERE user_id=:id"), {"id": uid})
            for fid in file_ids:
                connection.execute(
                    text("UPDATE files SET status='DELETED',scanned_at=NULL WHERE id=:id"),
                    {"id": fid},
                )
