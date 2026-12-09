from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from tests.test_academic import approve_student, preview_commit
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import PASSWORD_HASH, login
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


def _create_enrolled_student(client, db, school, code):
    uid = db.scalar(
        text(
            """INSERT INTO users(username, email, status, password_hash, email_verified_at)
            VALUES(:u, :e, 'ACTIVE', :h, now()) RETURNING id"""
        ),
        {"u": code.lower(), "e": f"{code.lower()}@example.org", "h": PASSWORD_HASH},
    )
    db.execute(
        text(
            "INSERT INTO user_roles(user_id, role_id, faculty_id) SELECT :uid, id, :fid FROM roles WHERE code='STUDENT'"
        ),
        {"uid": uid, "fid": school["faculties"][0]["id"]},
    )
    db.execute(text("INSERT INTO user_settings(user_id) VALUES(:uid)"), {"uid": uid})
    db.execute(
        text(
            "INSERT INTO student_profiles(user_id, student_code, full_name, class_id) VALUES(:uid, :code, :name, :cid)"
        ),
        {"uid": uid, "code": code, "name": f"SV {code}", "cid": school["class"]["id"]},
    )
    db.commit()
    login(client, school["trainer"])
    preview_commit(
        client,
        "eligibility/import",
        {
            "offering_id": school["offering"]["id"],
            "rows": [
                {
                    "student_code": code,
                    "status": "APPROVED",
                    "reason": "Đã xác minh hồ sơ học vụ chính thức",
                }
            ],
        },
    )
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": code}]},
    )
    user = {"id": uid, "username": code.lower()}
    login(client, user)
    f = upload(client).json()["data"]
    cv = client.post("/api/v1/student-cvs", json={"file_id": f["id"]}).json()["data"]
    return {"user": user, "cv": cv}


