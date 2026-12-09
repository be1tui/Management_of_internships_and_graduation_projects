from datetime import timedelta
from uuid import uuid4

from sqlalchemy import text

from app.core.security import now
from tests.test_academic import approve_student, preview_commit, school  # noqa: F401
from tests.test_auth import PASSWORD, login


def _seed_offering_records(
    db,
    *,
    offering_id: str,
    faculty_id: str,
    student_id: str,
    advisor_id: str,
    reviewer_id: str,
    panel_staff_ids: list[str],
    enterprise_id: str,
    policy_id: str,
    prefix: str,
):
    enr_id = db.scalar(
        text("SELECT id FROM course_enrollments WHERE offering_id=:oid AND student_id=:sid"),
        {"oid": offering_id, "sid": student_id},
    )
    if enr_id is None:
        if not db.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM student_eligibility_checks WHERE offering_id=:oid AND student_id=:sid AND status IN ('APPROVED','OVERRIDDEN'))"
            ),
            {"oid": offering_id, "sid": student_id},
        ):
            db.execute(
                text(
                    """INSERT INTO student_eligibility_checks(id, offering_id, student_id, status)
                       VALUES (:elid, :oid, :sid, 'APPROVED')"""
                ),
                {"elid": str(uuid4()), "oid": offering_id, "sid": student_id},
            )
        enrollment_id = str(uuid4())
        db.execute(
            text(
                """INSERT INTO course_enrollments(id, offering_id, student_id, status, assigned_advisor_id)
                   VALUES (:eid, :oid, :sid, 'ACTIVE', :adv)"""
            ),
            {"eid": enrollment_id, "oid": offering_id, "sid": student_id, "adv": advisor_id},
        )
        enr_id = enrollment_id
    else:
        enr_id = str(enr_id)
        db.execute(
            text(
                """UPDATE course_enrollments
                   SET status='ACTIVE', assigned_advisor_id=:adv
                   WHERE id=:eid"""
            ),
            {"eid": enr_id, "adv": advisor_id},
        )

    ev_file_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO files(
                   id, owner_id, object_key, original_name, mime_type, size_bytes, sha256, status, scanned_at
               ) VALUES (
                   :fid, :sid, :okey, 'evidence.pdf', 'application/pdf', 1024,
                   'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'READY', now()
               )"""
        ),
        {"fid": ev_file_id, "sid": student_id, "okey": f"test/{ev_file_id}.pdf"},
    )

    req_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO external_company_requests(
                   id, enrollment_id, enterprise_id, evidence_file_id,
                   position_name, start_date, end_date, status, reviewed_by, reviewed_at
               ) VALUES (
                   :rid, :eid, :ent, :fid,
                   'Thực tập sinh', CURRENT_DATE, CURRENT_DATE + 30, 'APPROVED', :adv, now()
               )"""
        ),
        {"rid": req_id, "eid": enr_id, "ent": enterprise_id, "fid": ev_file_id, "adv": advisor_id},
    )

    placement_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO internship_placements(
                   id, enrollment_id, enterprise_id, request_id, source, status,
                   start_date, end_date, faculty_approved_by, faculty_approved_at
               ) VALUES (
                   :pid, :eid, :ent, :rid, 'EXTERNAL', 'ACTIVE',
                   CURRENT_DATE, CURRENT_DATE + 30, :adv, now()
               )"""
        ),
        {"pid": placement_id, "eid": enr_id, "ent": enterprise_id, "rid": req_id, "adv": advisor_id},
    )

    topic_id = str(uuid4())
    assignment_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO thesis_topics(id, offering_id, title, creator_id)
               VALUES (:tid, :oid, :title, :adv)"""
        ),
        {"tid": topic_id, "oid": offering_id, "title": f"Đề tài {prefix}", "adv": advisor_id},
    )
    db.execute(
        text(
            """INSERT INTO thesis_assignments(
                   id, enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility
               ) VALUES (:aid, :eid, :oid, :tid, :adv, 'ACTIVE', 'READY')"""
        ),
        {
            "aid": assignment_id,
            "eid": enr_id,
            "oid": offering_id,
            "tid": topic_id,
            "adv": advisor_id,
        },
    )

    ts_id = str(uuid4())
    tsv_id = str(uuid4())
    db.execute(
        text("INSERT INTO thesis_submissions(id, assignment_id, status) VALUES (:tsid, :aid, 'VERIFIED')"),
        {"tsid": ts_id, "aid": assignment_id},
    )
    db.execute(
        text(
            """INSERT INTO thesis_submission_versions(id, submission_id, revision_no, report_file_id)
               VALUES (:tsvid, :tsid, 1, :fid)"""
        ),
        {"tsvid": tsv_id, "tsid": ts_id, "fid": ev_file_id},
    )
    db.execute(
        text("UPDATE thesis_submissions SET current_version_id=:tsvid WHERE id=:tsid"),
        {"tsvid": tsv_id, "tsid": ts_id},
    )

    ra_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO reviewer_assignments(id, assignment_id, reviewer_id, submission_version_id, status)
               VALUES (:raid, :aid, :rid, :tsvid, 'ASSIGNED')"""
        ),
        {"raid": ra_id, "aid": assignment_id, "rid": reviewer_id, "tsvid": tsv_id},
    )

    panel_id = str(uuid4())
    start_at = now() + timedelta(days=5 if prefix == "ACT" else -10)
    db.execute(
        text(
            """INSERT INTO defense_panels(id, offering_id, name, location, session_at)
               VALUES (:pid, :oid, :name, :loc, :sat)"""
        ),
        {
            "pid": panel_id,
            "oid": offering_id,
            "name": f"HĐ {prefix}",
            "loc": f"P.{prefix}",
            "sat": start_at,
        },
    )
    roles = ["CHAIR", "SECRETARY", "REVIEWER"]
    for idx, st_id in enumerate(panel_staff_ids):
        db.execute(
            text(
                """INSERT INTO panel_members(id, panel_id, staff_id, role)
                   VALUES (:mid, :pid, :sid, :role)"""
            ),
            {"mid": str(uuid4()), "pid": panel_id, "sid": st_id, "role": roles[idx]},
        )

    schedule_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO defense_schedules(
                   id, panel_id, assignment_id, start_at, end_at, room, status
               ) VALUES (:sid, :pid, :aid, :st, :en, :room, 'COMPLETED')"""
        ),
        {
            "sid": schedule_id,
            "pid": panel_id,
            "aid": assignment_id,
            "st": start_at,
            "en": start_at + timedelta(hours=1),
            "room": f"R-{prefix}",
        },
    )
    db.execute(
        text(
            """INSERT INTO defense_minutes(id, schedule_id, conclusion, notes, created_by, confirmed_at)
               VALUES (:mid, :sid, 'PASS', :notes, :rec, now())"""
        ),
        {
            "mid": str(uuid4()),
            "sid": schedule_id,
            "notes": f"Biên bản {prefix}",
            "rec": panel_staff_ids[1],
        },
    )

    grade_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO final_grades(
                   id, enrollment_id, policy_version, policy_snapshot,
                   tt_score, advisor_score, reviewer_score, council_score,
                   a1_score, a2_score, datn_score, final_score, final_display_score,
                   letter_grade, gpa_4, clo_scores_json, grade_status,
                   calculated_at, approved_by, approved_at, locked_by, locked_at, published_at,
                   version, is_current
               ) VALUES (
                   :gid, :eid, :pol_ver, CAST('{"min_pass_tt": 4.0, "min_pass_datn": 4.0, "min_pass_final": 4.0, "formula_mode": "FOUR_COMPONENT"}' AS jsonb),
                   8.5, 8.5, 8.0, 8.5,
                   8.5, 8.4, 8.4, 8.45, 8.5,
                   'A', 4.0, CAST(:clo AS jsonb), 'PUBLISHED',
                   now(), :adv, now(), :adv, now(), now(),
                   1, true
               )"""
        ),
        {
            "gid": grade_id,
            "eid": enr_id,
            "pol_ver": policy_id,
            "adv": advisor_id,
            "clo": '{"overall_attainment_pct": 85.0, "clos": {"CLO3.2": {"plo": "PLO3", "label": "Bảo vệ", "score": 1.7, "max_score": 2.0, "attainment_pct": 85.0, "achieved": true, "sources": ["A2.2"]}}}',
        },
    )
    appeal_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO grade_appeals(id, enrollment_id, grade_type, reason, status)
               VALUES (:apid, :eid, 'FINAL', :reason, 'SUBMITTED')"""
        ),
        {
            "apid": appeal_id,
            "eid": enr_id,
            "reason": f"Phúc khảo {prefix}",
        },
    )

    return {
        "enrollment_id": enr_id,
        "placement_id": placement_id,
        "assignment_id": assignment_id,
        "reviewer_assignment_id": ra_id,
        "panel_id": panel_id,
        "schedule_id": schedule_id,
        "grade_id": grade_id,
        "appeal_id": appeal_id,
    }


