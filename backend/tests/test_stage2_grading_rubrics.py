from datetime import timedelta

from sqlalchemy import text

from app.core.security import now
from app.modules.files import service as files_service
from tests.test_academic import (
    approve_student,
    preview_commit,
    school,  # noqa: F401
)
from tests.test_auth import PASSWORD, PASSWORD_HASH, login


def _seed_stage2_enrollment(client, db, school, *, reviewer_required=True):  # noqa: F811
    approve_student(client, school)
    offering_id = school["offering"]["id"]
    db.execute(
        text("UPDATE course_offerings SET reviewer_required = :rr WHERE id = :oid"),
        {"rr": bool(reviewer_required), "oid": offering_id},
    )
    db.commit()

    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": offering_id, "rows": [{"student_code": "TEST_SV"}]},
    )
    row = (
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
    db.execute(
        text("UPDATE users SET password_hash = :ph, status = 'ACTIVE' WHERE id = :uid"),
        {"ph": PASSWORD_HASH, "uid": row["student_id"]},
    )
    db.commit()
    res = dict(row)
    res["student_user"] = {"id": row["student_id"], "username": row["student_username"], "password": PASSWORD}
    return res


def test_four_component_policy_rubrics_and_calculation(client, db, create_user, school, monkeypatch):  # noqa: F811
    monkeypatch.setattr(files_service, "checked_content", lambda row: b"%PDF-1.4 test")
    sv = _seed_stage2_enrollment(client, db, school, reviewer_required=True)
    offering_id = school["offering"]["id"]
    faculty_id = school["faculties"][0]["id"]
    trainer = school["trainer"]
    enrollment_id = sv["enrollment_id"]

    faculty = create_user("FACULTY", faculty=faculty_id)
    advisor = create_user("LECTURER")
    reviewer = create_user("REVIEWER", faculty=faculty_id)
    chair = create_user("PANEL", faculty=faculty_id)
    secretary = create_user("PANEL", faculty=faculty_id)
    panel_reviewer = create_user("PANEL", faculty=faculty_id)
    enterprise_user = create_user("ENTERPRISE")

    for idx, uid in enumerate(
        [advisor["id"], reviewer["id"], chair["id"], secretary["id"], panel_reviewer["id"], faculty["id"]],
        start=1,
    ):
        db.execute(
            text(
                """INSERT INTO staff_profiles(user_id, staff_code, faculty_id)
                VALUES(:uid, :code, :fid) ON CONFLICT (user_id) DO NOTHING"""
            ),
            {"uid": uid, "code": f"STF_S2_{idx}", "fid": faculty_id},
        )
        if uid == advisor["id"]:
            db.execute(
                text(
                    """INSERT INTO user_roles(user_id, role_id)
                    SELECT :uid, id FROM roles WHERE code = 'ADVISOR'
                    ON CONFLICT DO NOTHING"""
                ),
                {"uid": uid},
            )
    db.commit()

    # Create active FOUR_COMPONENT policy (30 / 20 / 10 / 40) via Academic API
    login(client, trainer)
    r_pol = client.post(
        "/api/v1/academic/policies",
        json={
            "offering_id": offering_id,
            "activate": True,
            "weight_tt": 0.3,
            "weight_advisor": 0.2,
            "weight_reviewer": 0.1,
            "weight_council": 0.4,
            "policy_json": {
                "formula_mode": "FOUR_COMPONENT",
                "min_pass_tt": 5.0,
                "min_pass_datn": 5.0,
                "min_pass_council": 5.0,
                "min_pass_final": 5.0,
                "round_mode": "ROUND_HALF_UP",
                "digits": 1,
                "required_panel_members": 3,
                "appeal_window_days": 7,
            },
        },
    )
    assert r_pol.status_code in (200, 201), r_pol.text
    pol_data = r_pol.json()["data"]
    assert float(pol_data["weight_tt"]) == 0.3
    assert float(pol_data["weight_advisor"]) == 0.2
    assert float(pol_data["weight_reviewer"]) == 0.1
    assert float(pol_data["weight_council"]) == 0.4
    assert float(pol_data["weight_datn"]) == 0.7

    # Seed PARTNER enterprise + placement + submit binary rubric A1.1
    file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, 'test/s2_eval.pdf', :sha, 's2_eval.pdf', 'application/pdf', 256, 'READY', now()) RETURNING id"""
        ),
        {"uid": enterprise_user["id"], "sha": "b" * 64},
    )
    ent_id = db.scalar(
        text(
            """INSERT INTO enterprises(legal_name, tax_code, address, status)
            VALUES('Vinh Partner Co', '0108887776', 'Vinh', 'ACTIVE') RETURNING id"""
        )
    )
    db.execute(
        text(
            """INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active)
            VALUES(:eid, :uid, 'SUPERVISOR', TRUE)"""
        ),
        {"eid": ent_id, "uid": enterprise_user["id"]},
    )
    partnership_id = db.scalar(
        text(
            """INSERT INTO enterprise_partnerships(
                enterprise_id, reference_no, valid_from, valid_to, status, verified_by, verified_at
            ) VALUES(:eid, 'MOU-S2-01', CURRENT_DATE - 30, CURRENT_DATE + 365, 'ACTIVE', :uid, :ts) RETURNING id"""
        ),
        {"eid": ent_id, "uid": faculty["id"], "ts": now()},
    )
    posting_id = db.scalar(
        text(
            """INSERT INTO internship_postings(
                partnership_id, title, position_name, quota, due_at, status, published_at, moderated_by
            ) VALUES(:pid, 'SE Intern', 'Fullstack Intern', 5, now() + interval '30 days', 'PUBLISHED', :ts, :uid) RETURNING id"""
        ),
        {"pid": partnership_id, "ts": now(), "uid": faculty["id"]},
    )
    cv_id = db.scalar(
        text(
            """INSERT INTO student_cvs(student_id, file_id, version, visibility)
            VALUES(:sid, :fid, 1, 'APPLICATION_ONLY') RETURNING id"""
        ),
        {"sid": sv["student_id"], "fid": file_id},
    )
    app_id = db.scalar(
        text(
            """INSERT INTO internship_applications(
                posting_id, enrollment_id, cv_id, status, student_confirmed_at, decided_at
            ) VALUES(:pid, :eid, :cid, 'CONFIRMED_BY_FACULTY', :ts, :ts) RETURNING id"""
        ),
        {"pid": posting_id, "eid": enrollment_id, "cid": cv_id, "ts": now()},
    )
    placement_id = db.scalar(
        text(
            """INSERT INTO internship_placements(
                enrollment_id, enterprise_id, source, application_id, start_date, end_date, status, faculty_approved_by, faculty_approved_at
            ) VALUES(:eid, :cid, 'PARTNER', :aid, :sd, :ed, 'ACTIVE', :uid, :ts) RETURNING id"""
        ),
        {
            "eid": enrollment_id,
            "cid": ent_id,
            "aid": app_id,
            "sd": now().date(),
            "ed": (now() + timedelta(days=45)).date(),
            "uid": trainer["id"],
            "ts": now(),
        },
    )
    db.commit()

    # Enterprise submits 10 binary items
    login(client, enterprise_user)
    a11_items = (
        [
            {"criterion_code": f"NV1.{i}", "criterion": f"Chỉ báo 1.{i}", "max_score": 1.0, "score": 1.0, "achieved": True, "clo_required": True}
            for i in range(1, 4)
        ]
        + [
            {"criterion_code": f"NV2.{i}", "criterion": f"Chỉ báo 2.{i}", "max_score": 1.0, "score": 1.0 if i <= 2 else 0.0, "achieved": i <= 2, "clo_required": i == 1}
            for i in range(1, 4)
        ]
        + [
            {"criterion_code": f"ETH.{i}", "criterion": f"Đạo đức {i}", "max_score": 1.0, "score": 1.0, "achieved": True, "clo_required": False}
            for i in range(1, 5)
        ]
    )
    r_ent_eval = client.post(
        f"/api/v1/internship-placements/{placement_id}/evaluation",
        json={
            "score": 9.0,
            "signed_file_id": str(file_id),
            "evaluator_notes": "Hoàn thành tốt thực tập tại cơ sở",
            "rubric_items": a11_items,
            "outstanding_achievements": "Chủ động học công nghệ mới",
            "limitations": "Cần cải thiện ước lượng thời gian",
        },
    )
    assert r_ent_eval.status_code == 201, r_ent_eval.text
    eval_data = r_ent_eval.json()["data"]
    assert eval_data["rubric_json"]["outstanding_achievements"] == "Chủ động học công nghệ mới"
    assert len(eval_data["rubric_json"]["items"]) == 10

    # Verify company eval + approve internship grade = 8.5
    db.execute(
        text("UPDATE company_evaluations SET status='VERIFIED', score=8.5, evaluator_name='Nguyễn DN', verified_by=:uid, verified_at=:ts WHERE id=:id"),
        {"uid": trainer["id"], "ts": now(), "id": eval_data["id"]},
    )
    db.execute(
        text(
            """INSERT INTO internship_grades(placement_id, company_evaluation_id, score, approver_id, status, approved_at)
            VALUES(:pid, :ceid, 8.5, :uid, 'APPROVED', :ts)"""
        ),
        {"pid": placement_id, "ceid": eval_data["id"], "uid": trainer["id"], "ts": now()},
    )

    # Seed topic + assignment (reviewer_id assigned below via Faculty API)
    topic_id = db.scalar(
        text("INSERT INTO thesis_topics(offering_id, title, creator_id, status) VALUES(:oid, 'Topic Vinh S2', :uid, 'APPROVED') RETURNING id"),
        {"oid": offering_id, "uid": advisor["id"]},
    )
    assignment_id = db.scalar(
        text(
            """INSERT INTO thesis_assignments(enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility)
            VALUES(:eid, :oid, :tid, :aid, 'ACTIVE', 'READY') RETURNING id"""
        ),
        {"eid": enrollment_id, "oid": offering_id, "tid": topic_id, "aid": advisor["id"]},
    )
    sv_file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, 'test/s2_thesis.pdf', :sha, 's2_thesis.pdf', 'application/pdf', 256, 'READY', now()) RETURNING id"""
        ),
        {"uid": sv["student_id"], "sha": "d" * 64},
    )
    db.commit()

    # Student submits final thesis + Faculty verifies via API
    login(client, sv["student_user"])
    r_sub = client.post(
        f"/api/v1/thesis/assignments/{assignment_id}/submissions",
        json={"report_file_id": str(sv_file_id)},
    )
    assert r_sub.status_code == 201, r_sub.text
    sub_id = r_sub.json()["data"]["id"]

    login(client, faculty)
    r_ver = client.patch(
        f"/api/v1/thesis/submissions/{sub_id}/verify",
        json={"decision": "VERIFIED", "reason": "Hồ sơ ĐATN hợp lệ"},
    )
    assert r_ver.status_code == 200, r_ver.text

    # A1.2 via Advisor API
    login(client, advisor)
    r_adv = client.post(
        f"/api/v1/thesis/assignments/{assignment_id}/advisor-evaluation",
        json={
            "defense_recommendation": "READY",
            "comments": "Đồ án đáp ứng CLO",
            "rubric_items": [
                {"criterion_code": "CLO2.2", "criterion": "Độ sâu", "max_score": 2.0, "score": 1.8},
                {"criterion_code": "CLO2.3", "criterion": "Thái độ", "max_score": 1.0, "score": 0.9},
                {"criterion_code": "CLO2.4", "criterion": "Quản lý thời gian", "max_score": 1.0, "score": 0.9},
                {"criterion_code": "CLO3.4", "criterion": "Làm việc nhóm", "max_score": 1.0, "score": 0.9},
                {"criterion_code": "CLO2.5", "criterion": "Sản phẩm", "max_score": 2.0, "score": 1.8},
                {"criterion_code": "CLO4.2", "criterion": "Báo cáo", "max_score": 1.0, "score": 0.9},
                {"criterion_code": "CLO4.3", "criterion": "Thuật ngữ", "max_score": 1.0, "score": 0.9},
                {"criterion_code": "CLO4.4", "criterion": "Biểu đạt", "max_score": 1.0, "score": 0.9},
            ],
        },
    )
    assert r_adv.status_code == 201, r_adv.text
    assert float(r_adv.json()["data"]["score"]) == 9.0

    # Faculty assigns Reviewer + Reviewer submits A2.1 -> sets reviewer_evaluations.score = 8.0 & rubric_json
    login(client, faculty)
    r_ra = client.post(
        "/api/v1/reviewer-assignments",
        json={"assignment_id": str(assignment_id), "reviewer_id": str(reviewer["id"])},
    )
    assert r_ra.status_code == 201, r_ra.text
    ra_id = r_ra.json()["data"]["id"]

    login(client, reviewer)
    r_rev = client.post(
        f"/api/v1/reviewer-assignments/{ra_id}/evaluation",
        json={
            "conclusion": "ACCEPT",
            "comments": "Báo cáo và sản phẩm đạt chuẩn. Câu hỏi 1?",
            "rubric_items": [
                {"criterion_code": "CLO3.3", "criterion": "Nội dung", "max_score": 2.0, "score": 1.6},
                {"criterion_code": "CLO4.3", "criterion": "Ý nghĩa", "max_score": 2.0, "score": 1.6},
                {"criterion_code": "CLO4.4", "criterion": "Kết cấu", "max_score": 2.0, "score": 1.6},
                {"criterion_code": "CLO4.5", "criterion": "Thể thức", "max_score": 2.0, "score": 1.6},
                {"criterion_code": "CLO4.6", "criterion": "Chất lượng", "max_score": 2.0, "score": 1.6},
            ],
        },
    )
    assert r_rev.status_code == 201, r_rev.text
    assert float(r_rev.json()["data"]["evaluation"]["score"]) == 8.0

    # Defense panel with 'REVIEWER' role via FACULTY API!
    login(client, faculty)
    ts_start = now() + timedelta(days=2)
    r_panel = client.post(
        "/api/v1/defense/panels",
        json={
            "offering_id": offering_id,
            "name": "HĐ CNTT S2",
            "location": "P301 - Nhà A",
            "session_at": ts_start.isoformat(),
            "member_ids": [
                {"staff_id": str(chair["id"]), "role": "CHAIR"},
                {"staff_id": str(secretary["id"]), "role": "SECRETARY"},
                {"staff_id": str(panel_reviewer["id"]), "role": "REVIEWER"},
            ],
        },
    )
    assert r_panel.status_code in (200, 201), r_panel.text
    panel = r_panel.json()["data"]
    assert any(m["role"] == "REVIEWER" for m in panel["members"])

    # Defense schedule COMPLETED + 3 CONFIRMED council scores avg = 8.5
    sched_id = db.scalar(
        text(
            """INSERT INTO defense_schedules(
                panel_id, assignment_id, room, start_at, end_at, status
            ) VALUES(:pid, :aid, 'P301', :st, :et, 'COMPLETED') RETURNING id"""
        ),
        {
            "pid": panel["id"],
            "aid": assignment_id,
            "st": ts_start,
            "et": ts_start + timedelta(minutes=30),
        },
    )
    for member, sc_val in zip(panel["members"], [8.0, 8.5, 9.0], strict=True):
        db.execute(
            text(
                """INSERT INTO council_scores(schedule_id, member_id, final_score, status, submitted_at)
                VALUES(:sid, :mid, :sc, 'CONFIRMED', :ts)"""
            ),
            {"sid": sched_id, "mid": member["id"], "sc": sc_val, "ts": now()},
        )
    db.commit()

    # Recalculate 4-component grade as TRAINING:
    # A1 = 0.6*8.5 + 0.4*9.0 = 8.7
    # A2 = 0.2*8.0 + 0.8*8.5 = 8.4
    # Final = 0.3*8.5 + 0.2*9.0 + 0.1*8.0 + 0.4*8.5 = 8.55 -> 8.6 (A, 4.0)
    login(client, trainer)
    r_calc = client.post("/api/v1/grades/recalculate", json={"enrollment_id": str(enrollment_id)})
    assert r_calc.status_code == 200, r_calc.text
    grade = r_calc.json()["data"][0]
    assert grade["grade_status"] == "CALCULATED"
    assert float(grade["tt_score"]) == 8.5
    assert float(grade["advisor_score"]) == 9.0
    assert float(grade["reviewer_score"]) == 8.0
    assert float(grade["council_score"]) == 8.5
    assert float(grade["a1_score"]) == 8.7
    assert float(grade["a2_score"]) == 8.4
    assert float(grade["final_score"]) == 8.55
    assert float(grade["final_display_score"]) == 8.6
    assert grade["letter_grade"] == "A"
    assert float(grade["gpa_4"]) == 4.0
    assert grade["passed"] is True

    # Approve -> Lock -> Publish -> Student view
    gid = grade["id"]
    assert client.post(f"/api/v1/grades/{gid}/approve").status_code == 200
    assert client.post(f"/api/v1/grades/{gid}/lock").status_code == 200
    assert client.post(f"/api/v1/grades/{gid}/publish").status_code == 200

    login(client, sv["student_user"])
    r_my = client.get("/api/v1/grades/me")
    assert r_my.status_code == 200, r_my.text
    cur = r_my.json()["data"]["current"]
    assert cur["letter_grade"] == "A"
    assert float(cur["gpa_4"]) == 4.0
    assert float(cur["a1_score"]) == 8.7
    assert float(cur["a2_score"]) == 8.4
    assert float(cur["reviewer_score"]) == 8.0
    assert cur["passed"] is True


