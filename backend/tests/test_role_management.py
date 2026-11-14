from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.core.security import now
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import email_token, login
from tests.test_catalog_changes import concurrency_engine as role_race_engine  # noqa: F401

BASE = "/api/v1/admin/users"


@pytest.fixture
def role_school(request):
    return request.getfixturevalue("school_fixture")


def test_concurrent_admins_only_one_assignment_snapshot_wins(request):
    import hashlib
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy.orm import Session

    from app.core.exceptions import DomainError
    from app.core.permissions import Principal
    from app.core.security import hasher
    from app.modules.admin.role_service import change_role, read_roles
    from app.modules.admin.schemas import AssignRole

    engine = request.getfixturevalue("role_race_engine")
    prefix = uuid4().hex[:16]
    password = hasher.hash("TestRoleConcurrency!" + uuid4().hex)
    users, actors = [], []
    with engine.begin() as conn:
        for index in range(3):
            uid = conn.scalar(
                text(
                    "INSERT INTO users(username,email,status,password_hash,email_verified_at) VALUES (:name,:email,'ACTIVE',:hash,now()) RETURNING id"
                ),
                {
                    "name": f"race_role_{prefix}_{index}",
                    "email": f"race_role_{prefix}_{index}@example.org",
                    "hash": password,
                },
            )
            users.append(uid)
            conn.execute(
                text(
                    "INSERT INTO user_roles(user_id,role_id) SELECT :id,id FROM roles WHERE code=:code"
                ),
                {"id": uid, "code": "ADMIN" if index < 2 else "ADVISOR"},
            )
            sid = conn.scalar(
                text(
                    "INSERT INTO auth_sessions(user_id,refresh_token_hash,expires_at) VALUES (:id,:hash,now()+interval '1 hour') RETURNING id"
                ),
                {"id": uid, "hash": hashlib.sha256(uuid4().bytes).hexdigest()},
            )
            actors.append(
                (
                    uid,
                    sid,
                    conn.scalar(text("SELECT authz_version FROM users WHERE id=:id"), {"id": uid}),
                )
            )
    target = users[-1]
    with Session(engine) as session:
        revision = read_roles(session, target)["revision"]
    barrier = threading.Barrier(2)

    def attempt(index):
        with Session(engine) as session:
            session.execute(text("SET LOCAL lock_timeout='5s'"))
            barrier.wait(timeout=10)
            try:
                result = change_role(
                    session,
                    Principal(*actors[index], []),
                    target,
                    AssignRole(
                        role_code="TRAINING" if index == 0 else "FACULTY",
                        expected_revision=revision,
                        reason="Phân quyền đồng thời bởi hai quản trị viên",
                    ),
                )
                return 201, result
            except DomainError as exc:
                session.rollback()
                return exc.status, exc.code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, range(2)))
        assert sorted(status for status, _ in results) == [201, 409]
        assert next(value for status, value in results if status == 409) == "STALE_ROLES"
        with engine.connect() as conn:
            assert (
                conn.scalar(
                    text("SELECT count(*) FROM user_roles WHERE user_id=:id"), {"id": target}
                )
                == 2
            )
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM notifications WHERE recipient_id=:id AND type='ACCOUNT_ROLES_CHANGED'"
                    ),
                    {"id": target},
                )
                == 1
            )
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM auth_sessions WHERE user_id=:id AND revoked_at IS NULL"
                    ),
                    {"id": target},
                )
                == 0
            )
    finally:
        with engine.begin() as conn:
            for uid in users:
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


