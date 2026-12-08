import socketserver
import threading
from datetime import timedelta
from email import policy
from email.parser import BytesParser
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.core.security import digest_token, hasher, now, verify_password
from app.modules.auth.bootstrap import bootstrap_admin

PASSWORD = "TestOnly!Password123"
NEXT_PASSWORD = "NextTestOnly!Password123"
PASSWORD_HASH = hasher.hash(PASSWORD)


@pytest.fixture
def create_user(db):
    def create(role="STUDENT", status="ACTIVE", faculty=None, valid_to=None):
        uid = uuid4()
        username = "test_" + uid.hex
        db.execute(
            text("""INSERT INTO users(id,username,email,status,password_hash,email_verified_at)
            VALUES (:id,:name,:email,:status,:hash,now())"""),
            {
                "id": uid,
                "name": username,
                "email": username + "@example.org",
                "status": status,
                "hash": PASSWORD_HASH if status == "ACTIVE" else None,
            },
        )
        db.execute(
            text(
                "INSERT INTO user_roles(user_id,role_id,faculty_id,valid_to) SELECT :uid,id,:faculty,:valid_to FROM roles WHERE code=:code"
            ),
            {"uid": uid, "code": role, "faculty": faculty, "valid_to": valid_to},
        )
        db.execute(text("INSERT INTO user_settings(user_id) VALUES (:uid)"), {"uid": uid})
        db.commit()
        return {"id": uid, "username": username, "email": username + "@example.org"}

    return create


def login(client, user, password=PASSWORD):
    response = client.post(
        "/api/v1/auth/login", json={"identifier": user["username"], "password": password}
    )
    assert response.status_code == 200, response.text
    token = response.json()["data"]["access_token"]
    client.headers["Authorization"] = "Bearer " + token
    return token


def test_login_me_logout_is_real_and_revokes_immediately(client, db, create_user):
    user = create_user()
    token = login(client, user)
    response = client.get("/api/v1/me")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["user"]["id"] == str(user["id"])
    assert data["user"]["full_name"] == user["username"]
    assert data["roles"][0]["role_code"] == "STUDENT"
    assert not any(
        secret in response.text for secret in ["password_hash", "refresh_token_hash", PASSWORD]
    )
    session = (
        db.execute(text("SELECT * FROM auth_sessions WHERE user_id=:uid"), {"uid": user["id"]})
        .mappings()
        .one()
    )
    cookie = client.cookies.get("datn_refresh")
    assert session["refresh_token_hash"] == digest_token(cookie)
    assert cookie not in response.text
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer " + token}).status_code == 401
    assert db.scalar(
        text("SELECT revoked_at IS NOT NULL FROM auth_sessions WHERE id=:sid"),
        {"sid": session["id"]},
    )


def test_cookie_security_and_csrf(client, create_user):
    user = create_user()
    response = client.post(
        "/api/v1/auth/login", json={"identifier": user["username"], "password": PASSWORD}
    )
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/v1/auth" in cookie
    client.headers.pop("X-DATN-CSRF")
    assert client.post("/api/v1/auth/refresh").status_code == 403
    client.headers["X-DATN-CSRF"] = "1"
    assert (
        client.post(
            "/api/v1/auth/refresh", headers={"Origin": "https://attacker.example"}
        ).status_code
        == 403
    )
    assert (
        client.post("/api/v1/auth/refresh", headers={"Sec-Fetch-Site": "cross-site"}).status_code
        == 403
    )


def test_refresh_rotation_reuse_revokes_family(client, db, create_user):
    user = create_user()
    old_access = login(client, user)
    old_cookie = client.cookies.get("datn_refresh")
    response = client.post("/api/v1/auth/refresh")
    assert response.status_code == 200
    new_access = response.json()["data"]["access_token"]
    assert old_cookie != client.cookies.get("datn_refresh")
    assert (
        client.get("/api/v1/me", headers={"Authorization": "Bearer " + old_access}).status_code
        == 401
    )
    assert (
        client.get("/api/v1/me", headers={"Authorization": "Bearer " + new_access}).status_code
        == 200
    )
    response = client.post("/api/v1/auth/refresh", headers={"Cookie": "datn_refresh=" + old_cookie})
    assert response.status_code == 401
    assert (
        client.get("/api/v1/me", headers={"Authorization": "Bearer " + new_access}).status_code
        == 401
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM auth_sessions WHERE user_id=:uid AND revoked_at IS NULL"),
            {"uid": user["id"]},
        )
        == 0
    )


