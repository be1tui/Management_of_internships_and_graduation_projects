import pytest
from sqlalchemy import text

from tests.test_academic import post
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login

BASE = "/api/v1/academic/staff"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


def body(school, user):
    return {
        "user_id": str(user["id"]),
        "staff_code": "001STAFF",
        "full_name": "Giảng viên chính thức",
        "faculty_id": school["faculties"][0]["id"],
        "max_supervisions": 5,
        "reason": "Đối chiếu danh sách cán bộ chính thức",
    }


def test_candidate_and_profile_paging_and_matching_offering_scope(client, db, school, create_user):
    users = []
    for index in range(27):
        user = create_user("ADVISOR", faculty=school["faculties"][0]["id"])
        db.execute(
            text("UPDATE users SET username=:name WHERE id=:id"),
            {"id": user["id"], "name": f"staff_page_{index:02}"},
        )
        users.append(user)
    db.execute(
        text("UPDATE user_roles SET faculty_id=NULL,offering_id=:offering WHERE user_id=:id"),
        {"id": users[0]["id"], "offering": school["offering"]["id"]},
    )
    db.commit()
    params = {"faculty_id": school["faculties"][0]["id"], "search": "staff_page_", "page_size": 10}
    first = client.get(BASE + "/candidates", params=params).json()
    last = client.get(BASE + "/candidates", params={**params, "page": 3}).json()
    assert first["meta"]["total"] == 27 and len(first["data"]) == 10 and len(last["data"]) == 7
    assert not {r["id"] for r in first["data"]} & {r["id"] for r in last["data"]}
    for index, user in enumerate(users):
        post(
            client,
            "staff",
            {
                **body(school, user),
                "staff_code": f"STAFF_{index:02}",
                "max_supervisions": 0 if index == 0 else None,
            },
        )
    rows = client.get(BASE).json()
    assert rows["meta"]["total"] == 27 and len(rows["data"]) == 25
    assert len(client.get(BASE, params={"page": 2}).json()["data"]) == 2
    assert client.get(BASE, params={"search": "STAFF_26"}).json()["meta"]["total"] == 1
    assert client.get(BASE, params={"search": "%"}).json()["meta"]["total"] == 0
    limited = client.get(BASE, params={"sort": "max_supervisions"}).json()["data"]
    assert limited[0]["max_supervisions"] == 0 and limited[1]["max_supervisions"] is None
    assert client.get(BASE + "/candidates", params=params).json()["meta"]["total"] == 0
    scoped = create_user("TRAINING", faculty=school["faculties"][0]["id"])
    db.execute(
        text("UPDATE user_roles SET offering_id=:offering WHERE user_id=:id"),
        {"id": scoped["id"], "offering": school["offering"]["id"]},
    )
    db.commit()
    login(client, scoped)
    assert client.get(BASE).json()["meta"]["total"] == 0
    assert client.get(BASE + "/candidates", params=params).status_code == 404


def test_create_edit_history_revision_and_no_role_or_account_mutation(
    client, db, school, create_user
):
    advisor = create_user("ADVISOR", faculty=school["faculties"][0]["id"])
    row = post(client, "staff", body(school, advisor))
    assert row["revision"] and row["staff_code"] == "001STAFF"
    assert client.get(BASE, params={"search": "001STAFF"}).json()["meta"]["total"] == 1
    payload = {
        "full_name": "Tên cán bộ đã đính chính",
        "title": "Giảng viên",
        "expertise": "Hệ thống thông tin",
        "max_supervisions": 0,
        "expected_revision": row["revision"],
        "reason": "Quyết định cập nhật hồ sơ chuyên môn",
    }
    response = client.patch(BASE + "/" + row["user_id"], json=payload)
    assert response.status_code == 200, response.text
    updated = response.json()["data"]
    assert updated["max_supervisions"] == 0 and updated["revision"] != row["revision"]
    assert updated["staff_code"] == row["staff_code"] and updated["faculty_id"] == row["faculty_id"]
    assert client.patch(BASE + "/" + row["user_id"], json=payload).status_code == 409
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM approval_events WHERE entity_id=:id AND action IN ('STAFF_CREATED','STAFF_UPDATED')"
            ),
            {"id": advisor["id"]},
        )
        == 2
    )
    audit = db.execute(
        text(
            "SELECT before_json,after_json FROM audit_logs WHERE entity_id=:id AND action='STAFF_UPDATED'"
        ),
        {"id": advisor["id"]},
    ).one()
    assert audit.before_json["max_supervisions"] == 5 and audit.after_json["max_supervisions"] == 0
    assert (
        db.scalar(text("SELECT count(*) FROM user_roles WHERE user_id=:id"), {"id": advisor["id"]})
        == 1
    )
    assert (
        db.scalar(text("SELECT status FROM users WHERE id=:id"), {"id": advisor["id"]}) == "ACTIVE"
    )
    assert "password_hash" not in str(client.get(BASE).json())


