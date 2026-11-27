import pytest
from sqlalchemy import text

from tests.test_academic import approve_student, post, preview_commit
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import docx, pdf, upload
from tests.test_files import file_services as file_services_fixture  # noqa: F401

BASE = "/api/v1/thesis"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def thesis_setup(client, db, school, create_user, file_services):
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )

    faculty = create_user("FACULTY", faculty=school["faculties"][0]["id"])
    other_faculty = create_user("FACULTY", faculty=school["faculties"][1]["id"])

    advisor1 = create_user("ADVISOR", faculty=school["faculties"][0]["id"])
    advisor2 = create_user("ADVISOR", faculty=school["faculties"][0]["id"])
    login(client, school["trainer"])
    post(
        client,
        "staff",
        {
            "user_id": str(advisor1["id"]),
            "staff_code": "GVHD01",
            "full_name": "TS. Nguyễn Văn A",
            "faculty_id": school["faculties"][0]["id"],
            "max_supervisions": 1,
            "reason": "Phân công cán bộ hướng dẫn chính thức",
        },
    )
    post(
        client,
        "staff",
        {
            "user_id": str(advisor2["id"]),
            "staff_code": "GVHD02",
            "full_name": "ThS. Trần Thị B",
            "faculty_id": school["faculties"][0]["id"],
            "max_supervisions": 5,
            "reason": "Phân công cán bộ hướng dẫn chính thức",
        },
    )

    student_id = db.scalar(text("SELECT id FROM users WHERE username='official_test_student'"))
    student = {"id": student_id, "username": "official_test_student"}
    login(client, student)
    docx_file = upload(
        client,
        content=docx(),
        name="ThuyetMinh.docx",
        mime=DOCX_MIME,
        category="TOPIC_DOCX",
    ).json()["data"]
    pdf_file = upload(client, content=pdf(), name="wrong.pdf", category="REPORT").json()["data"]

    return {
        "school": school,
        "student": student,
        "advisor1": advisor1,
        "advisor2": advisor2,
        "faculty": faculty,
        "other_faculty": other_faculty,
        "docx_file": docx_file,
        "pdf_file": pdf_file,
    }


def proposal_body(advisor_id, docx_id, **extra):
    data = {
        "advisor_id": str(advisor_id),
        "proposed_title": "Xây dựng hệ thống quản lý đồ án tốt nghiệp",
        "english_title": "Building a Graduation Thesis Management System",
        "problem_statement": "Quy trình quản lý đồ án hiện nay còn thủ công và rời rạc",
        "objectives": "Số hóa toàn bộ quy trình thực tập và đồ án tốt nghiệp",
        "scope": "Sinh viên, Giảng viên hướng dẫn, Khoa và Doanh nghiệp",
        "features": "Quản lý đề tài, báo cáo tuần, phản biện và hội đồng",
        "technology_stack": "FastAPI, PostgreSQL, React",
        "keywords": "DATN, FastAPI, PostgreSQL",
        "preliminary_plan": "Tuần 1-4 phân tích, Tuần 5-10 cài đặt, Tuần 11-12 kiểm thử",
        "docx_file_id": str(docx_id),
        "submit_now": True,
    }
    data.update(extra)
    return data


