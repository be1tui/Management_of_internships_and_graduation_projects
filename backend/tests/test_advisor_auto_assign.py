"""Tests cho nghiệp vụ Phân công GVHD (Thủ công, Tự động theo GPA/CV/Hồ sơ) & tắt luồng GVPB."""

import io
from uuid import uuid4

import pytest
from docx import Document
from reportlab.pdfgen import canvas
from sqlalchemy import text

from app.modules.files import storage
from tests.test_academic import approve_student, post, preview_commit
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import PASSWORD, email_token, login

BASE = "/api/v1/thesis"
PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


def _make_pdf_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 750
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_docx_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(buf)
    return buf.getvalue()


def _seed_student_with_enrollment(
    client,
    db,
    smtp,
    school,
    student_code: str,
    full_name: str,
    gpa: float | None,
    skills: str | None = None,
    cv_bytes: bytes | None = None,
    cv_mime: str | None = None,
    cv_name: str | None = None,
    mem_storage: dict[str, bytes] | None = None,
):
    login(client, school["trainer"])
    username = f"sv_{student_code.lower()}"
    post(
        client,
        "students",
        {
            "username": username,
            "email": f"{username}@example.org",
            "student_code": student_code,
            "full_name": full_name,
            "class_id": school["class"]["id"],
            "reason": "Tạo sinh viên kiểm thử phân công GVHD",
        },
    )
    tok = email_token(smtp)
    assert (
        client.post(
            "/api/v1/auth/accept-invitation", json={"token": tok, "new_password": PASSWORD}
        ).status_code
        == 200
    )
    uid = db.scalar(text("SELECT id FROM users WHERE username=:u"), {"u": username})
    db.execute(
        text("UPDATE student_profiles SET gpa=:gpa, skills=:skills WHERE user_id=:uid"),
        {"gpa": gpa, "skills": skills, "uid": uid},
    )
    db.commit()

    preview_commit(
        client,
        "eligibility/import",
        {
            "offering_id": school["offering"]["id"],
            "rows": [
                {
                    "student_code": student_code,
                    "status": "APPROVED",
                    "reason": "Đủ điều kiện tham gia đợt kiểm thử",
                }
            ],
        },
    )
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": student_code}]},
    )
    eid = db.scalar(
        text("SELECT id FROM course_enrollments WHERE student_id=:uid AND offering_id=:oid"),
        {"uid": uid, "oid": school["offering"]["id"]},
    )

    cv_file_id = None
    if cv_bytes is not None and cv_mime is not None and mem_storage is not None:
        fid = uuid4()
        key = f"private/{uid}/{fid.hex}"
        mem_storage[key] = cv_bytes
        db.execute(
            text(
                """INSERT INTO files(id, owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, visibility, scanned_at)
                   VALUES (:id, :owner, :key, :sha, :name, :mime, :size, 'READY', 'PRIVATE', now())"""
            ),
            {
                "id": fid,
                "owner": uid,
                "key": key,
                "sha": fid.hex * 2,
                "name": cv_name or "cv.pdf",
                "mime": cv_mime,
                "size": len(cv_bytes),
            },
        )
        db.execute(
            text(
                """INSERT INTO student_cvs(id, student_id, file_id, version, visibility)
                   VALUES (:cvid, :sid, :fid, 1, 'PRIVATE')"""
            ),
            {"cvid": uuid4(), "sid": uid, "fid": fid},
        )
        db.commit()
        cv_file_id = str(fid)

    return {"user_id": str(uid), "enrollment_id": str(eid), "student_code": student_code, "cv_file_id": cv_file_id}


def _create_advisor(client, school, create_user, faculty_id: str, code: str, name: str, expertise: str, max_sup: int | None = 10):
    user = create_user("ADVISOR", faculty=faculty_id)
    login(client, school["trainer"])
    post(
        client,
        "staff",
        {
            "user_id": str(user["id"]),
            "staff_code": code,
            "full_name": name,
            "faculty_id": faculty_id,
            "expertise": expertise,
            "max_supervisions": max_sup,
            "reason": "Tạo GVHD kiểm thử",
        },
    )
    return user


def test_reviewer_endpoints_disabled_and_manual_unassign(client, db, school, create_user):
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )

    faculty = create_user("FACULTY", faculty=school["faculties"][0]["id"])
    adv1 = _create_advisor(client, school, create_user, school["faculties"][0]["id"], "GV01", "TS. Một", "AI", 5)

    # All GVPB endpoints return 410 REVIEWER_FLOW_DISABLED
    login(client, faculty)
    for method, path, body in [
        ("GET", f"{BASE}/reviewers", None),
        ("GET", f"{BASE}/reviewer/students", None),
        ("GET", "/api/v1/reviewer-assignments", None),
        ("POST", "/api/v1/reviewer-assignments", {"assignment_id": str(uuid4()), "reviewer_id": str(adv1["id"])}),
        ("POST", f"/api/v1/reviewer-assignments/{uuid4()}/evaluation", {"conclusion": "ACCEPT", "comments": "Đạt yêu cầu"}),
    ]:
        res = client.request(method, path, json=body) if body else client.request(method, path)
        assert res.status_code == 410, (path, res.text)
        assert res.json()["error"]["code"] == "REVIEWER_FLOW_DISABLED"

    # Manual assign & unassign advisor
    enrollments = client.get(f"{BASE}/faculty/enrollments").json()["data"]
    eid = enrollments[0]["enrollment_id"]

    assigned = client.patch(
        f"{BASE}/faculty/enrollments/{eid}/staff",
        json={"advisor_id": str(adv1["id"])},
    )
    assert assigned.status_code == 200
    assert assigned.json()["data"]["assigned_advisor_id"] == str(adv1["id"])

    unassigned = client.patch(
        f"{BASE}/faculty/enrollments/{eid}/staff",
        json={"unassign_advisor": True, "reason": "Hủy phân công trước khi duyệt đề tài"},
    )
    assert unassigned.status_code == 200
    assert unassigned.json()["data"]["assigned_advisor_id"] is None

    # Cannot unassign if student already has ACTIVE thesis_assignment
    re_assigned = client.patch(
        f"{BASE}/faculty/enrollments/{eid}/staff",
        json={"advisor_id": str(adv1["id"])},
    )
    assert re_assigned.status_code == 200
    student_id = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))
    tid = uuid4()
    db.execute(
        text(
            "INSERT INTO thesis_topics(id, offering_id, title, creator_id, status) VALUES (:tid, :oid, 'Đề tài test', :cid, 'APPROVED')"
        ),
        {"tid": tid, "oid": school["offering"]["id"], "cid": student_id},
    )
    db.execute(
        text(
            "INSERT INTO thesis_assignments(id, enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility) VALUES (:aid, :eid, :oid, :tid, :adv, 'ACTIVE', 'PENDING')"
        ),
        {"aid": uuid4(), "eid": eid, "oid": school["offering"]["id"], "tid": tid, "adv": adv1["id"]},
    )
    db.commit()

    blocked_unassign = client.patch(
        f"{BASE}/faculty/enrollments/{eid}/staff",
        json={"unassign_advisor": True},
    )
    assert blocked_unassign.status_code == 409
    assert blocked_unassign.json()["error"]["code"] == "CANNOT_UNASSIGN_ACTIVE_THESIS"