def test_offering_normalization_student_profile_scope_and_disabled_target(
    client, db, role_school, create_user
):
    school = role_school
    login(client, create_user("ADMIN"))
    catalog = client.get("/api/v1/admin/role-catalog").json()["data"]
    assert len(catalog["roles"]) == 7 and "ENTERPRISE" not in {r["code"] for r in catalog["roles"]}
    target = create_user("ADVISOR")
    state = roles(client, target["id"])
    request = {
        "role_code": "TRAINING",
        "offering_id": school["offering"]["id"],
        "expected_revision": state["revision"],
        "reason": "Cấp quyền đúng khoa của đợt học phần",
    }
    response = client.post(f"{BASE}/{target['id']}/roles", json=request)
    assert response.status_code == 201, response.text
    current = response.json()["data"]
    granted = next(r for r in current["assignments"] if r["role_code"] == "TRAINING")
    assert granted["faculty_id"] == school["faculties"][0]["id"]
    assert (
        client.post(
            f"{BASE}/{target['id']}/roles",
            json={
                **request,
                "faculty_id": school["faculties"][0]["id"],
                "expected_revision": current["revision"],
            },
        ).status_code
        == 409
    )
    # Status changes also invalidate a previously loaded assignment set.
    db.execute(text("UPDATE users SET status='DISABLED' WHERE id=:id"), {"id": target["id"]})
    db.commit()
    assert (
        client.post(
            f"{BASE}/{target['id']}/roles",
            json={**request, "expected_revision": current["revision"]},
        ).status_code
        == 409
    )
    disabled = roles(client, target["id"])
    denied = client.post(
        f"{BASE}/{target['id']}/roles",
        json={
            "role_code": "FACULTY",
            "expected_revision": disabled["revision"],
            "reason": "Không kích hoạt tài khoản qua role",
        },
    )
    assert denied.status_code == 409 and denied.json()["error"]["code"] == "USER_NOT_ELIGIBLE"
    assert (
        client.request(
            "DELETE",
            f"{BASE}/{target['id']}/roles/{granted['id']}",
            json={
                "expected_revision": disabled["revision"],
                "reason": "Thu hồi quyền tài khoản đã ngừng dùng",
            },
        ).status_code
        == 200
    )
    student_id = school["student"]["user_id"]
    student = roles(client, student_id)
    original = student["assignments"][0]
    assert (
        client.request(
            "DELETE",
            f"{BASE}/{student_id}/roles/{original['id']}",
            json={
                "expected_revision": student["revision"],
                "reason": "Điều chỉnh cấp quyền hồ sơ chính thức",
            },
        ).status_code
        == 200
    )
    student = roles(client, student_id)
    payload = {
        "role_code": "STUDENT",
        "expected_revision": student["revision"],
        "reason": "Khôi phục quyền từ hồ sơ học vụ thật",
    }
    assert client.post(f"{BASE}/{student_id}/roles", json=payload).status_code == 422
    assert (
        client.post(
            f"{BASE}/{student_id}/roles",
            json={**payload, "faculty_id": school["faculties"][1]["id"]},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{BASE}/{student_id}/roles",
            json={**payload, "faculty_id": school["faculties"][0]["id"]},
        ).status_code
        == 201
    )


def roles(client, uid):
    response = client.get(f"{BASE}/{uid}/roles")
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_grant_revoke_sessions_revision_history_and_notification(client, db, create_user):
    admin, target = create_user("ADMIN"), create_user("ADVISOR")
    login(client, target)
    old_access = client.headers["Authorization"]
    old_version = db.scalar(
        text("SELECT authz_version FROM users WHERE id=:id"), {"id": target["id"]}
    )
    login(client, admin)
    before = roles(client, target["id"])
    body = {
        "role_code": "TRAINING",
        "expected_revision": before["revision"],
        "reason": "Quyết định phân quyền từ nguồn chính thức",
    }
    response = client.post(f"{BASE}/{target['id']}/roles", json=body)
    assert response.status_code == 201, response.text
    changed = response.json()["data"]
    assert changed["revision"] != before["revision"]
    assert (
        db.scalar(text("SELECT authz_version FROM users WHERE id=:id"), {"id": target["id"]})
        == old_version + 1
    )
    assert client.get("/api/v1/me", headers={"Authorization": old_access}).status_code == 401
    assert (
        db.scalar(
            text("SELECT count(*) FROM auth_sessions WHERE user_id=:id AND revoked_at IS NULL"),
            {"id": target["id"]},
        )
        == 0
    )
    assert client.post(f"{BASE}/{target['id']}/roles", json=body).status_code == 409
    new_grant = next(r for r in changed["assignments"] if r["role_code"] == "TRAINING")
    assert (
        client.request(
            "DELETE",
            f"{BASE}/{target['id']}/roles/{new_grant['id']}",
            json={
                "expected_revision": changed["revision"],
                "reason": "Thu hồi quyền theo quyết định mới",
            },
        ).status_code
        == 200
    )
    assert (
        client.get(f"{BASE}/{target['id']}/roles").json()["data"]["assignments"][0]["role_code"]
        == "ADVISOR"
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM approval_events WHERE entity_id=:id"),
            {"id": new_grant["id"]},
        )
        == 2
    )
    history = db.execute(
        text("SELECT after_json FROM audit_logs WHERE entity_id=:id AND action='ROLE_REVOKED'"),
        {"id": new_grant["id"]},
    ).scalar_one()
    assert not any(r["role_code"] == "TRAINING" for r in history["assignments"])
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE recipient_id=:id AND type='ACCOUNT_ROLES_CHANGED'"
            ),
            {"id": target["id"]},
        )
        == 2
    )