def test_four_component_no_reviewer_and_threshold_failure(client, db, create_user, school):  # noqa: F811
    sv = _seed_stage2_enrollment(client, db, school, reviewer_required=False)
    offering_id = school["offering"]["id"]
    faculty_id = school["faculties"][0]["id"]
    trainer = school["trainer"]
    advisor = create_user("LECTURER")
    chair = create_user("PANEL", faculty=faculty_id)
    secretary = create_user("PANEL", faculty=faculty_id)
    member3 = create_user("PANEL", faculty=faculty_id)

    for idx, uid in enumerate([advisor["id"], chair["id"], secretary["id"], member3["id"]], start=1):
        db.execute(
            text(
                """INSERT INTO staff_profiles(user_id, staff_code, faculty_id)
                VALUES(:uid, :code, :fid) ON CONFLICT (user_id) DO NOTHING"""
            ),
            {"uid": uid, "code": f"STF_NR_{idx}", "fid": faculty_id},
        )
    db.commit()

    login(client, trainer)
    r_pol = client.post(
        "/api/v1/academic/policies",
        json={
            "offering_id": offering_id,
            "activate": True,
            "weight_tt": 0.3,
            "weight_advisor": 0.2,
            "weight_reviewer": 0.1,
            "weight_council": 0.4,
            "policy_json": {
                "formula_mode": "FOUR_COMPONENT",
                "min_pass_tt": 5.0,
                "min_pass_datn": 5.0,
                "min_pass_council": 5.0,
                "min_pass_final": 5.0,
                "round_mode": "ROUND_HALF_UP",
                "digits": 1,
                "required_panel_members": 3,
                "appeal_window_days": 7,
            },
        },
    )
    assert r_pol.status_code in (200, 201), r_pol.text

    file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, mime_type, size_bytes, status)
            VALUES(:uid, 'test/nr.pdf', :sha, 'application/pdf', 100, 'READY') RETURNING id"""
        ),
        {"uid": sv["student_id"], "sha": "c" * 64},
    )
    ent_id = db.scalar(
        text("INSERT INTO enterprises(legal_name, tax_code, address, status) VALUES('NR Co', '0101234569', 'Vinh', 'ACTIVE') RETURNING id")
    )
    req_id = db.scalar(
        text("INSERT INTO external_company_requests(enrollment_id, enterprise_id, evidence_file_id, status) VALUES(:eid, :cid, :fid, 'APPROVED') RETURNING id"),
        {"eid": sv["enrollment_id"], "cid": ent_id, "fid": file_id},
    )
    pid = db.scalar(
        text(
            """INSERT INTO internship_placements(
                enrollment_id, enterprise_id, source, request_id, start_date, end_date, status, faculty_approved_by, faculty_approved_at
            ) VALUES(:eid, :cid, 'EXTERNAL', :rid, :sd, :ed, 'ACTIVE', :uid, :ts) RETURNING id"""
        ),
        {"eid": sv["enrollment_id"], "cid": ent_id, "rid": req_id, "sd": now().date(), "ed": (now() + timedelta(days=30)).date(), "uid": trainer["id"], "ts": now()},
    )
    ceid = db.scalar(
        text("INSERT INTO company_evaluations(placement_id, score, signed_file_id, status, verified_by, verified_at) VALUES(:pid, 4.5, :fid, 'VERIFIED', :uid, :ts) RETURNING id"),
        {"pid": pid, "fid": file_id, "uid": trainer["id"], "ts": now()},
    )
    db.execute(
        text("INSERT INTO internship_grades(placement_id, company_evaluation_id, score, approver_id, status, approved_at) VALUES(:pid, :ceid, 4.5, :uid, 'APPROVED', :ts)"),
        {"pid": pid, "ceid": ceid, "uid": trainer["id"], "ts": now()},
    )
    tid = db.scalar(
        text("INSERT INTO thesis_topics(offering_id, title, creator_id, status) VALUES(:oid, 'NR Topic', :uid, 'APPROVED') RETURNING id"),
        {"oid": offering_id, "uid": advisor["id"]},
    )
    aid = db.scalar(
        text("INSERT INTO thesis_assignments(enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility) VALUES(:eid, :oid, :tid, :aid, 'ACTIVE', 'READY') RETURNING id"),
        {"eid": sv["enrollment_id"], "oid": offering_id, "tid": tid, "aid": advisor["id"]},
    )
    db.execute(
        text("INSERT INTO advisor_evaluations(assignment_id, evaluator_id, score, rubric_json, defense_recommendation, status, submitted_at) VALUES(:aid, :uid, 9.0, '{}'::jsonb, 'READY', 'SUBMITTED', :ts)"),
        {"aid": aid, "uid": advisor["id"], "ts": now()},
    )
    ts_start = now() + timedelta(days=2)
    panel_id = db.scalar(
        text("INSERT INTO defense_panels(offering_id, name, session_at) VALUES(:oid, 'Panel NR', :ts) RETURNING id"),
        {"oid": offering_id, "ts": ts_start},
    )
    m_ids = [
        db.scalar(
            text("INSERT INTO panel_members(panel_id, staff_id, role) VALUES(:pid, :sid, :r) RETURNING id"),
            {"pid": panel_id, "sid": sid, "r": role},
        )
        for sid, role in [(chair["id"], "CHAIR"), (secretary["id"], "SECRETARY"), (member3["id"], "MEMBER")]
    ]
    sched_id = db.scalar(
        text("INSERT INTO defense_schedules(panel_id, assignment_id, room, start_at, end_at, status) VALUES(:pid, :aid, 'P302', :st, :et, 'COMPLETED') RETURNING id"),
        {"pid": panel_id, "aid": aid, "st": ts_start, "et": ts_start + timedelta(minutes=30)},
    )
    for mid in m_ids:
        db.execute(
            text("INSERT INTO council_scores(schedule_id, member_id, final_score, status, submitted_at) VALUES(:sid, :mid, 8.0, 'CONFIRMED', :ts)"),
            {"sid": sched_id, "mid": mid, "ts": now()},
        )
    db.commit()

    # Without reviewer_score and reviewer_required=False:
    # Weights (0.3, 0.2, 0.4) normalized by 0.9: (0.3*4.5 + 0.2*9.0 + 0.4*8.0) / 0.9 = 6.35 / 0.9 = 7.0556 -> 7.1
    # Still passed=False because tt_score=4.5 < min_pass_tt=5.0!
    r_calc = client.post("/api/v1/grades/recalculate", json={"enrollment_id": str(sv["enrollment_id"])})
    assert r_calc.status_code == 200, r_calc.text
    g = r_calc.json()["data"][0]
    assert g["grade_status"] == "CALCULATED"
    assert g["reviewer_score"] is None
    assert float(g["final_display_score"]) == 7.1
    assert g["passed"] is False
