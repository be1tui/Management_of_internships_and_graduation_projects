from datetime import timedelta

from sqlalchemy import text

from app.core.security import now
from tests.test_academic import approve_student, preview_commit, school  # noqa: F401
from tests.test_auth import PASSWORD, PASSWORD_HASH, login


def test_demo_p0_dashboard_grade_minutes_nested_and_student_panels(client, db, create_user, school):  # noqa: F811
    approve_student(client, school)
    offering_id = school["offering"]["id"]
    faculty_id = school["faculties"][0]["id"]
    trainer = school["trainer"]

    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": offering_id, "rows": [{"student_code": "TEST_SV"}]},
    )
    enr = (
        db.execute(
            text(
                """SELECT e.id AS enrollment_id, e.student_id, u.username AS student_username
                FROM course_enrollments e
                JOIN student_profiles sp ON sp.user_id = e.student_id
                JOIN users u ON u.id = e.student_id
                WHERE e.offering_id = :oid AND sp.student_code = 'TEST_SV'"""
            ),
            {"oid": offering_id},
        )
        .mappings()
        .one()
    )
    enrollment_id = enr["enrollment_id"]
    student_id = enr["student_id"]
    db.execute(
        text("UPDATE users SET password_hash = :ph, status = 'ACTIVE' WHERE id = :uid"),
        {"ph": PASSWORD_HASH, "uid": student_id},
    )
    student = {"id": student_id, "username": enr["student_username"], "password": PASSWORD}

    # Second unscheduled student + enterprise user to test panel authorization
    other_student = create_user("STUDENT")
    enterprise = create_user("ENTERPRISE")

    faculty = create_user("FACULTY", faculty=faculty_id)
    advisor = create_user("LECTURER")
    chair = create_user("PANEL", faculty=faculty_id)
    secretary = create_user("PANEL", faculty=faculty_id)
    panel_reviewer = create_user("PANEL", faculty=faculty_id)

    for idx, (uid, name) in enumerate(
        [
            (faculty["id"], "Trưởng Khoa"),
            (advisor["id"], "GV Hướng Dẫn"),
            (chair["id"], "Chủ Tịch Hội Đồng"),
            (secretary["id"], "Thư Ký Hội Đồng"),
            (panel_reviewer["id"], "Ủy Viên Phản Biện"),
        ],
        start=1,
    ):
        db.execute(
            text(
                """INSERT INTO staff_profiles(user_id, staff_code, full_name, faculty_id)
                VALUES(:uid, :code, :fn, :fid) ON CONFLICT (user_id) DO NOTHING"""
            ),
            {"uid": uid, "code": f"STF_DP0_{idx}", "fn": name, "fid": faculty_id},
        )

    # Seed PUBLISHED final grade with nested policy_json inside policy_snapshot (reproducing P0 #1)
    db.execute(
        text(
            """INSERT INTO final_grades(
                enrollment_id, policy_version, policy_snapshot,
                tt_score, advisor_score, reviewer_score, council_score,
                a1_score, a2_score, datn_score,
                final_score, final_display_score, letter_grade, gpa_4,
                clo_scores_json, is_current, version,
                grade_status, calculated_at, approved_by, approved_at,
                locked_by, locked_at, published_at
            ) VALUES(
                :eid, 1,
                '{"weight_tt": 0.3, "weight_datn": 0.7, "weight_advisor": 0.2, "weight_reviewer": 0.1, "weight_council": 0.4, "formula_mode": "FOUR_COMPONENT", "policy_json": {"min_pass_tt": 5.0, "min_pass_datn": 5.0, "min_pass_council": 5.0, "min_pass_final": 5.0, "digits": 1, "round_mode": "ROUND_HALF_UP"}}'::jsonb,
                8.5, 9.0, 8.0, 8.5,
                8.7, 8.4, 8.5714,
                8.55, 8.6, 'A', 4.00,
                '{}'::jsonb, TRUE, 1,
                'PUBLISHED', now(), :uid, now(), :uid, now(), now()
            )"""
        ),
        {"eid": enrollment_id, "uid": trainer["id"]},
    )

    topic_id = db.scalar(
        text("INSERT INTO thesis_topics(offering_id, title, creator_id, status) VALUES(:oid, 'Đề tài Demo P0', :uid, 'APPROVED') RETURNING id"),
        {"oid": offering_id, "uid": advisor["id"]},
    )
    aid = db.scalar(
        text("INSERT INTO thesis_assignments(enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility) VALUES(:eid, :oid, :tid, :aid, 'ACTIVE', 'READY') RETURNING id"),
        {"eid": enrollment_id, "oid": offering_id, "tid": topic_id, "aid": advisor["id"]},
    )
    db.commit()

    # P0 #1: GET /api/v1/dashboard/STUDENT returns flattened grade.policy_snapshot.min_pass_final & passed
    login(client, student)
    r_dash = client.get("/api/v1/dashboard/STUDENT")
    assert r_dash.status_code == 200, r_dash.text
    dash_grade = r_dash.json()["data"]["grade"]
    assert dash_grade is not None
    assert float(dash_grade["policy_snapshot"]["min_pass_final"]) == 5.0
    assert dash_grade["passed"] is True
    assert dash_grade["letter_grade"] == "A"
    assert float(dash_grade["gpa_4"]) == 4.0

    # Seed panel with CHAIR, SECRETARY, REVIEWER & schedule for P0 #2 and P0 #3
    login(client, faculty)
    ts = now() + timedelta(days=2)
    r_panel = client.post(
        "/api/v1/defense/panels",
        json={
            "offering_id": offering_id,
            "name": "HĐ Demo P0",
            "location": "P202",
            "session_at": ts.isoformat(),
            "member_ids": [
                {"staff_id": str(chair["id"]), "role": "CHAIR"},
                {"staff_id": str(secretary["id"]), "role": "SECRETARY"},
                {"staff_id": str(panel_reviewer["id"]), "role": "REVIEWER"},
            ],
        },
    )
    assert r_panel.status_code == 201, r_panel.text
    panel_id = r_panel.json()["data"]["id"]

    r_sched = client.post(
        "/api/v1/defense/schedules",
        json={
            "panel_id": panel_id,
            "assignment_id": str(aid),
            "start_at": ts.isoformat(),
            "end_at": (ts + timedelta(hours=1)).isoformat(),
            "room": "P202",
        },
    )
    assert r_sched.status_code == 201, r_sched.text
    sched_id = r_sched.json()["data"]["id"]
    assert r_sched.json()["data"]["minutes"] is None

    # All 3 members confirm score
    for scorer in (chair, secretary, panel_reviewer):
        login(client, scorer)
        assert (
            client.post(
                f"/api/v1/defense/schedules/{sched_id}/scores",
                json={
                    "rubric_items": [{"criterion_code": "CLO3.2", "criterion": "Trình bày", "max_score": 10, "score": 8.5}],
                    "notes": "Tốt",
                    "confirm": True,
                },
            ).status_code
            == 201
        )

    # P0 #2: save_minutes and list_schedules both return nested `minutes` object!
    login(client, secretary)
    r_min = client.post(
        f"/api/v1/defense/schedules/{sched_id}/minutes",
        json={"conclusion": "PASS", "notes": "Hội đồng nhất trí thông qua với kết quả tốt"},
    )
    assert r_min.status_code == 201, r_min.text
    assert r_min.json()["data"]["minutes"]["conclusion"] == "PASS"
    assert r_min.json()["data"]["minutes"]["notes"] == "Hội đồng nhất trí thông qua với kết quả tốt"

    r_council_list = client.get("/api/v1/defense/schedules", params={"scope": "council"})
    assert r_council_list.status_code == 200
    assert r_council_list.json()["data"][0]["minutes"]["id"] is not None
    assert r_council_list.json()["data"][0]["minutes"]["conclusion"] == "PASS"

    # Can close session cleanly after minutes saved + 3 confirmed scores
    login(client, chair)
    r_close = client.patch(f"/api/v1/defense/schedules/{sched_id}/close")
    assert r_close.status_code == 200
    assert r_close.json()["data"]["minutes"]["confirmed_at"] is not None

    # P0 #3: STUDENT can GET /api/v1/defense/panels scoped to their own scheduled panel, with staff_name + REVIEWER
    login(client, student)
    r_stu_panels = client.get("/api/v1/defense/panels")
    assert r_stu_panels.status_code == 200, r_stu_panels.text
    stu_panels = r_stu_panels.json()["data"]
    assert len(stu_panels) == 1
    assert stu_panels[0]["id"] == panel_id
    members_by_role = {m["role"]: m for m in stu_panels[0]["members"]}
    assert members_by_role["CHAIR"]["staff_name"] == "Chủ Tịch Hội Đồng"
    assert members_by_role["REVIEWER"]["staff_name"] == "Ủy Viên Phản Biện"
    assert members_by_role["REVIEWER"]["full_name"] == "Ủy Viên Phản Biện"

    r_stu_sched = client.get("/api/v1/defense/schedules", params={"scope": "student"})
    assert r_stu_sched.status_code == 200
    assert r_stu_sched.json()["data"][0]["minutes"]["conclusion"] == "PASS"

    # Unscheduled student sees empty list (cannot view other students' panels)
    login(client, other_student)
    assert client.get("/api/v1/defense/panels").json()["data"] == []

    # Non-permitted role (ENTERPRISE) still gets 403
    login(client, enterprise)
    assert client.get("/api/v1/defense/panels").status_code == 403
