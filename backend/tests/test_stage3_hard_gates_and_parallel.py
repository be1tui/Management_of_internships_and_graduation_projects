from datetime import timedelta

from sqlalchemy import text

from app.core.security import now
from app.modules.files import service as files_service
from tests.test_academic import approve_student, post, preview_commit, school  # noqa: F401
from tests.test_auth import PASSWORD, PASSWORD_HASH, login


def _setup_stage3_actors(client, db, create_user, school, *, reviewer_required=True):  # noqa: F811
    approve_student(client, school)
    offering_id = school["offering"]["id"]
    faculty_id = school["faculties"][0]["id"]
    trainer = school["trainer"]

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
    db.execute(
        text("UPDATE users SET password_hash = :ph, status = 'ACTIVE' WHERE id = :uid"),
        {"ph": PASSWORD_HASH, "uid": enr["student_id"]},
    )

    faculty = create_user("FACULTY", faculty=faculty_id)
    advisor = create_user("LECTURER")
    reviewer = create_user("REVIEWER", faculty=faculty_id)
    panel1 = create_user("PANEL", faculty=faculty_id)
    panel2 = create_user("PANEL", faculty=faculty_id)
    panel3 = create_user("PANEL", faculty=faculty_id)

    for idx, uid in enumerate(
        [faculty["id"], advisor["id"], reviewer["id"], panel1["id"], panel2["id"], panel3["id"]],
        start=1,
    ):
        db.execute(
            text(
                """INSERT INTO staff_profiles(user_id, staff_code, full_name, faculty_id)
                VALUES(:uid, :code, :fn, :fid) ON CONFLICT (user_id) DO NOTHING"""
            ),
            {"uid": uid, "code": f"STF_S3_{idx}", "fn": f"Cán bộ S3 {idx}", "fid": faculty_id},
        )
    db.execute(
        text(
            """INSERT INTO user_roles(user_id, role_id)
            SELECT :uid, id FROM roles WHERE code = 'ADVISOR' ON CONFLICT DO NOTHING"""
        ),
        {"uid": advisor["id"]},
    )
    db.commit()

    return {
        "offering_id": offering_id,
        "faculty_id": faculty_id,
        "trainer": trainer,
        "faculty": faculty,
        "advisor": advisor,
        "reviewer": reviewer,
        "panel": [panel1, panel2, panel3],
        "enrollment_id": enr["enrollment_id"],
        "student_id": enr["student_id"],
        "student": {"id": enr["student_id"], "username": enr["student_username"], "password": PASSWORD},
    }


def _ready_pdf(db, owner_id, key: str):
    return db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, :k, :sha, 'doc.pdf', 'application/pdf', 256, 'READY', now()) RETURNING id"""
        ),
        {"uid": owner_id, "k": key, "sha": ("f" * 60) + f"{abs(hash(key)) % 9999:04d}"},
    )


def _ready_docx(db, owner_id, key: str):
    return db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, :k, :sha, 'proposal.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 256, 'READY', now()) RETURNING id"""
        ),
        {"uid": owner_id, "k": key, "sha": ("e" * 60) + f"{abs(hash(key)) % 9999:04d}"},
    )