def test_auto_assign_stratified_balance_cv_expertise_and_commit(
    client, db, smtp, school, create_user, monkeypatch
):
    mem_storage: dict[str, bytes] = {}
    monkeypatch.setattr(storage, "get", lambda key: mem_storage[key])

    fac0 = school["faculties"][0]["id"]
    fac1 = school["faculties"][1]["id"]
    faculty_user = create_user("FACULTY", faculty=fac0)
    other_faculty_user = create_user("FACULTY", faculty=fac1)

    adv_ai = _create_advisor(
        client, school, create_user, fac0, "GV_AI", "TS. Nguyễn AI", "AI, Machine Learning, Deep Learning, Python", 6
    )
    adv_web = _create_advisor(
        client, school, create_user, fac0, "GV_WEB", "ThS. Trần Web", "Web, React, FastAPI, TypeScript, Backend", 6
    )
    adv_data = _create_advisor(
        client, school, create_user, fac0, "GV_DATA", "TS. Lê Data", "Data Science, SQL, Power BI, ETL", 6
    )
    # Advisor from another faculty MUST NOT be included
    _create_advisor(client, school, create_user, fac1, "GV_OTHER", "TS. Khoa Khác", "AI, Web", 10)

    # Seed 11 additional students (+1 existing TEST_SV = 12 students total):
    # Make TEST_SV EXCELLENT (3.80, Data Science) + SV01 (3.90, AI) + SV02 (3.70, Web) = 3 EXCELLENT
    test_sv_id = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))
    db.execute(text("UPDATE student_profiles SET gpa=3.80, skills='SQL, Data Science' WHERE user_id=:uid"), {"uid": test_sv_id})
    db.commit()
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )

    # Give one student GPA=None even though CV claims "GPA: 3.95" -> MUST stay in UNKNOWN tier
    cv_ai_pdf = _make_pdf_bytes(["Curriculum Vitae", "Skills: Python, PyTorch, Machine Learning, NLP", "GitHub Project"])
    cv_web_docx = _make_docx_bytes(["Ho so ca nhan", "Ky nang: React, TypeScript, FastAPI, Backend Web", "Kinh nghiem thuc tap"])
    cv_fake_gpa = _make_pdf_bytes(["GPA: 3.95", "Skills: SQL, Power BI, Data Analysis"])

    specs = [
        ("SV01", "Nguyễn Xuất Sắc 1", 3.90, "AI, Deep Learning", cv_ai_pdf, PDF_MIME, "sv01.pdf"),
        ("SV02", "Trần Xuất Sắc 2", 3.70, "React, FastAPI", cv_web_docx, DOCX_MIME, "sv02.docx"),
        ("SV03", "Lê Giỏi 1", 3.50, "SQL, ETL", None, None, None),
        ("SV04", "Phạm Giỏi 2", 3.40, "React, TypeScript", cv_web_docx, DOCX_MIME, "sv04.docx"),
        ("SV05", "Hoàng Giỏi 3", 3.30, "Machine Learning, NLP", cv_ai_pdf, PDF_MIME, "sv05.pdf"),
        ("SV06", "Vũ Khá 1", 3.00, "Power BI, SQL", None, None, None),
        ("SV07", "Đặng Khá 2", 2.80, "Backend, FastAPI", None, None, None),
        ("SV08", "Bùi Khá 3", 2.60, "PyTorch, AI", None, None, None),
        ("SV09", "Đỗ Trung Bình 1", 2.30, "Web, HTML, CSS", None, None, None),
        ("SV10", "Ngô Trung Bình 2", 2.10, "Data Science", None, None, None),
        ("SV11", "Dương Chưa GPA", None, "SQL", cv_fake_gpa, PDF_MIME, "sv11.pdf"),
    ]
    seeded = {}
    for code, name, gpa, skills, c_bytes, c_mime, c_name in specs:
        seeded[code] = _seed_student_with_enrollment(
            client, db, smtp, school, code, name, gpa, skills, c_bytes, c_mime, c_name, mem_storage
        )

    # Check Faculty CV download ACL (in-scope -> 200, out-of-scope -> 404)
    login(client, faculty_user)
    assert client.get(f"/api/v1/files/{seeded['SV01']['cv_file_id']}/download").status_code == 200
    login(client, other_faculty_user)
    assert client.get(f"/api/v1/files/{seeded['SV01']['cv_file_id']}/download").status_code == 404

    # Preview auto-assign for 12 students across 3 faculty advisors (max=5)
    login(client, faculty_user)
    preview_res = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/preview",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 5,
            "mode": "UNASSIGNED_ONLY",
            "excluded_advisor_ids": [],
        },
    )
    assert preview_res.status_code == 200, preview_res.text
    preview = preview_res.json()["data"]

    assert preview["summary"]["total_active_enrollments"] == 12
    assert preview["summary"]["assigned_count"] == 12
    assert preview["summary"]["unassigned_count"] == 0

    # Only the 3 advisors from fac0 appear
    assert len(preview["advisor_summaries"]) == 3
    for adv_sum in preview["advisor_summaries"]:
        # Each of the 3 advisors receives exactly 1 EXCELLENT, 1 GOOD, 1 FAIR, total 4 students
        assert adv_sum["tier_counts"]["EXCELLENT"] == 1
        assert adv_sum["tier_counts"]["GOOD"] == 1
        assert adv_sum["tier_counts"]["FAIR"] == 1
        assert adv_sum["total_in_offering"] == 4

    by_code = {p["student_code"]: p for p in preview["proposals"]}
    # Official GPA only: SV11 has gpa=None despite CV text "GPA: 3.95"
    assert by_code["SV11"]["gpa_tier"] == "UNKNOWN"
    # CV read & expertise matching within EXCELLENT tier: SV01 (AI PDF) -> adv_ai, SV02 (Web DOCX) -> adv_web
    assert by_code["SV01"]["cv_status"] == "READ"
    assert by_code["SV01"]["advisor_id"] == str(adv_ai["id"])
    assert by_code["SV02"]["cv_status"] == "READ"
    assert by_code["SV02"]["advisor_id"] == str(adv_web["id"])
    assert by_code["SV03"]["advisor_id"] == str(adv_data["id"])

    # Commit preview assignments
    commit_res = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/commit",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 5,
            "mode": "UNASSIGNED_ONLY",
            "excluded_advisor_ids": [],
            "assignments": [
                {"enrollment_id": p["enrollment_id"], "advisor_id": p["advisor_id"]}
                for p in preview["proposals"]
            ],
        },
    )
    assert commit_res.status_code == 200, commit_res.text
    assert commit_res.json()["data"]["updated_count"] == 12

    # Notifications & Audit logs created
    assert (
        db.scalar(text("SELECT count(*) FROM notifications WHERE type='ENROLLMENT_ADVISOR_ASSIGNED'"))
        == 12
    )
    assert db.scalar(text("SELECT count(*) FROM notifications WHERE type='ADVISOR_ASSIGNED'")) == 3
    assert (
        db.scalar(text("SELECT count(*) FROM audit_logs WHERE action='AUTO_ASSIGN_ADVISORS'"))
        == 1
    )


