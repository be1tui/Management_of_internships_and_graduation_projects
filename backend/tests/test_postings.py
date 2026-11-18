from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from tests.test_auth import login

BASE = "/api/v1/internship-postings"


def posting_body(**extra):
    data = {
        "title": "Thực tập sinh Backend Python",
        "position_name": "Backend Intern",
        "description": "Tham gia phát triển API FastAPI và PostgreSQL",
        "requirements": "Biết Python, SQL cơ bản",
        "location": "Hà Nội",
        "work_mode": "HYBRID",
        "quota": 5,
        "due_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        "start_date": "2026-06-01",
        "end_date": "2026-08-31",
    }
    data.update(extra)
    return data


@pytest.fixture
def partner_setup(db, create_user):
    trainer = create_user("TRAINING")
    faculty = create_user("FACULTY")
    student = create_user("STUDENT")

    ent_a_id = db.scalar(
        text(
            """INSERT INTO enterprises(tax_code, legal_name, address, status)
            VALUES('0311111111', 'Công ty A', '1 Đường A, Hà Nội', 'ACTIVE')
            RETURNING id"""
        )
    )
    part_a_id = db.scalar(
        text(
            """INSERT INTO enterprise_partnerships(
                enterprise_id, reference_no, valid_from, valid_to, status, verified_by, verified_at
            ) VALUES (:eid, 'HD-A-001', '2026-01-01', '2099-12-31', 'ACTIVE', :actor, now())
            RETURNING id"""
        ),
        {"eid": ent_a_id, "actor": trainer["id"]},
    )

    ent_b_id = db.scalar(
        text(
            """INSERT INTO enterprises(tax_code, legal_name, address, status)
            VALUES('0322222222', 'Công ty B', '2 Đường B, Hà Nội', 'ACTIVE')
            RETURNING id"""
        )
    )
    part_b_pending = db.scalar(
        text(
            """INSERT INTO enterprise_partnerships(
                enterprise_id, reference_no, valid_from, valid_to, status
            ) VALUES (:eid, 'HD-B-001', '2026-01-01', '2099-12-31', 'PENDING')
            RETURNING id"""
        ),
        {"eid": ent_b_id},
    )

    recruiter_a = create_user("ENTERPRISE")
    db.execute(
        text(
            """INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active)
            VALUES(:eid, :uid, 'RECRUITER', true)"""
        ),
        {"eid": ent_a_id, "uid": recruiter_a["id"]},
    )

    viewer_a = create_user("ENTERPRISE")
    db.execute(
        text(
            """INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active)
            VALUES(:eid, :uid, 'VIEWER', true)"""
        ),
        {"eid": ent_a_id, "uid": viewer_a["id"]},
    )

    inactive_a = create_user("ENTERPRISE")
    db.execute(
        text(
            """INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active)
            VALUES(:eid, :uid, 'RECRUITER', false)"""
        ),
        {"eid": ent_a_id, "uid": inactive_a["id"]},
    )

    recruiter_b = create_user("ENTERPRISE")
    db.execute(
        text(
            """INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active)
            VALUES(:eid, :uid, 'RECRUITER', true)"""
        ),
        {"eid": ent_b_id, "uid": recruiter_b["id"]},
    )
    db.commit()

    return {
        "trainer": trainer,
        "faculty": faculty,
        "student": student,
        "ent_a_id": ent_a_id,
        "part_a_id": part_a_id,
        "ent_b_id": ent_b_id,
        "part_b_pending": part_b_pending,
        "recruiter_a": recruiter_a,
        "viewer_a": viewer_a,
        "inactive_a": inactive_a,
        "recruiter_b": recruiter_b,
    }