def test_wrong_password_persists_lockout(client, db, create_user):
    user = create_user()
    for _ in range(5):
        assert (
            client.post(
                "/api/v1/auth/login", json={"identifier": user["username"], "password": "wrong"}
            ).status_code
            == 401
        )
    assert db.scalar(
        text("SELECT locked_until>now() FROM users WHERE id=:uid"), {"uid": user["id"]}
    )
    assert (
        client.post(
            "/api/v1/auth/login", json={"identifier": user["username"], "password": PASSWORD}
        ).status_code
        == 401
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM auth_sessions WHERE user_id=:uid"), {"uid": user["id"]}
        )
        == 0
    )


def test_nonexistent_and_invited_have_same_login_error(client, create_user):
    user = create_user(status="INVITED")
    first = client.post(
        "/api/v1/auth/login", json={"identifier": "not_in_db", "password": PASSWORD}
    )
    second = client.post(
        "/api/v1/auth/login", json={"identifier": user["username"], "password": PASSWORD}
    )
    assert first.status_code == second.status_code == 401
    assert first.json()["error"]["message"] == second.json()["error"]["message"]


def test_profile_whitelist_settings_and_no_virtual_fields(client, db, create_user):
    user = create_user()
    login(client, user)
    response = client.patch("/api/v1/me", json={"phone": "0900000000", "bio": "Hồ sơ kiểm thử"})
    assert response.status_code == 200, response.text
    assert (
        db.scalar(text("SELECT phone FROM users WHERE id=:uid"), {"uid": user["id"]})
        == "0900000000"
    )
    assert (
        client.patch(
            "/api/v1/me", json={"status": "ACTIVE", "email": "bad@example.org"}
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/v1/me/settings", json={"theme": "DARK", "timezone": "Asia/Bangkok"}
        ).status_code
        == 200
    )
    assert (
        db.scalar(text("SELECT theme FROM user_settings WHERE user_id=:uid"), {"uid": user["id"]})
        == "DARK"
    )
    assert (
        client.patch(
            "/api/v1/me/settings", json={"thesis_deadline_notifications": True}
        ).status_code
        == 422
    )
    assert client.patch("/api/v1/me/settings", json={"theme": None}).status_code == 422
    assert (
        client.patch("/api/v1/me/settings", json={"timezone": "not/a/timezone"}).status_code == 422
    )


def test_password_change_revokes_all_sessions(client, db, create_user):
    user = create_user()
    login(client, user)
    login(client, user)
    response = client.post(
        "/api/v1/me/change-password",
        json={"current_password": PASSWORD, "new_password": NEXT_PASSWORD},
    )
    assert response.status_code == 200, response.text
    assert client.get("/api/v1/me").status_code == 401
    assert (
        db.scalar(
            text("SELECT count(*) FROM auth_sessions WHERE user_id=:uid AND revoked_at IS NULL"),
            {"uid": user["id"]},
        )
        == 0
    )
    assert verify_password(
        db.scalar(text("SELECT password_hash FROM users WHERE id=:uid"), {"uid": user["id"]}),
        NEXT_PASSWORD,
    )
    login(client, user, NEXT_PASSWORD)


def test_sessions_cross_owner_is_404(client, db, create_user):
    a, b = create_user(), create_user()
    login(client, a)
    other_id = client.get("/api/v1/me/sessions").json()["data"][0]["id"]
    login(client, b)
    response = client.get("/api/v1/me/sessions")
    assert response.status_code == 200
    assert len(response.json()["data"]) == 1
    assert response.json()["data"][0]["is_current"]
    assert client.delete("/api/v1/me/sessions/" + other_id).status_code == 404
    assert (
        db.scalar(text("SELECT revoked_at FROM auth_sessions WHERE id=:id"), {"id": other_id})
        is None
    )


