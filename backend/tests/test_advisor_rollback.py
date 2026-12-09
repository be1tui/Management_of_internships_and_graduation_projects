"""Tests cho nghiệp vụ Hoàn tác (Rollback) phân công GVHD hàng loạt theo đợt để chia lại."""

from uuid import uuid4

import pytest
from sqlalchemy import text

from tests.test_academic import approve_student, preview_commit
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import PASSWORD_HASH, login

BASE = "/api/v1/thesis"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


def _create_enrolled_student(client, db, school, code: str, gpa: float):
    uid = db.scalar(
        text(
            """INSERT INTO users(username, email, status, password_hash, email_verified_at)
               VALUES(:u, :e, 'ACTIVE', :h, now()) RETURNING id"""
        ),
        {"u": code.lower(), "e": f"{code.lower()}@example.org", "h": PASSWORD_HASH},
    )
    db.execute(
        text(
            "INSERT INTO user_roles(user_id, role_id, faculty_id) SELECT :uid, id, :fid FROM roles WHERE code='STUDENT'"
        ),
        {"uid": uid, "fid": school["faculties"][0]["id"]},
    )
    db.execute(text("INSERT INTO user_settings(user_id) VALUES(:uid)"), {"uid": uid})
    db.execute(
        text(
            "INSERT INTO student_profiles(user_id, student_code, full_name, class_id, gpa) VALUES(:uid, :code, :name, :cid, :gpa)"
        ),
        {"uid": uid, "code": code, "name": f"SV {code}", "cid": school["class"]["id"], "gpa": gpa},
    )
    db.commit()
    login(client, school["trainer"])
    preview_commit(
        client,
        "eligibility/import",
        {
            "offering_id": school["offering"]["id"],
            "rows": [{"student_code": code, "status": "APPROVED", "reason": "Đủ điều kiện học vụ"}],
        },
    )
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": code}]},
    )
    eid = db.scalar(
        text("SELECT id FROM course_enrollments WHERE student_id=:sid AND offering_id=:oid"),
        {"sid": uid, "oid": school["offering"]["id"]},
    )
    return {"user_id": uid, "enrollment_id": eid, "code": code}


def _create_advisor(db, faculty_id, code: str, expertise: str = "FastAPI, React"):
    uid = db.scalar(
        text(
            """INSERT INTO users(username, email, status, password_hash, email_verified_at)
               VALUES(:u, :e, 'ACTIVE', :h, now()) RETURNING id"""
        ),
        {"u": code.lower(), "e": f"{code.lower()}@example.org", "h": PASSWORD_HASH},
    )
    db.execute(
        text(
            "INSERT INTO user_roles(user_id, role_id, faculty_id) SELECT :uid, id, :fid FROM roles WHERE code='ADVISOR'"
        ),
        {"uid": uid, "fid": faculty_id},
    )
    db.execute(text("INSERT INTO user_settings(user_id) VALUES(:uid)"), {"uid": uid})
    db.execute(
        text(
            """INSERT INTO staff_profiles(user_id, staff_code, full_name, faculty_id, expertise, max_supervisions)
               VALUES(:uid, :code, :name, :fid, :exp, 15)"""
        ),
        {"uid": uid, "code": code, "name": f"GV {code}", "fid": faculty_id, "exp": expertise},
    )
    db.commit()
    return {"id": uid, "username": code.lower()}


