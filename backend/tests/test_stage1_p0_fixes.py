import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from app.core.security import now
from app.modules.files import service as files_service
from app.modules.theses.schemas import RubricItemInput
from tests.test_academic import post, preview_commit, school  # noqa: F401
from tests.test_auth import login


def test_rubric_item_input_supports_unified_and_legacy_formats():
    # Direct points + CLO code
    p1 = RubricItemInput(
        criterion_code="CLO2.2",
        criterion="Xây dựng đề cương và giải pháp",
        max_score=2.0,
        score=1.75,
        clo_required=True,
        comment="Tốt",
    )
    assert p1.criterion == "Xây dựng đề cương và giải pháp"
    assert p1.score == 1.75
    assert p1.max_score == 2.0

    # Legacy weighted format (label + weight + raw_score)
    p2 = RubricItemInput(
        criterion_code="TECHNICAL",
        label="Chất lượng kỹ thuật",
        weight=0.45,
        raw_score=8.0,
    )
    assert p2.criterion == "Chất lượng kỹ thuật"
    assert p2.max_score == 4.5
    assert p2.score == 3.6

    # Binary achieved format (A1.1)
    p3 = RubricItemInput(
        criterion_code="CLO1.1",
        criterion="Thực hiện đúng quy trình",
        max_score=1.0,
        achieved=True,
        clo_required=True,
    )
    assert p3.score == 1.0
    p4 = RubricItemInput(
        criterion_code="CLO1.2",
        criterion="Kỷ luật lao động",
        max_score=1.0,
        achieved=False,
    )
    assert p4.score == 0.0

    # Score above max_score rejected
    with pytest.raises(ValidationError):
        RubricItemInput(criterion="Test", max_score=2.0, score=2.5)


