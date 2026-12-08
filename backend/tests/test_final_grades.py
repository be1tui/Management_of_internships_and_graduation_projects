from datetime import timedelta

from sqlalchemy import text

from app.core.security import now
from tests.test_academic import (
    approve_student,
    preview_commit,
    school,  # noqa: F401
)
from tests.test_auth import login


def test_final_grade_recalculate_and_lifecycle(client, db, create_user, school):  # noqa: F811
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
    training_id = school["trainer"]["id"]
    offering_id = school["offering"]["id"]
    advisor = create_user("LECTURER")
    advisor_id = advisor["id"]

    # Ensure ACTIVE grading policy exists for the offering
    existing_policy = db.scalar(
        text("SELECT id FROM grading_policies WHERE offering_id=:oid LIMIT 1"),
        {"oid": offering_id},
    )
    if existing_policy:
        db.execute(
            text("UPDATE grading_policies SET status='ACTIVE' WHERE id=:pid"),
            {"pid": existing_policy},
        )
    else:
        db.execute(
            text(
                """INSERT INTO grading_policies(offering_id, version, status)
                VALUES(:oid, 1, 'ACTIVE')"""
            ),
            {"oid": offering_id},
        )
    db.commit()

    # 1. Recalculate while incomplete
    login(client, school["trainer"])
    r_inc = client.post("/api/v1/grades/recalculate", json={"offering_id": offering_id})
    assert r_inc.status_code == 200
    items = r_inc.json()["data"]
    assert len(items) == 1
    grade_id = items[0]["id"]
    assert items[0]["grade_status"] == "INCOMPLETE"
    assert items[0]["final_display_score"] is None

    # Cannot approve INCOMPLETE grade
    assert (
        client.post(f"/api/v1/grades/{grade_id}/approve").json()["error"]["code"]
        == "GRADE_INCOMPLETE"
    )

    # 2. Seed approved internship grade (8.0), advisor evaluation (9.0), council scores (8.0, 9.0 -> avg 8.5)
    file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, mime_type, size_bytes, status)
            VALUES(:uid, 'test/fg_eval.pdf', :sha, 'application/pdf', 128, 'READY') RETURNING id"""
        ),
        {"uid": student_id, "sha": "a" * 64},
    )
    enterprise_id = db.scalar(
        text(
            """INSERT INTO enterprises(legal_name, tax_code, address, status)
            VALUES('FG Corp', '0109998887', 'HN', 'ACTIVE') RETURNING id"""
        )
    )
    req_id = db.scalar(
        text(
            """INSERT INTO external_company_requests(
                enrollment_id, enterprise_id, evidence_file_id, status
            ) VALUES(:eid, :cid, :fid, 'APPROVED') RETURNING id"""
        ),
        {"eid": enrollment_id, "cid": enterprise_id, "fid": file_id},
    )
    placement_id = db.scalar(
        text(
            """INSERT INTO internship_placements(
                enrollment_id, enterprise_id, source, request_id, start_date, end_date,
                status, faculty_approved_by, faculty_approved_at
            ) VALUES(:eid, :cid, 'EXTERNAL', :rid, :sd, :ed, 'ACTIVE', :uid, :ts) RETURNING id"""
        ),
        {
            "eid": enrollment_id,
            "cid": enterprise_id,
            "rid": req_id,
            "sd": now().date(),
            "ed": (now() + timedelta(days=60)).date(),
            "uid": training_id,
            "ts": now(),
        },
    )
    comp_eval_id = db.scalar(
        text(
            """INSERT INTO company_evaluations(
                placement_id, score, signed_file_id, status, verified_by, verified_at
            ) VALUES(:pid, 8.0, :fid, 'VERIFIED', :uid, :ts) RETURNING id"""
        ),
        {"pid": placement_id, "fid": file_id, "uid": training_id, "ts": now()},
    )
    db.execute(
        text(
            """INSERT INTO internship_grades(
                placement_id, company_evaluation_id, score, approver_id, status, approved_at
            ) VALUES(:pid, :ceid, 8.0, :uid, 'APPROVED', :ts)"""
        ),
        {"pid": placement_id, "ceid": comp_eval_id, "uid": training_id, "ts": now()},
    )

    panel_member3 = create_user("LECTURER")
    db.execute(
        text(
            """INSERT INTO staff_profiles(user_id, staff_code, faculty_id)
            VALUES(:u1, 'STF_FG1', :fid), (:u2, 'STF_FG2', :fid), (:u3, 'STF_FG3', :fid)
            ON CONFLICT (user_id) DO NOTHING"""
        ),
        {"u1": advisor_id, "u2": training_id, "u3": panel_member3["id"], "fid": school["faculties"][0]["id"]},
    )
    topic_id = db.scalar(
        text(
            """INSERT INTO thesis_topics(offering_id, title, creator_id, status)
            VALUES(:oid, 'Topic FG', :uid, 'APPROVED') RETURNING id"""
        ),
        {"oid": offering_id, "uid": advisor_id},
    )
    assignment_id = db.scalar(
        text(
            """INSERT INTO thesis_assignments(
                enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility
            ) VALUES(:eid, :oid, :tid, :aid, 'ACTIVE', 'READY') RETURNING id"""
        ),
        {
            "eid": enrollment_id,
            "oid": offering_id,
            "tid": topic_id,
            "aid": advisor_id,
        },
    )
    db.execute(
        text(
            """INSERT INTO advisor_evaluations(
                assignment_id, evaluator_id, score, rubric_json, defense_recommendation, status, submitted_at
            ) VALUES(:aid, :uid, 9.0, '{}'::jsonb, 'READY', 'SUBMITTED', :ts)"""
        ),
        {"aid": assignment_id, "uid": advisor_id, "ts": now()},
    )

    ts_start = now() + timedelta(days=1)
    panel_id = db.scalar(
        text(
            """INSERT INTO defense_panels(offering_id, name, session_at)
            VALUES(:oid, 'Panel FG', :ts) RETURNING id"""
        ),
        {"oid": offering_id, "ts": ts_start},
    )
    m1 = db.scalar(
        text(
            """INSERT INTO panel_members(panel_id, staff_id, role)
            VALUES(:pid, :uid, 'CHAIR') RETURNING id"""
        ),
        {"pid": panel_id, "uid": advisor_id},
    )
    m2 = db.scalar(
        text(
            """INSERT INTO panel_members(panel_id, staff_id, role)
            VALUES(:pid, :uid, 'MEMBER') RETURNING id"""
        ),
        {"pid": panel_id, "uid": training_id},
    )
    m3 = db.scalar(
        text(
            """INSERT INTO panel_members(panel_id, staff_id, role)
            VALUES(:pid, :uid, 'SECRETARY') RETURNING id"""
        ),
        {"pid": panel_id, "uid": panel_member3["id"]},
    )
    sched_id = db.scalar(
        text(
            """INSERT INTO defense_schedules(
                panel_id, assignment_id, start_at, end_at, room, status
            ) VALUES(:pid, :aid, :s, :e, 'P401', 'COMPLETED') RETURNING id"""
        ),
        {"pid": panel_id, "aid": assignment_id, "s": ts_start, "e": ts_start + timedelta(hours=1)},
    )
    db.execute(
        text(
            """INSERT INTO council_scores(schedule_id, member_id, final_score, status, submitted_at)
            VALUES(:sid, :m1, 8.0, 'CONFIRMED', :ts), (:sid, :m2, 8.5, 'CONFIRMED', :ts), (:sid, :m3, 9.0, 'CONFIRMED', :ts)"""
        ),
        {"sid": sched_id, "m1": m1, "m2": m2, "m3": m3, "ts": now()},
    )
    db.commit()

    # 3. Recalculate -> CALCULATED: datn = 9*0.4 + 8.5*0.6 = 8.7; final = 8*0.4 + 8.7*0.6 = 8.42 -> 8.4
    r_calc = client.post("/api/v1/grades/recalculate", json={"enrollment_id": str(enrollment_id)})
    assert r_calc.status_code == 200
    calc = r_calc.json()["data"][0]
    assert calc["id"] == grade_id
    assert calc["grade_status"] == "CALCULATED"
    assert float(calc["tt_score"]) == 8.0
    assert float(calc["advisor_score"]) == 9.0
    assert float(calc["council_score"]) == 8.5
    assert float(calc["datn_score"]) == 8.7
    assert float(calc["final_score"]) == 8.42
    assert float(calc["final_display_score"]) == 8.4
    assert calc["passed"] is True

    # List grades (TRAINING & FACULTY allowed; STUDENT forbidden)
    r_list = client.get(f"/api/v1/grades?offering_id={offering_id}")
    assert r_list.status_code == 200
    assert r_list.json()["meta"]["total"] == 1

    login(client, {"username": student_username})
    assert client.get("/api/v1/grades").status_code == 403

    # 4. Lifecycle: lock before approve -> 409; approve -> lock -> publish
    login(client, school["trainer"])
    assert client.post(f"/api/v1/grades/{grade_id}/lock").status_code == 409
    assert client.post(f"/api/v1/grades/{grade_id}/publish").status_code == 409

    r_app = client.post(f"/api/v1/grades/{grade_id}/approve")
    assert r_app.status_code == 200
    assert r_app.json()["data"]["grade_status"] == "APPROVED"

    r_lock = client.post(f"/api/v1/grades/{grade_id}/lock")
    assert r_lock.status_code == 200
    assert r_lock.json()["data"]["grade_status"] == "LOCKED"

    r_pub = client.post(f"/api/v1/grades/{grade_id}/publish")
    assert r_pub.status_code == 200
    assert r_pub.json()["data"]["grade_status"] == "PUBLISHED"
    assert r_pub.json()["data"]["published_at"] is not None

    # Recalculate skips PUBLISHED grade
    r_re2 = client.post("/api/v1/grades/recalculate", json={"offering_id": offering_id})
    assert r_re2.status_code == 200
    assert r_re2.json()["data"][0]["grade_status"] == "PUBLISHED"

    # Student sees published grade
    login(client, {"username": student_username})
    r_me = client.get("/api/v1/grades/me")
    assert r_me.status_code == 200
    assert r_me.json()["data"]["current"]["id"] == grade_id
    assert float(r_me.json()["data"]["current"]["final_display_score"]) == 8.4

    # Notification exists
    notif_count = db.scalar(
        text(
            "SELECT count(*) FROM notifications WHERE recipient_id=:sid AND type='GRADE_PUBLISHED'"
        ),
        {"sid": student_id},
    )
    assert notif_count == 1
