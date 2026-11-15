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
        "objectives": "Số hóa toàn bộ quy trình thực tập và đồ án tốt nghiệp",
        "scope": "Sinh viên, Giảng viên hướng dẫn, Khoa và Doanh nghiệp",
        "features": "Quản lý đề tài, báo cáo tuần, phản biện và hội đồng",
        "technology_stack": "FastAPI, PostgreSQL, React",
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

    # Non-DOCX rejected with 422
    bad_file = client.post(
        f"{BASE}/proposals",
        json=proposal_body(adv1["id"], thesis_setup["pdf_file"]["id"]),
    )
    assert bad_file.status_code == 422

    # Student submits proposal v1
    created = client.post(
        f"{BASE}/proposals",
        json=proposal_body(adv1["id"], thesis_setup["docx_file"]["id"]),
    )
    assert created.status_code == 201, created.text
    p1 = created.json()["data"]
    assert p1["status"] == "SUBMITTED" and p1["revision_no"] == 1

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

    # Topics endpoint lists the approved topic
    login(client, student)
    topics = client.get(f"{BASE}/topics").json()
    assert topics["meta"]["total"] == 1 and topics["data"][0]["id"] == res["topic_id"]
    # Advisor 1 now has active_supervisions = 1 (at max_supervisions=1)
    advs = client.get(f"{BASE}/advisors").json()["data"]
    adv1_row = [a for a in advs if a["user_id"] == str(adv1["id"])][0]
    assert adv1_row["active_supervisions"] == 1
