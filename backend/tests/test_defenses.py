from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from tests.test_academic import post
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import file_services as file_services_fixture  # noqa: F401
from tests.test_files import pdf, upload
from tests.test_thesis_proposals import BASE as THESIS_BASE
from tests.test_thesis_proposals import thesis_setup as thesis_setup_fixture  # noqa: F401
from tests.test_thesis_weekly import assigned_setup as assigned_setup_fixture  # noqa: F401

BASE = "/api/v1/defense"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def thesis_setup(request):
    return request.getfixturevalue("thesis_setup_fixture")


@pytest.fixture
def assigned_setup(request):
    return request.getfixturevalue("assigned_setup_fixture")


def test_defense_panel_schedule_conflict_scores_minutes_and_close(
    client, db, assigned_setup, create_user
):
    aid = assigned_setup["assignment_id"]
    faculty = assigned_setup["faculty"]
    adv1 = assigned_setup["advisor1"]
    student = assigned_setup["student"]
    fac_id = assigned_setup["school"]["faculties"][0]["id"]

    # Create 3 PANEL members and 1 outsider PANEL member
    chair = create_user("PANEL", faculty=fac_id)
    secretary = create_user("PANEL", faculty=fac_id)
    member3 = create_user("PANEL", faculty=fac_id)
    outsider = create_user("PANEL", faculty=fac_id)
    login(client, assigned_setup["school"]["trainer"])
    for idx, u in enumerate((chair, secretary, member3, outsider), start=1):
        post(
            client,
            "staff",
            {
                "user_id": str(u["id"]),
                "staff_code": f"HD0{idx}",
                "full_name": f"Thành viên HĐ {idx}",
                "faculty_id": fac_id,
                "reason": "Phân công hội đồng bảo vệ chính thức",
            },
        )

    # Create 3-member panel (meets default Gate 2 required_panel_members=3)
    login(client, faculty)
    now_dt = datetime.now(timezone.utc) + timedelta(days=3)
    panel_res = client.post(
        f"{BASE}/panels",
        json={
            "name": "Hội đồng KTPM 01",
            "location": "Nhà C1",
            "session_at": now_dt.isoformat(),
            "member_ids": [
                {"staff_id": str(chair["id"]), "role": "CHAIR"},
                {"staff_id": str(secretary["id"]), "role": "SECRETARY"},
                {"staff_id": str(member3["id"]), "role": "MEMBER"},
            ],
        },
    )
    assert panel_res.status_code == 201, panel_res.text
    panel_id = panel_res.json()["data"]["id"]

    # Schedule before READY -> 409 NOT_DEFENSE_READY
    start_at = now_dt
    end_at = now_dt + timedelta(hours=1)
    not_ready = client.post(
        f"{BASE}/schedules",
        json={
            "panel_id": panel_id,
            "assignment_id": aid,
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
            "room": "C1-201",
        },
    )
    assert not_ready.status_code == 409 and not_ready.json()["error"]["code"] == "NOT_DEFENSE_READY"

    # Advisor marks assignment READY after seeding Gate 1 prerequisites
    eid = assigned_setup["enrollment_id"]
    oid = assigned_setup["offering_id"]
    fid = assigned_setup["ev_file"]["id"]
    db.execute(text("UPDATE course_offerings SET reviewer_required = false WHERE id = :oid"), {"oid": oid})
    ent_id = db.scalar(
        text("INSERT INTO enterprises(legal_name, tax_code, address, status) VALUES('DEF Corp', '0109922334', 'HN', 'ACTIVE') RETURNING id")
    )
    req_id = db.scalar(
        text("INSERT INTO external_company_requests(enrollment_id, enterprise_id, evidence_file_id, status) VALUES(:eid, :cid, :fid, 'APPROVED') RETURNING id"),
        {"eid": eid, "cid": ent_id, "fid": fid},
    )
    pid = db.scalar(
        text(
            """INSERT INTO internship_placements(
                enrollment_id, enterprise_id, source, request_id, start_date, end_date, status, faculty_approved_by, faculty_approved_at
            ) VALUES(:eid, :cid, 'EXTERNAL', :rid, CURRENT_DATE, CURRENT_DATE + 30, 'ACTIVE', :uid, now()) RETURNING id"""
        ),
        {"eid": eid, "cid": ent_id, "rid": req_id, "uid": faculty["id"]},
    )
    ceid = db.scalar(
        text("INSERT INTO company_evaluations(placement_id, score, signed_file_id, status, verified_by, verified_at) VALUES(:pid, 8.5, :fid, 'VERIFIED', :uid, now()) RETURNING id"),
        {"pid": pid, "fid": fid, "uid": faculty["id"]},
    )
    db.execute(
        text("INSERT INTO internship_grades(placement_id, company_evaluation_id, score, approver_id, status, approved_at) VALUES(:pid, :ceid, 8.5, :uid, 'APPROVED', now())"),
        {"pid": pid, "ceid": ceid, "uid": faculty["id"]},
    )
    db.execute(
        text("INSERT INTO thesis_submissions(assignment_id, status, verified_by, verified_at) VALUES(:aid, 'VERIFIED', :uid, now())"),
        {"aid": aid, "uid": faculty["id"]},
    )
    db.execute(
        text("INSERT INTO advisor_evaluations(assignment_id, evaluator_id, score, rubric_json, defense_recommendation, status, submitted_at) VALUES(:aid, :uid, 9.0, '{}'::jsonb, 'READY', 'SUBMITTED', now())"),
        {"aid": aid, "uid": adv1["id"]},
    )
    db.commit()

    login(client, adv1)
    assert (
        client.patch(
            f"{THESIS_BASE}/assignments/{aid}/defense-eligibility",
            json={"defense_eligibility": "READY", "reason": "Đủ điều kiện bảo vệ"},
        ).status_code
        == 200
    )

    # Faculty schedules defense
    login(client, faculty)
    sched_res = client.post(
        f"{BASE}/schedules",
        json={
            "panel_id": panel_id,
            "assignment_id": aid,
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
            "room": "C1-201",
        },
    )
    assert sched_res.status_code == 201, sched_res.text
    sched_id = sched_res.json()["data"]["id"]

    # Overlapping room schedule blocked by GiST -> 409 SCHEDULE_CONFLICT
    conflict = client.post(
        f"{BASE}/schedules",
        json={
            "panel_id": panel_id,
            "assignment_id": aid,
            "start_at": (start_at + timedelta(minutes=15)).isoformat(),
            "end_at": (end_at + timedelta(minutes=15)).isoformat(),
            "room": "C1-201",
        },
    )
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "SCHEDULE_CONFLICT"

    # Outsider cannot score
    login(client, outsider)
    assert (
        client.post(
            f"{BASE}/schedules/{sched_id}/scores",
            json={
                "rubric_items": [{"criterion": "Trình bày", "max_score": 10, "score": 8.0}],
                "notes": "Ngoài hội đồng",
            },
        ).status_code
        == 403
    )

    # Chair scores
    login(client, chair)
    assert client.get(f"{BASE}/schedules", params={"scope": "council"}).json()["meta"]["total"] == 1
    assert db.scalar(text("SELECT count(*) FROM notifications WHERE type='DEFENSE_SCHEDULED'")) >= 2
    sc_res = client.post(
        f"{BASE}/schedules/{sched_id}/scores",
        json={
            "rubric_items": [
                {"criterion": "Nội dung", "max_score": 5, "score": 4.5},
                {"criterion": "Trình bày", "max_score": 5, "score": 4.5},
            ],
            "notes": "Trình bày tự tin, trả lời tốt",
            "confirm": True,
        },
    )
    assert sc_res.status_code == 201 and float(sc_res.json()["data"]["final_score"]) == 9.0

    # Cannot close without minutes
    login(client, faculty)
    assert client.patch(f"{BASE}/schedules/{sched_id}/close").status_code == 409

    # Secretary uploads signed minutes file and saves minutes
    login(client, secretary)
    min_file = upload(client, content=pdf(), name="BienBan.pdf", category="REPORT").json()["data"]
    min_res = client.post(
        f"{BASE}/schedules/{sched_id}/minutes",
        json={
            "conclusion": "PASS",
            "notes": "Hội đồng nhất trí thông qua đề tài với điểm 9.0",
            "signed_file_id": min_file["id"],
        },
    )
    assert min_res.status_code == 201, min_res.text

    # Student and Chair can download signed minutes file; outsider cannot
    login(client, student)
    assert client.get(f"{BASE}/schedules", params={"scope": "student"}).json()["meta"]["total"] == 1
    assert client.get(f"/api/v1/files/{min_file['id']}/download").status_code == 200
    login(client, outsider)
    assert client.get(f"/api/v1/files/{min_file['id']}/download").status_code == 404

    # Cannot close session yet if only 1/3 members confirmed (Gate 2)
    login(client, chair)
    assert client.patch(f"{BASE}/schedules/{sched_id}/close").status_code == 409

    # Secretary and Member 3 confirm scores (total 3/3 confirmed)
    for scorer in (secretary, member3):
        login(client, scorer)
        sc2 = client.post(
            f"{BASE}/schedules/{sched_id}/scores",
            json={
                "rubric_items": [{"criterion": "Tổng hợp", "max_score": 10, "score": 9.0}],
                "notes": "Thống nhất đạt",
                "confirm": True,
            },
        )
        assert sc2.status_code == 201

    # Close session
    login(client, chair)
    closed = client.patch(f"{BASE}/schedules/{sched_id}/close")
    assert closed.status_code == 200 and closed.json()["data"]["status"] == "COMPLETED"
    assert db.scalar(
        text("SELECT confirmed_at IS NOT NULL FROM defense_minutes WHERE schedule_id=:sid"),
        {"sid": sched_id},
    )