def test_proposal_full_workflow_revision_acl_and_assignment_creation(client, db, thesis_setup):
    adv1 = thesis_setup["advisor1"]
    adv2 = thesis_setup["advisor2"]
    student = thesis_setup["student"]

    # List advisors returns both advisors with 0 active supervisions
    login(client, student)
    advisors = client.get(f"{BASE}/advisors").json()["data"]
    assert len(advisors) == 2

    # Before Khoa assigns GVHD: my-staff has no advisor, and proposing returns 409 ADVISOR_NOT_ASSIGNED
    my_staff_before = client.get(f"{BASE}/my-staff")
    assert my_staff_before.status_code == 200
    assert my_staff_before.json()["data"]["assigned_advisor"] is None
    unassigned_prop = client.post(
        f"{BASE}/proposals",
        json=proposal_body(adv1["id"], thesis_setup["docx_file"]["id"]),
    )
    assert unassigned_prop.status_code == 409
    assert unassigned_prop.json()["error"]["code"] == "ADVISOR_NOT_ASSIGNED"

    # Faculty lists enrollments and assigns adv1 as GVHD
    login(client, thesis_setup["faculty"])
    enrollments = client.get(f"{BASE}/faculty/enrollments").json()["data"]
    assert len(enrollments) == 1
    eid = enrollments[0]["enrollment_id"]
    assign_res = client.patch(
        f"{BASE}/faculty/enrollments/{eid}/staff",
        json={"advisor_id": str(adv1["id"])},
    )
    assert assign_res.status_code == 200, assign_res.text
    assert assign_res.json()["data"]["assigned_advisor_id"] == str(adv1["id"])

    # Advisor1 immediately sees the assigned student
    login(client, adv1)
    adv_students = client.get(f"{BASE}/advisor/students").json()["data"]
    assert len(adv_students) == 1 and adv_students[0]["student_id"] == str(student["id"])

    # Student sees assigned advisor and cannot override with adv2
    login(client, student)
    my_staff_after = client.get(f"{BASE}/my-staff").json()["data"]
    assert my_staff_after["assigned_advisor"]["user_id"] == str(adv1["id"])
    wrong_adv = client.post(
        f"{BASE}/proposals",
        json=proposal_body(adv2["id"], thesis_setup["docx_file"]["id"]),
    )
    assert wrong_adv.status_code == 409
    assert wrong_adv.json()["error"]["code"] == "ADVISOR_LOCKED_BY_FACULTY"

    # Student submits proposal v1 using DOCX (and PDF is also accepted for proposals)
    created = client.post(
        f"{BASE}/proposals",
        json=proposal_body(adv1["id"], thesis_setup["docx_file"]["id"]),
    )
    assert created.status_code == 201, created.text
    p1 = created.json()["data"]
    assert p1["status"] == "SUBMITTED" and p1["revision_no"] == 1
    assert len(p1["versions"]) == 1 and p1["versions"][0]["proposed_title"] == p1["proposed_title"]
    assert p1["versions"][0]["english_title"] == "Building a Graduation Thesis Management System"
    assert p1["versions"][0]["keywords"] == "DATN, FastAPI, PostgreSQL"
    assert p1["versions"][0]["problem_statement"] is not None
    assert p1["versions"][0]["preliminary_plan"] is not None

    # Advisor 2 (not assigned) cannot review -> 404
    login(client, adv2)
    assert (
        client.patch(
            f"{BASE}/proposals/{p1['id']}/advisor-review",
            json={"decision": "ADVISOR_APPROVED"},
        ).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/files/{thesis_setup['docx_file']['id']}/download").status_code == 404
    )

    # Assigned Advisor 1 can download DOCX and request changes
    login(client, adv1)
    assert (
        client.get(f"/api/v1/files/{thesis_setup['docx_file']['id']}/download").status_code == 200
    )
    assert (
        client.patch(
            f"{BASE}/proposals/{p1['id']}/advisor-review",
            json={"decision": "CHANGES_REQUESTED", "reason": "ngắn"},
        ).status_code
        == 422
    )
    req_chg = client.patch(
        f"{BASE}/proposals/{p1['id']}/advisor-review",
        json={
            "decision": "CHANGES_REQUESTED",
            "reason": "Cần bổ sung kiến trúc bảo mật và biểu đồ tuần tự",
            "expected_revision": p1["revision"],
        },
    )
    assert req_chg.status_code == 200 and req_chg.json()["data"]["status"] == "CHANGES_REQUESTED"

    # Student submits revision 2
    login(client, student)
    v2 = client.post(
        f"{BASE}/proposals",
        json=proposal_body(
            adv1["id"],
            thesis_setup["docx_file"]["id"],
            proposal_id=p1["id"],
            proposed_title="Xây dựng hệ thống quản lý ĐATN (v2)",
        ),
    )
    assert v2.status_code == 201, v2.text
    p2 = v2.json()["data"]
    assert p2["status"] == "SUBMITTED" and p2["revision_no"] == 2

    # Advisor approves
    login(client, adv1)
    adv_ok = client.patch(
        f"{BASE}/proposals/{p1['id']}/advisor-review",
        json={"decision": "ADVISOR_APPROVED", "expected_revision": p2["revision"]},
    )
    assert adv_ok.status_code == 200 and adv_ok.json()["data"]["status"] == "ADVISOR_APPROVED"

    # Out-of-scope faculty gets 404
    login(client, thesis_setup["other_faculty"])
    assert (
        client.patch(
            f"{BASE}/proposals/{p1['id']}/faculty-approve",
            json={"decision": "FACULTY_APPROVED"},
        ).status_code
        == 404
    )

    # In-scope faculty can download DOCX and approves -> creates topic + active assignment
    login(client, thesis_setup["faculty"])
    assert (
        client.get(f"/api/v1/files/{thesis_setup['docx_file']['id']}/download").status_code == 200
    )
    fac_ok = client.patch(
        f"{BASE}/proposals/{p1['id']}/faculty-approve",
        json={"decision": "FACULTY_APPROVED"},
    )
    assert fac_ok.status_code == 200, fac_ok.text
    res = fac_ok.json()["data"]
    assert res["status"] == "APPROVED" and res["topic_id"] and res["assignment_id"]

    # Topic & Assignment created in DB, plus notification
    assert (
        db.scalar(
            text("SELECT status FROM thesis_assignments WHERE id=:id"),
            {"id": res["assignment_id"]},
        )
        == "ACTIVE"
    )
    assert (
        db.scalar(
            text("SELECT status FROM thesis_topics WHERE id=:id"),
            {"id": res["topic_id"]},
        )
        == "APPROVED"
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE type='THESIS_PROPOSAL_APPROVED'"),
        )
        == 1
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='THESIS_PROPOSAL_SUBMITTED'"),
            {"uid": adv1["id"]},
        )
        == 2
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='THESIS_PROPOSAL_ADVISOR_REVIEWED'"),
            {"uid": student["id"]},
        )
        == 2
    )

    # Topics endpoint lists the approved topic
    login(client, student)
    topics = client.get(f"{BASE}/topics").json()
    assert topics["meta"]["total"] == 1 and topics["data"][0]["id"] == res["topic_id"]
    # Advisor 1 now has active_supervisions = 1 (at max_supervisions=1)
    advs = client.get(f"{BASE}/advisors").json()["data"]
    adv1_row = [a for a in advs if a["user_id"] == str(adv1["id"])][0]
    assert adv1_row["active_supervisions"] == 1


