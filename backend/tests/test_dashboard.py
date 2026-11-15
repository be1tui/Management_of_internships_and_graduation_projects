import pytest

from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import file_services as file_services_fixture  # noqa: F401
from tests.test_thesis_proposals import thesis_setup as thesis_setup_fixture  # noqa: F401
from tests.test_thesis_weekly import assigned_setup as assigned_setup_fixture  # noqa: F401

BASE = "/api/v1/dashboard"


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


def test_dashboard_empty_and_forbidden_roles(client, create_user):
    stu = create_user("STUDENT")
    ent = create_user("ENTERPRISE")
    adm = create_user("ADMIN")

    tok_stu = login(client, stu)
    r = client.get(f"{BASE}/student", headers={"Authorization": f"Bearer {tok_stu}"})
    assert r.status_code == 200
    body = r.json()["data"]
    assert body["offering"] is None
    assert body["enrollment"] is None
    assert body["grade"] is None

    # Sinh viên không được xem dashboard FACULTY
    r_forbid = client.get(f"{BASE}/faculty", headers={"Authorization": f"Bearer {tok_stu}"})
    assert r_forbid.status_code == 403

    # Enterprise chưa liên kết -> toàn 0
    tok_ent = login(client, ent)
    r_ent = client.get(f"{BASE}/enterprise", headers={"Authorization": f"Bearer {tok_ent}"})
    assert r_ent.status_code == 200
    assert r_ent.json()["data"]["partnership"] is None
    assert r_ent.json()["data"]["stats"]["active_interns"] == 0

    # Admin
    tok_adm = login(client, adm)
    r_adm = client.get(f"{BASE}/admin", headers={"Authorization": f"Bearer {tok_adm}"})
    assert r_adm.status_code == 200
    assert r_adm.json()["data"]["stats"]["total_users"] >= 3


def test_dashboard_real_data_student_advisor_faculty(client, assigned_setup):
    student = assigned_setup["student"]
    advisor = assigned_setup["advisor1"]
    faculty = assigned_setup["faculty"]

    tok_stu = login(client, student)
    r_stu = client.get(f"{BASE}/student", headers={"Authorization": f"Bearer {tok_stu}"})
    assert r_stu.status_code == 200
    s_data = r_stu.json()["data"]
    assert s_data["offering"] is not None
    assert s_data["enrollment"] is not None
    assert s_data["thesis"]["assignment"]["id"] == assigned_setup["assignment_id"]
    assert s_data["grade"] is None

    tok_adv = login(client, advisor)
    r_adv = client.get(f"{BASE}/advisor", headers={"Authorization": f"Bearer {tok_adv}"})
    assert r_adv.status_code == 200
    a_data = r_adv.json()["data"]
    assert a_data["stats"]["supervised_students"] >= 1
    assert any(a["id"] == assigned_setup["assignment_id"] for a in a_data["assignments"])

    tok_fac = login(client, faculty)
    r_fac = client.get(f"{BASE}/faculty", headers={"Authorization": f"Bearer {tok_fac}"})
    assert r_fac.status_code == 200
    f_data = r_fac.json()["data"]
    assert "queues" in f_data
    assert len(f_data["progress_by_class"]) >= 1