def test_parallel_non_blocking_staff_board_and_gate1(client, db, create_user, school, monkeypatch):  # noqa: F811
    monkeypatch.setattr(files_service, "checked_content", lambda row: b"%PDF-1.4 test")
    ctx = _setup_stage3_actors(client, db, create_user, school, reviewer_required=True)

    # Active grading policy (required_panel_members = 3)
    login(client, ctx["trainer"])
    assert (
        client.post(
            "/api/v1/academic/policies",
            json={
                "offering_id": ctx["offering_id"],
                "activate": True,
                "weight_tt": 0.3,
                "weight_advisor": 0.2,
                "weight_reviewer": 0.1,
                "weight_council": 0.4,
                "policy_json": {
                    "formula_mode": "FOUR_COMPONENT",
                    "required_panel_members": 3,
                    "appeal_window_days": 7,
                },
            },
        ).status_code
        in (200, 201)
    )

    # Parallel TT-DATN: SV has NO internship placement/grade yet, still can propose & approve topic + weekly report!
    docx_id = _ready_docx(db, ctx["student_id"], "test/s3_prop.docx")
    pdf_id = _ready_pdf(db, ctx["student_id"], "test/s3_thesis.pdf")
    db.commit()

    login(client, ctx["student"])
    r_prop = client.post(
        "/api/v1/thesis/proposals",
        json={
            "advisor_id": str(ctx["advisor"]["id"]),
            "proposed_title": "Hệ thống quản lý ĐATN song song",
            "objectives": "Nghiên cứu và xây dựng quy trình song song ĐH Vinh",
            "scope": "Phạm vi toàn khóa K64",
            "docx_file_id": str(docx_id),
            "submit_now": True,
        },
    )
    assert r_prop.status_code == 201, r_prop.text
    prop_id = r_prop.json()["data"]["id"]

    login(client, ctx["advisor"])
    assert (
        client.patch(
            f"/api/v1/thesis/proposals/{prop_id}/advisor-review",
            json={"decision": "ADVISOR_APPROVED"},
        ).status_code
        == 200
    )

    login(client, ctx["faculty"])
    r_fapp = client.patch(
        f"/api/v1/thesis/proposals/{prop_id}/faculty-approve",
        json={"decision": "FACULTY_APPROVED"},
    )
    assert r_fapp.status_code == 200, r_fapp.text
    aid = r_fapp.json()["data"]["assignment_id"]

    # Faculty endpoints: /thesis/staff?role=..., /defense/offerings, /thesis/faculty-review-board
    r_rev_staff = client.get("/api/v1/thesis/staff", params={"role": "REVIEWER"})
    assert r_rev_staff.status_code == 200
    assert any(s["id"] == str(ctx["reviewer"]["id"]) for s in r_rev_staff.json()["data"])

    r_pan_staff = client.get("/api/v1/thesis/staff", params={"role": "PANEL"})
    assert r_pan_staff.status_code == 200
    assert len(r_pan_staff.json()["data"]) >= 3

    r_off = client.get("/api/v1/defense/offerings")
    assert r_off.status_code == 200
    assert any(o["id"] == str(ctx["offering_id"]) for o in r_off.json()["data"])

    # Student can submit weekly report even with 0 internship record
    login(client, ctx["student"])
    r_wk = client.post(
        f"/api/v1/thesis/assignments/{aid}/weekly-reports/1/versions",
        json={
            "completed_tasks": "Hoàn thành phân tích yêu cầu",
            "issues": "Không có",
            "next_plan": "Thiết kế CSDL",
            "progress_percent": 15,
            "evidences": [{"type": "FILE", "file_id": str(pdf_id)}],
            "submit_now": True,
        },
    )
    assert r_wk.status_code == 201, r_wk.text

    # Gate 1 checks: initially all 4 false -> READY blocked (409 DEFENSE_PREREQUISITES_NOT_MET)
    login(client, ctx["faculty"])
    board = client.get("/api/v1/thesis/faculty-review-board", params={"offering_id": ctx["offering_id"]}).json()["data"]
    assert len(board) == 1
    assert board[0]["gate_checks"]["all_passed"] is False

    r_g1_fail = client.patch(
        f"/api/v1/thesis/assignments/{aid}/defense-eligibility",
        json={"defense_eligibility": "READY", "reason": "Thử vượt cổng"},
    )
    assert r_g1_fail.status_code == 409
    assert r_g1_fail.json()["error"]["code"] == "DEFENSE_PREREQUISITES_NOT_MET"

    # Step 1: Internship grade APPROVED
    ent_id = db.scalar(
        text("INSERT INTO enterprises(legal_name, tax_code, address, status) VALUES('S3 Co', '0103334445', 'Vinh', 'ACTIVE') RETURNING id")
    )
    req_id = db.scalar(
        text("INSERT INTO external_company_requests(enrollment_id, enterprise_id, evidence_file_id, status) VALUES(:eid, :cid, :fid, 'APPROVED') RETURNING id"),
        {"eid": ctx["enrollment_id"], "cid": ent_id, "fid": pdf_id},
    )
    pid = db.scalar(
        text(
            """INSERT INTO internship_placements(
                enrollment_id, enterprise_id, source, request_id, start_date, end_date, status, faculty_approved_by, faculty_approved_at
            ) VALUES(:eid, :cid, 'EXTERNAL', :rid, CURRENT_DATE, CURRENT_DATE + 30, 'ACTIVE', :uid, now()) RETURNING id"""
        ),
        {"eid": ctx["enrollment_id"], "cid": ent_id, "rid": req_id, "uid": ctx["faculty"]["id"]},
    )
    ceid = db.scalar(
        text("INSERT INTO company_evaluations(placement_id, score, signed_file_id, status, verified_by, verified_at) VALUES(:pid, 8.5, :fid, 'VERIFIED', :uid, now()) RETURNING id"),
        {"pid": pid, "fid": pdf_id, "uid": ctx["faculty"]["id"]},
    )
    db.execute(
        text("INSERT INTO internship_grades(placement_id, company_evaluation_id, score, approver_id, status, approved_at) VALUES(:pid, :ceid, 8.5, :uid, 'APPROVED', now())"),
        {"pid": pid, "ceid": ceid, "uid": ctx["faculty"]["id"]},
    )
    db.commit()

    # Still blocked (missing final submission, advisor, reviewer)
    assert client.patch(
        f"/api/v1/thesis/assignments/{aid}/defense-eligibility",
        json={"defense_eligibility": "READY", "reason": "Chưa đủ 4"},
    ).status_code == 409

    # Step 2: Final thesis submitted & verified
    login(client, ctx["student"])
    sub_id = client.post(
        f"/api/v1/thesis/assignments/{aid}/submissions",
        json={"report_file_id": str(pdf_id)},
    ).json()["data"]["id"]
    login(client, ctx["faculty"])
    assert (
        client.patch(
            f"/api/v1/thesis/submissions/{sub_id}/verify",
            json={"decision": "VERIFIED", "reason": "Đạt yêu cầu"},
        ).status_code
        == 200
    )

    # Step 3: Advisor submits A1.2 READY
    login(client, ctx["advisor"])
    assert (
        client.post(
            f"/api/v1/thesis/assignments/{aid}/advisor-evaluation",
            json={
                "defense_recommendation": "READY",
                "comments": "Đạt CLO",
                "rubric_items": [{"criterion_code": "CLO2.2", "criterion": "Chuyên môn", "max_score": 10, "score": 9.0}],
            },
        ).status_code
        == 201
    )

    # Still blocked because GVPB A2.1 ACCEPT missing
    login(client, ctx["faculty"])
    assert client.patch(
        f"/api/v1/thesis/assignments/{aid}/defense-eligibility",
        json={"defense_eligibility": "READY", "reason": "Thiếu GVPB"},
    ).status_code == 409

    # Step 4: Assign reviewer & submit A2.1 ACCEPT
    ra_id = client.post(
        "/api/v1/reviewer-assignments",
        json={"assignment_id": aid, "reviewer_id": str(ctx["reviewer"]["id"])},
    ).json()["data"]["id"]
    login(client, ctx["reviewer"])
    assert (
        client.post(
            f"/api/v1/reviewer-assignments/{ra_id}/evaluation",
            json={
                "conclusion": "ACCEPT",
                "comments": "Đồng ý bảo vệ",
                "rubric_items": [{"criterion_code": "CLO3.3", "criterion": "Nội dung", "max_score": 10, "score": 8.0}],
            },
        ).status_code
        == 201
    )

    # Now all 4 prerequisites passed -> Faculty board shows all_passed=True and READY succeeds!
    login(client, ctx["faculty"])
    board2 = client.get("/api/v1/thesis/faculty-review-board", params={"offering_id": ctx["offering_id"]}).json()["data"]
    assert board2[0]["gate_checks"]["all_passed"] is True

    r_g1_ok = client.patch(
        f"/api/v1/thesis/assignments/{aid}/defense-eligibility",
        json={"defense_eligibility": "READY", "reason": "Đủ cả 4 điều kiện"},
    )
    assert r_g1_ok.status_code == 200, r_g1_ok.text
    assert r_g1_ok.json()["data"]["defense_eligibility"] == "READY"


