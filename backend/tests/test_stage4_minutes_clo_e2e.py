import hashlib
from datetime import timedelta

from sqlalchemy import text

from app.core.security import now
from app.modules.defenses.minutes_formatter import score_to_vietnamese_words
from app.modules.files import service as files_service
from tests.test_academic import approve_student, preview_commit, school  # noqa: F401
from tests.test_auth import PASSWORD, PASSWORD_HASH, login


def test_score_to_vietnamese_words():
    assert score_to_vietnamese_words(0) == "Không"
    assert score_to_vietnamese_words(8) == "Tám"
    assert score_to_vietnamese_words(8.5) == "Tám phẩy năm"
    assert score_to_vietnamese_words(8.25) == "Tám phẩy hai lăm"
    assert score_to_vietnamese_words(10.0) == "Mười"
    assert score_to_vietnamese_words(None) == "Chưa có điểm"


def _seed_file(db, owner_id, object_key: str, mime_type: str = "application/pdf", raw: bytes = b"%PDF-1.4"):
    return db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, :k, :sha, :name, :mime, :sz, 'READY', now()) RETURNING id"""
        ),
        {
            "uid": owner_id,
            "k": object_key,
            "sha": hashlib.sha256(f"{object_key}:{raw.decode(errors='ignore')}".encode()).hexdigest(),
            "name": object_key.rsplit("/", 1)[-1],
            "mime": mime_type,
            "sz": len(raw),
        },
    )


def test_full_vinh_swe30021_e2e_minutes_clo_report(client, db, create_user, school, monkeypatch):  # noqa: F811
    dummy_bytes = b"%PDF-1.4 full-e2e"
    monkeypatch.setattr(files_service, "checked_content", lambda row: dummy_bytes)

    approve_student(client, school)
    offering_id = school["offering"]["id"]
    faculty_id = school["faculties"][0]["id"]
    trainer = school["trainer"]

    db.execute(text("UPDATE course_offerings SET reviewer_required = true WHERE id = :oid"), {"oid": offering_id})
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
    enrollment_id = enr["enrollment_id"]
    student_id = enr["student_id"]
    db.execute(
        text("UPDATE users SET password_hash = :ph, status = 'ACTIVE' WHERE id = :uid"),
        {"ph": PASSWORD_HASH, "uid": student_id},
    )
    student = {"id": student_id, "username": enr["student_username"], "password": PASSWORD}

    faculty = create_user("FACULTY", faculty=faculty_id)
    enterprise_user = create_user("ENTERPRISE")
    advisor = create_user("LECTURER")
    reviewer = create_user("REVIEWER", faculty=faculty_id)
    chair = create_user("PANEL", faculty=faculty_id)
    secretary = create_user("PANEL", faculty=faculty_id)
    panel_reviewer = create_user("PANEL", faculty=faculty_id)

    for idx, uid in enumerate(
        [faculty["id"], advisor["id"], reviewer["id"], chair["id"], secretary["id"], panel_reviewer["id"]],
        start=1,
    ):
        db.execute(
            text(
                """INSERT INTO staff_profiles(user_id, staff_code, full_name, faculty_id)
                VALUES(:uid, :code, :fn, :fid) ON CONFLICT (user_id) DO NOTHING"""
            ),
            {"uid": uid, "code": f"STF_E2E_{idx}", "fn": f"Giảng viên E2E {idx}", "fid": faculty_id},
        )
    db.execute(
        text("INSERT INTO user_roles(user_id, role_id) SELECT :uid, id FROM roles WHERE code='ADVISOR' ON CONFLICT DO NOTHING"),
        {"uid": advisor["id"]},
    )
    db.commit()

    # 1. Training activates FOUR_COMPONENT policy (30/20/10/40)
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
    assert r_pol.status_code == 201, r_pol.text

    # 2. Seed PARTNER internship placement + Student dossier + Enterprise A1.1 -> Faculty approves 8.5
    eval_file_id = _seed_file(db, enterprise_user["id"], "e2e/a11.pdf", raw=dummy_bytes)
    tt_report_id = _seed_file(db, student_id, "e2e/tt_report.pdf", raw=dummy_bytes)
    ev_file_id = _seed_file(db, student_id, "e2e/tt_ev.pdf", raw=dummy_bytes)
    docx_id = _seed_file(
        db,
        student_id,
        "e2e/proposal.docx",
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        raw=dummy_bytes,
    )
    thesis_pdf_id = _seed_file(db, student_id, "e2e/thesis.pdf", raw=dummy_bytes)

    ent_id = db.scalar(
        text("INSERT INTO enterprises(legal_name, tax_code, address, status) VALUES('Vinh E2E Corp', '0109988776', 'Vinh', 'ACTIVE') RETURNING id")
    )
    db.execute(
        text("INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active) VALUES(:eid, :uid, 'SUPERVISOR', TRUE)"),
        {"eid": ent_id, "uid": enterprise_user["id"]},
    )
    part_id = db.scalar(
        text("INSERT INTO enterprise_partnerships(enterprise_id, reference_no, valid_from, valid_to, status, verified_by, verified_at) VALUES(:eid, 'MOU-E2E', CURRENT_DATE - 30, CURRENT_DATE + 365, 'ACTIVE', :uid, now()) RETURNING id"),
        {"eid": ent_id, "uid": faculty["id"]},
    )
    post_id = db.scalar(
        text("INSERT INTO internship_postings(partnership_id, title, position_name, quota, due_at, status, published_at, moderated_by) VALUES(:pid, 'E2E Intern', 'SWE Intern', 5, now() + interval '30 days', 'PUBLISHED', now(), :uid) RETURNING id"),
        {"pid": part_id, "uid": faculty["id"]},
    )
    cv_id = db.scalar(
        text("INSERT INTO student_cvs(student_id, file_id, version, visibility) VALUES(:sid, :fid, 1, 'APPLICATION_ONLY') RETURNING id"),
        {"sid": student_id, "fid": tt_report_id},
    )
    app_id = db.scalar(
        text("INSERT INTO internship_applications(posting_id, enrollment_id, cv_id, status, student_confirmed_at, decided_at) VALUES(:pid, :eid, :cid, 'CONFIRMED_BY_FACULTY', now(), now()) RETURNING id"),
        {"pid": post_id, "eid": enrollment_id, "cid": cv_id},
    )
    placement_id = db.scalar(
        text("INSERT INTO internship_placements(enrollment_id, enterprise_id, source, application_id, start_date, end_date, status, faculty_approved_by, faculty_approved_at) VALUES(:eid, :cid, 'PARTNER', :aid, CURRENT_DATE, CURRENT_DATE + 45, 'ACTIVE', :uid, now()) RETURNING id"),
        {"eid": enrollment_id, "cid": ent_id, "aid": app_id, "uid": faculty["id"]},
    )
    db.commit()

    # Track 1 (PARTNER TT) + Track 2 (Proposal -> Approval -> Weekly -> Thesis Final) in parallel
    login(client, enterprise_user)
    a11_items = [
        {"criterion_code": "CLO1.1", "criterion": f"Nhiệm vụ {i}", "max_score": 1.0, "score": 1.0, "achieved": True, "clo_required": True}
        for i in range(1, 7)
    ] + [
        {"criterion_code": "CLO1.2", "criterion": f"Nội quy {i}", "max_score": 1.0, "score": 1.0 if i <= 3 else 0.0, "achieved": i <= 3}
        for i in range(1, 5)
    ]
    r_ce = client.post(
        f"/api/v1/internship-placements/{placement_id}/evaluation",
        json={
            "score": 9.0,
            "signed_file_id": str(eval_file_id),
            "evaluator_notes": "Hoàn thành tốt các nhiệm vụ thực tập",
            "rubric_items": a11_items,
        },
    )
    assert r_ce.status_code == 201, r_ce.text

    login(client, student)
    # Student submits TT dossier
    placement_detail = client.get("/api/v1/internship-placements", params={"scope": "student"}).json()["data"][0]
    r_tt_sub = client.post(
        f"/api/v1/internship-placements/{placement_id}/final-submission",
        json={
            "expected_revision": placement_detail["revision"],
            "report_file_id": str(tt_report_id),
            "evidences": [{"evidence_type": "PHOTO", "file_id": str(ev_file_id), "description": "Minh chứng E2E"}],
        },
    )
    assert r_tt_sub.status_code == 201, r_tt_sub.text

    # Student submits topic proposal -> Advisor & Faculty approve -> Weekly -> Final Thesis
    prop = client.post(
        "/api/v1/thesis/proposals",
        json={
            "advisor_id": str(advisor["id"]),
            "proposed_title": "Nền tảng quản lý học phần tích hợp SWE30021",
            "objectives": "Hoàn thiện hệ thống ĐH Vinh",
            "scope": "Toàn trường ĐH Vinh",
            "docx_file_id": str(docx_id),
            "submit_now": True,
        },
    ).json()["data"]

    login(client, advisor)
    assert client.patch(f"/api/v1/thesis/proposals/{prop['id']}/advisor-review", json={"decision": "ADVISOR_APPROVED"}).status_code == 200

    login(client, faculty)
    aid = client.patch(f"/api/v1/thesis/proposals/{prop['id']}/faculty-approve", json={"decision": "FACULTY_APPROVED"}).json()["data"]["assignment_id"]

    # Faculty verifies TT submission & evaluation -> approves TT grade = 8.5
    p_refreshed = client.get("/api/v1/internship-placements", params={"scope": "faculty"}).json()["data"][0]
    tt_sub_id = p_refreshed["submission"]["id"]
    sub_rev = p_refreshed["submission"]["revision"]
    ev_id = p_refreshed["company_evaluation"]["id"]
    ev_rev = p_refreshed["company_evaluation"]["revision"]
    assert client.patch(
        f"/api/v1/internship-submissions/{tt_sub_id}/verify",
        json={"decision": "VERIFIED", "expected_revision": sub_rev, "reason": "Hồ sơ thực tập hợp lệ"},
    ).status_code == 200
    p_after_sub = client.get("/api/v1/internship-placements", params={"scope": "faculty"}).json()["data"][0]
    assert client.patch(
        f"/api/v1/company-evaluations/{ev_id}/verify",
        json={
            "decision": "VERIFIED",
            "expected_revision": ev_rev,
            "expected_submission_revision": p_after_sub["submission"]["revision"],
            "reason": "Khớp phiếu điểm cơ sở",
            "score": "8.5",
            "evaluator_name": "Trưởng phòng Kỹ thuật",
        },
    ).status_code == 200
    p_after_ver = client.get("/api/v1/internship-placements", params={"scope": "faculty"}).json()["data"][0]
    assert client.post(
        f"/api/v1/internship-placements/{placement_id}/grade",
        json={
            "score": "8.5",
            "reason": "Phê duyệt điểm Thực tập A1.1 chuẩn 8.5",
            "expected_revision": p_after_ver["revision"],
            "expected_policy_revision": p_after_ver["grading_policy"]["revision"],
        },
    ).status_code == 201

    # Track 2 final thesis -> Faculty verifies -> Advisor A1.2 (9.0) -> Reviewer A2.1 (8.0)
    login(client, student)
    sub_id = client.post(f"/api/v1/thesis/assignments/{aid}/submissions", json={"report_file_id": str(thesis_pdf_id)}).json()["data"]["id"]

    login(client, faculty)
    assert client.patch(f"/api/v1/thesis/submissions/{sub_id}/verify", json={"decision": "VERIFIED", "reason": "Quyển đạt"}).status_code == 200

    login(client, advisor)
    assert (
        client.post(
            f"/api/v1/thesis/assignments/{aid}/advisor-evaluation",
            json={
                "defense_recommendation": "READY",
                "comments": "Sản phẩm và báo cáo đạt CLO",
                "rubric_items": [
                    {"criterion_code": "CLO2.2", "criterion": "Độ sâu", "max_score": 2.0, "score": 1.8},
                    {"criterion_code": "CLO2.3", "criterion": "Thái độ", "max_score": 1.0, "score": 0.9},
                    {"criterion_code": "CLO2.4", "criterion": "Tiến độ", "max_score": 1.0, "score": 0.9},
                    {"criterion_code": "CLO3.4", "criterion": "Nhóm", "max_score": 1.0, "score": 0.9},
                    {"criterion_code": "CLO2.5", "criterion": "Sản phẩm", "max_score": 2.0, "score": 1.8},
                    {"criterion_code": "CLO4.2", "criterion": "Báo cáo", "max_score": 1.0, "score": 0.9},
                    {"criterion_code": "CLO4.3", "criterion": "Thuật ngữ", "max_score": 1.0, "score": 0.9},
                    {"criterion_code": "CLO4.4", "criterion": "Logic", "max_score": 1.0, "score": 0.9},
                ],
            },
        ).status_code
        == 201
    )

    login(client, faculty)
    ra_id = client.post("/api/v1/reviewer-assignments", json={"assignment_id": aid, "reviewer_id": str(reviewer["id"])}).json()["data"]["id"]
    login(client, reviewer)
    assert (
        client.post(
            f"/api/v1/reviewer-assignments/{ra_id}/evaluation",
            json={
                "conclusion": "ACCEPT",
                "comments": "Đồng ý bảo vệ. Hỏi kiến trúc DB?",
                "rubric_items": [
                    {"criterion_code": "CLO3.3", "criterion": "Nội dung", "max_score": 2.0, "score": 1.6},
                    {"criterion_code": "CLO4.3", "criterion": "Ý nghĩa", "max_score": 2.0, "score": 1.6},
                    {"criterion_code": "CLO4.4", "criterion": "Kết cấu", "max_score": 2.0, "score": 1.6},
                    {"criterion_code": "CLO4.5", "criterion": "Thể thức", "max_score": 2.0, "score": 1.6},
                    {"criterion_code": "CLO4.6", "criterion": "Chất lượng", "max_score": 2.0, "score": 1.6},
                ],
            },
        ).status_code
        == 201
    )

    # 3. Hard Gate 1 READY -> Defense Panel + Schedule -> 3 blind scores A2.2 (8.0, 8.5, 9.0 -> avg 8.5) -> Minutes -> Close
    login(client, faculty)
    assert client.patch(
        f"/api/v1/thesis/assignments/{aid}/defense-eligibility",
        json={"defense_eligibility": "READY", "reason": "Đủ 4 điều kiện"},
    ).status_code == 200

    ts_start = now() + timedelta(days=5)
    panel = client.post(
        "/api/v1/defense/panels",
        json={
            "offering_id": offering_id,
            "name": "HĐ CNTT E2E",
            "location": "Nhà B1",
            "session_at": ts_start.isoformat(),
            "member_ids": [
                {"staff_id": str(chair["id"]), "role": "CHAIR"},
                {"staff_id": str(secretary["id"]), "role": "SECRETARY"},
                {"staff_id": str(panel_reviewer["id"]), "role": "REVIEWER"},
            ],
        },
    ).json()["data"]
    sched_id = client.post(
        "/api/v1/defense/schedules",
        json={
            "panel_id": panel["id"],
            "assignment_id": aid,
            "start_at": ts_start.isoformat(),
            "end_at": (ts_start + timedelta(minutes=45)).isoformat(),
            "room": "B1-305",
        },
    ).json()["data"]["id"]

    for scorer, pts in zip([chair, secretary, panel_reviewer], [1.6, 1.7, 1.8], strict=True):
        login(client, scorer)
        assert (
            client.post(
                f"/api/v1/defense/schedules/{sched_id}/scores",
                json={
                    "rubric_items": [
                        {"criterion_code": "CLO3.2", "criterion": "Trình bày", "max_score": 2.0, "score": pts},
                        {"criterion_code": "CLO3.3", "criterion": "Trả lời", "max_score": 2.0, "score": pts},
                        {"criterion_code": "CLO4.6", "criterion": "Sản phẩm", "max_score": 2.0, "score": pts},
                        {"criterion_code": "CLO4.7", "criterion": "Thái độ", "max_score": 2.0, "score": pts},
                        {"criterion_code": "CLO4.8", "criterion": "Định hướng", "max_score": 2.0, "score": pts},
                    ],
                    "notes": "Bảo vệ thuyết phục",
                    "confirm": True,
                },
            ).status_code
            == 201
        )

    login(client, secretary)
    assert (
        client.post(
            f"/api/v1/defense/schedules/{sched_id}/minutes",
            json={"conclusion": "PASS", "notes": "Hội đồng nhất trí thông qua với điểm 8.5"},
        ).status_code
        == 201
    )
    login(client, chair)
    assert client.patch(f"/api/v1/defense/schedules/{sched_id}/close").json()["data"]["status"] == "COMPLETED"

    # 4. Official Defense Minutes Mẫu 17
    r_min = client.get(f"/api/v1/defense/schedules/{sched_id}/official-minutes")
    assert r_min.status_code == 200, r_min.text
    official = r_min.json()["data"]
    assert official["template_code"] == "MAU_17_DHV"
    assert official["average_score"] == 8.5
    assert official["average_score_words"] == "Tám phẩy năm"
    assert len(official["members"]) == 3
    assert len(official["signatures"]) == 4

    # 5. Recalculate (with CLO aggregation) -> Approve -> Lock -> Publish -> Enrollment COMPLETED
    login(client, trainer)
    g = client.post("/api/v1/grades/recalculate", json={"enrollment_id": str(enrollment_id)}).json()["data"][0]
    assert float(g["final_display_score"]) == 8.6
    assert g["letter_grade"] == "A"
    assert float(g["gpa_4"]) == 4.0
    assert g["passed"] is True
    assert "CLO2.2" in g["clo_scores_json"]["clos"]
    assert "CLO3.2" in g["clo_scores_json"]["clos"]
    assert g["clo_scores_json"]["overall_attainment_pct"] > 75.0

    gid = g["id"]
    assert client.post(f"/api/v1/grades/{gid}/approve").status_code == 200
    assert client.post(f"/api/v1/grades/{gid}/lock").status_code == 200
    assert client.post(f"/api/v1/grades/{gid}/publish").status_code == 200
    assert db.scalar(text("SELECT status FROM course_enrollments WHERE id=:eid"), {"eid": enrollment_id}) == "COMPLETED"

    # 6. Appeal + v2 Apply -> Student views v2 current + v1 history
    login(client, student)
    appeal_id = client.post(f"/api/v1/grades/{gid}/appeals", json={"grade_type": "FINAL", "reason": "Phúc khảo GVPB"}).json()["data"]["id"]
    login(client, trainer)
    cr_id = client.patch(f"/api/v1/grade-appeals/{appeal_id}/resolve", json={"status": "ACCEPTED", "decision": "Chấp thuận"}).json()["data"]["change_request_id"]
    r_v2 = client.post(f"/api/v1/grade-change-requests/{cr_id}/apply", json={"reviewer_score": 9.0})
    assert r_v2.status_code == 200, r_v2.text
    assert r_v2.json()["data"]["new_grade"]["version"] == 2

    login(client, student)
    r_me = client.get("/api/v1/grades/me").json()["data"]
    assert r_me["current"]["version"] == 2
    assert len(r_me["history"]) == 1

    # 7. CLO/PLO JSON Report + UTF-8 BOM CSV Export
    login(client, faculty)
    r_clo = client.get("/api/v1/reports/clo-plo", params={"offering_id": offering_id})
    assert r_clo.status_code == 200, r_clo.text
    clo_data = r_clo.json()["data"]
    assert clo_data["total_students"] == 1
    assert len(clo_data["clo_summary"]) >= 8
    assert len(clo_data["plo_summary"]) >= 4

    r_csv = client.get("/api/v1/reports/clo-plo.csv", params={"offering_id": offering_id})
    assert r_csv.status_code == 200
    assert r_csv.content.startswith(b"\xef\xbb\xbf")
    assert "TEST_SV" in r_csv.content.decode("utf-8-sig")