def test_role_status_and_authz_version_rechecked(client, db, create_user):
    admin = create_user("ADMIN")
    login(client, admin)
    assert client.get("/api/v1/admin/users").status_code == 200
    db.execute(
        text("UPDATE user_roles SET valid_to=now()-interval '1 minute' WHERE user_id=:uid"),
        {"uid": admin["id"]},
    )
    db.commit()
    assert client.get("/api/v1/admin/users").status_code == 403
    db.execute(
        text("UPDATE users SET authz_version=authz_version+1 WHERE id=:uid"), {"uid": admin["id"]}
    )
    db.commit()
    assert client.get("/api/v1/me").status_code == 401


def test_admin_status_change_revokes_target_and_audits(client, db, create_user):
    target = create_user()
    target_access = login(client, target)
    admin = create_user("ADMIN")
    login(client, admin)
    response = client.patch(
        f"/api/v1/admin/users/{target['id']}/status",
        json={"status": "LOCKED", "reason": "Khóa tài khoản theo quyết định kiểm thử"},
    )
    assert response.status_code == 200, response.text
    assert (
        client.get("/api/v1/me", headers={"Authorization": "Bearer " + target_access}).status_code
        == 401
    )
    assert (
        db.scalar(
            text("SELECT count(*) FROM approval_events WHERE entity_id=:id AND action='LOCKED'"),
            {"id": target["id"]},
        )
        == 1
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{admin['id']}/status",
            json={"status": "LOCKED", "reason": "Tự khóa không được phép"},
        ).status_code
        == 409
    )


def test_bootstrap_only_first_admin(db):
    uid = bootstrap_admin(db, "bootstrap_test", "bootstrap@example.org", PASSWORD)
    assert uid
    assert db.scalar(text("SELECT count(*) FROM users")) == 1
    with pytest.raises(DomainError, match="Đã có"):
        bootstrap_admin(db, "another_test", "another@example.org", PASSWORD)


def test_validation_does_not_echo_password(client):
    response = client.post(
        "/api/v1/auth/login", json={"identifier": "test", "password": PASSWORD * 20}
    )
    assert response.status_code == 422
    assert PASSWORD not in response.text


class SMTPHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 localhost test SMTP\r\n")
        while raw := self.rfile.readline():
            command = raw.decode().strip().upper()
            if command.startswith("EHLO"):
                self.wfile.write(b"250-localhost\r\n250 SIZE 1000000\r\n")
            elif command == "DATA":
                self.wfile.write(b"354 End with dot\r\n")
                chunks = []
                while (line := self.rfile.readline()) != b".\r\n":
                    if not line:
                        return
                    chunks.append(line)
                self.server.messages.append(b"".join(chunks))
                self.wfile.write(b"250 Message accepted\r\n")
            elif command == "QUIT":
                self.wfile.write(b"221 Bye\r\n")
                return
            else:
                self.wfile.write(b"250 OK\r\n")


@pytest.fixture
def smtp(monkeypatch):
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), SMTPHandler)
    server.messages = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", str(server.server_address[1]))
    monkeypatch.setenv("SMTP_SECURITY", "NONE")
    get_settings.cache_clear()
    yield server.messages
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)
    get_settings.cache_clear()


def email_token(messages):
    message = BytesParser(policy=policy.default).parsebytes(messages[-1])
    body = message.get_content()
    link = next(line.strip() for line in body.splitlines() if line.startswith("http://"))
    return parse_qs(urlsplit(link).query)["token"][0]


def test_forgot_reset_smtp_real_one_time_and_revoke(client, db, create_user, smtp):
    user = create_user()
    login(client, user)
    assert (
        client.post("/api/v1/auth/forgot-password", json={"identifier": user["email"]}).status_code
        == 202
    )
    assert len(smtp) == 1
    token = email_token(smtp)
    assert db.scalar(
        text("SELECT token_hash FROM auth_action_tokens WHERE user_id=:uid"), {"uid": user["id"]}
    ) == digest_token(token)
    payload = {"token": token, "new_password": NEXT_PASSWORD, "confirm_password": NEXT_PASSWORD}
    response = client.post("/api/v1/auth/reset-password", json=payload)
    assert response.status_code == 200, response.text
    assert client.get("/api/v1/me").status_code == 401
    assert client.post("/api/v1/auth/reset-password", json=payload).status_code == 400
    login(client, user, NEXT_PASSWORD)