def test_conflicts_gate2_gate3_and_enrollment_sync(client, db, create_user, school, monkeypatch):  # noqa: F811
    monkeypatch.setattr(files_service, "checked_content", lambda row: b"%PDF-1.4 test")
    ctx = _setup_stage3_actors(client, db, create_user, school, reviewer_required=False)

    login(client, ctx["trainer"])
    client.post(
        "/api/v1/academic/policies",
        json={
            "offering_id": ctx["offering_id"],
            "activate": True,
            "weight_tt": 0.3,
            "weight_advisor": 0.2,
            "weight_reviewer": 0.1,
            "weight_council": 0.4,
            "policy_json": {
                "formula_mode": "FOUR_COMPONENT",
                "required_panel_members": 3,
                "min_pass_tt": 5.0,
                "min_pass_datn": 5.0,
                "min_pass_council": 5.0,
                "min_pass_final": 5.0,
                "appeal_window_days": 7,
            },
        },
    )

    pdf_id = _ready_pdf(db, ctx["student_id"], "test/s3_g2.pdf")
    ent_id = db.scalar(text("INSERT INTO enterprises(legal_name, tax_code, address, status) VALUES('G2 Co', '0105556667', 'Vinh', 'ACTIVE') RETURNING id"))
    req_id = db.scalar(
        text("INSERT INTO external_company_requests(enrollment_id, enterprise_id, evidence_file_id, status) VALUES(:eid, :cid, :fid, 'APPROVED') RETURNING id"),
        {"eid": ctx["enrollment_id"], "cid": ent_id, "fid": pdf_id},
    )
    pid = db.scalar(
        text("INSERT INTO internship_placements(enrollment_id, enterprise_id, source, request_id, start_date, end_date, status, faculty_approved_by, faculty_approved_at) VALUES(:eid, :cid, 'EXTERNAL', :rid, CURRENT_DATE, CURRENT_DATE + 30, 'ACTIVE', :uid, now()) RETURNING id"),
        {"eid": ctx["enrollment_id"], "cid": ent_id, "rid": req_id, "uid": ctx["faculty"]["id"]},
    )
    ceid = db.scalar(
        text("INSERT INTO company_evaluations(placement_id, score, signed_file_id, status, verified_by, verified_at) VALUES(:pid, 8.0, :fid, 'VERIFIED', :uid, now()) RETURNING id"),
        {"pid": pid, "fid": pdf_id, "uid": ctx["faculty"]["id"]},
    )
    db.execute(
        text("INSERT INTO internship_grades(placement_id, company_evaluation_id, score, approver_id, status, approved_at) VALUES(:pid, :ceid, 8.0, :uid, 'APPROVED', now())"),
        {"pid": pid, "ceid": ceid, "uid": ctx["faculty"]["id"]},
    )
    tid = db.scalar(
        text("INSERT INTO thesis_topics(offering_id, title, creator_id, status) VALUES(:oid, 'Gate2 Topic', :uid, 'APPROVED') RETURNING id"),
        {"oid": ctx["offering_id"], "uid": ctx["advisor"]["id"]},
    )
    aid = db.scalar(
        text("INSERT INTO thesis_assignments(enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility) VALUES(:eid, :oid, :tid, :aid, 'ACTIVE', 'READY') RETURNING id"),
        {"eid": ctx["enrollment_id"], "oid": ctx["offering_id"], "tid": tid, "aid": ctx["advisor"]["id"]},
    )
    db.execute(
        text("INSERT INTO thesis_submissions(assignment_id, status, verified_by, verified_at) VALUES(:aid, 'VERIFIED', :uid, now())"),
        {"aid": aid, "uid": ctx["faculty"]["id"]},
    )
    db.execute(
        text("INSERT INTO advisor_evaluations(assignment_id, evaluator_id, score, rubric_json, defense_recommendation, status, submitted_at) VALUES(:aid, :uid, 9.0, '{}'::jsonb, 'READY', 'SUBMITTED', now())"),
        {"aid": aid, "uid": ctx["advisor"]["id"]},
    )

    # Create second READY student in same offering to test panel-member & advisor schedule conflicts!
    login(client, ctx["trainer"])
    post(
        client,
        "students",
        {
            "username": "test_sv2_s3",
            "email": "test_sv2_s3@example.org",
            "student_code": "TEST_SV2",
            "full_name": "Sinh viên Hai",
            "class_id": school["class"]["id"],
            "reason": "Ghi danh kiểm thử bảo vệ 2",
        },
    )
    preview_commit(
        client,
        "eligibility/import",
        {
            "offering_id": ctx["offering_id"],
            "rows": [{"student_code": "TEST_SV2", "status": "APPROVED", "reason": "Đạt điều kiện kiểm thử"}],
        },
    )
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": ctx["offering_id"], "rows": [{"student_code": "TEST_SV2"}]},
    )
    enr2_id = db.scalar(
        text(
            """SELECT e.id FROM course_enrollments e
            JOIN student_profiles sp ON sp.user_id=e.student_id
            WHERE e.offering_id=:oid AND sp.student_code='TEST_SV2'"""
        ),
        {"oid": ctx["offering_id"]},
    )
    tid2 = db.scalar(
        text("INSERT INTO thesis_topics(offering_id, title, creator_id, status) VALUES(:oid, 'Gate2 Topic 2', :uid, 'APPROVED') RETURNING id"),
        {"oid": ctx["offering_id"], "uid": ctx["advisor"]["id"]},
    )
    aid2 = db.scalar(
        text("INSERT INTO thesis_assignments(enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility) VALUES(:eid, :oid, :tid, :aid, 'ACTIVE', 'READY') RETURNING id"),
        {"eid": enr2_id, "oid": ctx["offering_id"], "tid": tid2, "aid": ctx["advisor"]["id"]},
    )
    extra_p1 = create_user("PANEL", faculty=ctx["faculty_id"])
    extra_p2 = create_user("PANEL", faculty=ctx["faculty_id"])
    for idx, uid in enumerate([extra_p1["id"], extra_p2["id"]], start=1):
        db.execute(
            text("INSERT INTO staff_profiles(user_id, staff_code, full_name, faculty_id) VALUES(:uid, :c, :fn, :fid)"),
            {"uid": uid, "c": f"STF_EX_{idx}", "fn": f"Extra P {idx}", "fid": ctx["faculty_id"]},
        )
    db.commit()

    login(client, ctx["faculty"])
    ts = now() + timedelta(days=3)
    panel1_id = client.post(
        "/api/v1/defense/panels",
        json={
            "offering_id": ctx["offering_id"],
            "name": "HĐ S3 01",
            "location": "P501",
            "session_at": ts.isoformat(),
            "member_ids": [
                {"staff_id": str(ctx["panel"][0]["id"]), "role": "CHAIR"},
                {"staff_id": str(ctx["panel"][1]["id"]), "role": "SECRETARY"},
                {"staff_id": str(ctx["panel"][2]["id"]), "role": "MEMBER"},
            ],
        },
    ).json()["data"]["id"]

    # Second panel sharing ctx["panel"][0] -> triggers panel member conflict for overlapping slot!
    panel2_id = client.post(
        "/api/v1/defense/panels",
        json={
            "offering_id": ctx["offering_id"],
            "name": "HĐ S3 02",
            "location": "P502",
            "session_at": ts.isoformat(),
            "member_ids": [
                {"staff_id": str(ctx["panel"][0]["id"]), "role": "CHAIR"},
                {"staff_id": str(extra_p1["id"]), "role": "SECRETARY"},
                {"staff_id": str(extra_p2["id"]), "role": "MEMBER"},
            ],
        },
    ).json()["data"]["id"]

    sched1 = client.post(
        "/api/v1/defense/schedules",
        json={
            "panel_id": panel1_id,
            "assignment_id": str(aid),
            "start_at": ts.isoformat(),
            "end_at": (ts + timedelta(hours=1)).isoformat(),
            "room": "P501",
        },
    )
    assert sched1.status_code == 201, sched1.text
    sched1_id = sched1.json()["data"]["id"]

    # Room / Student overlap -> 409 SCHEDULE_CONFLICT
    assert (
        client.post(
            "/api/v1/defense/schedules",
            json={
                "panel_id": panel1_id,
                "assignment_id": str(aid),
                "start_at": (ts + timedelta(minutes=15)).isoformat(),
                "end_at": (ts + timedelta(minutes=45)).isoformat(),
                "room": "P599",
            },
        ).status_code
        == 409
    )

    # Panel member overlap (panel2_id + sv2 + different room P502) -> 409 SCHEDULE_CONFLICT
    r_mem_conf = client.post(
        "/api/v1/defense/schedules",
        json={
            "panel_id": panel2_id,
            "assignment_id": str(aid2),
            "start_at": (ts + timedelta(minutes=15)).isoformat(),
            "end_at": (ts + timedelta(minutes=45)).isoformat(),
            "room": "P502",
        },
    )
    assert r_mem_conf.status_code == 409
    assert r_mem_conf.json()["error"]["code"] == "SCHEDULE_CONFLICT"

    # Gate 2: minutes required, then >= 3 CONFIRMED scores required unless POSTPONED
    assert client.patch(f"/api/v1/defense/schedules/{sched1_id}/close").json()["error"]["code"] == "MINUTES_REQUIRED"

    assert (
        client.post(
            f"/api/v1/defense/schedules/{sched1_id}/minutes",
            json={"conclusion": "PASS", "notes": "Đạt yêu cầu"},
        ).status_code
        == 201
    )

    # Only 2 confirmed scores -> blocked with INSUFFICIENT_COUNCIL_SCORES (409)
    for scorer in ctx["panel"][:2]:
        login(client, scorer)
        assert (
            client.post(
                f"/api/v1/defense/schedules/{sched1_id}/scores",
                json={
                    "rubric_items": [{"criterion_code": "CLO3.2", "criterion": "ND", "max_score": 10, "score": 8.0}],
                    "notes": "Tốt",
                    "confirm": True,
                },
            ).status_code
            == 201
        )
    login(client, ctx["faculty"])
    r_g2_fail = client.patch(f"/api/v1/defense/schedules/{sched1_id}/close")
    assert r_g2_fail.status_code == 409
    assert r_g2_fail.json()["error"]["code"] == "INSUFFICIENT_COUNCIL_SCORES"

    # Gate 3 partial check: even if DB status somehow were COMPLETED with 2/3 confirmed scores, recalculate stays INCOMPLETE!
    db.execute(text("UPDATE defense_schedules SET status='COMPLETED' WHERE id=:sid"), {"sid": sched1_id})
    db.commit()
    login(client, ctx["trainer"])
    r_inc = client.post("/api/v1/grades/recalculate", json={"enrollment_id": str(ctx["enrollment_id"])})
    assert r_inc.json()["data"][0]["grade_status"] == "INCOMPLETE"
    db.execute(text("UPDATE defense_schedules SET status='SCHEDULED' WHERE id=:sid"), {"sid": sched1_id})
    db.commit()

    # 3rd panelist confirms score -> Gate 2 close passes -> recalculate CALCULATED -> approve -> lock -> publish!
    login(client, ctx["panel"][2])
    assert (
        client.post(
            f"/api/v1/defense/schedules/{sched1_id}/scores",
            json={
                "rubric_items": [{"criterion_code": "CLO3.2", "criterion": "ND", "max_score": 10, "score": 8.5}],
                "notes": "Đạt",
                "confirm": True,
            },
        ).status_code
        == 201
    )
    login(client, ctx["faculty"])
    r_close = client.patch(f"/api/v1/defense/schedules/{sched1_id}/close")
    assert r_close.status_code == 200 and r_close.json()["data"]["status"] == "COMPLETED"

    login(client, ctx["trainer"])
    grade = client.post("/api/v1/grades/recalculate", json={"enrollment_id": str(ctx["enrollment_id"])}).json()["data"][0]
    assert grade["grade_status"] == "CALCULATED"
    gid = grade["id"]
    assert client.post(f"/api/v1/grades/{gid}/approve").status_code == 200
    assert client.post(f"/api/v1/grades/{gid}/lock").status_code == 200
    assert client.post(f"/api/v1/grades/{gid}/publish").status_code == 200

    # Gate 3 Enrollment status synced to COMPLETED!
    assert db.scalar(text("SELECT status FROM course_enrollments WHERE id=:eid"), {"eid": ctx["enrollment_id"]}) == "COMPLETED"

    # Appeal v2 below threshold (< 5.0) syncs course_enrollments.status -> FAILED!
    login(client, ctx["student"])
    app_id = client.post(
        f"/api/v1/grades/{gid}/appeals",
        json={"grade_type": "FINAL", "reason": "Đề nghị rà soát lại điểm"},
    ).json()["data"]["id"]

    login(client, ctx["trainer"])
    cr_id = client.patch(
        f"/api/v1/grade-appeals/{app_id}/resolve",
        json={"status": "ACCEPTED", "decision": "Chấp thuận xem xét"},
    ).json()["data"]["change_request_id"]
    r_app_v2 = client.post(
        f"/api/v1/grade-change-requests/{cr_id}/apply",
        json={
            "tt_score": 3.0,
            "advisor_score": 3.0,
            "council_score": 3.0,
        },
    )
    assert r_app_v2.status_code == 200, r_app_v2.text
    assert r_app_v2.json()["data"]["new_grade"]["passed"] is False
    assert db.scalar(text("SELECT status FROM course_enrollments WHERE id=:eid"), {"eid": ctx["enrollment_id"]}) == "FAILED"