def test_auto_assign_caps_exclusion_shortage_and_rebalance(client, db, smtp, school, create_user):
    fac0 = school["faculties"][0]["id"]
    faculty_user = create_user("FACULTY", faculty=fac0)

    # adv1 has per-staff max_supervisions=2 (lower than input 5 -> effective_cap = 2 under Plan Option 1)
    adv1 = _create_advisor(client, school, create_user, fac0, "GV_CAP1", "TS. Trần Hạn Mức", "AI", 2)
    adv2 = _create_advisor(client, school, create_user, fac0, "GV_CAP2", "TS. Nguyễn Rảnh", "Web", 10)

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    db.execute(
        text("UPDATE student_profiles SET gpa=3.8 WHERE student_code='TEST_SV'")
    )
    db.commit()

    s1 = _seed_student_with_enrollment(client, db, smtp, school, "SV_C1", "SV Giỏi C1", 3.4)
    s2 = _seed_student_with_enrollment(client, db, smtp, school, "SV_C2", "SV Khá C2", 2.9)
    _seed_student_with_enrollment(client, db, smtp, school, "SV_C3", "SV Khá C3", 2.7)

    login(client, faculty_user)

    # Exclude adv2 and cap=5 -> only adv1 participates with effective_cap=min(5, 2)=2 for 4 students -> 2 assigned, 2 unassigned
    short_prev = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/preview",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 5,
            "mode": "UNASSIGNED_ONLY",
            "excluded_advisor_ids": [str(adv2["id"])],
        },
    ).json()["data"]
    assert short_prev["summary"]["assigned_count"] == 2
    assert short_prev["summary"]["unassigned_count"] == 2
    adv1_sum = [a for a in short_prev["advisor_summaries"] if a["advisor_id"] == str(adv1["id"])][0]
    assert adv1_sum["effective_cap"] == 2

    # Commit exceeding cap manually (3 distinct students to adv1 whose cap=2) -> 409 ADVISOR_QUOTA_EXCEEDED
    test_sv_eid = str(
        db.scalar(
            text("SELECT ce.id FROM course_enrollments ce JOIN student_profiles sp ON sp.user_id=ce.student_id WHERE sp.student_code='TEST_SV'")
        )
    )
    bad_commit = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/commit",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 5,
            "mode": "UNASSIGNED_ONLY",
            "excluded_advisor_ids": [str(adv2["id"])],
            "assignments": [
                {"enrollment_id": test_sv_eid, "advisor_id": str(adv1["id"])},
                {"enrollment_id": s1["enrollment_id"], "advisor_id": str(adv1["id"])},
                {"enrollment_id": s2["enrollment_id"], "advisor_id": str(adv1["id"])},
            ],
        },
    )
    assert bad_commit.status_code == 409

    # Assign s1 to adv1 manually and mark s1 as having an ACTIVE thesis_assignment; assign s2 to adv1 without thesis
    client.patch(f"{BASE}/faculty/enrollments/{s1['enrollment_id']}/staff", json={"advisor_id": str(adv1["id"])})
    client.patch(f"{BASE}/faculty/enrollments/{s2['enrollment_id']}/staff", json={"advisor_id": str(adv1["id"])})
    tid = uuid4()
    db.execute(
        text("INSERT INTO thesis_topics(id, offering_id, title, creator_id, status) VALUES (:tid, :oid, 'Đề tài khóa', :cid, 'APPROVED')"),
        {"tid": tid, "oid": school["offering"]["id"], "cid": s1["user_id"]},
    )
    db.execute(
        text("INSERT INTO thesis_assignments(id, enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility) VALUES (:aid, :eid, :oid, :tid, :adv, 'ACTIVE', 'PENDING')"),
        {"aid": uuid4(), "eid": s1["enrollment_id"], "oid": school["offering"]["id"], "tid": tid, "adv": adv1["id"]},
    )
    db.commit()

    # Bỏ chế độ REBALANCE_WITHOUT_ASSIGNMENT: gửi mode này phải trả về 422
    rejected_rebal = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/preview",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 3,
            "mode": "REBALANCE_WITHOUT_ASSIGNMENT",
            "excluded_advisor_ids": [],
        },
    )
    assert rejected_rebal.status_code == 422

    # UNASSIGNED_ONLY giữ nguyên toàn bộ SV đã có GVHD (s1 và s2), chỉ phân công 2 SV chưa có GVHD
    only_unassigned = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/preview",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 3,
            "mode": "UNASSIGNED_ONLY",
            "excluded_advisor_ids": [],
        },
    ).json()["data"]
    assert only_unassigned["summary"]["fixed_count"] == 2
    assert only_unassigned["summary"]["target_count"] == 2
    assert only_unassigned["summary"]["assigned_count"] == 2
    assert all(p["enrollment_id"] not in {s1["enrollment_id"], s2["enrollment_id"]} for p in only_unassigned["proposals"])

    # Commit cố chèn s2 (đã có GVHD) qua auto-assign/commit -> 409 ENROLLMENT_ALREADY_ASSIGNED
    bad_auto_assigned = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/commit",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 5,
            "mode": "UNASSIGNED_ONLY",
            "excluded_advisor_ids": [],
            "assignments": [{"enrollment_id": s2["enrollment_id"], "advisor_id": str(adv2["id"])}],
        },
    )
    assert bad_auto_assigned.status_code == 409
    assert bad_auto_assigned.json()["error"]["code"] == "ENROLLMENT_ALREADY_ASSIGNED"