def test_invite_smtp_activate_and_no_enterprise_self_registration(client, db, create_user, smtp):
    admin = create_user("ADMIN")
    login(client, admin)
    payload = {
        "email": "invited@example.org",
        "username": "official_user",
        "reason": "Hồ sơ chính thức đã được kiểm tra",
        "roles": [{"role_code": "TRAINING"}],
    }
    response = client.post("/api/v1/admin/users/invite", json=payload)
    assert response.status_code == 201, response.text
    assert response.json()["data"]["status"] == "INVITED"
    token = email_token(smtp)
    activation = {"token": token, "new_password": PASSWORD}
    assert client.post("/api/v1/auth/accept-invitation", json=activation).status_code == 200
    assert client.post("/api/v1/auth/accept-invitation", json=activation).status_code == 400
    login(client, {"username": "official_user"})
    assert client.get("/api/v1/me").json()["data"]["roles"][0]["role_code"] == "TRAINING"
    assert client.post("/api/v1/admin/users/invite", json=payload).status_code == 403
    assert client.post("/api/v1/auth/register", json={}).status_code == 404


def test_expired_and_wrong_purpose_action_tokens_rejected(client, db, create_user):
    user = create_user()
    token = "test-only-action-token-" + uuid4().hex
    db.execute(
        text(
            "INSERT INTO auth_action_tokens(user_id,token_hash,purpose,expires_at,created_at) VALUES (:uid,:hash,'RESET_PASSWORD',:expired,:created)"
        ),
        {
            "uid": user["id"],
            "hash": digest_token(token),
            "expired": now() - timedelta(minutes=1),
            "created": now() - timedelta(minutes=21),
        },
    )
    db.commit()
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": NEXT_PASSWORD, "confirm_password": NEXT_PASSWORD},
        ).status_code
        == 400
    )


def test_email_change_verifies_new_mailbox_and_revokes(client, db, create_user, smtp):
    user = create_user()
    login(client, user)
    response = client.post(
        "/api/v1/me/request-email-change", json={"new_email": "new_verified@example.org"}
    )
    assert response.status_code == 200, response.text
    assert len(smtp) == 2
    token = email_token(smtp[:1])
    assert (
        db.scalar(text("SELECT email FROM users WHERE id=:uid"), {"uid": user["id"]})
        == user["email"]
    )
    response = client.post("/api/v1/auth/confirm-email-change", json={"token": token})
    assert response.status_code == 200, response.text
    assert client.get("/api/v1/me").status_code == 401
    assert (
        db.scalar(text("SELECT email FROM users WHERE id=:uid"), {"uid": user["id"]})
        == "new_verified@example.org"
    )
    assert (
        client.post("/api/v1/auth/confirm-email-change", json={"token": token}).status_code == 400
    )


def test_invite_smtp_failure_rolls_back_all_records(client, db, create_user, monkeypatch):
    from app.modules.admin import service as admin_service

    admin = create_user("ADMIN")
    login(client, admin)

    def fail(*args):
        raise DomainError(503, "SMTP_UNAVAILABLE", "SMTP unavailable")

    monkeypatch.setattr(admin_service, "send_action_email", fail)
    payload = {
        "email": "not_delivered@example.org",
        "username": "not_delivered",
        "reason": "Hồ sơ kiểm thử chưa gửi được",
        "roles": [{"role_code": "TRAINING"}],
    }
    assert client.post("/api/v1/admin/users/invite", json=payload).status_code == 503
    assert db.scalar(text("SELECT count(*) FROM users WHERE username='not_delivered'")) == 0
    assert db.scalar(text("SELECT count(*) FROM auth_action_tokens")) == 0


def test_notifications_owner_scope_and_idempotent_read(client, db, create_user):
    a, b = create_user(), create_user()
    nid = db.scalar(
        text(
            "INSERT INTO notifications(recipient_id,type,subject) VALUES (:uid,'TEST','Thông báo kiểm thử') RETURNING id"
        ),
        {"uid": a["id"]},
    )
    db.commit()
    login(client, b)
    assert client.get("/api/v1/notifications").json()["data"] == []
    assert client.patch(f"/api/v1/notifications/{nid}/read").status_code == 404
    login(client, a)
    assert len(client.get("/api/v1/notifications").json()["data"]) == 1
    first = client.patch(f"/api/v1/notifications/{nid}/read").json()["data"]["read_at"]
    assert client.patch(f"/api/v1/notifications/{nid}/read").json()["data"]["read_at"] == first


