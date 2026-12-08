import pytest
from sqlalchemy import text

from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import file_services as file_services_fixture  # noqa: F401
from tests.test_files import pdf, upload
from tests.test_thesis_proposals import BASE, proposal_body
from tests.test_thesis_proposals import thesis_setup as thesis_setup_fixture  # noqa: F401

WEEKLY = "/api/v1/weekly-reports"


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
def assigned_setup(client, thesis_setup):
    login(client, thesis_setup["faculty"])
    enrollments = client.get(f"{BASE}/faculty/enrollments").json()["data"]
    assert len(enrollments) >= 1
    assign_res = client.patch(
        f"{BASE}/faculty/enrollments/{enrollments[0]['enrollment_id']}/staff",
        json={"advisor_id": str(thesis_setup["advisor1"]["id"])},
    )
    assert assign_res.status_code == 200, assign_res.text

    login(client, thesis_setup["student"])
    p = client.post(
        f"{BASE}/proposals",
        json=proposal_body(thesis_setup["advisor1"]["id"], thesis_setup["docx_file"]["id"]),
    ).json()["data"]

    login(client, thesis_setup["advisor1"])
    client.patch(
        f"{BASE}/proposals/{p['id']}/advisor-review",
        json={"decision": "ADVISOR_APPROVED"},
    )
    login(client, thesis_setup["faculty"])
    res = client.patch(
        f"{BASE}/proposals/{p['id']}/faculty-approve",
        json={"decision": "FACULTY_APPROVED"},
    ).json()["data"]

    login(client, thesis_setup["student"])
    ev_file = upload(client, content=pdf(), name="week1.pdf", category="WEEKLY_EVIDENCE").json()[
        "data"
    ]
    return {**thesis_setup, "assignment_id": res["assignment_id"], "ev_file": ev_file}


