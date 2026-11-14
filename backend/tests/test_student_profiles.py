import pytest
from sqlalchemy import text

from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login

BASE = "/api/v1/academic/students"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


def test_name_correction_revision_audit_and_identity_unchanged(client, db, school):
    before = client.get(BASE).json()["data"][0]
    payload = {
        "full_name": "  Họ tên đã đối chiếu  ",
        "expected_revision": before["revision"],
        "reason": "Đính chính theo hồ sơ học vụ chính thức",
    }
    response = client.patch(BASE + "/" + before["user_id"], json=payload)
    assert response.status_code == 200, response.text
    after = response.json()["data"]
    assert after["full_name"] == "Họ tên đã đối chiếu" and after["revision"] != before["revision"]
    for key in ["user_id", "student_code", "class_id", "email", "username", "account_status"]:
        assert after[key] == before[key]
    assert client.patch(BASE + "/" + before["user_id"], json=payload).status_code == 409
    history = db.execute(
        text("SELECT before_json,after_json FROM audit_logs WHERE action='STUDENT_NAME_CORRECTED'")
    ).one()
    assert history.before_json == {"full_name": before["full_name"]}
    assert history.after_json == {"full_name": after["full_name"]}
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM approval_events WHERE action='NAME_CORRECTED' AND reason=:reason"
            ),
            {"reason": payload["reason"]},
        )
        == 1
    )
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 0


def test_paging_filters_search_and_no_auth_secrets(client, db, school):
    for i in range(27):
        uid = db.scalar(
            text(
                "INSERT INTO users(username,email,status) VALUES (:name,:email,'INVITED') RETURNING id"
            ),
            {"name": f"profile_{i:02}", "email": f"profile_{i:02}@example.invalid"},
        )
        db.execute(
            text(
                "INSERT INTO student_profiles(user_id,student_code,full_name,class_id) VALUES (:id,:code,:name,:class)"
            ),
            {
                "id": uid,
                "code": f"000{i:02}",
                "name": f"Sinh viên hồ sơ {i}",
                "class": school["class"]["id"],
            },
        )
    db.commit()
    first = client.get(BASE).json()
    last = client.get(BASE, params={"page": 2}).json()
    assert first["meta"]["total"] == 28 and len(first["data"]) == 25 and len(last["data"]) == 3
    assert not {r["user_id"] for r in first["data"]} & {r["user_id"] for r in last["data"]}
    invited = client.get(
        BASE,
        params={
            "account_status": "INVITED",
            "class_id": school["class"]["id"],
            "sort": "-student_code",
        },
    ).json()
    assert invited["meta"]["total"] == 27 and invited["data"][0]["student_code"] == "00026"
    assert (
        client.get(BASE, params={"search": "profile_26@example.invalid"}).json()["meta"]["total"]
        == 1
    )
    assert client.get(BASE, params={"search": "%"}).json()["meta"]["total"] == 0
    assert "password_hash" not in str(first) and "refresh_token" not in str(first)
    assert client.get(BASE, params={"sort": "email;SELECT 1"}).status_code == 422


def test_scope_roles_and_cannot_edit_identity(client, db, school, create_user):
    before = client.get(BASE).json()["data"][0]
    endpoint = BASE + "/" + before["user_id"]
    payload = {
        "full_name": "Tên đã kiểm chứng",
        "expected_revision": before["revision"],
        "reason": "Đính chính thông tin học vụ chính thức",
    }
    for patch in [
        {"reason": "   "},
        {"full_name": "    "},
        {"email": "different@example.invalid"},
        {"class_id": school["class"]["id"]},
        {"student_code": "DIFFERENT"},
    ]:
        assert client.patch(endpoint, json={**payload, **patch}).status_code == 422
    login(client, create_user("TRAINING", faculty=school["faculties"][1]["id"]))
    assert client.get(BASE).json()["meta"]["total"] == 0
    assert client.patch(endpoint, json=payload).status_code == 404
    # A grant restricted to the offering is not a grant to alter faculty identities.
    scoped = create_user("TRAINING", faculty=school["faculties"][0]["id"])
    db.execute(
        text("UPDATE user_roles SET offering_id=:offering WHERE user_id=:id"),
        {"offering": school["offering"]["id"], "id": scoped["id"]},
    )
    db.commit()
    login(client, scoped)
    assert client.get(BASE).json()["meta"]["total"] == 0
    assert client.patch(endpoint, json=payload).status_code == 404
    login(client, create_user("TRAINING", faculty=school["faculties"][0]["id"]))
    assert client.patch(endpoint, json=payload).status_code == 200
    login(client, create_user("ADMIN"))
    assert client.get(BASE).status_code == 403
    login(client, {"username": "official_test_student"})
    assert client.patch(endpoint, json=payload).status_code == 403