def test_partner_internship_submission_and_grade_approval_flow(
    client, db, create_user, school, monkeypatch  # noqa: F811
):
    from tests.test_academic import approve_student

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    enrollment_row = (
        db.execute(
            text(
                """SELECT e.id, e.student_id, u.username AS student_username
                FROM course_enrollments e
                JOIN student_profiles s ON s.user_id=e.student_id
                JOIN users u ON u.id=e.student_id
                WHERE e.offering_id=:oid AND s.student_code='TEST_SV'"""
            ),
            {"oid": school["offering"]["id"]},
        )
        .mappings()
        .one()
    )
    enrollment_id = enrollment_row["id"]
    student_id = enrollment_row["student_id"]
    student_username = enrollment_row["student_username"]
    fac_id = school["faculties"][0]["id"]

    faculty = create_user("FACULTY", faculty=fac_id)
    mentor = create_user("ENTERPRISE")

    # Active grading policy
    login(client, school["trainer"])
    post(client, "policies", {"offering_id": school["offering"]["id"], "activate": True})

    # Seed PARTNER enterprise + partnership + posting + application (CONFIRMED_BY_FACULTY) + ACTIVE placement
    ent_id = db.scalar(
        text(
            """INSERT INTO enterprises(legal_name, tax_code, address, status)
            VALUES('Partner Tech JSC', '0107776665', 'Vinh', 'ACTIVE') RETURNING id"""
        )
    )
    db.execute(
        text(
            """INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active)
            VALUES(:eid, :uid, 'SUPERVISOR', TRUE)"""
        ),
        {"eid": ent_id, "uid": mentor["id"]},
    )
    partnership_id = db.scalar(
        text(
            """INSERT INTO enterprise_partnerships(
                enterprise_id, reference_no, valid_from, valid_to, status, verified_by, verified_at
            ) VALUES(:eid, 'MOU-P0-01', CURRENT_DATE - 30, CURRENT_DATE + 365, 'ACTIVE', :fid, now()) RETURNING id"""
        ),
        {"eid": ent_id, "fid": faculty["id"]},
    )
    posting_id = db.scalar(
        text(
            """INSERT INTO internship_postings(
                partnership_id, title, position_name, quota, due_at, status, published_at, moderated_by
            ) VALUES(:pid, 'Thực tập backend', 'Backend Intern', 5, now() + interval '30 days', 'PUBLISHED', now(), :fid) RETURNING id"""
        ),
        {"pid": partnership_id, "fid": faculty["id"]},
    )

    dummy_bytes = b"%PDF-1.4 test"
    dummy_sha = hashlib.sha256(dummy_bytes).hexdigest()
    cv_file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, 'test/partner_cv.pdf', :sha, 'cv.pdf', 'application/pdf', :sz, 'READY', now()) RETURNING id"""
        ),
        {"uid": student_id, "sha": dummy_sha, "sz": len(dummy_bytes)},
    )
    cv_id = db.scalar(
        text(
            """INSERT INTO student_cvs(student_id, file_id, version, visibility)
            VALUES(:sid, :fid, 1, 'APPLICATION_ONLY') RETURNING id"""
        ),
        {"sid": student_id, "fid": cv_file_id},
    )
    app_id = db.scalar(
        text(
            """INSERT INTO internship_applications(
                posting_id, enrollment_id, cv_id, status, student_confirmed_at, decided_at
            ) VALUES(:pid, :eid, :cid, 'CONFIRMED_BY_FACULTY', now(), now()) RETURNING id"""
        ),
        {"pid": posting_id, "eid": enrollment_id, "cid": cv_id},
    )
    placement_id = db.scalar(
        text(
            """INSERT INTO internship_placements(
                enrollment_id, enterprise_id, source, application_id, start_date, end_date,
                status, faculty_approved_by, faculty_approved_at
            ) VALUES(:eid, :cid, 'PARTNER', :aid, :sd, :ed, 'ACTIVE', :fid, :ts) RETURNING id"""
        ),
        {
            "eid": enrollment_id,
            "cid": ent_id,
            "aid": app_id,
            "sd": now().date(),
            "ed": (now() + timedelta(days=60)).date(),
            "fid": faculty["id"],
            "ts": now(),
        },
    )

    eval_file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, 'test/partner_eval.pdf', :sha, 'eval.pdf', 'application/pdf', :sz, 'READY', now()) RETURNING id"""
        ),
        {"uid": mentor["id"], "sha": dummy_sha, "sz": len(dummy_bytes)},
    )
    report_file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, 'test/partner_report.pdf', :sha, 'report.pdf', 'application/pdf', :sz, 'READY', now()) RETURNING id"""
        ),
        {"uid": student_id, "sha": dummy_sha, "sz": len(dummy_bytes)},
    )
    ev_file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
            VALUES(:uid, 'test/partner_ev.pdf', :sha, 'ev.pdf', 'application/pdf', :sz, 'READY', now()) RETURNING id"""
        ),
        {"uid": student_id, "sha": dummy_sha, "sz": len(dummy_bytes)},
    )
    db.commit()

    monkeypatch.setattr(files_service, "checked_content", lambda row: dummy_bytes)

    # 1. Enterprise lists scope=enterprise and submits evaluation
    login(client, mentor)
    ent_list = client.get("/api/v1/internship-placements", params={"scope": "enterprise"})
    assert ent_list.status_code == 200
    assert ent_list.json()["meta"]["total"] == 1
    assert ent_list.json()["data"][0]["id"] == str(placement_id)

    ev_res = client.post(
        f"/api/v1/internship-placements/{placement_id}/evaluation",
        json={
            "score": "8.75",
            "evaluator_notes": "Sinh viên thực hiện tốt cả 2 nhiệm vụ tại doanh nghiệp",
            "signed_file_id": str(eval_file_id),
        },
    )
    assert ev_res.status_code == 201, ev_res.text
    assert ev_res.json()["data"]["status"] == "SUBMITTED"

    # 2. Student submits final internship dossier WITHOUT duplicate evaluation_file_id
    login(client, {"username": student_username})
    stu_placement = client.get("/api/v1/internship-placements", params={"scope": "student"}).json()[
        "data"
    ][0]
    assert stu_placement["company_evaluation"]["status"] == "SUBMITTED"
    assert stu_placement["company_evaluation"]["score"] is None

    sub_res = client.post(
        f"/api/v1/internship-placements/{placement_id}/final-submission",
        json={
            "expected_revision": stu_placement["revision"],
            "report_file_id": str(report_file_id),
            "evidences": [{"evidence_type": "CERTIFICATE", "file_id": str(ev_file_id)}],
        },
    )
    assert sub_res.status_code == 201, sub_res.text
    sub_data = sub_res.json()["data"]
    assert sub_data["status"] == "SUBMITTED"

    # 3. Faculty verifies submission, verifies PARTNER company evaluation (SUBMITTED -> VERIFIED), and approves grade
    login(client, faculty)
    fac_sub = client.get("/api/v1/internship-placements", params={"scope": "faculty"}).json()[
        "data"
    ][0]["submission"]
    ver_res = client.patch(
        f"/api/v1/internship-submissions/{fac_sub['id']}/verify",
        json={
            "decision": "VERIFIED",
            "expected_revision": fac_sub["revision"],
            "reason": "Đầy đủ báo cáo, minh chứng và phiếu đánh giá DN đối tác",
        },
    )
    assert ver_res.status_code == 200, ver_res.text

    fac_after_sub = client.get("/api/v1/internship-placements", params={"scope": "faculty"}).json()[
        "data"
    ][0]
    ver_eval = client.patch(
        f"/api/v1/company-evaluations/{fac_after_sub['company_evaluation']['id']}/verify",
        json={
            "decision": "VERIFIED",
            "score": "8.75",
            "evaluator_name": "Nguyễn Văn Mentor",
            "reason": "Đối chiếu phiếu đánh giá doanh nghiệp đối tác",
            "expected_revision": fac_after_sub["company_evaluation"]["revision"],
            "expected_submission_revision": fac_after_sub["submission"]["revision"],
        },
    )
    assert ver_eval.status_code == 200, ver_eval.text

    fac_placement = client.get("/api/v1/internship-placements", params={"scope": "faculty"}).json()[
        "data"
    ][0]
    grade_res = client.post(
        f"/api/v1/internship-placements/{placement_id}/grade",
        json={
            "score": "8.75",
            "reason": "Phê duyệt điểm thực tập doanh nghiệp liên kết",
            "expected_revision": fac_placement["revision"],
            "expected_policy_revision": fac_placement["grading_policy"]["revision"],
        },
    )
    assert grade_res.status_code == 201, grade_res.text
    assert grade_res.json()["data"]["status"] == "APPROVED"
    assert float(grade_res.json()["data"]["score"]) == 8.75


