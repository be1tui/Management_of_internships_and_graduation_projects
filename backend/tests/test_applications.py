from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from tests.test_academic import approve_student, preview_commit
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import file_services as file_services_fixture  # noqa: F401
from tests.test_files import upload

POSTINGS = "/api/v1/internship-postings"
APPS = "/api/v1/internship-applications"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def app_setup(client, db, school, create_user, file_services):
    trainer = school["trainer"]
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    faculty = create_user("FACULTY", faculty=school["faculties"][0]["id"])
    student_id = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))
    student = {"id": student_id, "username": "official_test_student"}

    # Upload & save READY CV for student
    login(client, student)
    f = upload(client).json()["data"]
    cv = client.post("/api/v1/student-cvs", json={"file_id": f["id"]}).json()["data"]

    # Create enterprise A (ACTIVE partnership) + published posting
    ent_a = db.scalar(
        text(
            "INSERT INTO enterprises(tax_code, legal_name, address, status) VALUES('0333333331', 'DN A', 'Hà Nội', 'ACTIVE') RETURNING id"
        )
    )
    db.scalar(
        text(
            """INSERT INTO enterprise_partnerships(
                enterprise_id, reference_no, valid_from, valid_to, status, verified_by, verified_at
            ) VALUES (:eid, 'HD-APP-A', '2026-01-01', '2099-12-31', 'ACTIVE', :actor, now())
            RETURNING id"""
        ),
        {"eid": ent_a, "actor": trainer["id"]},
    )
    recruiter_a = create_user("ENTERPRISE")
    db.execute(
        text(
            "INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active) VALUES(:eid, :uid, 'RECRUITER', true)"
        ),
        {"eid": ent_a, "uid": recruiter_a["id"]},
    )

    # Enterprise B (for scope isolation check)
    ent_b = db.scalar(
        text(
            "INSERT INTO enterprises(tax_code, legal_name, address, status) VALUES('0333333332', 'DN B', 'Hà Nội', 'ACTIVE') RETURNING id"
        )
    )
    recruiter_b = create_user("ENTERPRISE")
    db.execute(
        text(
            "INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active) VALUES(:eid, :uid, 'RECRUITER', true)"
        ),
        {"eid": ent_b, "uid": recruiter_b["id"]},
    )
    db.commit()

    login(client, recruiter_a)
    posting = client.post(
        POSTINGS,
        json={
            "title": "Thực tập Data Engineer",
            "work_mode": "ONSITE",
            "quota": 3,
            "due_at": (datetime.now(timezone.utc) + timedelta(days=20)).isoformat(),
        },
    ).json()["data"]
    client.post(f"{POSTINGS}/{posting['id']}/submit")
    login(client, faculty)
    posting = client.patch(
        f"{POSTINGS}/{posting['id']}/moderate", json={"decision": "APPROVE"}
    ).json()["data"]

    return {
        "student": student,
        "cv": cv,
        "file_id": f["id"],
        "posting": posting,
        "recruiter_a": recruiter_a,
        "recruiter_b": recruiter_b,
        "faculty": faculty,
        "ent_a": ent_a,
        "class_id": db.scalar(
            text("SELECT class_id FROM student_profiles WHERE user_id=:uid"),
            {"uid": student_id},
        ),
    }