def test_admin_invite_creates_staff_profile_and_full_name(client, db, create_user, smtp):
    admin = create_user("ADMIN")
    faculty_id = str(
        db.scalar(
            text("INSERT INTO faculties(code,name) VALUES ('CNTT_INV','Khoa CNTT') RETURNING id")
        )
    )
    db.commit()
    login(client, admin)
    payload = {
        "username": "gv.nguyenvanan",
        "email": "an.nguyen@example.org",
        "full_name": "Nguyễn Văn An",
        "phone": "0912345678",
        "staff_code": "GV_AN_01",
        "faculty_id": faculty_id,
        "title": "TS.",
        "max_supervisions": 12,
        "expertise": "Trí tuệ nhân tạo",
        "reason": "Mời giảng viên hướng dẫn đồ án",
        "roles": [{"role_code": "ADVISOR", "faculty_id": faculty_id}],
    }
    res = client.post("/api/v1/admin/users/invite", json=payload)
    assert res.status_code == 201, res.text
    data = res.json()["data"]
    assert data["full_name"] == "Nguyễn Văn An"
    assert data["username"] == "gv.nguyenvanan"
    assert data["phone"] == "0912345678"
    profile = (
        db.execute(
            text("SELECT staff_code, full_name, title, max_supervisions, expertise FROM staff_profiles WHERE user_id=:uid"),
            {"uid": data["id"]},
        )
        .mappings()
        .one()
    )
    assert profile["staff_code"] == "GV_AN_01"
    assert profile["full_name"] == "Nguyễn Văn An"
    assert profile["title"] == "TS."
    assert profile["max_supervisions"] == 12
    assert profile["expertise"] == "Trí tuệ nhân tạo"


def test_admin_bulk_import_excel_multi_role(client, db, create_user, smtp):
    import io

    from openpyxl import Workbook

    admin = create_user("ADMIN")
    db.execute(text("INSERT INTO faculties(code,name) VALUES ('CNTT_XL','Khoa CNTT Excel')"))
    db.commit()
    login(client, admin)

    tpl = client.get("/api/v1/admin/users/import-template")
    assert tpl.status_code == 200
    assert "spreadsheetml" in tpl.headers["content-type"]

    wb = Workbook()
    ws = wb.active
    ws.append(
        [
            "username",
            "email",
            "full_name",
            "roles",
            "faculty_code",
            "offering_code",
            "staff_code",
            "title",
            "phone",
            "max_supervisions",
            "expertise",
        ]
    )
    ws.append(
        [
            "gv.multi.role",
            "multi.role@example.org",
            "Lê Văn Đa Vai Trò",
            "ADVISOR;REVIEWER;PANEL",
            "CNTT_XL",
            "",
            "GV_MULTI_01",
            "PGS.TS.",
            "0909123456",
            "8",
            "An toàn thông tin",
        ]
    )
    ws.append(
        [
            "dt.excel.user",
            "dt.excel@example.org",
            "Phạm Thị Đào Tạo",
            "TRAINING",
            "",
            "",
            "",
            "ThS.",
            "0908111222",
            "",
            "",
        ]
    )
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    preview = client.post(
        "/api/v1/admin/users/import-file",
        files={"file": ("users.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"reason": "Import thử nghiệm nhiều vai trò", "mode": "PREVIEW"},
    )
    assert preview.status_code == 200, preview.text
    pdata = preview.json()["data"]
    assert pdata["valid_count"] == 2 and pdata["invalid_count"] == 0

    commit = client.post(
        "/api/v1/admin/users/import-file",
        files={"file": ("users.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"reason": "Import chính thức nhiều vai trò", "mode": "COMMIT"},
    )
    assert commit.status_code == 200, commit.text
    assert commit.json()["data"]["imported_count"] == 2

    roles = db.scalars(
        text("""
        SELECT r.code FROM user_roles ur
        JOIN users u ON u.id=ur.user_id
        JOIN roles r ON r.id=ur.role_id
        WHERE u.username='gv.multi.role'
        ORDER BY r.code
    """)
    ).all()
    assert roles == ["ADVISOR", "PANEL", "REVIEWER"]
    assert (
        db.scalar(
            text("SELECT full_name FROM staff_profiles WHERE staff_code='GV_MULTI_01'")
        )
        == "Lê Văn Đa Vai Trò"
    )