@pytest.mark.parametrize(
    "invalid", ["expired", "future", "wrong_faculty", "wrong_offering", "disabled", "student_only"]
)
def test_candidate_roles_are_validated_again_at_create(client, db, school, create_user, invalid):
    faculty = school["faculties"][0]["id"]
    user = create_user("STUDENT" if invalid == "student_only" else "ADVISOR", faculty=faculty)
    if invalid == "expired":
        db.execute(
            text("UPDATE user_roles SET valid_to=now()-interval '1 second' WHERE user_id=:id"),
            {"id": user["id"]},
        )
    elif invalid == "future":
        db.execute(
            text("UPDATE user_roles SET valid_from=now()+interval '1 day' WHERE user_id=:id"),
            {"id": user["id"]},
        )
    elif invalid == "wrong_faculty":
        db.execute(
            text("UPDATE user_roles SET faculty_id=:faculty WHERE user_id=:id"),
            {"id": user["id"], "faculty": school["faculties"][1]["id"]},
        )
    elif invalid == "wrong_offering":
        other = post(
            client,
            "offerings",
            {**school["offer_payload"], "faculty_id": school["faculties"][1]["id"]},
        )
        db.execute(
            text("UPDATE user_roles SET faculty_id=NULL,offering_id=:offering WHERE user_id=:id"),
            {"id": user["id"], "offering": other["id"]},
        )
    elif invalid == "disabled":
        db.execute(text("UPDATE users SET status='DISABLED' WHERE id=:id"), {"id": user["id"]})
    db.commit()
    candidates = client.get(
        BASE + "/candidates", params={"faculty_id": faculty, "search": user["username"]}
    )
    assert candidates.status_code == 200 and candidates.json()["meta"]["total"] == 0
    response = client.post(BASE, json=body(school, user))
    assert response.status_code == 409 and response.json()["error"]["code"] == "STAFF_ROLE_REQUIRED"
    assert db.scalar(text("SELECT count(*) FROM staff_profiles")) == 0


def test_invited_candidate_scope_duplicate_validation_and_stale_candidate(
    client, db, school, create_user
):
    faculty = school["faculties"][0]["id"]
    user = create_user("ADVISOR", status="INVITED", faculty=faculty)
    params = {"faculty_id": faculty, "search": user["username"]}
    assert client.get(BASE + "/candidates", params=params).json()["meta"]["total"] == 1
    # A candidate displayed earlier cannot be used after the grant expires.
    db.execute(
        text("UPDATE user_roles SET valid_to=now()-interval '1 second' WHERE user_id=:id"),
        {"id": user["id"]},
    )
    db.commit()
    assert client.post(BASE, json=body(school, user)).status_code == 409
    db.execute(text("UPDATE user_roles SET valid_to=NULL WHERE user_id=:id"), {"id": user["id"]})
    db.commit()
    for patch in [{"reason": "   "}, {"full_name": "   "}, {"max_supervisions": -1}]:
        assert client.post(BASE, json={**body(school, user), **patch}).status_code == 422
    row = post(client, "staff", body(school, user))
    assert row["account_status"] == "INVITED"
    assert client.post(BASE, json=body(school, user)).status_code == 409
    assert client.get(BASE + "/candidates", params=params).json()["meta"]["total"] == 0
    update = {
        "full_name": "Tên mới",
        "expected_revision": row["revision"],
        "reason": "Quyết định học vụ chính thức",
    }
    assert (
        client.patch(
            BASE + "/" + row["user_id"], json={**update, "faculty_id": faculty}
        ).status_code
        == 422
    )
    login(client, create_user("TRAINING", faculty=school["faculties"][1]["id"]))
    assert client.get(BASE).json()["meta"]["total"] == 0
    assert client.get(BASE + "/candidates", params=params).status_code == 404
    assert client.patch(BASE + "/" + row["user_id"], json=update).status_code == 404
    login(client, create_user("ADMIN"))
    assert client.get(BASE).status_code == 403