def test_faculty_bulk_assign_reviewer_rule_and_auto_reviewer(client, db, thesis_setup):
    adv1 = thesis_setup["advisor1"]
    adv2 = thesis_setup["advisor2"]
    student = thesis_setup["student"]

    # Ensure adv2 also has active REVIEWER role
    reviewer_role_id = db.scalar(text("SELECT id FROM roles WHERE code='REVIEWER'"))
    db.execute(
        text(
            """INSERT INTO user_roles(user_id, role_id)
               VALUES (:uid, :rid) ON CONFLICT DO NOTHING"""
        ),
        {"uid": adv2["id"], "rid": reviewer_role_id},
    )
    db.commit()

    login(client, thesis_setup["faculty"])
    reviewers = client.get(f"{BASE}/reviewers").json()["data"]
    assert any(r["user_id"] == str(adv2["id"]) for r in reviewers)

    enrollments = client.get(f"{BASE}/faculty/enrollments").json()["data"]
    eid = enrollments[0]["enrollment_id"]

    # Cannot assign same person as both GVHD and GVPB -> 422/409
    same_staff = client.post(
        f"{BASE}/faculty/enrollments/bulk-assign",
        json={"enrollment_ids": [eid], "advisor_id": str(adv1["id"]), "reviewer_id": str(adv1["id"])},
    )
    assert same_staff.status_code in (409, 422)

    # Bulk assign GVHD=adv1 and GVPB=adv2
    bulk_ok = client.post(
        f"{BASE}/faculty/enrollments/bulk-assign",
        json={
            "enrollment_ids": [eid],
            "advisor_id": str(adv1["id"]),
            "reviewer_id": str(adv2["id"]),
            "reason": "Phân công đầu học kỳ",
        },
    )
    assert bulk_ok.status_code == 200, bulk_ok.text
    row = bulk_ok.json()["data"][0]
    assert row["assigned_advisor_id"] == str(adv1["id"])
    assert row["assigned_reviewer_id"] == str(adv2["id"])

    # Notifications sent to GVHD, GVPB, and Student
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='ADVISOR_ASSIGNED'"),
            {"uid": adv1["id"]},
        )
        == 1
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='REVIEWER_ASSIGNED'"),
            {"uid": adv2["id"]},
        )
        == 1
    )
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type IN ('ENROLLMENT_ADVISOR_ASSIGNED','ENROLLMENT_REVIEWER_ASSIGNED')"
            ),
            {"uid": student["id"]},
        )
        == 2
    )

    # Student can propose using PDF without specifying advisor_id (auto-uses Khoa's assigned advisor)
    login(client, student)
    body = proposal_body(adv1["id"], thesis_setup["pdf_file"]["id"])
    body.pop("advisor_id", None)
    p = client.post(f"{BASE}/proposals", json=body)
    assert p.status_code == 201, p.text
    pid = p.json()["data"]["id"]

    login(client, adv1)
    assert (
        client.patch(
            f"{BASE}/proposals/{pid}/advisor-review",
            json={"decision": "ADVISOR_APPROVED"},
        ).status_code
        == 200
    )
    login(client, thesis_setup["faculty"])
    fac = client.patch(
        f"{BASE}/proposals/{pid}/faculty-approve",
        json={"decision": "FACULTY_APPROVED"},
    )
    assert fac.status_code == 200, fac.text
    assignment_id = fac.json()["data"]["assignment_id"]

    # Reviewer sees pre-assigned student even before final submission
    login(client, adv2)
    rev_students = client.get(f"{BASE}/reviewer/students").json()["data"]
    assert len(rev_students) == 1 and rev_students[0]["student_id"] == str(student["id"])

    # Student submits thesis report -> reviewer_assignments auto-created for pre-assigned GVPB (adv2)
    login(client, student)
    sub = client.post(
        f"{BASE}/assignments/{assignment_id}/submissions",
        json={"report_file_id": str(thesis_setup["pdf_file"]["id"])},
    )
    assert sub.status_code == 201, sub.text
    sv_id = sub.json()["data"]["current_version_id"]
    assigned_rev = db.scalar(
        text("SELECT reviewer_id FROM reviewer_assignments WHERE submission_version_id=:svid"),
        {"svid": sv_id},
    )
    assert str(assigned_rev) == str(adv2["id"])
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='THESIS_SUBMISSION_SUBMITTED'"),
            {"uid": adv1["id"]},
        )
        == 1
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='REVIEWER_ASSIGNED'"),
            {"uid": adv2["id"]},
        )
        >= 2
    )

    # Faculty re-applies/updates reviewer after submission without SQL error
    login(client, thesis_setup["faculty"])
    re_rev = client.patch(
        f"{BASE}/faculty/enrollments/{eid}/staff",
        json={"reviewer_id": str(adv2["id"]), "reason": "Xác nhận lại GVPB"},
    )
    assert re_rev.status_code == 200, re_rev.text