def test_grade_change_request_returns_scores_and_recalculate_skips_withdrawn(
    client, db, school  # noqa: F811
):
    from tests.test_academic import approve_student

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    enrollment_row = (
        db.execute(
            text(
                """SELECT e.id, u.username AS student_username
                FROM course_enrollments e
                JOIN student_profiles s ON s.user_id=e.student_id
                JOIN users u ON u.id=e.student_id
                WHERE e.offering_id=:oid AND s.student_code='TEST_SV'"""
            ),
            {"oid": school["offering"]["id"]},
        )
        .mappings()
        .one()
    )
    enrollment_id = enrollment_row["id"]
    student_username = enrollment_row["student_username"]
    trainer_id = school["trainer"]["id"]

    login(client, school["trainer"])
    post(client, "policies", {"offering_id": school["offering"]["id"], "activate": True})

    grade_v1_id = db.scalar(
        text(
            """INSERT INTO final_grades(
                enrollment_id, policy_version, policy_snapshot,
                tt_score, advisor_score, council_score, datn_score,
                final_score, final_display_score, is_current, version,
                grade_status, calculated_at, approved_by, approved_at,
                locked_by, locked_at, published_at
            ) VALUES(
                :eid, 1,
                '{"weight_tt": 0.4, "weight_datn": 0.6, "advisor_weight": 0.4, "council_weight": 0.6, "policy_json": {"digits": 1, "round_mode": "ROUND_HALF_UP", "min_pass_final": 5.0, "appeal_window_days": 7}}'::jsonb,
                8.0, 8.5, 7.5, 7.9, 7.94, 7.9, TRUE, 1,
                'PUBLISHED', now(), :uid, now(), :uid, now(), now()
            ) RETURNING id"""
        ),
        {"eid": enrollment_id, "uid": trainer_id},
    )
    db.commit()

    # Submit & accept appeal -> change request includes old_scores & proposed_scores
    login(client, {"username": student_username})
    app_res = client.post(
        f"/api/v1/grades/{grade_v1_id}/appeals",
        json={"grade_type": "FINAL", "reason": "Đề nghị phúc khảo điểm hội đồng bảo vệ"},
    )
    assert app_res.status_code == 201
    appeal_id = app_res.json()["data"]["id"]

    login(client, school["trainer"])
    res_acc = client.patch(
        f"/api/v1/grade-appeals/{appeal_id}/resolve",
        json={"status": "ACCEPTED", "decision": "Chấp thuận rà soát điểm"},
    )
    assert res_acc.status_code == 200

    cr_list = client.get(f"/api/v1/grade-change-requests?offering_id={school['offering']['id']}")
    assert cr_list.status_code == 200
    cr_item = cr_list.json()["data"][0]
    assert float(cr_item["old_scores"]["tt_score"]) == 8.0
    assert float(cr_item["old_scores"]["advisor_score"]) == 8.5
    assert float(cr_item["old_scores"]["council_score"]) == 7.5
    assert float(cr_item["old_scores"]["final_display_score"]) == 7.9
    assert float(cr_item["proposed_scores"]["final_display_score"]) == 7.9

    # Mark enrollment WITHDRAWN -> recalculate does not crash on invalid enum and skips it
    db.execute(
        text("UPDATE course_enrollments SET status='WITHDRAWN' WHERE id=:eid"),
        {"eid": enrollment_id},
    )
    db.commit()
    recalc_offering = client.post(
        "/api/v1/grades/recalculate", json={"offering_id": school["offering"]["id"]}
    )
    assert recalc_offering.status_code == 404
    recalc_all = client.post("/api/v1/grades/recalculate", json={})
    assert recalc_all.status_code == 200
    assert recalc_all.json()["data"] == []