def test_apply_consent_duplicate_and_enterprise_cv_acl(client, db, app_setup, create_user):
    posting_id = app_setup["posting"]["id"]
    cv_id = app_setup["cv"]["id"]

    # Non-student cannot apply
    login(client, app_setup["recruiter_a"])
    assert (
        client.post(
            f"{POSTINGS}/{posting_id}/apply",
            json={"cv_id": cv_id, "consent_accepted": True},
        ).status_code
        == 403
    )

    # Student without consent -> 422
    login(client, app_setup["student"])
    assert (
        client.post(
            f"{POSTINGS}/{posting_id}/apply",
            json={"cv_id": cv_id, "consent_accepted": False},
        ).status_code
        == 422
    )

    # Foreign CV -> 404
    other_student = create_user("STUDENT")
    db.execute(
        text(
            "INSERT INTO student_profiles(user_id, student_code, full_name, class_id) VALUES(:uid, 'SV_OTHER', 'SV Khác', :cid)"
        ),
        {"uid": other_student["id"], "cid": app_setup["class_id"]},
    )
    other_file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, visibility, scanned_at)
            VALUES(:uid, 'private/x', :sha, 'other.pdf', 'application/pdf', 100, 'READY', 'PRIVATE', now()) RETURNING id"""
        ),
        {"uid": other_student["id"], "sha": "a" * 64},
    )
    other_cv_id = db.scalar(
        text(
            "INSERT INTO student_cvs(student_id, file_id, version, visibility) VALUES(:uid, :fid, 1, 'PRIVATE') RETURNING id"
        ),
        {"uid": other_student["id"], "fid": other_file_id},
    )
    db.commit()
    assert (
        client.post(
            f"{POSTINGS}/{posting_id}/apply",
            json={"cv_id": str(other_cv_id), "consent_accepted": True},
        ).status_code
        == 404
    )

    # Valid apply
    res = client.post(
        f"{POSTINGS}/{posting_id}/apply",
        json={
            "cv_id": cv_id,
            "cover_letter": "Em mong muốn thực tập vị trí Data Engineer",
            "consent_accepted": True,
        },
    )
    assert res.status_code == 201, res.text
    app = res.json()["data"]
    assert app["status"] == "APPLIED" and app["consent_accepted"] is True

    # Duplicate apply -> 409 ALREADY_APPLIED
    dup = client.post(
        f"{POSTINGS}/{posting_id}/apply",
        json={"cv_id": cv_id, "consent_accepted": True},
    )
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "ALREADY_APPLIED"

    # Student lists own application
    s_apps = client.get(APPS, params={"scope": "student"}).json()
    assert s_apps["meta"]["total"] == 1 and s_apps["data"][0]["id"] == app["id"]

    # Enterprise A sees application and can get download ticket for the submitted CV file
    login(client, app_setup["recruiter_a"])
    e_apps = client.get(APPS, params={"scope": "enterprise"}).json()
    assert e_apps["meta"]["total"] == 1 and e_apps["data"][0]["cv_file_id"] == app_setup["file_id"]
    ticket_a = client.get(f"/api/v1/files/{app_setup['file_id']}/download")
    assert ticket_a.status_code == 200, ticket_a.text

    # Enterprise B cannot see application and cannot download CV file
    login(client, app_setup["recruiter_b"])
    assert client.get(APPS, params={"scope": "enterprise"}).json()["meta"]["total"] == 0
    assert client.get(f"/api/v1/files/{app_setup['file_id']}/download").status_code == 404


def test_apply_rejects_draft_posting_or_active_placement(client, db, app_setup):
    # Draft posting rejected
    login(client, app_setup["recruiter_a"])
    draft = client.post(
        POSTINGS,
        json={
            "title": "Tin nháp",
            "work_mode": "REMOTE",
            "quota": 2,
            "due_at": (datetime.now(timezone.utc) + timedelta(days=10)).isoformat(),
        },
    ).json()["data"]

    login(client, app_setup["student"])
    assert (
        client.post(
            f"{POSTINGS}/{draft['id']}/apply",
            json={"cv_id": app_setup["cv"]["id"], "consent_accepted": True},
        ).status_code
        == 409
    )

    # If student already has ACTIVE placement (simulated via external request), apply rejected
    enrollment_id = db.scalar(
        text("SELECT id FROM course_enrollments WHERE student_id=:uid AND status='ACTIVE' LIMIT 1"),
        {"uid": app_setup["student"]["id"]},
    )
    ev_file = app_setup["file_id"]
    req_id = db.scalar(
        text(
            """INSERT INTO external_company_requests(
                enrollment_id, enterprise_id, evidence_file_id, position_name, start_date, end_date, status
            ) VALUES (:eid, :ent, :fid, 'Dev', '2026-06-01', '2026-08-01', 'APPROVED') RETURNING id"""
        ),
        {"eid": enrollment_id, "ent": app_setup["ent_a"], "fid": ev_file},
    )
    db.execute(
        text(
            """INSERT INTO internship_placements(
                enrollment_id, enterprise_id, source, request_id, start_date, end_date, status,
                faculty_approved_by, faculty_approved_at
            ) VALUES (:eid, :ent, 'EXTERNAL', :rid, '2026-06-01', '2026-08-01', 'ACTIVE', :fac, now())"""
        ),
        {
            "eid": enrollment_id,
            "ent": app_setup["ent_a"],
            "rid": req_id,
            "fac": app_setup["faculty"]["id"],
        },
    )
    db.commit()

    res = client.post(
        f"{POSTINGS}/{app_setup['posting']['id']}/apply",
        json={"cv_id": app_setup["cv"]["id"], "consent_accepted": True},
    )
    assert res.status_code == 409 and res.json()["error"]["code"] == "PLACEMENT_EXISTS"