def test_closed_and_archived_offering_isolation_and_read_only(client, db, create_user, school):  # noqa: F811
    approve_student(client, school)
    active_offering_id = school["offering"]["id"]
    faculty_id = school["faculties"][0]["id"]
    trainer = school["trainer"]

    policy_id = int(
        db.scalar(text("SELECT COALESCE(MAX(version), 1) FROM grading_policies")) or 1
    )

    # Create two students (one per offering)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": active_offering_id, "rows": [{"student_code": "TEST_SV"}]},
    )
    sv_active_row = (
        db.execute(
            text(
                """SELECT sp.user_id, u.username
                   FROM student_profiles sp JOIN users u ON u.id = sp.user_id
                   WHERE sp.student_code = 'TEST_SV'"""
            )
        )
        .mappings()
        .one()
    )
    sv_active_id = str(sv_active_row["user_id"])

    sv_closed_user = create_user("STUDENT")
    sv_closed_id = str(sv_closed_user["id"])
    class_id = str(db.scalar(text("SELECT id FROM student_classes LIMIT 1")))
    db.execute(
        text(
            """INSERT INTO student_profiles(user_id, student_code, full_name, class_id)
               VALUES (:uid, 'CLOSED_SV_01', 'SV Đợt Đã Đóng', :cid)
               ON CONFLICT (user_id) DO NOTHING"""
        ),
        {"uid": sv_closed_id, "cid": class_id},
    )

    faculty = create_user("FACULTY", faculty=faculty_id)
    advisor = create_user("ADVISOR", faculty=faculty_id)
    reviewer = create_user("REVIEWER", faculty=faculty_id)
    other_reviewer = create_user("REVIEWER", faculty=faculty_id)
    chair = create_user("PANEL", faculty=faculty_id)
    secretary = create_user("PANEL", faculty=faculty_id)
    panel_rev = create_user("PANEL", faculty=faculty_id)
    for idx, (uid, name) in enumerate(
        [
            (faculty["id"], "Trưởng Khoa"),
            (advisor["id"], "GVHD Test"),
            (reviewer["id"], "GVPB Test"),
            (other_reviewer["id"], "GVPB Khác"),
            (chair["id"], "Chủ Tịch HĐ"),
            (secretary["id"], "Thư Ký HĐ"),
            (panel_rev["id"], "Ủy Viên PB"),
        ],
        start=1,
    ):
        db.execute(
            text(
                """INSERT INTO staff_profiles(user_id, staff_code, full_name, faculty_id)
                   VALUES (:uid, :code, :fn, :fid) ON CONFLICT (user_id) DO NOTHING"""
            ),
            {"uid": uid, "code": f"STF_ARC_{idx}", "fn": name, "fid": faculty_id},
        )

    # Create a second offering in the same faculty that will be CLOSED -> ARCHIVED
    closed_offering_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO course_offerings(
                   id, term_id, faculty_id, name,
                   start_at, end_at, enrollment_deadline, status, reviewer_required
               )
               SELECT :cid, term_id, faculty_id, 'Đợt Đã Đóng Test',
                      start_at - interval '120 days', end_at - interval '30 days',
                      enrollment_deadline - interval '90 days', 'ACTIVE', true
               FROM course_offerings WHERE id = :aid"""
        ),
        {"cid": closed_offering_id, "aid": active_offering_id},
    )

    enterprise_id = str(uuid4())
    db.execute(
        text(
            """INSERT INTO enterprises(id, tax_code, legal_name, address, status)
               VALUES (:eid, '9900112233', 'Công ty Lưu Trữ Test', '182 Lê Duẩn, TP Vinh', 'APPROVED')"""
        ),
        {"eid": enterprise_id},
    )

    active_refs = _seed_offering_records(
        db,
        offering_id=active_offering_id,
        faculty_id=faculty_id,
        student_id=sv_active_id,
        advisor_id=str(advisor["id"]),
        reviewer_id=str(reviewer["id"]),
        panel_staff_ids=[str(chair["id"]), str(secretary["id"]), str(panel_rev["id"])],
        enterprise_id=enterprise_id,
        policy_id=policy_id,
        prefix="ACT",
    )
    closed_refs = _seed_offering_records(
        db,
        offering_id=closed_offering_id,
        faculty_id=faculty_id,
        student_id=sv_closed_id,
        advisor_id=str(advisor["id"]),
        reviewer_id=str(reviewer["id"]),
        panel_staff_ids=[str(chair["id"]), str(secretary["id"]), str(panel_rev["id"])],
        enterprise_id=enterprise_id,
        policy_id=policy_id,
        prefix="CLS",
    )
    # Close the second offering
    db.execute(
        text("UPDATE course_offerings SET status='CLOSED', updated_at=now() WHERE id=:oid"),
        {"oid": closed_offering_id},
    )
    db.commit()

    fac_headers = {"Authorization": f"Bearer {login(client, faculty, PASSWORD)}"}
    trn_headers = {"Authorization": f"Bearer {login(client, trainer, PASSWORD)}"}
    sv_closed_headers = {"Authorization": f"Bearer {login(client, sv_closed_user, PASSWORD)}"}

    # 1. Default visibility (no offering_id, include_archived=false): CLOSED offering is HIDDEN
    offs = client.get("/api/v1/defense/offerings", headers=fac_headers).json()["data"]
    off_ids = {o["id"] for o in offs}
    assert active_offering_id in off_ids
    assert closed_offering_id not in off_ids

    panels = client.get("/api/v1/defense/panels", headers=fac_headers).json()["data"]
    assert {p["id"] for p in panels} == {active_refs["panel_id"]}

    scheds = client.get(
        "/api/v1/defense/schedules?scope=faculty", headers=fac_headers
    ).json()["data"]
    assert {s["id"] for s in scheds} == {active_refs["schedule_id"]}

    grades_res = client.get("/api/v1/grades", headers=trn_headers)
    assert grades_res.status_code == 200, grades_res.text
    grades = grades_res.json()["data"]
    assert {g["id"] for g in grades} == {active_refs["grade_id"]}

    appeals = client.get("/api/v1/grade-appeals", headers=trn_headers).json()["data"]
    assert {a["id"] for a in appeals} == {active_refs["appeal_id"]}

    board = client.get("/api/v1/thesis/faculty-review-board", headers=fac_headers).json()["data"]
    assert {b["id"] for b in board} == {active_refs["assignment_id"]}

    assignments = client.get(
        "/api/v1/thesis/assignments?scope=faculty", headers=fac_headers
    ).json()["data"]
    assert {a["id"] for a in assignments} == {active_refs["assignment_id"]}

    rev_assigns = client.get(
        "/api/v1/reviewer-assignments?scope=faculty", headers=fac_headers
    ).json()["data"]
    assert {r["id"] for r in rev_assigns} == {active_refs["reviewer_assignment_id"]}

    placements = client.get(
        "/api/v1/internship-placements?scope=faculty", headers=fac_headers
    ).json()["data"]
    assert {p["id"] for p in placements} == {active_refs["placement_id"]}

    clo_default = client.get("/api/v1/reports/clo-plo", headers=trn_headers).json()["data"]
    assert clo_default["total_students"] == 1
    assert clo_default["students"][0]["offering_id"] == active_offering_id

    # 2. Explicit offering_id=<closed> or include_archived=true: historical inspection works!
    offs_inc = client.get(
        "/api/v1/defense/offerings?include_archived=true", headers=fac_headers
    ).json()["data"]
    assert closed_offering_id in {o["id"] for o in offs_inc}

    panels_cls = client.get(
        f"/api/v1/defense/panels?offering_id={closed_offering_id}", headers=fac_headers
    ).json()["data"]
    assert {p["id"] for p in panels_cls} == {closed_refs["panel_id"]}

    grades_cls = client.get(
        f"/api/v1/grades?offering_id={closed_offering_id}", headers=trn_headers
    ).json()["data"]
    assert {g["id"] for g in grades_cls} == {closed_refs["grade_id"]}

    minutes_res = client.get(
        f"/api/v1/defense/schedules/{closed_refs['schedule_id']}/official-minutes",
        headers=fac_headers,
    )
    assert minutes_res.status_code == 200
    assert minutes_res.json()["data"]["schedule_id"] == closed_refs["schedule_id"]

    clo_cls_csv = client.get(
        f"/api/v1/reports/clo-plo.csv?offering_id={closed_offering_id}", headers=trn_headers
    )
    assert clo_cls_csv.status_code == 200
    assert "CLOSED_SV_01" in clo_cls_csv.text

    # 3. Student's own historical endpoints still return their closed offering records
    assert (
        client.get("/api/v1/grades/me", headers=sv_closed_headers).json()["data"]["current"]["id"]
        == closed_refs["grade_id"]
    )
    assert (
        client.get("/api/v1/defense/schedules?scope=student", headers=sv_closed_headers).json()[
            "data"
        ][0]["id"]
        == closed_refs["schedule_id"]
    )
    assert (
        client.get("/api/v1/defense/panels", headers=sv_closed_headers).json()["data"][0]["id"]
        == closed_refs["panel_id"]
    )
    assert (
        client.get("/api/v1/internship-placements?scope=student", headers=sv_closed_headers).json()[
            "data"
        ][0]["id"]
        == closed_refs["placement_id"]
    )

    # 4. Write mutations on CLOSED offering are blocked with 409 OFFERING_CLOSED
    for method, url, body in [
        ("POST", "/api/v1/grades/recalculate", {"offering_id": closed_offering_id}),
        (
            "POST",
            "/api/v1/defense/panels",
            {
                "offering_id": closed_offering_id,
                "name": "HĐ Bị Chặn",
                "location": "P101",
                "session_at": (now() + timedelta(days=1)).isoformat(),
                "member_ids": [
                    {"staff_id": str(chair["id"]), "role": "CHAIR"},
                    {"staff_id": str(secretary["id"]), "role": "SECRETARY"},
                    {"staff_id": str(panel_rev["id"]), "role": "REVIEWER"},
                ],
            },
        ),
        (
            "PATCH",
            f"/api/v1/thesis/assignments/{closed_refs['assignment_id']}/defense-eligibility",
            {"defense_eligibility": "NOT_READY", "reason": "Thử sửa đợt đã đóng"},
        ),
        (
            "POST",
            "/api/v1/reviewer-assignments",
            {
                "assignment_id": closed_refs["assignment_id"],
                "reviewer_id": str(other_reviewer["id"]),
            },
        ),
    ]:
        hdrs = trn_headers if "/grades" in url else fac_headers
        res = client.request(method, url, headers=hdrs, json=body)
        assert res.status_code == 409, f"{method} {url} -> {res.status_code} {res.text}"
        assert res.json()["error"]["code"] == "OFFERING_CLOSED"

    # Also verify ARCHIVED offering behaves identically
    db.execute(
        text("UPDATE course_offerings SET status='ARCHIVED', updated_at=now() WHERE id=:oid"),
        {"oid": closed_offering_id},
    )
    db.commit()
    grades_after_archive = client.get("/api/v1/grades", headers=trn_headers).json()["data"]
    assert {g["id"] for g in grades_after_archive} == {active_refs["grade_id"]}
    grades_arch_explicit = client.get(
        f"/api/v1/grades?offering_id={closed_offering_id}", headers=trn_headers
    ).json()["data"]
    assert {g["id"] for g in grades_arch_explicit} == {closed_refs["grade_id"]}