def test_bulk_assign_excel_export_import_and_submission_no_reviewer(
    client, db, smtp, school, create_user
):
    from openpyxl import Workbook, load_workbook

    fac0 = school["faculties"][0]["id"]
    faculty_user = create_user("FACULTY", faculty=fac0)
    adv1 = _create_advisor(client, school, create_user, fac0, "GV_XL1", "TS. Excel 1", "AI", 5)
    adv2 = _create_advisor(client, school, create_user, fac0, "GV_XL2", "TS. Excel 2", "Web", 5)

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    s1 = _seed_student_with_enrollment(client, db, smtp, school, "SV_XL1", "SV Excel 1", 3.65)
    test_sv_eid = str(
        db.scalar(
            text(
                "SELECT ce.id FROM course_enrollments ce JOIN student_profiles sp ON sp.user_id=ce.student_id WHERE sp.student_code='TEST_SV'"
            )
        )
    )
    test_sv_uid = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))

    login(client, faculty_user)
    # 1. Bulk assign both students to adv1
    bulk_res = client.post(
        f"{BASE}/faculty/enrollments/bulk-assign",
        json={
            "enrollment_ids": [test_sv_eid, s1["enrollment_id"]],
            "advisor_id": str(adv1["id"]),
            "reason": "Phân công hàng loạt kiểm thử",
        },
    )
    assert bulk_res.status_code == 200, bulk_res.text
    assert len(bulk_res.json()["data"]) == 2
    assert all(row["assigned_advisor_id"] == str(adv1["id"]) for row in bulk_res.json()["data"])

    # 2. Export Excel template (GVHD-only columns, no reviewer columns)
    tpl = client.get(
        f"{BASE}/faculty/enrollments/export-template",
        params={"offering_id": school["offering"]["id"]},
    )
    assert tpl.status_code == 200
    wb = load_workbook(io.BytesIO(tpl.content))
    assert "PhanCongGV" in wb.sheetnames and "DanhSachGiangVien" in wb.sheetnames
    headers = [str(c).lower() for c in next(wb["PhanCongGV"].iter_rows(values_only=True))]
    assert "advisor_staff_code" in headers
    assert "gpa" in headers and "gpa_tier" in headers
    assert "reviewer_staff_code" not in headers

    # 3. Invalid Excel rolls back cleanly
    bad_wb = Workbook()
    bad_ws = bad_wb.active
    bad_ws.title = "PhanCongGV"
    bad_ws.append(["student_code", "advisor_staff_code", "reason"])
    bad_ws.append(["SV_XL1", "NO_SUCH_GV", "Lỗi mã GV"])
    bad_buf = io.BytesIO()
    bad_wb.save(bad_buf)
    bad_res = client.post(
        f"{BASE}/faculty/enrollments/import-excel",
        data={"offering_id": school["offering"]["id"]},
        files={
            "file": (
                "bad.xlsx",
                bad_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert bad_res.status_code == 422
    assert bad_res.json()["error"]["code"] == "IMPORT_VALIDATION_FAILED"

    # 4. Valid Excel reassigns SV_XL1 to adv2
    good_wb = Workbook()
    good_ws = good_wb.active
    good_ws.title = "PhanCongGV"
    good_ws.append(["student_code", "advisor_staff_code", "reason"])
    good_ws.append(["SV_XL1", "GV_XL2", "Chuyển sang GV_XL2"])
    good_buf = io.BytesIO()
    good_wb.save(good_buf)
    good_res = client.post(
        f"{BASE}/faculty/enrollments/import-excel",
        data={"offering_id": school["offering"]["id"]},
        files={
            "file": (
                "good.xlsx",
                good_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert good_res.status_code == 200, good_res.text
    assert good_res.json()["data"]["updated_count"] == 1
    assert good_res.json()["data"]["items"][0]["assigned_advisor_id"] == str(adv2["id"])

    # 5. Create active thesis & submit report -> verify NO reviewer_assignments created
    tid = uuid4()
    aid = uuid4()
    fid = uuid4()
    db.execute(
        text(
            "INSERT INTO thesis_topics(id, offering_id, title, creator_id, status) VALUES (:tid, :oid, 'Đề tài XL', :cid, 'APPROVED')"
        ),
        {"tid": tid, "oid": school["offering"]["id"], "cid": test_sv_uid},
    )
    db.execute(
        text(
            "INSERT INTO thesis_assignments(id, enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility) VALUES (:aid, :eid, :oid, :tid, :adv, 'ACTIVE', 'PENDING')"
        ),
        {"aid": aid, "eid": test_sv_eid, "oid": school["offering"]["id"], "tid": tid, "adv": adv1["id"]},
    )
    db.execute(
        text(
            """INSERT INTO files(id, owner_id, object_key, sha256, original_name, mime_type, size_bytes, status, visibility, scanned_at)
               VALUES (:id, :owner, :key, :sha, 'BaoCao.pdf', 'application/pdf', 1200, 'READY', 'PRIVATE', now())"""
        ),
        {"id": fid, "owner": test_sv_uid, "key": f"private/{test_sv_uid}/{fid.hex}", "sha": fid.hex * 2},
    )
    db.commit()

    login(client, {"id": test_sv_uid, "username": "official_test_student"})
    my_staff = client.get(f"{BASE}/my-staff").json()["data"]
    assert my_staff["assigned_advisor"]["user_id"] == str(adv1["id"])
    assert my_staff["assigned_reviewer"] is None

    sub = client.post(
        f"{BASE}/assignments/{aid}/submissions",
        json={"report_file_id": str(fid)},
    )
    assert sub.status_code == 201, sub.text
    assert db.scalar(text("SELECT count(*) FROM reviewer_assignments")) == 0
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE type IN ('REVIEWER_ASSIGNED','ENROLLMENT_REVIEWER_ASSIGNED')")
        )
        == 0
    )


def test_default_max_supervisions_15_when_unset(client, db, school, create_user):
    fac0 = school["faculties"][0]["id"]
    faculty_user = create_user("FACULTY", faculty=fac0)
    adv_unset = _create_advisor(
        client,
        school,
        create_user,
        fac0,
        "GV_DEFAULT15",
        "ThS. Mặc Định 15",
        "Backend, Cloud",
        None,
    )

    login(client, faculty_user)
    advisors_res = client.get(f"{BASE}/advisors", params={"offering_id": school["offering"]["id"]})
    assert advisors_res.status_code == 200, advisors_res.text
    matched = [a for a in advisors_res.json()["data"] if a["user_id"] == str(adv_unset["id"])]
    assert len(matched) == 1
    assert matched[0]["max_supervisions"] == 15

    # Khi trần đợt = 20 nhưng GV chưa được Khoa phân giới hạn riêng -> trần hiệu lực phải lấy mặc định 15
    preview_20 = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/preview",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 20,
            "mode": "UNASSIGNED_ONLY",
            "excluded_advisor_ids": [],
        },
    )
    assert preview_20.status_code == 200, preview_20.text
    summary_20 = [
        a
        for a in preview_20.json()["data"]["advisor_summaries"]
        if a["advisor_id"] == str(adv_unset["id"])
    ][0]
    assert summary_20["max_supervisions"] == 15
    assert summary_20["effective_cap"] == 15

    # Khi trần đợt = 8 < mặc định 15 -> trần hiệu lực lấy min(8, 15) = 8
    preview_8 = client.post(
        f"{BASE}/faculty/enrollments/auto-assign/preview",
        json={
            "offering_id": school["offering"]["id"],
            "max_students_per_advisor": 8,
            "mode": "UNASSIGNED_ONLY",
            "excluded_advisor_ids": [],
        },
    )
    assert preview_8.status_code == 200, preview_8.text
    summary_8 = [
        a
        for a in preview_8.json()["data"]["advisor_summaries"]
        if a["advisor_id"] == str(adv_unset["id"])
    ][0]
    assert summary_8["max_supervisions"] == 15
    assert summary_8["effective_cap"] == 8


def test_mandatory_reason_split_audit_old_advisor_notif_and_history(
    client, db, smtp, school, create_user
):
    from openpyxl import Workbook

    fac0 = school["faculties"][0]["id"]
    fac1 = school["faculties"][1]["id"]
    faculty_user = create_user("FACULTY", faculty=fac0)
    other_faculty_user = create_user("FACULTY", faculty=fac1)

    adv1 = _create_advisor(client, school, create_user, fac0, "GV_HIS1", "TS. Lịch Sử 1", "AI, ML", 10)
    adv2 = _create_advisor(client, school, create_user, fac0, "GV_HIS2", "ThS. Lịch Sử 2", "Web, Cloud", 10)

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    s2 = _seed_student_with_enrollment(client, db, smtp, school, "SV_HIS2", "Nguyễn Lịch Sử 2", 3.55)
    test_sv_eid = str(
        db.scalar(
            text(
                "SELECT ce.id FROM course_enrollments ce JOIN student_profiles sp ON sp.user_id=ce.student_id WHERE sp.student_code='TEST_SV'"
            )
        )
    )
    test_sv_uid = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))

    # 1. Phân công lần đầu (chưa có GVHD) không cần nhập lý do vẫn thành công và ghi log ASSIGNED
    login(client, faculty_user)
    assign1 = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"advisor_id": str(adv1["id"])},
    )
    assert assign1.status_code == 200, assign1.text
    assert assign1.json()["data"]["assigned_advisor_id"] == str(adv1["id"])

    # 2. Đổi GVHD khi đã có GVHD mà thiếu/ngắn lý do -> 422 REASON_REQUIRED
    no_reason_reassign = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"advisor_id": str(adv2["id"])},
    )
    assert no_reason_reassign.status_code == 422
    assert no_reason_reassign.json()["error"]["code"] == "REASON_REQUIRED"

    short_reason_reassign = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"advisor_id": str(adv2["id"]), "reason": "doi"},
    )
    assert short_reason_reassign.status_code == 422
    assert short_reason_reassign.json()["error"]["code"] == "REASON_REQUIRED"

    # 3. Đổi GVHD có lý do hợp lệ -> ghi log REASSIGNED, gửi thông báo GVHD cũ + GVHD mới + SV
    ok_reassign = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={
            "advisor_id": str(adv2["id"]),
            "reason": "Điều chỉnh GVHD theo đúng hướng nghiên cứu Web",
        },
    )
    assert ok_reassign.status_code == 200, ok_reassign.text
    assert ok_reassign.json()["data"]["assigned_advisor_id"] == str(adv2["id"])

    old_adv_unassign_notifs = db.scalar(
        text(
            "SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='ADVISOR_UNASSIGNED'"
        ),
        {"uid": adv1["id"]},
    )
    assert old_adv_unassign_notifs == 1
    stu_reassign_notifs = db.scalar(
        text(
            "SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='ENROLLMENT_ADVISOR_REASSIGNED'"
        ),
        {"uid": test_sv_uid},
    )
    assert stu_reassign_notifs == 1

    # 4. Gỡ GVHD thiếu lý do -> 422 REASON_REQUIRED; có lý do -> ghi log UNASSIGNED & báo GVHD cũ
    no_reason_unassign = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"unassign_advisor": True},
    )
    assert no_reason_unassign.status_code == 422
    assert no_reason_unassign.json()["error"]["code"] == "REASON_REQUIRED"

    ok_unassign = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={
            "unassign_advisor": True,
            "reason": "GVHD bận công tác dài hạn, tạm gỡ chờ phân công mới",
        },
    )
    assert ok_unassign.status_code == 200, ok_unassign.text
    assert ok_unassign.json()["data"]["assigned_advisor_id"] is None
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='ADVISOR_UNASSIGNED'"
            ),
            {"uid": adv2["id"]},
        )
        == 1
    )

    # 5. Bulk assign chứa SV đã có GVHD mà không có lý do -> 422 REASON_REQUIRED và rollback toàn bộ
    assert (
        client.patch(
            f"{BASE}/faculty/enrollments/{s2['enrollment_id']}/staff",
            json={"advisor_id": str(adv1["id"])},
        ).status_code
        == 200
    )
    bulk_fail = client.post(
        f"{BASE}/faculty/enrollments/bulk-assign",
        json={
            "enrollment_ids": [test_sv_eid, s2["enrollment_id"]],
            "advisor_id": str(adv2["id"]),
        },
    )
    assert bulk_fail.status_code == 422
    assert bulk_fail.json()["error"]["code"] == "REASON_REQUIRED"
    # Đảm bảo test_sv vẫn chưa bị gán adv2 do transaction rollback
    assert (
        db.scalar(
            text("SELECT assigned_advisor_id FROM course_enrollments WHERE id=:eid"),
            {"eid": test_sv_eid},
        )
        is None
    )

    bulk_ok = client.post(
        f"{BASE}/faculty/enrollments/bulk-assign",
        json={
            "enrollment_ids": [test_sv_eid, s2["enrollment_id"]],
            "advisor_id": str(adv2["id"]),
            "reason": "Cân đối lại số lượng sinh viên theo nhóm chuyên môn",
        },
    )
    assert bulk_ok.status_code == 200, bulk_ok.text

    # 6. Import Excel đổi GVHD nhưng bỏ trống cột reason -> 422 IMPORT_VALIDATION_FAILED
    bad_wb = Workbook()
    bad_ws = bad_wb.active
    bad_ws.title = "PhanCongGV"
    bad_ws.append(["student_code", "advisor_staff_code", "reason"])
    bad_ws.append(["SV_HIS2", "GV_HIS1", ""])
    bad_buf = io.BytesIO()
    bad_wb.save(bad_buf)
    xl_fail = client.post(
        f"{BASE}/faculty/enrollments/import-excel",
        data={"offering_id": school["offering"]["id"]},
        files={
            "file": (
                "missing_reason.xlsx",
                bad_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert xl_fail.status_code == 422
    assert xl_fail.json()["error"]["code"] == "IMPORT_VALIDATION_FAILED"

    # 7. Siết chặt nghiệp vụ: không cho chọn GVHD khác Khoa, kiểm tra ADVISOR_APPROVED proposal, và auto-assign chỉ gán SV chưa có GVHD
    other_adv = _create_advisor(client, school, create_user, fac1, "GV_FAC1", "TS. Khoa Khác", "AI", 10)
    login(client, faculty_user)
    cross_fac = client.patch(
        f"{BASE}/faculty/enrollments/{s2['enrollment_id']}/staff",
        json={
            "advisor_id": str(other_adv["id"]),
            "reason": "Thử gán giảng viên thuộc khoa khác",
        },
    )
    assert cross_fac.status_code == 409
    assert cross_fac.json()["error"]["code"] == "ADVISOR_WRONG_FACULTY"

    # Đề xuất đang ADVISOR_APPROVED -> cấm gỡ GVHD; cho phép đổi GVHD khác nhưng phải reset proposal về SUBMITTED
    prop_id = uuid4()
    db.execute(
        text(
            """INSERT INTO topic_proposals(id, enrollment_id, advisor_id, status)
               VALUES (:pid, :eid, :aid, 'ADVISOR_APPROVED')"""
        ),
        {"pid": prop_id, "eid": s2["enrollment_id"], "aid": adv2["id"]},
    )
    db.commit()

    locked_unassign = client.patch(
        f"{BASE}/faculty/enrollments/{s2['enrollment_id']}/staff",
        json={"unassign_advisor": True, "reason": "Thử gỡ khi đề xuất đã được GV duyệt"},
    )
    assert locked_unassign.status_code == 409
    assert locked_unassign.json()["error"]["code"] == "PROPOSAL_IN_REVIEW_LOCKED"

    reassign_prop = client.patch(
        f"{BASE}/faculty/enrollments/{s2['enrollment_id']}/staff",
        json={
            "advisor_id": str(adv1["id"]),
            "reason": "Chuyển GVHD mới để xem xét lại đề xuất đã nộp",
        },
    )
    assert reassign_prop.status_code == 200, reassign_prop.text
    prop_after = (
        db.execute(
            text("SELECT advisor_id, status FROM topic_proposals WHERE id=:pid"),
            {"pid": prop_id},
        )
        .mappings()
        .first()
    )
    assert str(prop_after["advisor_id"]) == str(adv1["id"])
    assert prop_after["status"] == "SUBMITTED"

    # 8. Lịch sử phân công của Khoa + phân quyền theo Khoa + bộ lọc (action, source, advisor_id)
    hist_all = client.get(
        f"{BASE}/faculty/advisor-history",
        params={"offering_id": school["offering"]["id"]},
    )
    assert hist_all.status_code == 200, hist_all.text
    items = hist_all.json()["data"]
    actions_seen = {it["action"] for it in items}
    assert {
        "ENROLLMENT_ADVISOR_ASSIGNED",
        "ENROLLMENT_ADVISOR_REASSIGNED",
        "ENROLLMENT_ADVISOR_UNASSIGNED",
    }.issubset(actions_seen)

    hist_reassigned = client.get(
        f"{BASE}/faculty/advisor-history",
        params={
            "enrollment_id": test_sv_eid,
            "action": "ENROLLMENT_ADVISOR_REASSIGNED",
        },
    )
    assert hist_reassigned.status_code == 200
    re_items = hist_reassigned.json()["data"]
    assert len(re_items) >= 1
    assert all(it["reason"] and len(it["reason"]) >= 5 for it in re_items)

    hist_by_advisor = client.get(
        f"{BASE}/faculty/advisor-history",
        params={"advisor_id": str(adv1["id"])},
    )
    assert hist_by_advisor.status_code == 200
    assert all(
        it["from_advisor_id"] == str(adv1["id"]) or it["to_advisor_id"] == str(adv1["id"])
        for it in hist_by_advisor.json()["data"]
    )

    # Khoa khác không được thấy lịch sử của Khoa này
    login(client, other_faculty_user)
    other_hist = client.get(f"{BASE}/faculty/advisor-history")
    assert other_hist.status_code == 200
    assert other_hist.json()["data"] == []

    # 9. Đổi GVHD trên thesis_assignments bắt buộc reason, đồng bộ lịch sử + khóa khi có evaluation / lịch BV / READY
    tid = uuid4()
    aid = uuid4()
    db.execute(
        text(
            "INSERT INTO thesis_topics(id, offering_id, title, creator_id, status) VALUES (:tid, :oid, 'Đề tài History', :cid, 'APPROVED')"
        ),
        {"tid": tid, "oid": school["offering"]["id"], "cid": test_sv_uid},
    )
    db.execute(
        text(
            "INSERT INTO thesis_assignments(id, enrollment_id, offering_id, topic_id, advisor_id, status, defense_eligibility) VALUES (:aid, :eid, :oid, :tid, :adv, 'ACTIVE', 'PENDING')"
        ),
        {"aid": aid, "eid": test_sv_eid, "oid": school["offering"]["id"], "tid": tid, "adv": adv1["id"]},
    )
    db.commit()

    login(client, faculty_user)
    ta_no_reason = client.patch(
        f"{BASE}/assignments/{aid}/advisor",
        json={"advisor_id": str(adv2["id"])},
    )
    assert ta_no_reason.status_code == 422
    assert ta_no_reason.json()["error"]["code"] == "REASON_REQUIRED"

    ta_ok = client.patch(
        f"{BASE}/assignments/{aid}/advisor",
        json={
            "advisor_id": str(adv2["id"]),
            "reason": "Điều chuyển giảng viên phụ trách ĐATN sang nhóm chuyên đề mới",
        },
    )
    assert ta_ok.status_code == 200, ta_ok.text
    hist_after_ta = client.get(
        f"{BASE}/faculty/advisor-history",
        params={"enrollment_id": test_sv_eid, "source": "ASSIGNMENT_REASSIGN"},
    ).json()["data"]
    assert len(hist_after_ta) == 1
    assert hist_after_ta[0]["action"] == "ENROLLMENT_ADVISOR_REASSIGNED"

    # Khóa đổi GVHD khi đã nộp advisor_evaluations (SUBMITTED)
    eval_id = uuid4()
    db.execute(
        text(
            """INSERT INTO advisor_evaluations(id, assignment_id, evaluator_id, score, defense_recommendation, status, submitted_at)
               VALUES (:id, :aid, :eid, 8.5, 'READY', 'SUBMITTED', now())"""
        ),
        {"id": eval_id, "aid": aid, "eid": adv2["id"]},
    )
    db.commit()
    locked_eval = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"advisor_id": str(adv1["id"]), "reason": "Thử đổi GVHD sau khi đã có đánh giá"},
    )
    assert locked_eval.status_code == 409
    assert locked_eval.json()["error"]["code"] == "ADVISOR_EVALUATION_LOCKED"

    # Xóa đánh giá tạm để kiểm tra khóa DEFENSE_ALREADY_READY và DEFENSE_SCHEDULED_LOCKED
    db.execute(text("DELETE FROM advisor_evaluations WHERE id=:id"), {"id": eval_id})
    db.execute(
        text("UPDATE thesis_assignments SET defense_eligibility='READY' WHERE id=:aid"),
        {"aid": aid},
    )
    db.commit()
    locked_ready = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"advisor_id": str(adv1["id"]), "reason": "Thử đổi GVHD khi đã chốt đủ điều kiện bảo vệ"},
    )
    assert locked_ready.status_code == 409
    assert locked_ready.json()["error"]["code"] == "DEFENSE_ALREADY_READY"

    panel_id = uuid4()
    sched_id = uuid4()
    db.execute(
        text(
            """INSERT INTO defense_panels(id, offering_id, name, session_at, status)
               VALUES (:pid, :oid, 'Hội đồng Test', now() + interval '3 days', 'DRAFT')"""
        ),
        {"pid": panel_id, "oid": school["offering"]["id"]},
    )
    db.execute(
        text(
            """INSERT INTO defense_schedules(id, panel_id, assignment_id, start_at, end_at, room, status)
               VALUES (:sid, :pid, :aid, now() + interval '3 days', now() + interval '3 days 1 hour', 'P.101', 'SCHEDULED')"""
        ),
        {"sid": sched_id, "pid": panel_id, "aid": aid},
    )
    db.commit()
    locked_sched = client.patch(
        f"{BASE}/assignments/{aid}/advisor",
        json={"advisor_id": str(adv1["id"]), "reason": "Thử đổi GVHD khi đã xếp lịch hội đồng"},
    )
    assert locked_sched.status_code == 409
    assert locked_sched.json()["error"]["code"] == "DEFENSE_SCHEDULED_LOCKED"