def test_faculty_export_and_import_enrollment_staff_excel(client, db, thesis_setup):
    from io import BytesIO

    from openpyxl import Workbook, load_workbook

    adv1 = thesis_setup["advisor1"]
    adv2 = thesis_setup["advisor2"]
    student = thesis_setup["student"]

    reviewer_role_id = db.scalar(text("SELECT id FROM roles WHERE code='REVIEWER'"))
    db.execute(
        text(
            """INSERT INTO user_roles(user_id, role_id)
               VALUES (:uid, :rid) ON CONFLICT DO NOTHING"""
        ),
        {"uid": adv2["id"], "rid": reviewer_role_id},
    )
    db.commit()

    adv1_code = db.scalar(
        text("SELECT staff_code FROM staff_profiles WHERE user_id=:uid"), {"uid": adv1["id"]}
    )
    adv2_code = db.scalar(
        text("SELECT staff_code FROM staff_profiles WHERE user_id=:uid"), {"uid": adv2["id"]}
    )
    student_code = db.scalar(
        text("SELECT student_code FROM student_profiles WHERE user_id=:uid"), {"uid": student["id"]}
    )

    login(client, thesis_setup["faculty"])

    # 1. Export template contains student row and staff directory sheet
    tpl = client.get(f"{BASE}/faculty/enrollments/export-template")
    assert tpl.status_code == 200
    wb = load_workbook(BytesIO(tpl.content))
    assert "PhanCongGV" in wb.sheetnames and "DanhSachGiangVien" in wb.sheetnames
    rows = list(wb["PhanCongGV"].iter_rows(values_only=True))
    assert rows[0][0] == "student_code"
    assert any(r[0] == student_code for r in rows[1:])

    # 2. Invalid Excel (GVPB == GVHD) rolls back and returns 422 with row errors
    bad_wb = Workbook()
    bad_ws = bad_wb.active
    bad_ws.title = "PhanCongGV"
    bad_ws.append(["student_code", "advisor_staff_code", "reviewer_staff_code", "reason"])
    bad_ws.append([student_code, adv1_code, adv1_code, "Trùng GV"])
    bad_buf = BytesIO()
    bad_wb.save(bad_buf)
    bad_res = client.post(
        f"{BASE}/faculty/enrollments/import-excel",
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
    assert len(bad_res.json()["error"]["details"]["errors"]) == 1

    # 3. Valid Excel assigns GVHD + GVPB, updates advisor load & sends notifications
    good_wb = Workbook()
    good_ws = good_wb.active
    good_ws.title = "PhanCongGV"
    good_ws.append(["student_code", "advisor_staff_code", "reviewer_staff_code", "reason"])
    good_ws.append([student_code, adv1_code, adv2_code, "Import đầu kỳ"])
    good_buf = BytesIO()
    good_wb.save(good_buf)
    good_res = client.post(
        f"{BASE}/faculty/enrollments/import-excel",
        files={
            "file": (
                "good.xlsx",
                good_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert good_res.status_code == 200, good_res.text
    payload = good_res.json()["data"]
    assert payload["updated_count"] == 1
    assert payload["items"][0]["assigned_advisor_id"] == str(adv1["id"])
    assert payload["items"][0]["assigned_reviewer_id"] == str(adv2["id"])

    advs = client.get(f"{BASE}/advisors").json()["data"]
    adv1_row = [a for a in advs if a["user_id"] == str(adv1["id"])][0]
    assert adv1_row["current_supervisions"] == 1