@pytest.fixture
def flow_setup(client, db, school, create_user, file_services):
    trainer = school["trainer"]
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    faculty = create_user("FACULTY", faculty=school["faculties"][0]["id"])
    other_faculty = create_user("FACULTY", faculty=school["faculties"][1]["id"])

    sv1_id = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))
    sv1 = {"id": sv1_id, "username": "official_test_student"}
    login(client, sv1)
    f1 = upload(client).json()["data"]
    cv1 = client.post("/api/v1/student-cvs", json={"file_id": f1["id"]}).json()["data"]

    sv2 = _create_enrolled_student(client, db, school, "SV_FLOW_02")

    # Enterprise A (quota=1)
    ent_a = db.scalar(
        text(
            "INSERT INTO enterprises(tax_code, legal_name, address, status) VALUES('0344444441', 'DN Flow A', 'Hà Nội', 'ACTIVE') RETURNING id"
        )
    )
    db.execute(
        text(
            """INSERT INTO enterprise_partnerships(
                enterprise_id, reference_no, valid_from, valid_to, status, verified_by, verified_at
            ) VALUES (:eid, 'HD-FL-A', '2026-01-01', '2099-12-31', 'ACTIVE', :actor, now())"""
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

    # Enterprise B (for dual-offer confirm test)
    ent_b = db.scalar(
        text(
            "INSERT INTO enterprises(tax_code, legal_name, address, status) VALUES('0344444442', 'DN Flow B', 'Hà Nội', 'ACTIVE') RETURNING id"
        )
    )
    db.execute(
        text(
            """INSERT INTO enterprise_partnerships(
                enterprise_id, reference_no, valid_from, valid_to, status, verified_by, verified_at
            ) VALUES (:eid, 'HD-FL-B', '2026-01-01', '2099-12-31', 'ACTIVE', :actor, now())"""
        ),
        {"eid": ent_b, "actor": trainer["id"]},
    )
    recruiter_b = create_user("ENTERPRISE")
    db.execute(
        text(
            "INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active) VALUES(:eid, :uid, 'RECRUITER', true)"
        ),
        {"eid": ent_b, "uid": recruiter_b["id"]},
    )
    db.commit()

    def make_posting(recruiter, title, quota):
        login(client, recruiter)
        p = client.post(
            POSTINGS,
            json={
                "title": title,
                "work_mode": "HYBRID",
                "quota": quota,
                "due_at": (datetime.now(timezone.utc) + timedelta(days=20)).isoformat(),
            },
        ).json()["data"]
        client.post(f"{POSTINGS}/{p['id']}/submit")
        login(client, faculty)
        return client.patch(f"{POSTINGS}/{p['id']}/moderate", json={"decision": "APPROVE"}).json()[
            "data"
        ]

    posting_a = make_posting(recruiter_a, "Vị trí Quota 1", 1)
    posting_b = make_posting(recruiter_b, "Vị trí B", 2)

    return {
        "sv1": sv1,
        "cv1": cv1,
        "sv2": sv2["user"],
        "cv2": sv2["cv"],
        "recruiter_a": recruiter_a,
        "recruiter_b": recruiter_b,
        "faculty": faculty,
        "other_faculty": other_faculty,
        "posting_a": posting_a,
        "posting_b": posting_b,
    }


def test_quota_reserve_decline_and_faculty_confirm_creates_partner_placement(
    client, db, flow_setup
):
    pa = flow_setup["posting_a"]["id"]
    pb = flow_setup["posting_b"]["id"]

    # Both students apply to A; SV2 also applies to B
    login(client, flow_setup["sv1"])
    app1 = client.post(
        f"{POSTINGS}/{pa}/apply",
        json={"cv_id": flow_setup["cv1"]["id"], "consent_accepted": True},
    ).json()["data"]

    login(client, flow_setup["sv2"])
    app2_a = client.post(
        f"{POSTINGS}/{pa}/apply",
        json={"cv_id": flow_setup["cv2"]["id"], "consent_accepted": True},
    ).json()["data"]
    app2_b = client.post(
        f"{POSTINGS}/{pb}/apply",
        json={"cv_id": flow_setup["cv2"]["id"], "consent_accepted": True},
    ).json()["data"]

    # Enterprise B cannot decide Enterprise A's application
    login(client, flow_setup["recruiter_b"])
    assert (
        client.patch(f"{APPS}/{app1['id']}/decision", json={"status": "RESERVED"}).status_code
        == 403
    )

    # Enterprise A reserves SV1 -> quota 1/1 used
    login(client, flow_setup["recruiter_a"])
    res1 = client.patch(
        f"{APPS}/{app1['id']}/decision",
        json={"status": "RESERVED", "expected_row_version": 1},
    )
    assert res1.status_code == 200, res1.text
    assert res1.json()["data"]["status"] == "RESERVED" and res1.json()["data"]["reserved_until"]

    # Stale row_version blocked
    assert (
        client.patch(
            f"{APPS}/{app2_a['id']}/decision",
            json={"status": "IN_REVIEW", "expected_row_version": 99},
        ).status_code
        == 409
    )

    # Enterprise A tries to reserve SV2 while quota is full -> 409 POSTING_QUOTA_FULL
    full = client.patch(f"{APPS}/{app2_a['id']}/decision", json={"status": "RESERVED"})
    assert full.status_code == 409 and full.json()["error"]["code"] == "POSTING_QUOTA_FULL"

    # SV1 declines -> releases quota
    login(client, flow_setup["sv1"])
    dec1 = client.post(f"{APPS}/{app1['id']}/confirm", json={"decision": "DECLINE"})
    assert dec1.status_code == 200 and dec1.json()["data"]["status"] == "STUDENT_DECLINED"

    # Now Enterprise A can reserve SV2, and Enterprise B also reserves SV2
    login(client, flow_setup["recruiter_a"])
    res2_a = client.patch(f"{APPS}/{app2_a['id']}/decision", json={"status": "RESERVED"})
    assert res2_a.status_code == 200

    login(client, flow_setup["recruiter_b"])
    res2_b = client.patch(f"{APPS}/{app2_b['id']}/decision", json={"status": "RESERVED"})
    assert res2_b.status_code == 200

    # SV2 confirms A -> B automatically becomes EXPIRED
    login(client, flow_setup["sv2"])
    conf = client.post(f"{APPS}/{app2_a['id']}/confirm", json={"decision": "CONFIRM"})
    assert conf.status_code == 200 and conf.json()["data"]["status"] == "STUDENT_CONFIRMED"
    assert (
        db.scalar(
            text("SELECT status FROM internship_applications WHERE id=:id"),
            {"id": app2_b["id"]},
        )
        == "EXPIRED"
    )

    # Out-of-scope faculty gets 404
    login(client, flow_setup["other_faculty"])
    assert client.post(f"{APPS}/{app2_a['id']}/faculty-confirm").status_code == 404

    # Khoa thấy đơn chờ xác nhận (scope=faculty); khoa khác và vai trò khác bị chặn/cô lập
    assert (
        client.get(APPS, params={"scope": "faculty", "status": "STUDENT_CONFIRMED"}).json()[
            "data"
        ]
        == []
    )
    login(client, flow_setup["sv2"])
    assert client.get(APPS, params={"scope": "faculty"}).status_code == 403
    login(client, flow_setup["faculty"])
    pending = client.get(APPS, params={"scope": "faculty", "status": "STUDENT_CONFIRMED"})
    assert pending.status_code == 200, pending.text
    pending_ids = [r["id"] for r in pending.json()["data"]]
    assert pending_ids == [app2_a["id"]]
    assert pending.json()["data"][0]["offering_name"]
    # In-scope faculty confirms -> CONFIRMED_BY_FACULTY + PARTNER ACTIVE placement + notification
    login(client, flow_setup["faculty"])
    fac = client.post(
        f"{APPS}/{app2_a['id']}/faculty-confirm",
        json={"reason": "Khoa xác nhận sinh viên thực tập tại đối tác"},
    )
    assert fac.status_code == 200, fac.text
    fac_data = fac.json()["data"]
    assert fac_data["status"] == "CONFIRMED_BY_FACULTY" and fac_data["placement_id"]
    assert (
        client.get(APPS, params={"scope": "faculty", "status": "STUDENT_CONFIRMED"}).json()[
            "data"
        ]
        == []
    )

    placement = (
        db.execute(
            text("SELECT source, status, application_id FROM internship_placements WHERE id=:id"),
            {"id": fac_data["placement_id"]},
        )
        .mappings()
        .one()
    )
    assert placement["source"] == "PARTNER" and placement["status"] == "ACTIVE"
    assert str(placement["application_id"]) == app2_a["id"]
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE type='PLACEMENT_CONFIRMED' AND payload_json->>'placement_id'=:pid"
            ),
            {"pid": fac_data["placement_id"]},
        )
        == 1
    )


def test_expired_reservation_cannot_be_confirmed(client, db, flow_setup):
    pa = flow_setup["posting_a"]["id"]
    login(client, flow_setup["sv1"])
    app1 = client.post(
        f"{POSTINGS}/{pa}/apply",
        json={"cv_id": flow_setup["cv1"]["id"], "consent_accepted": True},
    ).json()["data"]

    login(client, flow_setup["recruiter_a"])
    client.patch(f"{APPS}/{app1['id']}/decision", json={"status": "RESERVED"})

    # Simulate 72h expiry
    db.execute(
        text(
            "UPDATE internship_applications SET reserved_until = now() - interval '1 hour' WHERE id=:id"
        ),
        {"id": app1["id"]},
    )
    db.commit()

    login(client, flow_setup["sv1"])
    res = client.post(f"{APPS}/{app1['id']}/confirm", json={"decision": "CONFIRM"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "RESERVATION_EXPIRED"
    assert (
        db.scalar(
            text("SELECT status FROM internship_applications WHERE id=:id"),
            {"id": app1["id"]},
        )
        == "EXPIRED"
    )