def test_posting_rbac_and_enterprise_scope(client, partner_setup, create_user):
    # Non-enterprise roles cannot create postings
    for role in ("STUDENT", "FACULTY", "TRAINING", "ADMIN"):
        login(client, create_user(role))
        assert client.post(BASE, json=posting_body()).status_code == 403

    # Inactive member or VIEWER cannot create posting
    login(client, partner_setup["inactive_a"])
    assert client.post(BASE, json=posting_body()).status_code == 403
    assert client.get(BASE, params={"scope": "enterprise"}).status_code == 403

    login(client, partner_setup["viewer_a"])
    assert client.post(BASE, json=posting_body()).status_code == 403
    assert client.get(BASE, params={"scope": "enterprise"}).status_code == 200

    # Enterprise B with only PENDING partnership cannot create posting
    login(client, partner_setup["recruiter_b"])
    res_b = client.post(BASE, json=posting_body())
    assert res_b.status_code == 403 and res_b.json()["error"]["code"] == "PARTNERSHIP_NOT_ACTIVE"

    # Enterprise A creates posting
    login(client, partner_setup["recruiter_a"])
    created = client.post(BASE, json=posting_body())
    assert created.status_code == 201, created.text
    posting_id = created.json()["data"]["id"]

    # Enterprise B cannot submit Enterprise A's posting
    login(client, partner_setup["recruiter_b"])
    assert client.post(f"{BASE}/{posting_id}/submit").status_code == 403
    assert client.get(BASE, params={"scope": "enterprise"}).json()["meta"]["total"] == 0

    # Student cannot list enterprise/faculty scope
    login(client, partner_setup["student"])
    assert client.get(BASE, params={"scope": "enterprise"}).status_code == 403
    assert client.get(BASE, params={"scope": "faculty"}).status_code == 403


def test_posting_lifecycle_submit_moderate_and_filters(client, db, partner_setup):
    login(client, partner_setup["recruiter_a"])
    # Past due_at rejected
    past = client.post(
        BASE,
        json=posting_body(due_at=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat()),
    )
    assert past.status_code == 422

    # Create DRAFT
    created = client.post(BASE, json=posting_body()).json()["data"]
    assert created["status"] == "DRAFT" and created["remaining_quota"] == 5

    # Cannot moderate DRAFT directly
    login(client, partner_setup["faculty"])
    assert (
        client.patch(f"{BASE}/{created['id']}/moderate", json={"decision": "APPROVE"}).status_code
        == 409
    )

    # Not visible to student yet
    login(client, partner_setup["student"])
    assert client.get(BASE, params={"scope": "student"}).json()["meta"]["total"] == 0

    # Enterprise submits DRAFT -> PENDING_REVIEW
    login(client, partner_setup["recruiter_a"])
    submitted = client.post(
        f"{BASE}/{created['id']}/submit", json={"expected_revision": created["revision"]}
    )
    assert submitted.status_code == 200, submitted.text
    sub_data = submitted.json()["data"]
    assert sub_data["status"] == "PENDING_REVIEW"

    # Faculty rejects without reason -> 422; with reason -> REJECTED
    login(client, partner_setup["faculty"])
    assert (
        client.patch(
            f"{BASE}/{created['id']}/moderate", json={"decision": "REJECT", "reason": "ngắn"}
        ).status_code
        == 422
    )
    rejected = client.patch(
        f"{BASE}/{created['id']}/moderate",
        json={
            "decision": "REJECT",
            "reason": "Mô tả công việc chưa rõ yêu cầu kỹ thuật",
            "expected_revision": sub_data["revision"],
        },
    )
    assert rejected.status_code == 200, rejected.text
    rej_data = rejected.json()["data"]
    assert rej_data["status"] == "REJECTED"

    # Enterprise resubmits REJECTED -> PENDING_REVIEW
    login(client, partner_setup["recruiter_a"])
    resub = client.post(f"{BASE}/{created['id']}/submit")
    assert resub.status_code == 200
    resub_data = resub.json()["data"]

    # Stale revision blocked on moderate
    login(client, partner_setup["faculty"])
    stale = client.patch(
        f"{BASE}/{created['id']}/moderate",
        json={"decision": "APPROVE", "expected_revision": "0" * 64},
    )
    assert stale.status_code == 409

    # Approve -> PUBLISHED
    approved = client.patch(
        f"{BASE}/{created['id']}/moderate",
        json={"decision": "APPROVE", "expected_revision": resub_data["revision"]},
    )
    assert approved.status_code == 200, approved.text
    pub_data = approved.json()["data"]
    assert (
        pub_data["status"] == "PUBLISHED" and pub_data["published_at"] and pub_data["moderated_by"]
    )

    # Student sees PUBLISHED posting and filters work
    login(client, partner_setup["student"])
    s_list = client.get(
        BASE, params={"scope": "student", "work_mode": "HYBRID", "search": "Backend"}
    )
    assert s_list.status_code == 200
    assert s_list.json()["meta"]["total"] == 1
    assert s_list.json()["data"][0]["remaining_quota"] == 5
    assert (
        client.get(BASE, params={"scope": "student", "work_mode": "REMOTE"}).json()["meta"]["total"]
        == 0
    )
    assert client.get(BASE, params={"scope": "student", "search": "%"}).json()["meta"]["total"] == 0

    # Audit logs and approval events recorded
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM audit_logs WHERE entity='internship_postings' AND entity_id=:id"
            ),
            {"id": created["id"]},
        )
        >= 4
    )
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM approval_events WHERE entity_type='internship_postings' AND entity_id=:id"
            ),
            {"id": created["id"]},
        )
        == 2
    )