def test_rollback_offering_advisors_rbac_partial_skip_and_reauto_assign(
    client, db, school, create_user
):
    offering_id = school["offering"]["id"]
    faculty_id = school["faculties"][0]["id"]
    other_faculty_id = school["faculties"][1]["id"]

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": offering_id, "rows": [{"student_code": "TEST_SV"}]},
    )
    sv_locked_id = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))
    eid_locked = db.scalar(
        text("SELECT id FROM course_enrollments WHERE student_id=:sid AND offering_id=:oid"),
        {"sid": sv_locked_id, "oid": offering_id},
    )
    sv_clean = _create_enrolled_student(client, db, school, "SV_RB_01", 3.65)
    sv_draft = _create_enrolled_student(client, db, school, "SV_RB_02", 3.25)

    faculty = create_user("FACULTY", faculty=faculty_id)
    other_faculty = create_user("FACULTY", faculty=other_faculty_id)
    adv1 = _create_advisor(db, faculty_id, "GV_RB_1", "FastAPI, React")
    adv2 = _create_advisor(db, faculty_id, "GV_RB_2", "PostgreSQL, Docker")

    # Student / Advisor bị 403; Khoa khác bị 404
    login(client, {"username": "official_test_student"})
    assert (
        client.post(
            f"{BASE}/faculty/enrollments/rollback-advisors",
            json={"offering_id": offering_id, "reason": "Không đủ quyền"},
        ).status_code
        == 403
    )
    login(client, other_faculty)
    assert (
        client.post(
            f"{BASE}/faculty/enrollments/rollback-advisors",
            json={"offering_id": offering_id, "reason": "Khoa khác không được thao tác"},
        ).status_code
        == 404
    )

    # Chưa có SV nào được phân công -> 409 NO_ASSIGNED_STUDENTS
    login(client, faculty)
    r_empty = client.post(
        f"{BASE}/faculty/enrollments/rollback-advisors",
        json={"offering_id": offering_id, "reason": "Kiểm tra khi chưa phân công"},
    )
    assert r_empty.status_code == 409 and r_empty.json()["error"]["code"] == "NO_ASSIGNED_STUDENTS"

    # Phân công tự động cả 3 SV
    r_prev = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/preview",
        json={"offering_id": offering_id, "max_students_per_advisor": 10},
    )
    assert r_prev.status_code == 200, r_prev.text
    proposals = r_prev.json()["data"]["proposals"]
    assert len(proposals) == 3

    r_comm = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/commit",
        json={
            "offering_id": offering_id,
            "max_students_per_advisor": 10,
            "assignments": [
                {"enrollment_id": p["enrollment_id"], "advisor_id": p["advisor_id"]}
                for p in proposals
            ],
            "reason": "Phân công tự động đợt đầu",
        },
    )
    assert r_comm.status_code == 200, r_comm.text

    # Tạo đề xuất SUBMITTED cho sv_locked và đề xuất DRAFT cho sv_draft
    dummy_file = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, scanned_at)
               VALUES(:u, 'rb/p.pdf', repeat('a', 64), 'p.pdf', 'application/pdf', 100, 'READY', now())
               RETURNING id"""
        ),
        {"u": sv_locked_id},
    )
    prop_locked = uuid4()
    db.execute(
        text(
            "INSERT INTO topic_proposals(id, enrollment_id, advisor_id, status) VALUES(:pid, :eid, :aid, 'SUBMITTED')"
        ),
        {"pid": prop_locked, "eid": eid_locked, "aid": adv1["id"]},
    )
    prop_draft = uuid4()
    db.execute(
        text(
            "INSERT INTO topic_proposals(id, enrollment_id, advisor_id, status) VALUES(:pid, :eid, :aid, 'DRAFT')"
        ),
        {"pid": prop_draft, "eid": sv_draft["enrollment_id"], "aid": adv2["id"]},
    )
    db.execute(
        text(
            """INSERT INTO topic_proposal_versions(proposal_id, revision_no, proposed_title, objectives, scope, docx_file_id)
               VALUES(:p1, 1, 'T1', 'O1', 'S1', :fid), (:p2, 1, 'T2', 'O2', 'S2', :fid)"""
        ),
        {"p1": prop_locked, "p2": prop_draft, "fid": dummy_file},
    )
    db.commit()

    # Rollback đợt: 2 SV hợp lệ (clean + draft) được hoàn tác, 1 SV (SUBMITTED) được giữ nguyên
    r_rb = client.post(
        f"{BASE}/faculty/enrollments/rollback-advisors",
        json={"offering_id": offering_id, "reason": "Hoàn tác phân công để chia lại cho công bằng"},
    )
    assert r_rb.status_code == 200, r_rb.text
    rb_data = r_rb.json()["data"]
    assert rb_data["reverted_count"] == 2
    assert rb_data["skipped_count"] == 1
    assert rb_data["skipped"][0]["code"] == "PROPOSAL_IN_REVIEW_LOCKED"

    # Kiểm tra DB sau rollback
    assert (
        db.scalar(
            text("SELECT assigned_advisor_id FROM course_enrollments WHERE id=:eid"),
            {"eid": sv_clean["enrollment_id"]},
        )
        is None
    )
    assert (
        db.scalar(
            text("SELECT assigned_advisor_id FROM course_enrollments WHERE id=:eid"),
            {"eid": sv_draft["enrollment_id"]},
        )
        is None
    )
    assert (
        db.scalar(
            text("SELECT advisor_id FROM topic_proposals WHERE id=:pid"),
            {"pid": prop_draft},
        )
        is None
    )
    assert (
        db.scalar(
            text("SELECT assigned_advisor_id FROM course_enrollments WHERE id=:eid"),
            {"eid": eid_locked},
        )
        is not None
    )

    # Kiểm tra audit_logs, approval_events, notifications & advisor-history?source=ROLLBACK
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM audit_logs WHERE entity='course_offerings' AND entity_id=:oid AND action='ROLLBACK_ADVISOR_ASSIGNMENTS'"
            ),
            {"oid": offering_id},
        )
        == 1
    )
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM approval_events WHERE entity_type='course_enrollments' AND action='ENROLLMENT_ADVISOR_UNASSIGNED'"
            )
        )
        == 2
    )
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE type='ENROLLMENT_ADVISOR_UNASSIGNED'"
            )
        )
        == 2
    )
    hist = client.get(
        f"{BASE}/faculty/advisor-history",
        params={"offering_id": offering_id, "source": "ROLLBACK"},
    )
    assert hist.status_code == 200 and len(hist.json()["data"]) == 2

    # Bấm rollback lần nữa khi chỉ còn SV bị khóa -> 409 ALL_STUDENTS_LOCKED
    r_rb2 = client.post(
        f"{BASE}/faculty/enrollments/rollback-advisors",
        json={"offering_id": offering_id, "reason": "Thử hoàn tác khi tất cả đã khóa"},
    )
    assert r_rb2.status_code == 409 and r_rb2.json()["error"]["code"] == "ALL_STUDENTS_LOCKED"

    # Chia lại từ đầu cho 2 SV vừa hoàn tác bằng auto-assign -> thành công!
    r_prev2 = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/preview",
        json={"offering_id": offering_id, "max_students_per_advisor": 10},
    )
    assert r_prev2.status_code == 200
    proposals2 = r_prev2.json()["data"]["proposals"]
    assert len(proposals2) == 2
    r_comm2 = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/commit",
        json={
            "offering_id": offering_id,
            "max_students_per_advisor": 10,
            "assignments": [
                {"enrollment_id": p["enrollment_id"], "advisor_id": p["advisor_id"]}
                for p in proposals2
            ],
            "reason": "Chia lại GVHD sau khi hoàn tác",
        },
    )
    assert r_comm2.status_code == 200 and r_comm2.json()["data"]["updated_count"] == 2


def test_rollback_selected_enrollments_only_reverts_checked_students(
    client, db, school, create_user
):
    offering_id = school["offering"]["id"]
    faculty_id = school["faculties"][0]["id"]

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": offering_id, "rows": [{"student_code": "TEST_SV"}]},
    )
    sv1_id = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))
    eid1 = db.scalar(
        text("SELECT id FROM course_enrollments WHERE student_id=:sid AND offering_id=:oid"),
        {"sid": sv1_id, "oid": offering_id},
    )
    sv2 = _create_enrolled_student(client, db, school, "SV_SEL_02", 3.55)

    faculty = create_user("FACULTY", faculty=faculty_id)
    adv1 = _create_advisor(db, faculty_id, "GV_SEL_1", "FastAPI, React")

    login(client, faculty)
    r_bulk = client.post(
        f"{BASE}/faculty/enrollments/bulk-assign",
        json={"enrollment_ids": [str(eid1), str(sv2["enrollment_id"])], "advisor_id": str(adv1["id"])},
    )
    assert r_bulk.status_code == 200

    # Chỉ hoàn tác SV thứ 2 (được tích chọn), SV thứ 1 phải giữ nguyên GVHD
    r_rb = client.post(
        f"{BASE}/faculty/enrollments/rollback-advisors",
        json={
            "offering_id": offering_id,
            "enrollment_ids": [str(sv2["enrollment_id"])],
            "reason": "Hoàn tác riêng sinh viên đã tích chọn",
        },
    )
    assert r_rb.status_code == 200, r_rb.text
    data = r_rb.json()["data"]
    assert data["reverted_count"] == 1
    assert data["reverted_enrollment_ids"] == [str(sv2["enrollment_id"])]
    assert (
        db.scalar(
            text("SELECT assigned_advisor_id FROM course_enrollments WHERE id=:eid"),
            {"eid": sv2["enrollment_id"]},
        )
        is None
    )
    assert (
        db.scalar(
            text("SELECT assigned_advisor_id FROM course_enrollments WHERE id=:eid"),
            {"eid": eid1},
        )
        == adv1["id"]
    )