def test_period_states_timezone_duplicates_and_cross_user_ids(client, db, create_user):
    admin, target, other = create_user("ADMIN"), create_user("ADVISOR"), create_user()
    login(client, admin)
    before = roles(client, target["id"])
    assignment = before["assignments"][0]
    start, end = now() + timedelta(days=1), now() + timedelta(days=2)
    body = {
        "valid_from": start.isoformat(),
        "valid_to": end.isoformat(),
        "expected_revision": before["revision"],
        "reason": "Lập thời hạn phân quyền sắp tới",
    }
    endpoint = f"{BASE}/{target['id']}/roles/{assignment['id']}"
    response = client.patch(endpoint, json=body)
    assert response.status_code == 200, response.text
    state = response.json()["data"]
    assert state["assignments"][0]["state"] == "SCHEDULED"
    invalid = {**body, "expected_revision": state["revision"], "valid_to": start.isoformat()}
    assert client.patch(endpoint, json=invalid).status_code == 422
    assert (
        client.patch(endpoint, json={**body, "valid_from": "2027-01-01T00:00:00"}).status_code
        == 422
    )
    expired = client.patch(
        endpoint,
        json={
            **body,
            "expected_revision": state["revision"],
            "valid_from": (now() - timedelta(days=2)).isoformat(),
            "valid_to": (now() - timedelta(days=1)).isoformat(),
        },
    )
    assert (
        expired.status_code == 200
        and expired.json()["data"]["assignments"][0]["state"] == "EXPIRED"
    )
    duplicate = client.post(
        f"{BASE}/{target['id']}/roles",
        json={
            "role_code": "ADVISOR",
            "expected_revision": expired.json()["data"]["revision"],
            "reason": "Không tạo gán trùng cùng phạm vi",
        },
    )
    assert duplicate.status_code == 409
    cross = roles(client, other["id"])
    assert (
        client.request(
            "DELETE",
            f"{BASE}/{other['id']}/roles/{assignment['id']}",
            json={
                "expected_revision": cross["revision"],
                "reason": "Không xóa role thuộc người khác",
            },
        ).status_code
        == 404
    )


def test_self_enterprise_and_scope_rules_and_non_admin(client, db, create_user):
    admin, target = create_user("ADMIN"), create_user("ENTERPRISE")
    login(client, admin)
    own = roles(client, admin["id"])
    assert (
        client.post(
            f"{BASE}/{admin['id']}/roles",
            json={
                "role_code": "TRAINING",
                "expected_revision": own["revision"],
                "reason": "Không tự sửa quyền quản trị đang dùng",
            },
        ).status_code
        == 409
    )
    state = roles(client, target["id"])
    decision = {
        "expected_revision": state["revision"],
        "reason": "Không đi tắt quy trình liên kết doanh nghiệp",
    }
    assert (
        client.request(
            "DELETE", f"{BASE}/{target['id']}/roles/{state['assignments'][0]['id']}", json=decision
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{BASE}/{target['id']}/roles", json={**decision, "role_code": "ENTERPRISE"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{BASE}/{target['id']}/roles",
            json={**decision, "role_code": "ADMIN", "faculty_id": str(uuid4())},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{BASE}/{target['id']}/roles",
            json={**decision, "role_code": "TRAINING", "faculty_id": str(uuid4())},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{BASE}/{target['id']}/roles",
            json={**decision, "role_code": "TRAINING", "reason": "    "},
        ).status_code
        == 422
    )
    login(client, create_user("TRAINING"))
    assert client.get("/api/v1/admin/role-catalog").status_code == 403
    assert client.get(f"{BASE}/{target['id']}/roles").status_code == 403
    # Malformed legacy ADMIN scope is not a global administrator.
    faculty = db.scalar(
        text(
            "INSERT INTO faculties(code,name) VALUES ('ADMIN_SCOPE_TEST','Khoa kiểm thử') RETURNING id"
        )
    )
    db.commit()
    login(client, create_user("ADMIN", faculty=faculty))
    assert client.get("/api/v1/admin/users").status_code == 403


def test_invite_with_period_scope_normalization_and_official_student_rule(
    client, db, create_user, smtp
):
    login(client, create_user("ADMIN"))
    period = {
        "role_code": "ADVISOR",
        "valid_from": (now() + timedelta(days=1)).isoformat(),
        "valid_to": (now() + timedelta(days=2)).isoformat(),
    }
    payload = {
        "email": "role_period@example.org",
        "username": "role_period",
        "reason": "Tài khoản nhân sự chính thức đã đối chiếu",
        "roles": [period],
    }
    assert client.post(BASE + "/invite", json={**payload, "reason": "     "}).status_code == 422
    assert len(smtp) == 0
    response = client.post(BASE + "/invite", json=payload)
    assert response.status_code == 201, response.text
    uid = response.json()["data"]["id"]
    state = roles(client, uid)
    assert state["assignments"][0]["state"] == "SCHEDULED"
    assert email_token(smtp)
    assert db.scalar(text("SELECT password_hash FROM users WHERE id=:id"), {"id": uid}) is None
    payload.update(
        email="bad_student@example.org",
        username="bad_student",
        roles=[{"role_code": "STUDENT"}],
    )
    invalid = client.post(BASE + "/invite", json=payload)
    assert (
        invalid.status_code == 422
        and invalid.json()["error"]["code"] == "OFFICIAL_STUDENT_REQUIRED"
    )
    assert db.scalar(text("SELECT count(*) FROM users WHERE username='bad_student'")) == 0
