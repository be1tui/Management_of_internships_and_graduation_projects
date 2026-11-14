import pytest
from sqlalchemy import text

from tests.test_auth import login


@pytest.fixture
def paged_admin(client, db, create_user):
    admin = create_user("ADMIN")
    for index in range(31):
        uid = db.scalar(
            text(
                "INSERT INTO users(username,email,status) VALUES (:name,:email,:status) RETURNING id"
            ),
            {
                "name": f"pager_{index:02}",
                "email": f"pager_{index:02}@example.org",
                "status": "INVITED" if index < 30 else "DISABLED",
            },
        )
        db.execute(
            text(
                "INSERT INTO user_roles(user_id,role_id) SELECT :uid,id FROM roles WHERE code='STUDENT'"
            ),
            {"uid": uid},
        )
        db.execute(
            text(
                "INSERT INTO audit_logs(actor_id,entity,entity_id,action) VALUES (:actor,'users',:id,:action)"
            ),
            {"actor": admin["id"], "id": uid, "action": f"QA_PAGE_{index:02}"},
        )
    # An expired role must not match role search.
    db.execute(
        text(
            "UPDATE user_roles SET valid_to=now()-interval '1 day' WHERE user_id=(SELECT id FROM users WHERE username='pager_30')"
        )
    )
    db.commit()
    login(client, admin)
    return admin


def test_user_paging_counts_filters_role_search_and_stable_sort(client, paged_admin):
    pages = []
    for page in range(1, 5):
        response = client.get(
            "/api/v1/admin/users",
            params={"page": page, "page_size": 10, "search": "pager_", "sort": "username"},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["meta"] == {"page": page, "page_size": 10, "total": 31}
        pages += [row["username"] for row in data["data"]]
    assert pages == [f"pager_{index:02}" for index in range(31)]
    assert len(set(pages)) == 31
    filtered = client.get("/api/v1/admin/users", params={"status": "DISABLED"}).json()
    assert filtered["meta"]["total"] == 1 and filtered["data"][0]["username"] == "pager_30"
    role = client.get("/api/v1/admin/users", params={"search": "STUDENT", "page_size": 100}).json()
    assert role["meta"]["total"] == 30
    desc = client.get(
        "/api/v1/admin/users", params={"search": "pager_", "sort": "-username", "page_size": 1}
    ).json()
    assert desc["data"][0]["username"] == "pager_30"


def test_search_is_literal_and_sort_does_not_accept_sql(client, paged_admin):
    assert client.get("/api/v1/admin/users", params={"search": "%"}).json()["meta"]["total"] == 0
    assert (
        client.get("/api/v1/admin/users", params={"search": "pager_30' OR 1=1--"}).json()["meta"][
            "total"
        ]
        == 0
    )
    for params in [
        {"sort": "username;SELECT 1"},
        {"status": "ANYTHING"},
        {"page": 0},
        {"page_size": 101},
    ]:
        assert client.get("/api/v1/admin/users", params=params).status_code == 422


def test_audit_paging_actor_search_and_filters(client, paged_admin):
    params = {"search": "QA_PAGE_", "sort": "action", "page": 3, "page_size": 10}
    response = client.get("/api/v1/admin/audit-logs", params=params)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["meta"] == {"page": 3, "page_size": 10, "total": 31}
    assert [row["action"] for row in data["data"]] == [
        f"QA_PAGE_{index:02}" for index in range(20, 30)
    ]
    actor = client.get(
        "/api/v1/admin/audit-logs",
        params={"search": paged_admin["username"], "entity": "users", "action": "QA_PAGE_30"},
    ).json()
    assert actor["meta"]["total"] == 1 and actor["data"][0]["action"] == "QA_PAGE_30"
    assert (
        client.get("/api/v1/admin/audit-logs", params={"search": "%"}).json()["meta"]["total"] == 0
    )
    assert (
        client.get("/api/v1/admin/audit-logs", params={"sort": "password_hash"}).status_code == 422
    )


def test_admin_paging_still_requires_real_admin(client, create_user):
    user = create_user("TRAINING")
    login(client, user)
    assert client.get("/api/v1/admin/users", params={"page": 2}).status_code == 403
    assert client.get("/api/v1/admin/audit-logs", params={"sort": "action"}).status_code == 403