def test_council_schedule_dto_exposes_staff_id_and_rubric_items(client, db, create_user, school):  # noqa: F811
    from tests.test_academic import approve_student

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    enrollment_id = db.scalar(
        text("SELECT id FROM course_enrollments WHERE offering_id=:oid LIMIT 1"),
        {"oid": school["offering"]["id"]},
    )
    fac_id = school["faculties"][0]["id"]
    faculty = create_user("FACULTY", faculty=fac_id)
    adv = create_user("ADVISOR", faculty=fac_id)
    chair = create_user("PANEL", faculty=fac_id)
    login(client, school["trainer"])
    for idx, u in enumerate((adv, chair), start=1):
        post(
            client,
            "staff",
            {
                "user_id": str(u["id"]),
                "staff_code": f"P0{idx}",
                "full_name": f"Cán bộ P0{idx}",
                "faculty_id": fac_id,
                "reason": "Tạo hồ sơ cán bộ kiểm thử P0",
            },
        )
    tid = db.scalar(
        text(
            "INSERT INTO thesis_topics(offering_id, title, creator_id, status) VALUES(:oid, 'Đề tài P0', :uid, 'APPROVED') RETURNING id"
        ),
        {"oid": school["offering"]["id"], "uid": adv["id"]},
    )
    aid = db.scalar(
        text(
            """INSERT INTO thesis_assignments(enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility)
            VALUES(:eid, :oid, :tid, :aid, 'ACTIVE', 'READY') RETURNING id"""
        ),
        {"eid": enrollment_id, "oid": school["offering"]["id"], "tid": tid, "aid": adv["id"]},
    )
    db.commit()

    login(client, faculty)
    now_dt = datetime.now(timezone.utc) + timedelta(days=2)
    panel = client.post(
        "/api/v1/defense/panels",
        json={
            "offering_id": school["offering"]["id"],
            "name": "HĐ P0",
            "location": "P101",
            "session_at": now_dt.isoformat(),
            "member_ids": [{"staff_id": str(chair["id"]), "role": "CHAIR"}],
        },
    ).json()["data"]
    sched = client.post(
        "/api/v1/defense/schedules",
        json={
            "panel_id": panel["id"],
            "assignment_id": str(aid),
            "start_at": now_dt.isoformat(),
            "end_at": (now_dt + timedelta(hours=1)).isoformat(),
            "room": "P101",
        },
    ).json()["data"]

    login(client, chair)
    sc = client.post(
        f"/api/v1/defense/schedules/{sched['id']}/scores",
        json={
            "rubric_items": [
                {"criterion_code": "CLO3.2", "criterion": "Thuyết trình", "max_score": 2.0, "score": 1.8},
                {"criterion_code": "CLO4.6", "criterion": "Trả lời câu hỏi", "max_score": 2.0, "score": 1.9},
            ],
            "notes": "Tốt",
            "confirm": True,
        },
    )
    assert sc.status_code == 201, sc.text

    listed = client.get("/api/v1/defense/schedules", params={"scope": "council"}).json()["data"][0]
    score_entry = listed["scores"][0]
    assert score_entry["staff_id"] == str(chair["id"])
    assert len(score_entry["rubric_items"]) == 2
    assert score_entry["rubric_items"][0]["criterion_code"] == "CLO3.2"
    assert float(score_entry["rubric_items"][0]["score"]) == 1.8
