import pytest
from sqlalchemy import text

from tests.test_academic import post
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login


@pytest.fixture
def concurrency_engine(engine):
    from sqlalchemy import create_engine

    from alembic import command
    from tests.conftest import migration_config

    assert engine.url.username == "datn_test" and engine.url.database.startswith("datn_")
    admin = create_engine(
        engine.url.set(database="postgres"), isolation_level="AUTOCOMMIT", hide_parameters=True
    )
    with admin.connect() as connection:
        if not connection.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname='datn_catalog_concurrency')"
            )
        ):
            connection.execute(text("CREATE DATABASE datn_catalog_concurrency"))
    admin.dispose()
    isolated = create_engine(
        engine.url.set(database="datn_catalog_concurrency"), hide_parameters=True
    )
    with isolated.begin() as connection:
        command.upgrade(migration_config(connection), "head")
    try:
        yield isolated
    finally:
        isolated.dispose()


def test_two_connections_do_not_overwrite_same_catalog_revision(concurrency_engine):
    import hashlib
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from uuid import uuid4

    from sqlalchemy.orm import Session

    from app.core.exceptions import DomainError
    from app.core.permissions import Principal
    from app.core.security import hasher
    from app.modules.academic.catalog_changes import change_catalog, with_revision
    from app.modules.academic.schemas import FacultyEdit

    # Separate DB retains append-only evidence; test actors are disabled/revoked.
    engine = concurrency_engine
    prefix = uuid4().hex[:20]
    password_hash = hasher.hash("ConcurrencyTest!" + uuid4().hex)
    actors = []
    with engine.begin() as conn:
        row = (
            conn.execute(
                text(
                    "INSERT INTO faculties(code,name) VALUES (:code,'Concurrent test') RETURNING *"
                ),
                {"code": "CC_" + prefix},
            )
            .mappings()
            .one()
        )
        item_id, revision = row["id"], with_revision("faculties", row)["revision"]
        for index in range(2):
            name = f"cc_{prefix}_{index}"
            uid = conn.scalar(
                text(
                    "INSERT INTO users(username,email,password_hash,status,email_verified_at) VALUES (:name,:email,:password,'ACTIVE',now()) RETURNING id"
                ),
                {"name": name, "email": name + "@example.invalid", "password": password_hash},
            )
            conn.execute(
                text(
                    "INSERT INTO user_roles(user_id,role_id) SELECT :id,id FROM roles WHERE code='TRAINING'"
                ),
                {"id": uid},
            )
            sid = conn.scalar(
                text(
                    "INSERT INTO auth_sessions(user_id,refresh_token_hash,expires_at) VALUES (:id,:hash,now()+interval '1 hour') RETURNING id"
                ),
                {"id": uid, "hash": hashlib.sha256(uuid4().bytes).hexdigest()},
            )
            version = conn.scalar(text("SELECT authz_version FROM users WHERE id=:id"), {"id": uid})
            actors.append((uid, sid, version))
    barrier = threading.Barrier(2)

    def change(index):
        uid, sid, version = actors[index]
        with Session(engine) as session:
            session.execute(text("SET LOCAL lock_timeout='5s'"))
            barrier.wait(timeout=10)
            try:
                result = change_catalog(
                    session,
                    Principal(uid, sid, version, []),
                    "faculties",
                    item_id,
                    FacultyEdit(
                        code="CC_" + prefix,
                        name=f"Winner {index}",
                        expected_revision=revision,
                        reason="Quyết định đồng thời qua kết nối riêng",
                    ),
                )
                return 200, result["name"]
            except DomainError as exc:
                session.rollback()
                return exc.status, exc.code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(change, range(2)))
        assert sorted(status for status, _ in results) == [200, 409]
        assert next(value for status, value in results if status == 409) == "STALE_CATALOG"
        with engine.connect() as conn:
            assert conn.scalar(
                text("SELECT name FROM faculties WHERE id=:id"), {"id": item_id}
            ) == next(value for status, value in results if status == 200)
            assert (
                conn.scalar(
                    text("SELECT count(*) FROM audit_logs WHERE entity_id=:id"), {"id": item_id}
                )
                == 1
            )
    finally:
        with engine.begin() as conn:
            for uid, _, _ in actors:
                conn.execute(
                    text(
                        "UPDATE auth_sessions SET revoked_at=now(),revoke_reason='TEST_FINISHED' WHERE user_id=:id"
                    ),
                    {"id": uid},
                )
                conn.execute(text("DELETE FROM user_roles WHERE user_id=:id"), {"id": uid})
                conn.execute(
                    text(
                        "UPDATE users SET status='DISABLED',authz_version=authz_version+1 WHERE id=:id"
                    ),
                    {"id": uid},
                )


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