def test_audit_10_items_scope_closed_offering_locks_and_approval_events(
    client, db, smtp, school, create_user
):
    from openpyxl import load_workbook

    fac0 = school["faculties"][0]["id"]
    fac1 = school["faculties"][1]["id"]
    faculty_user = create_user("FACULTY", faculty=fac0)

    adv_f0 = _create_advisor(client, school, create_user, fac0, "GV_F0", "TS. Khoa 0", "AI", 2)
    adv_f1 = _create_advisor(client, school, create_user, fac1, "GV_F1", "TS. Khoa 1", "Web", 5)

    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    sv2 = _seed_student_with_enrollment(client, db, smtp, school, "SV_AUD2", "Trần Kiểm Định 2", 3.45)
    sv3 = _seed_student_with_enrollment(client, db, smtp, school, "SV_AUD3", "Lê Kiểm Định 3", 3.15)
    test_sv_eid = str(
        db.scalar(
            text(
                "SELECT ce.id FROM course_enrollments ce JOIN student_profiles sp ON sp.user_id=ce.student_id WHERE sp.student_code='TEST_SV'"
            )
        )
    )
    test_sv_uid = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))

    # Hạng mục 2: FACULTY gọi GET /thesis/advisors và export-template không truyền offering_id -> chỉ thấy GV khoa mình
    login(client, faculty_user)
    advs_no_off = client.get(f"{BASE}/advisors").json()["data"]
    adv_ids = {a["user_id"] for a in advs_no_off}
    assert str(adv_f0["id"]) in adv_ids
    assert str(adv_f1["id"]) not in adv_ids

    tpl = client.get(f"{BASE}/faculty/enrollments/export-template")
    assert tpl.status_code == 200
    wb = load_workbook(io.BytesIO(tpl.content))
    staff_codes = [row[0] for row in list(wb["DanhSachGiangVien"].iter_rows(values_only=True))[1:]]
    assert "GV_F0" in staff_codes
    assert "GV_F1" not in staff_codes

    # Hạng mục 3 & 6: Tạo đợt 2 (CLOSED) và đợt 3 (OPEN) trong cùng Khoa; tạo GV bị giới hạn role theo offering_id = school['offering']['id']
    closed_off_id = uuid4()
    open_off2_id = uuid4()
    db.execute(
        text(
            """INSERT INTO course_offerings(id, term_id, faculty_id, name, start_at, end_at, enrollment_deadline, status)
               VALUES
                 (:closed_id, :tid, :fid, 'Đợt đã đóng', now() - interval '90 days', now() - interval '10 days', now() - interval '30 days', 'CLOSED'),
                 (:open2_id, :tid, :fid, 'Đợt mở thứ 2', now() - interval '1 day', now() + interval '60 days', now() + interval '15 days', 'OPEN')"""
        ),
        {"closed_id": closed_off_id, "open2_id": open_off2_id, "tid": school["term"]["id"], "fid": fac0},
    )
    # Gán 2 sinh viên ACTIVE cho adv_f0 (max_supervisions=2) trong đợt CLOSED -> không được tính vào tải hiện tại
    for extra_uid in (test_sv_uid, sv2["user_id"]):
        db.execute(
            text(
                """INSERT INTO student_eligibility_checks(id, offering_id, student_id, status)
                   VALUES (:elid, :oid, :sid, 'APPROVED')"""
            ),
            {"elid": uuid4(), "oid": closed_off_id, "sid": extra_uid},
        )
        db.execute(
            text(
                """INSERT INTO course_enrollments(id, offering_id, student_id, assigned_advisor_id, status)
                   VALUES (:eid, :oid, :sid, :aid, 'ACTIVE')"""
            ),
            {"eid": uuid4(), "oid": closed_off_id, "sid": extra_uid, "aid": adv_f0["id"]},
        )

    # Tạo GV_SCOPE chỉ có role ADVISOR cho đợt 1 (school['offering']['id']), không có hiệu lực ở đợt 2 (open_off2_id)
    scoped_adv_user = create_user("ADVISOR", faculty=fac0)
    db.execute(
        text("UPDATE user_roles SET offering_id=:oid WHERE user_id=:uid"),
        {"oid": school["offering"]["id"], "uid": scoped_adv_user["id"]},
    )
    db.commit()
    login(client, school["trainer"])
    from tests.test_academic import post as academic_post

    academic_post(
        client,
        "staff",
        {
            "user_id": str(scoped_adv_user["id"]),
            "staff_code": "GV_SCOPE",
            "full_name": "ThS. Giới Hạn Đợt 1",
            "faculty_id": fac0,
            "expertise": "Mobile",
            "max_supervisions": 10,
            "reason": "Tạo GVHD giới hạn theo đợt 1",
        },
    )

    login(client, faculty_user)
    advs_off1 = client.get(f"{BASE}/advisors", params={"offering_id": school["offering"]["id"]}).json()["data"]
    adv_f0_info = [a for a in advs_off1 if a["user_id"] == str(adv_f0["id"])][0]
    assert adv_f0_info["current_supervisions"] == 0  # Không tính 2 SV từ đợt CLOSED
    assert any(a["user_id"] == str(scoped_adv_user["id"]) for a in advs_off1)

    advs_off2 = client.get(f"{BASE}/advisors", params={"offering_id": str(open_off2_id)}).json()["data"]
    assert all(a["user_id"] != str(scoped_adv_user["id"]) for a in advs_off2)

    # Ghi danh sv3 vào đợt 2 (open_off2_id) và thử gán GV_SCOPE -> 409 STAFF_ROLE_INVALID; gán adv_f0 -> 200
    eid_off2 = uuid4()
    db.execute(
        text(
            """INSERT INTO student_eligibility_checks(id, offering_id, student_id, status)
               VALUES (:elid, :oid, :sid, 'APPROVED')"""
        ),
        {"elid": uuid4(), "oid": open_off2_id, "sid": sv3["user_id"]},
    )
    db.execute(
        text("INSERT INTO course_enrollments(id, offering_id, student_id, status) VALUES (:eid, :oid, :sid, 'ACTIVE')"),
        {"eid": eid_off2, "oid": open_off2_id, "sid": sv3["user_id"]},
    )
    db.commit()
    scoped_block = client.patch(
        f"{BASE}/faculty/enrollments/{eid_off2}/staff",
        json={"advisor_id": str(scoped_adv_user["id"])},
    )
    assert scoped_block.status_code == 409
    assert scoped_block.json()["error"]["code"] == "STAFF_ROLE_INVALID"

    assign_despite_closed = client.patch(
        f"{BASE}/faculty/enrollments/{eid_off2}/staff",
        json={"advisor_id": str(adv_f0["id"])},
    )
    assert assign_despite_closed.status_code == 200, assign_despite_closed.text

    # Hạng mục 4: Đề xuất SUBMITTED -> cấm gỡ GVHD (409 PROPOSAL_IN_REVIEW_LOCKED); đề xuất CHANGES_REQUESTED -> gỡ được & reset về DRAFT
    assert (
        client.patch(
            f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
            json={"advisor_id": str(adv_f0["id"])},
        ).status_code
        == 200
    )
    prop_sub_id = uuid4()
    db.execute(
        text("INSERT INTO topic_proposals(id, enrollment_id, advisor_id, status) VALUES (:pid, :eid, :aid, 'SUBMITTED')"),
        {"pid": prop_sub_id, "eid": test_sv_eid, "aid": adv_f0["id"]},
    )
    db.commit()
    unassign_sub = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"unassign_advisor": True, "reason": "Thử gỡ GVHD khi đề xuất đang SUBMITTED"},
    )
    assert unassign_sub.status_code == 409
    assert unassign_sub.json()["error"]["code"] == "PROPOSAL_IN_REVIEW_LOCKED"

    # Đổi sang CHANGES_REQUESTED có feedback -> đổi GVHD tiền tố góp ý cũ; sau đó gỡ GVHD -> reset DRAFT & clear feedback
    db.execute(
        text(
            "UPDATE topic_proposals SET status='CHANGES_REQUESTED', advisor_feedback='Cần bổ sung mục tiêu' WHERE id=:pid"
        ),
        {"pid": prop_sub_id},
    )
    db.commit()
    adv_b = _create_advisor(client, school, create_user, fac0, "GV_B", "TS. GV B", "AI", 10)
    login(client, faculty_user)
    reassign_cr = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"advisor_id": str(adv_b["id"]), "reason": "Chuyển GVHD mới tiếp nhận đề xuất đang chỉnh sửa"},
    )
    assert reassign_cr.status_code == 200, reassign_cr.text
    fb_after = db.scalar(text("SELECT advisor_feedback FROM topic_proposals WHERE id=:pid"), {"pid": prop_sub_id})
    assert fb_after.startswith("[Góp ý từ GVHD trước]:")

    unassign_cr = client.patch(
        f"{BASE}/faculty/enrollments/{test_sv_eid}/staff",
        json={"unassign_advisor": True, "reason": "Gỡ tạm GVHD khi SV cần viết lại đề xuất từ đầu"},
    )
    assert unassign_cr.status_code == 200, unassign_cr.text
    prop_reset = db.execute(
        text("SELECT advisor_id, status, advisor_feedback FROM topic_proposals WHERE id=:pid"),
        {"pid": prop_sub_id},
    ).mappings().first()
    assert prop_reset["advisor_id"] is None
    assert prop_reset["status"] == "DRAFT"
    assert prop_reset["advisor_feedback"] is None

    # Hạng mục 7: approval_events ghi đầy đủ cho REASSIGNED và UNASSIGNED
    ev_actions = set(
        db.scalars(
            text("SELECT action FROM approval_events WHERE entity_type='course_enrollments' AND entity_id=:eid"),
            {"eid": test_sv_eid},
        ).all()
    )
    assert {"ENROLLMENT_ADVISOR_REASSIGNED", "ENROLLMENT_ADVISOR_UNASSIGNED"}.issubset(ev_actions)

    # Hạng mục 5: Reset defense_eligibility NOT_READY -> PENDING khi đổi GVHD; chặn VERIFIED submission, APPROVED evaluation, LOCKED final_grades
    assert (
        client.patch(
            f"{BASE}/faculty/enrollments/{sv2['enrollment_id']}/staff",
            json={"advisor_id": str(adv_f0["id"])},
        ).status_code
        == 200
    )
    tid2 = uuid4()
    aid2 = uuid4()
    db.execute(
        text("INSERT INTO thesis_topics(id, offering_id, title, creator_id, status) VALUES (:tid, :oid, 'Đề tài 5', :cid, 'APPROVED')"),
        {"tid": tid2, "oid": school["offering"]["id"], "cid": sv2["user_id"]},
    )
    db.execute(
        text(
            """INSERT INTO thesis_assignments(
                   id, enrollment_id, offering_id, topic_id, advisor_id, status,
                   defense_eligibility, eligibility_reason, eligibility_decided_by, eligibility_decided_at
               ) VALUES (:aid, :eid, :oid, :tid, :adv, 'ACTIVE', 'NOT_READY', 'Chưa đạt tiến độ', :dec, now())"""
        ),
        {"aid": aid2, "eid": sv2["enrollment_id"], "oid": school["offering"]["id"], "tid": tid2, "adv": adv_f0["id"], "dec": adv_f0["id"]},
    )
    db.commit()

    reassign_not_ready = client.patch(
        f"{BASE}/faculty/enrollments/{sv2['enrollment_id']}/staff",
        json={"advisor_id": str(adv_b["id"]), "reason": "Đổi GVHD khác để đánh giá lại điều kiện bảo vệ"},
    )
    assert reassign_not_ready.status_code == 200, reassign_not_ready.text
    ta2_after = db.execute(
        text(
            """SELECT advisor_id, defense_eligibility, eligibility_reason, eligibility_decided_by, eligibility_decided_at
               FROM thesis_assignments WHERE id=:aid"""
        ),
        {"aid": aid2},
    ).mappings().first()
    assert str(ta2_after["advisor_id"]) == str(adv_b["id"])
    assert ta2_after["defense_eligibility"] == "PENDING"
    assert ta2_after["eligibility_reason"] is None
    assert ta2_after["eligibility_decided_by"] is None
    assert ta2_after["eligibility_decided_at"] is None

    # thesis_submissions VERIFIED -> 409 SUBMISSION_VERIFIED_LOCKED
    sub_id = uuid4()
    db.execute(
        text("INSERT INTO thesis_submissions(id, assignment_id, status, verified_by, verified_at) VALUES (:id, :aid, 'VERIFIED', :vb, now())"),
        {"id": sub_id, "aid": aid2, "vb": adv_b["id"]},
    )
    db.commit()
    locked_sub = client.patch(
        f"{BASE}/faculty/enrollments/{sv2['enrollment_id']}/staff",
        json={"advisor_id": str(adv_f0["id"]), "reason": "Thử đổi khi bài nộp đã VERIFIED"},
    )
    assert locked_sub.status_code == 409
    assert locked_sub.json()["error"]["code"] == "SUBMISSION_VERIFIED_LOCKED"

    # advisor_evaluations APPROVED -> 409 ADVISOR_EVALUATION_LOCKED
    db.execute(text("DELETE FROM thesis_submissions WHERE id=:id"), {"id": sub_id})
    eval_app_id = uuid4()
    db.execute(
        text(
            """INSERT INTO advisor_evaluations(id, assignment_id, evaluator_id, score, defense_recommendation, status, submitted_at)
               VALUES (:id, :aid, :eid, 9.0, 'READY', 'APPROVED', now())"""
        ),
        {"id": eval_app_id, "aid": aid2, "eid": adv_b["id"]},
    )
    db.commit()
    locked_eval_app = client.patch(
        f"{BASE}/faculty/enrollments/{sv2['enrollment_id']}/staff",
        json={"advisor_id": str(adv_f0["id"]), "reason": "Thử đổi khi đánh giá đã APPROVED"},
    )
    assert locked_eval_app.status_code == 409
    assert locked_eval_app.json()["error"]["code"] == "ADVISOR_EVALUATION_LOCKED"

    # final_grades LOCKED -> 409 FINAL_GRADE_LOCKED
    db.execute(text("DELETE FROM advisor_evaluations WHERE id=:id"), {"id": eval_app_id})
    fg_id = uuid4()
    db.execute(
        text(
            """INSERT INTO final_grades(
                   id, enrollment_id, policy_version, policy_snapshot,
                   tt_score, advisor_score, council_score, datn_score, final_score, final_display_score,
                   grade_status, locked_by, locked_at
               )
               VALUES (
                   :id, :eid, 1, '{}'::jsonb,
                   8.0, 8.5, 8.5, 8.5, 8.4, 8.4,
                   'LOCKED', :lb, now()
               )"""
        ),
        {"id": fg_id, "eid": sv2["enrollment_id"], "lb": faculty_user["id"]},
    )
    db.commit()
    locked_fg = client.patch(
        f"{BASE}/faculty/enrollments/{sv2['enrollment_id']}/staff",
        json={"advisor_id": str(adv_f0["id"]), "reason": "Thử đổi khi bảng điểm đã LOCKED"},
    )
    assert locked_fg.status_code == 409
    assert locked_fg.json()["error"]["code"] == "FINAL_GRADE_LOCKED"