def test_assignment_reassign_weekly_versions_review_and_eligibility(client, db, assigned_setup):
    aid = assigned_setup["assignment_id"]
    adv1 = assigned_setup["advisor1"]
    adv2 = assigned_setup["advisor2"]
    student = assigned_setup["student"]

    # Student sees assignment
    login(client, student)
    s_list = client.get(f"{BASE}/assignments", params={"scope": "student"}).json()
    assert s_list["meta"]["total"] == 1 and s_list["data"][0]["id"] == aid

    # Reassign advisor1 -> advisor2 (only FACULTY)
    assert (
        client.patch(
            f"{BASE}/assignments/{aid}/advisor",
            json={"advisor_id": str(adv2["id"])},
        ).status_code
        == 403
    )
    login(client, assigned_setup["faculty"])
    reassigned = client.patch(
        f"{BASE}/assignments/{aid}/advisor",
        json={"advisor_id": str(adv2["id"]), "reason": "Điều chuyển tải hướng dẫn"},
    )
    assert reassigned.status_code == 200 and reassigned.json()["data"]["advisor_id"] == str(
        adv2["id"]
    )

    # Student submits week 1 v1 with FILE + GITHUB evidences
    login(client, student)
    v1_res = client.post(
        f"{BASE}/assignments/{aid}/weekly-reports/1/versions",
        json={
            "completed_tasks": "Hoàn thành thiết kế CSDL và API xác thực",
            "issues": "Chưa có vướng mắc",
            "next_plan": "Triển khai API báo cáo tuần",
            "progress_percent": 30,
            "evidences": [
                {"type": "FILE", "file_id": assigned_setup["ev_file"]["id"]},
                {
                    "type": "GITHUB",
                    "github_url": "https://github.com/example/datn",
                    "branch": "main",
                    "commit_sha": "abc1234",
                },
            ],
            "submit_now": True,
        },
    )
    assert v1_res.status_code == 201, v1_res.text
    w1 = v1_res.json()["data"]
    assert w1["status"] == "SUBMITTED" and w1["revision_no"] == 1 and len(w1["evidences"]) == 2

    # Old advisor1 cannot view/review or download evidence
    login(client, adv1)
    assert (
        client.post(
            f"/api/v1/weekly-report-versions/{w1['current_version_id']}/review",
            json={"decision": "APPROVED", "comment": "Không hợp lệ"},
        ).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/files/{assigned_setup['ev_file']['id']}/download").status_code == 404
    )

    # New advisor2 can list, download evidence, and request revision
    login(client, adv2)
    assert client.get(WEEKLY, params={"scope": "advisor"}).json()["meta"]["total"] == 1
    assert (
        client.get(f"/api/v1/files/{assigned_setup['ev_file']['id']}/download").status_code == 200
    )
    rev1 = client.post(
        f"/api/v1/weekly-report-versions/{w1['current_version_id']}/review",
        json={"decision": "NEEDS_REVISION", "comment": "Cần bổ sung test case chi tiết"},
    )
    assert rev1.status_code == 200 and rev1.json()["data"]["status"] == "NEEDS_REVISION"

    # Student submits v2
    login(client, student)
    v2_res = client.post(
        f"{BASE}/assignments/{aid}/weekly-reports/1/versions",
        json={
            "completed_tasks": "Đã bổ sung đầy đủ test case và tài liệu API",
            "issues": "",
            "next_plan": "Chuẩn bị nộp bản cuối kỳ",
            "progress_percent": 45,
            "evidences": [{"type": "FILE", "file_id": assigned_setup["ev_file"]["id"]}],
            "submit_now": True,
        },
    )
    assert v2_res.status_code == 201
    w1_v2 = v2_res.json()["data"]
    assert w1_v2["revision_no"] == 2 and w1_v2["status"] == "SUBMITTED"

    # Advisor2 approves -> REVIEWED; duplicate review -> 409
    login(client, adv2)
    ok_rev = client.post(
        f"/api/v1/weekly-report-versions/{w1_v2['current_version_id']}/review",
        json={"decision": "APPROVED", "comment": "Đạt yêu cầu tuần 1"},
    )
    assert ok_rev.status_code == 200 and ok_rev.json()["data"]["status"] == "REVIEWED"

    # Locked once REVIEWED: student cannot submit v3
    login(client, student)
    locked = client.post(
        f"{BASE}/assignments/{aid}/weekly-reports/1/versions",
        json={
            "completed_tasks": "Thử nộp lại sau khi đã duyệt",
            "next_plan": "Không hợp lệ",
            "progress_percent": 50,
        },
    )
    assert locked.status_code == 409 and locked.json()["error"]["code"] == "WEEK_LOCKED"

    # Calendar returns week 1 with review
    cal = client.get(f"{BASE}/assignments/{aid}/weekly-calendar").json()["data"]
    assert len(cal) == 1 and len(cal[0]["reviews"]) == 1

    # Defense eligibility: student forbidden; advisor2 blocked until Gate 1 prerequisites pass; then READY succeeds
    assert (
        client.patch(
            f"{BASE}/assignments/{aid}/defense-eligibility",
            json={"defense_eligibility": "READY", "reason": "Tự đặt không hợp lệ"},
        ).status_code
        == 403
    )
    login(client, adv2)
    blocked = client.patch(
        f"{BASE}/assignments/{aid}/defense-eligibility",
        json={"defense_eligibility": "READY", "reason": "Chưa đủ điều kiện Gate 1"},
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "DEFENSE_PREREQUISITES_NOT_MET"

    # Seed Gate 1 prerequisites (APPROVED TT grade, VERIFIED submission, advisor evaluation READY)
    ent_id = db.scalar(
        text("INSERT INTO enterprises(legal_name, tax_code, address, status) VALUES('TW Corp', '0109911223', 'HN', 'ACTIVE') RETURNING id")
    )
    eid = assigned_setup["enrollment_id"]
    fid = assigned_setup["ev_file"]["id"]
    oid = assigned_setup["offering_id"]
    db.execute(text("UPDATE course_offerings SET reviewer_required = false WHERE id = :oid"), {"oid": oid})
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
        {"eid": eid, "cid": ent_id, "rid": req_id, "uid": assigned_setup["faculty"]["id"]},
    )
    ceid = db.scalar(
        text("INSERT INTO company_evaluations(placement_id, score, signed_file_id, status, verified_by, verified_at) VALUES(:pid, 8.5, :fid, 'VERIFIED', :uid, now()) RETURNING id"),
        {"pid": pid, "fid": fid, "uid": assigned_setup["faculty"]["id"]},
    )
    db.execute(
        text("INSERT INTO internship_grades(placement_id, company_evaluation_id, score, approver_id, status, approved_at) VALUES(:pid, :ceid, 8.5, :uid, 'APPROVED', now())"),
        {"pid": pid, "ceid": ceid, "uid": assigned_setup["faculty"]["id"]},
    )
    db.execute(
        text("INSERT INTO thesis_submissions(assignment_id, status, verified_by, verified_at) VALUES(:aid, 'VERIFIED', :uid, now())"),
        {"aid": aid, "uid": assigned_setup["faculty"]["id"]},
    )
    db.execute(
        text("INSERT INTO advisor_evaluations(assignment_id, evaluator_id, score, rubric_json, defense_recommendation, status, submitted_at) VALUES(:aid, :uid, 8.5, '{}'::jsonb, 'READY', 'SUBMITTED', now())"),
        {"aid": aid, "uid": adv2["id"]},
    )
    db.commit()

    elig = client.patch(
        f"{BASE}/assignments/{aid}/defense-eligibility",
        json={"defense_eligibility": "READY", "reason": "Sinh viên hoàn thành tốt các mốc tuần"},
    )
    assert elig.status_code == 200 and elig.json()["data"]["defense_eligibility"] == "READY"
    assert (
        db.scalar(text("SELECT count(*) FROM notifications WHERE type='WEEKLY_REPORT_REVIEWED'"))
        == 2
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='WEEKLY_REPORT_SUBMITTED'"),
            {"uid": adv2["id"]},
        )
        == 2
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='DEFENSE_ELIGIBILITY_SET'"),
            {"uid": student["id"]},
        )
        == 1
    )
