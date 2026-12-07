import pytest

from tests.test_academic import post
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import file_services as file_services_fixture  # noqa: F401
from tests.test_files import pdf, upload
from tests.test_thesis_proposals import BASE
from tests.test_thesis_proposals import thesis_setup as thesis_setup_fixture  # noqa: F401
from tests.test_thesis_weekly import assigned_setup as assigned_setup_fixture  # noqa: F401


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def thesis_setup(request):
    return request.getfixturevalue("thesis_setup_fixture")


@pytest.fixture
def assigned_setup(request):
    return request.getfixturevalue("assigned_setup_fixture")


def test_thesis_submission_advisor_eval_and_independent_reviewer(
    client, db, assigned_setup, create_user
):
    aid = assigned_setup["assignment_id"]
    student = assigned_setup["student"]
    adv1 = assigned_setup["advisor1"]
    faculty = assigned_setup["faculty"]

    # Create reviewer account only to verify reviewer endpoints return 410
    reviewer = create_user("REVIEWER", faculty=assigned_setup["school"]["faculties"][0]["id"])
    login(client, assigned_setup["school"]["trainer"])
    post(
        client,
        "staff",
        {
            "user_id": str(reviewer["id"]),
            "staff_code": "GVPB01",
            "full_name": "PGS. Lê Văn Phản Biện",
            "faculty_id": assigned_setup["school"]["faculties"][0]["id"],
            "reason": "Cán bộ phản biện chính thức",
        },
    )

    # Student uploads report PDF and submits v1
    login(client, student)
    assert client.get(f"{BASE}/assignments/{aid}/submissions").json()["data"] is None
    report_pdf = upload(client, content=pdf(), name="BaoCaoDATN.pdf", category="REPORT").json()[
        "data"
    ]
    sub1 = client.post(
        f"{BASE}/assignments/{aid}/submissions",
        json={
            "report_file_id": report_pdf["id"],
            "github_url": "https://github.com/example/datn-final",
            "commit_sha": "deadbeef123",
        },
    )
    assert sub1.status_code == 201, sub1.text
    s1 = sub1.json()["data"]
    assert s1["status"] == "SUBMITTED" and s1["revision_no"] == 1

    # Faculty requests changes -> Student submits v2 -> Faculty verifies
    login(client, faculty)
    chg = client.patch(
        f"{BASE}/submissions/{s1['id']}/verify",
        json={"decision": "CHANGES_REQUESTED", "reason": "Cần bổ sung phụ lục kiểm thử"},
    )
    assert chg.status_code == 200 and chg.json()["data"]["status"] == "CHANGES_REQUESTED"

    login(client, student)
    sub2 = client.post(
        f"{BASE}/assignments/{aid}/submissions",
        json={"report_file_id": report_pdf["id"]},
    )
    assert sub2.status_code == 201 and sub2.json()["data"]["revision_no"] == 2

    login(client, faculty)
    ver = client.patch(
        f"{BASE}/submissions/{s1['id']}/verify",
        json={"decision": "VERIFIED", "reason": "Hồ sơ nộp bài đầy đủ và hợp lệ"},
    )
    assert ver.status_code == 200 and ver.json()["data"]["status"] == "VERIFIED"

    # Locked once VERIFIED
    login(client, student)
    assert (
        client.post(
            f"{BASE}/assignments/{aid}/submissions",
            json={"report_file_id": report_pdf["id"]},
        ).status_code
        == 409
    )

    # Advisor submits evaluation
    login(client, adv1)
    ae = client.post(
        f"{BASE}/assignments/{aid}/advisor-evaluation",
        json={
            "rubric_items": [
                {"criterion": "Nội dung chuyên môn", "max_score": 5, "score": 4.5},
                {"criterion": "Triển khai thực nghiệm", "max_score": 5, "score": 4.0},
            ],
            "defense_recommendation": "READY",
            "comments": "Sinh viên làm việc nghiêm túc, hệ thống chạy ổn định",
        },
    )
    assert ae.status_code == 201, ae.text
    assert float(ae.json()["data"]["score"]) == 8.5
    assert client.get("/api/v1/advisor-evaluations").json()["meta"]["total"] == 1

    # Reviewer flow is disabled -> 410 REVIEWER_FLOW_DISABLED
    login(client, faculty)
    ra_post = client.post(
        "/api/v1/reviewer-assignments",
        json={"assignment_id": aid, "reviewer_id": str(reviewer["id"])},
    )
    assert ra_post.status_code == 410
    assert ra_post.json()["error"]["code"] == "REVIEWER_FLOW_DISABLED"

    login(client, reviewer)
    assert client.get("/api/v1/reviewer-assignments").status_code == 410
    assert (
        client.post(
            f"/api/v1/reviewer-assignments/{aid}/evaluation",
            json={
                "conclusion": "ACCEPT",
                "comments": "Đề tài đạt yêu cầu ra hội đồng bảo vệ",
                "rubric_items": [],
            },
        ).status_code
        == 410
    )
