import pytest
from sqlalchemy import text

from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import file_services as file_services_fixture  # noqa: F401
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


def test_maintenance_reminders_and_csv_reports(client, db, assigned_setup, create_user):
    student = assigned_setup["student"]
    faculty = assigned_setup["faculty"]
    other_fac = assigned_setup["school"]["faculties"][1]["id"]
    foreign_faculty = create_user("FACULTY", faculty=other_fac)
    admin = create_user("ADMIN")

    # Tạo 1 weekly_report đã quá hạn ở trạng thái DRAFT
    db.execute(
        text(
            """INSERT INTO weekly_reports(assignment_id, week_no, due_at, status)
               VALUES(:aid, 99, now() - interval '2 hours', 'DRAFT')
               ON CONFLICT (assignment_id, week_no) DO UPDATE SET due_at = now() - interval '2 hours'"""
        ),
        {"aid": assigned_setup["assignment_id"]},
    )

    # Sinh viên bị 403
    tok_stu = login(client, student)
    assert (
        client.post(
            "/api/v1/notifications/run-maintenance",
            headers={"Authorization": f"Bearer {tok_stu}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/reports/thesis-progress.csv",
            headers={"Authorization": f"Bearer {tok_stu}"},
        ).status_code
        == 403
    )

    # Admin chạy maintenance -> gửi reminder
    tok_adm = login(client, admin)
    r1 = client.post(
        "/api/v1/notifications/run-maintenance",
        headers={"Authorization": f"Bearer {tok_adm}"},
    )
    assert r1.status_code == 200
    assert r1.json()["data"]["weekly_reminders_sent"] >= 1

    # Chạy lại ngay không spam trùng
    r2 = client.post(
        "/api/v1/notifications/run-maintenance",
        headers={"Authorization": f"Bearer {tok_adm}"},
    )
    assert r2.status_code == 200
    assert r2.json()["data"]["weekly_reminders_sent"] == 0

    # Khoa đúng phạm vi tải báo cáo CSV UTF-8 BOM
    tok_fac = login(client, faculty)
    for ep in ("internships.csv", "thesis-progress.csv", "grades.csv"):
        res = client.get(
            f"/api/v1/reports/{ep}",
            headers={"Authorization": f"Bearer {tok_fac}"},
        )
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/csv")
        assert res.content.startswith(b"\xef\xbb\xbf")

    prog = client.get(
        "/api/v1/reports/thesis-progress.csv",
        headers={"Authorization": f"Bearer {tok_fac}"},
    )
    assert "Mã SV" in prog.text
    assert len(prog.text.strip().splitlines()) >= 2

    # Khoa ngoài scope chỉ thấy header
    tok_foreign = login(client, foreign_faculty)
    prog_foreign = client.get(
        "/api/v1/reports/thesis-progress.csv",
        headers={"Authorization": f"Bearer {tok_foreign}"},
    )
    assert prog_foreign.status_code == 200
    assert len(prog_foreign.text.strip().splitlines()) == 1