@pytest.mark.parametrize("kind", ["faculties", "programs", "classes", "terms"])
def test_edit_and_delete_unused_with_stale_guard_and_history(client, db, school, kind):
    fields = {
        "faculties": {"code": "UNUSED_F", "name": "Khoa chưa sử dụng"},
        "programs": {
            "faculty_id": school["faculties"][0]["id"],
            "code": "UNUSED_P",
            "name": "Chương trình chưa sử dụng",
        },
        "classes": {"program_id": school["program"]["id"], "code": "UNUSED_C", "cohort": "2030"},
        "terms": {
            **{k: school["term"][k] for k in ["semester", "start_date", "end_date"]},
            "academic_year": "UNUSED",
        },
    }[kind]
    item = post(client, kind, fields)
    listed = client.get("/api/v1/academic/catalog").json()["data"][kind]
    assert next(r for r in listed if r["id"] == item["id"])["revision"] == item["revision"]
    endpoint = f"/api/v1/academic/{kind}/{item['id']}"
    editable = {k: v for k, v in fields.items() if k not in {"faculty_id", "program_id"}}
    key = "name" if "name" in editable else "cohort" if "cohort" in editable else "academic_year"
    editable[key] = "UPDATED"
    payload = {
        **editable,
        "expected_revision": item["revision"],
        "reason": "Quyết định sửa thông tin chính thức",
    }
    response = client.patch(endpoint, json=payload)
    assert response.status_code == 200, response.text
    updated = response.json()["data"]
    assert updated[key] == "UPDATED" and updated["revision"] != item["revision"]
    assert client.patch(endpoint, json=payload).status_code == 409
    deletion = f"/api/v1/academic/catalog/{kind}/{item['id']}"
    assert (
        client.request(
            "DELETE",
            deletion,
            json={
                "expected_revision": item["revision"],
                "reason": "Không được xóa theo dữ liệu cũ",
            },
        ).status_code
        == 409
    )
    reason = "Xóa danh mục tạo nhầm chưa sử dụng"
    deleted = client.request(
        "DELETE", deletion, json={"expected_revision": updated["revision"], "reason": reason}
    )
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["data"]["deleted"] is True
    history = (
        db.execute(
            text(
                "SELECT action,before_json,after_json FROM audit_logs WHERE entity_id=:id ORDER BY action"
            ),
            {"id": item["id"]},
        )
        .mappings()
        .all()
    )
    changes = {r["action"]: r for r in history}
    assert changes["CATALOG_UPDATED"]["before_json"][key] == fields[key]
    assert changes["CATALOG_UPDATED"]["after_json"][key] == "UPDATED"
    assert changes["CATALOG_DELETED"]["before_json"][key] == "UPDATED"
    assert changes["CATALOG_DELETED"]["after_json"] is None
    assert (
        db.scalar(
            text("SELECT count(*) FROM approval_events WHERE entity_id=:id AND reason=:reason"),
            {"id": item["id"], "reason": reason},
        )
        == 1
    )


def test_used_catalog_cannot_delete_or_change_term(client, db, school):
    catalog = client.get("/api/v1/academic/catalog").json()["data"]
    identities = {
        "faculties": school["faculties"][0]["id"],
        "programs": school["program"]["id"],
        "classes": school["class"]["id"],
        "terms": school["term"]["id"],
    }
    for kind, item_id in identities.items():
        item = next(r for r in catalog[kind] if r["id"] == item_id)
        response = client.request(
            "DELETE",
            f"/api/v1/academic/catalog/{kind}/{item_id}",
            json={
                "expected_revision": item["revision"],
                "reason": "Thử xóa danh mục đang được sử dụng",
            },
        )
        assert response.status_code == 409
    term = next(r for r in catalog["terms"] if r["id"] == identities["terms"])
    response = client.patch(
        f"/api/v1/academic/terms/{term['id']}",
        json={
            **{k: term[k] for k in ["academic_year", "semester", "start_date", "end_date"]},
            "expected_revision": term["revision"],
            "reason": "Không sửa học kỳ đang có đợt",
        },
    )
    assert response.status_code == 409 and response.json()["error"]["code"] == "TERM_IN_USE"
    assert db.scalar(text("SELECT count(*) FROM student_profiles")) == 1
    assert (
        db.scalar(text("SELECT count(*) FROM approval_events WHERE action='CATALOG_DELETED'")) == 0
    )


def test_scope_and_required_decision_and_no_parent_transfer(client, db, school, create_user):
    item = client.get("/api/v1/academic/catalog").json()["data"]["programs"][0]
    endpoint = f"/api/v1/academic/programs/{item['id']}"
    payload = {
        "code": item["code"],
        "name": "Tên chính thức mới",
        "expected_revision": item["revision"],
        "reason": "Quyết định thay đổi tên chương trình",
    }
    assert client.patch(endpoint, json={**payload, "reason": "     "}).status_code == 422
    assert (
        client.patch(
            endpoint, json={**payload, "faculty_id": school["faculties"][1]["id"]}
        ).status_code
        == 422
    )
    login(client, create_user("TRAINING", faculty=school["faculties"][1]["id"]))
    assert client.patch(endpoint, json=payload).status_code == 404
    login(client, create_user("TRAINING", faculty=school["faculties"][0]["id"]))
    assert client.patch(endpoint, json=payload).status_code == 200
    faculty = school["faculties"][0]
    assert (
        client.request(
            "DELETE",
            f"/api/v1/academic/catalog/faculties/{faculty['id']}",
            json={
                "expected_revision": faculty["revision"],
                "reason": "Không có quyền danh mục toàn trường",
            },
        ).status_code
        == 403
    )
    login(client, create_user("ADMIN"))
    assert client.patch(endpoint, json=payload).status_code == 403