def test_excel_skip_unchanged_duplicate_student_and_same_advisor_reassign_noop(
    client, db, smtp, school, create_user
):
    from pathlib import Path

    from openpyxl import Workbook

    fac0 = school["faculties"][0]["id"]
    faculty_user = create_user("FACULTY", faculty=fac0)
    adv1 = _create_advisor(client, school, create_user, fac0, "GV_EX1", "TS. GV Excel 1", "AI", 10)
    adv2 = _create_advisor(client, school, create_user, fac0, "GV_EX2", "TS. GV Excel 2", "Web", 10)

    sv1 = _seed_student_with_enrollment(client, db, smtp, school, "SV_EX1", "Nguyễn Excel 1", 3.5)
    _seed_student_with_enrollment(client, db, smtp, school, "SV_EX2", "Trần Excel 2", 3.2)

    login(client, faculty_user)
    # Gán sẵn SV_EX1 -> GV_EX1
    r_init = client.patch(
        f"{BASE}/faculty/enrollments/{sv1['enrollment_id']}/staff",
        json={"advisor_id": str(adv1["id"])},
    )
    assert r_init.status_code == 200, r_init.text

    # 1. Import Excel gồm 1 dòng giữ nguyên (SV_EX1 -> GV_EX1, không cần reason) + 1 dòng mới (SV_EX2 -> GV_EX2)
    #    -> updated_count phải == 1 (không đếm nhầm dòng giữ nguyên)
    wb_mix = Workbook()
    ws_mix = wb_mix.active
    ws_mix.title = "PhanCongGV"
    ws_mix.append(["student_code", "advisor_staff_code", "reason"])
    ws_mix.append(["SV_EX1", "GV_EX1", ""])
    ws_mix.append(["SV_EX2", "GV_EX2", ""])
    buf_mix = io.BytesIO()
    wb_mix.save(buf_mix)
    res_mix = client.post(
        f"{BASE}/faculty/enrollments/import-excel",
        data={"offering_id": school["offering"]["id"]},
        files={
            "file": (
                "mix.xlsx",
                buf_mix.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert res_mix.status_code == 200, res_mix.text
    assert res_mix.json()["data"]["updated_count"] == 1
    assert len(res_mix.json()["data"]["items"]) == 1
    assert res_mix.json()["data"]["items"][0]["student_code"] == "SV_EX2"
    assert res_mix.json()["data"]["items"][0]["assigned_advisor_id"] == str(adv2["id"])

    # 2. Import lại file Excel chỉ gồm các dòng giữ nguyên GVHD cũ -> 422 EMPTY_IMPORT
    wb_same = Workbook()
    ws_same = wb_same.active
    ws_same.title = "PhanCongGV"
    ws_same.append(["student_code", "advisor_staff_code", "reason"])
    ws_same.append(["SV_EX1", "GV_EX1", ""])
    ws_same.append(["SV_EX2", "GV_EX2", ""])
    buf_same = io.BytesIO()
    wb_same.save(buf_same)
    res_same = client.post(
        f"{BASE}/faculty/enrollments/import-excel",
        data={"offering_id": school["offering"]["id"]},
        files={
            "file": (
                "same.xlsx",
                buf_same.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert res_same.status_code == 422
    assert res_same.json()["error"]["code"] == "EMPTY_IMPORT"

    # 3. Import Excel có 2 dòng trùng student_code (SV_EX1 xuất hiện 2 lần) -> 422 IMPORT_VALIDATION_FAILED
    wb_dup = Workbook()
    ws_dup = wb_dup.active
    ws_dup.title = "PhanCongGV"
    ws_dup.append(["student_code", "advisor_staff_code", "reason"])
    ws_dup.append(["SV_EX1", "GV_EX1", ""])
    ws_dup.append(["SV_EX1", "GV_EX2", "Đổi thử sang GV2"])
    buf_dup = io.BytesIO()
    wb_dup.save(buf_dup)
    res_dup = client.post(
        f"{BASE}/faculty/enrollments/import-excel",
        data={"offering_id": school["offering"]["id"]},
        files={
            "file": (
                "dup.xlsx",
                buf_dup.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert res_dup.status_code == 422
    dup_err = res_dup.json()["error"]
    assert dup_err["code"] == "IMPORT_VALIDATION_FAILED"
    assert any("lặp lại nhiều dòng" in e["message"] for e in dup_err["details"]["errors"])
    # Đảm bảo SV_EX1 vẫn giữ nguyên GV_EX1 (không commit dở dang)
    cur_adv_sv1 = db.scalar(
        text("SELECT assigned_advisor_id FROM course_enrollments WHERE id=:eid"),
        {"eid": sv1["enrollment_id"]},
    )
    assert str(cur_adv_sv1) == str(adv1["id"])

    # 4. PATCH /thesis/assignments/{id}/advisor với ĐÚNG GVHD cũ không được reset NOT_READY -> PENDING
    tid = uuid4()
    aid = uuid4()
    db.execute(
        text(
            "INSERT INTO thesis_topics(id, offering_id, title, creator_id, status) VALUES (:tid, :oid, 'Đề tài Same Advisor', :cid, 'APPROVED')"
        ),
        {"tid": tid, "oid": school["offering"]["id"], "cid": sv1["user_id"]},
    )
    db.execute(
        text(
            """INSERT INTO thesis_assignments(
                   id, enrollment_id, offering_id, topic_id, advisor_id, status,
                   defense_eligibility, eligibility_reason, eligibility_decided_by, eligibility_decided_at
               ) VALUES (:aid, :eid, :oid, :tid, :adv, 'ACTIVE', 'NOT_READY', 'Chưa đạt tiến độ', :dec, now())"""
        ),
        {
            "aid": aid,
            "eid": sv1["enrollment_id"],
            "oid": school["offering"]["id"],
            "tid": tid,
            "adv": adv1["id"],
            "dec": adv1["id"],
        },
    )
    db.commit()

    res_noop = client.patch(
        f"{BASE}/assignments/{aid}/advisor",
        json={"advisor_id": str(adv1["id"])},
    )
    assert res_noop.status_code == 200, res_noop.text
    ta_after = db.execute(
        text("SELECT defense_eligibility, eligibility_reason, eligibility_decided_by FROM thesis_assignments WHERE id=:aid"),
        {"aid": aid},
    ).mappings().first()
    assert ta_after["defense_eligibility"] == "NOT_READY"
    assert ta_after["eligibility_reason"] == "Chưa đạt tiến độ"
    assert str(ta_after["eligibility_decided_by"]) == str(adv1["id"])

    # 5. Đảm bảo khóa ghi staff_profiles dùng FOR NO KEY UPDATE (không còn FOR SHARE gây race condition)
    theses_dir = Path(__file__).resolve().parents[1] / "app" / "modules" / "theses"
    for fname in ("assignment_service.py", "auto_assign_service.py"):
        src = (theses_dir / fname).read_text(encoding="utf-8")
        assert "FOR SHARE" not in src, f"Còn FOR SHARE trong {fname}"
        assert "FOR NO KEY UPDATE" in src, f"Thiếu FOR NO KEY UPDATE trong {fname}"