def test_moderate_blocked_if_partnership_expired_or_suspended(client, db, partner_setup):
    login(client, partner_setup["recruiter_a"])
    created = client.post(BASE, json=posting_body()).json()["data"]
    client.post(f"{BASE}/{created['id']}/submit")

    # Suspend partnership before faculty approves
    db.execute(
        text("UPDATE enterprise_partnerships SET status='SUSPENDED' WHERE id=:pid"),
        {"pid": partner_setup["part_a_id"]},
    )
    db.commit()

    login(client, partner_setup["faculty"])
    res = client.patch(f"{BASE}/{created['id']}/moderate", json={"decision": "APPROVE"})
    assert res.status_code == 409
    assert (
        db.scalar(
            text("SELECT status FROM internship_postings WHERE id=:id"), {"id": created["id"]}
        )
        == "PENDING_REVIEW"
    )


def test_posting_persists_skills_and_allowance_across_scopes(client, db, partner_setup):
    login(client, partner_setup["recruiter_a"])
    res = client.post(
        BASE,
        json=posting_body(
            skills=[" Python ", "FastAPI", "PostgreSQL", ""],
            allowance="4.000.000 VNĐ/tháng",
        ),
    )
    assert res.status_code == 201, res.text
    created = res.json()["data"]
    assert created["skills"] == ["Python", "FastAPI", "PostgreSQL"]
    assert created["allowance"] == "4.000.000 VNĐ/tháng"

    assert client.post(f"{BASE}/{created['id']}/submit").status_code == 200

    # Faculty sees skills & allowance before moderating
    login(client, partner_setup["faculty"])
    fac_list = client.get(BASE, params={"scope": "faculty"}).json()["data"]
    fac_item = next(item for item in fac_list if item["id"] == created["id"])
    assert fac_item["skills"] == ["Python", "FastAPI", "PostgreSQL"]
    assert fac_item["allowance"] == "4.000.000 VNĐ/tháng"

    assert (
        client.patch(f"{BASE}/{created['id']}/moderate", json={"decision": "APPROVE"}).status_code
        == 200
    )

    # Student sees persisted skills & allowance after PUBLISHED
    login(client, partner_setup["student"])
    stu_list = client.get(BASE, params={"scope": "student"}).json()["data"]
    stu_item = next(item for item in stu_list if item["id"] == created["id"])
    assert stu_item["skills"] == ["Python", "FastAPI", "PostgreSQL"]
    assert stu_item["allowance"] == "4.000.000 VNĐ/tháng"
