import pytest
from sqlalchemy import text

from app.core.exceptions import DomainError
from tests.test_auth import login

BASE = "/api/v1/partnerships"


def body(**extra):
    data = {
        "enterprise_name": "Công ty TNHH Đối tác Kiểm thử",
        "tax_code": "0312345678",
        "address": "1 Đường Thử Nghiệm, Hà Nội",
        "contact_email": "lienhe@doitac.example.org",
        "reference_no": "HTHT-2026-001",
        "valid_from": "2026-01-01",
        "valid_to": "2099-12-31",
        "reason": "Đối chiếu biên bản ký kết hợp tác",
    }
    data.update(extra)
    return data


def create(client, **extra):
    response = client.post(BASE, json=body(**extra))
    assert response.status_code == 201, response.text
    return response.json()["data"]


@pytest.fixture
def trainer(client, create_user):
    user = create_user("TRAINING")
    login(client, user)
    return user


def test_only_training_can_manage_partnerships(client, create_user):
    for role in ("ADMIN", "STUDENT", "ADVISOR"):
        login(client, create_user(role))
        assert client.post(BASE, json=body()).status_code == 403
        assert client.get(BASE).status_code == 403


def test_create_list_filter_and_validation(client, db, trainer):
    row = create(client)
    assert row["status"] == "PENDING" and row["verified_by"] is None and row["revision"]
    assert db.scalar(text("SELECT count(*) FROM enterprises WHERE tax_code='0312345678'")) == 1
    listing = client.get(BASE, params={"search": "0312345678", "status": "PENDING"}).json()
    assert listing["meta"]["total"] == 1 and listing["data"][0]["id"] == row["id"]
    assert client.get(BASE, params={"search": "%"}).json()["meta"]["total"] == 0
    assert client.get(BASE, params={"status": "ACTIVE"}).json()["meta"]["total"] == 0
    assert client.get(BASE, params={"status": "BAD"}).status_code == 422
    assert client.post(BASE, json=body(valid_to="2025-12-31")).status_code == 422
    assert client.post(BASE, json=body(reference_no="X2", extra_field=1)).status_code == 422
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM audit_logs WHERE entity_id=:id AND action='PARTNERSHIP_CREATED'"
            ),
            {"id": row["id"]},
        )
        == 1
    )


def test_duplicate_reference_identity_conflict_and_reuse_enterprise(client, db, trainer):
    first = create(client)
    assert client.post(BASE, json=body()).status_code == 409
    other = create(client, reference_no="HTHT-2026-002")
    assert other["enterprise_id"] == first["enterprise_id"]
    assert (
        client.post(
            BASE, json=body(reference_no="HTHT-2026-003", enterprise_name="Tên khác hẳn")
        ).status_code
        == 409
    )
    assert db.scalar(text("SELECT count(*) FROM enterprises WHERE tax_code='0312345678'")) == 1
    missing = client.post(BASE, json=body(reference_no="HTHT-4", document_file_id=first["id"]))
    assert missing.status_code == 409


def test_approve_requires_faculty_revision_and_notifies_training(client, db, create_user, trainer):
    faculty = create_user("FACULTY")
    row = create(client)
    # Khoa nhận thông báo có đối tác mới chờ duyệt
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='PARTNERSHIP_PENDING_APPROVAL'"
            ),
            {"uid": faculty["id"]},
        )
        == 1
    )
    payload = {"expected_revision": row["revision"], "reason": "Đã đối chiếu hồ sơ pháp lý"}
    # Đào tạo không tự duyệt được
    own = client.patch(f"{BASE}/{row['id']}/approve", json=payload)
    assert own.status_code == 403

    login(client, faculty)
    # Khoa không tự tạo mới được
    assert client.post(BASE, json=body(reference_no="HTHT-FAC-FORBIDDEN")).status_code == 403

    stale = client.patch(
        f"{BASE}/{row['id']}/approve", json={**payload, "expected_revision": "0" * 64}
    )
    assert stale.status_code == 409
    ok = client.patch(f"{BASE}/{row['id']}/approve", json=payload)
    assert ok.status_code == 200, ok.text
    data = ok.json()["data"]
    assert data["status"] == "ACTIVE" and data["verified_by"] and data["verified_at"]
    # Đào tạo nhận thông báo đối tác đã được Khoa duyệt ACTIVE
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='PARTNERSHIP_APPROVED'"
            ),
            {"uid": trainer["id"]},
        )
        == 1
    )
    again = client.patch(
        f"{BASE}/{row['id']}/approve", json={**payload, "expected_revision": data["revision"]}
    )
    assert again.status_code == 409
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM audit_logs WHERE entity_id=:id AND action='PARTNERSHIP_APPROVED'"
            ),
            {"id": row["id"]},
        )
        == 1
    )


def test_approve_expired_rejected(client, db, create_user, trainer):
    row = create(client, valid_from="2020-01-01", valid_to="2020-12-31")
    login(client, create_user("FACULTY"))
    response = client.patch(
        f"{BASE}/{row['id']}/approve",
        json={"expected_revision": row["revision"], "reason": "Thử duyệt hết hạn"},
    )
    assert response.status_code == 409
    assert (
        db.scalar(
            text("SELECT status FROM enterprise_partnerships WHERE id=:id"), {"id": row["id"]}
        )
        == "PENDING"
    )


def active_partnership(client, create_user, trainer=None):
    row = create(client)
    login(client, create_user("FACULTY"))
    response = client.patch(
        f"{BASE}/{row['id']}/approve",
        json={"expected_revision": row["revision"], "reason": "Đã đối chiếu hồ sơ pháp lý"},
    )
    assert response.status_code == 200, response.text
    if trainer is not None:
        login(client, trainer)
    else:
        login(client, create_user("TRAINING"))
    return response.json()["data"]


def test_invite_member_sends_real_mail_and_blocks_duplicates(
    client, db, create_user, trainer, smtp
):
    pending = create(
        client, reference_no="HTHT-PENDING", tax_code="0399999999", enterprise_name="DN chờ duyệt"
    )
    target = create_user("STUDENT")
    assert (
        client.post(
            f"{BASE}/{pending['id']}/members", json={"user_id": str(target["id"])}
        ).status_code
        == 409
    )
    assert smtp == []
    partnership = active_partnership(client, create_user)
    url = f"{BASE}/{partnership['id']}/members"
    response = client.post(url, json={"user_id": str(target["id"]), "member_role": "RECRUITER"})
    assert response.status_code == 201, response.text
    assert len(smtp) == 1
    member = db.execute(
        text("SELECT active, member_role FROM enterprise_members WHERE user_id=:u"),
        {"u": target["id"]},
    ).one()
    assert member.active is False and member.member_role == "RECRUITER"
    assert client.post(url, json={"user_id": str(target["id"])}).status_code == 409
    assert len(smtp) == 1
    assert (
        client.post(url, json={"user_id": str(target["id"]), "member_role": "OWNER"}).status_code
        == 422
    )
    disabled = create_user("STUDENT", status="DISABLED")
    assert client.post(url, json={"user_id": str(disabled["id"])}).status_code == 409


def test_invite_member_mail_failure_does_not_create_member(
    client, db, create_user, trainer, monkeypatch
):
    from app.modules.internships import partnership_service

    partnership = active_partnership(client, create_user)
    target = create_user("STUDENT")

    def fail(*args, **kwargs):
        raise DomainError(503, "SMTP_UNAVAILABLE", "SMTP unavailable")

    monkeypatch.setattr(partnership_service, "send_action_email", fail)
    response = client.post(
        f"{BASE}/{partnership['id']}/members", json={"user_id": str(target["id"])}
    )
    assert response.status_code == 503
    assert (
        db.scalar(
            text("SELECT count(*) FROM enterprise_members WHERE user_id=:u"), {"u": target["id"]}
        )
        == 0
    )


def _extract_activate_query(raw_mail: bytes):
    from email import message_from_bytes
    from urllib.parse import parse_qs, urlparse

    msg = message_from_bytes(raw_mail)
    body = msg.get_payload(decode=True).decode("utf-8")
    link = next(line.strip() for line in body.splitlines() if "/account/activate" in line)
    return parse_qs(urlparse(link).query)


def test_training_creates_faculty_approves_notifies_and_training_invites_enterprise(
    client, db, create_user, smtp
):
    training_user = create_user("TRAINING")
    faculty_user = create_user("FACULTY")

    # 1. Phòng Đào tạo nhập thông tin DN gửi lên Khoa duyệt
    login(client, training_user)
    p = create(
        client,
        reference_no="HTHT-TRN-01",
        tax_code="0311112222",
        enterprise_name="Công ty Phần mềm ABC",
        contact_name="Nguyễn Văn Đại Diện",
    )
    # 2. Quản lý Khoa nhận thông báo và duyệt kích hoạt ACTIVE
    login(client, faculty_user)
    approved = client.patch(
        f"{BASE}/{p['id']}/approve",
        json={"expected_revision": p["revision"], "reason": "Khoa duyệt liên kết"},
    )
    assert approved.status_code == 200, approved.text
    # Khoa không tự gửi email tài khoản DN được (thuộc Phòng Đào tạo)
    assert (
        client.post(
            f"/api/v1/enterprise-partnerships/{p['id']}/invite-member",
            json={"email": "hr.abc@example.com", "member_role": "ADMIN"},
        ).status_code
        == 403
    )

    # 3. Phòng Đào tạo nhận thông báo DN đã được duyệt và gửi Email tài khoản cho DN
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='PARTNERSHIP_APPROVED'"
            ),
            {"uid": training_user["id"]},
        )
        == 1
    )
    login(client, training_user)
    invite_res = client.post(
        f"/api/v1/enterprise-partnerships/{p['id']}/invite-member",
        json={
            "email": "hr.abc@example.com",
            "username": "cong_ty_abc",
            "full_name": "HR Công ty ABC",
            "member_role": "RECRUITER",
        },
    )
    assert invite_res.status_code == 201, invite_res.text
    inv_data = invite_res.json()["data"]
    assert inv_data["username"] == "cong_ty_abc"
    assert inv_data["email"] == "hr.abc@example.com"
    assert len(smtp) == 1
    from email import message_from_bytes

    mail_body = message_from_bytes(smtp[-1]).get_payload(decode=True).decode("utf-8")
    assert "Người đại diện: Nguyễn Văn Đại Diện" in mail_body
    assert "Tên tài khoản: cong_ty_abc" in mail_body
    assert "Email đăng nhập: hr.abc@example.com" in mail_body
    assert "/account/activate" in mail_body
    token = _extract_activate_query(smtp[-1])["token"][0]

    client.cookies.clear()
    accept_res = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": token, "new_password": "Enterprise#Password123"},
    )
    assert accept_res.status_code == 200, accept_res.text

    member_active = db.scalar(
        text(
            """SELECT em.active FROM enterprise_members em
               JOIN users u ON u.id = em.user_id
               WHERE lower(u.email)='hr.abc@example.com'"""
        )
    )
    assert member_active is True

    login(client, {"username": "cong_ty_abc"}, password="Enterprise#Password123")

    own_partnerships = client.get(BASE)
    assert own_partnerships.status_code == 200, own_partnerships.text
    assert own_partnerships.json()["meta"]["total"] == 1
    assert own_partnerships.json()["data"][0]["id"] == p["id"]

    me_res = client.get("/api/v1/me")
    assert me_res.status_code == 200, me_res.text
    assert me_res.json()["data"]["user"]["username"] == "cong_ty_abc"
    assert me_res.json()["data"]["user"]["full_name"] == "Nguyễn Văn Đại Diện"

    admin_user = create_user("ADMIN")
    login(client, admin_user)
    admin_users = client.get("/api/v1/admin/users", params={"search": "cong_ty_abc"})
    assert admin_users.status_code == 200, admin_users.text
    assert admin_users.json()["data"][0]["full_name"] == "Nguyễn Văn Đại Diện"


def test_activate_existing_active_user_into_enterprise(client, db, create_user, trainer, smtp):
    partnership = active_partnership(client, create_user)
    existing_user = create_user("ENTERPRISE")

    invite_res = client.post(
        f"/api/v1/enterprise-partnerships/{partnership['id']}/invite-member",
        json={"email": existing_user["email"], "member_role": "ADMIN"},
    )
    assert invite_res.status_code == 201, invite_res.text
    assert len(smtp) == 1
    query = _extract_activate_query(smtp[-1])
    assert query.get("mode") == ["enterprise-activate"]
    token = query["token"][0]

    client.cookies.clear()
    act_res = client.post(
        "/api/v1/enterprise-partnerships/activate-member",
        json={"token": token},
    )
    assert act_res.status_code == 200, act_res.text
    assert (
        db.scalar(
            text("SELECT active FROM enterprise_members WHERE user_id=:uid"),
            {"uid": existing_user["id"]},
        )
        is True
    )


def test_one_enterprise_allows_only_one_account(client, create_user, trainer, smtp):
    partnership = active_partnership(client, create_user)
    first = client.post(
        f"/api/v1/enterprise-partnerships/{partnership['id']}/invite-member",
        json={"email": "only1@company.vn", "member_role": "ADMIN"},
    )
    assert first.status_code == 201, first.text

    second = client.post(
        f"/api/v1/enterprise-partnerships/{partnership['id']}/invite-member",
        json={"email": "second@company.vn", "member_role": "RECRUITER"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "ENTERPRISE_ACCOUNT_EXISTS"


def test_admin_locking_enterprise_user_suspends_enterprise_and_closes_postings(
    client, db, create_user, smtp
):
    from datetime import date, timedelta

    training_user = create_user("TRAINING")
    faculty_user = create_user("FACULTY")
    admin = create_user("ADMIN")
    student = create_user("STUDENT")

    login(client, training_user)
    p = create(
        client,
        reference_no="HTHT-LOCK-01",
        tax_code="0388889999",
        enterprise_name="Công ty Khóa Tự Động",
    )
    login(client, faculty_user)
    approved = client.patch(
        f"{BASE}/{p['id']}/approve",
        json={"expected_revision": p["revision"], "reason": "Khoa duyệt liên kết"},
    )
    assert approved.status_code == 200, approved.text

    login(client, training_user)
    inv = client.post(
        f"/api/v1/enterprise-partnerships/{p['id']}/invite-member",
        json={"email": "hr.lock@company.vn", "member_role": "ADMIN"},
    )
    assert inv.status_code == 201, inv.text
    token = _extract_activate_query(smtp[-1])["token"][0]

    client.cookies.clear()
    acc = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": token, "new_password": "Enterprise#LockPass123"},
    )
    assert acc.status_code == 200, acc.text

    ent_uid = db.scalar(
        text("SELECT id FROM users WHERE lower(email)='hr.lock@company.vn'")
    )

    # DN tạo và đăng tin PUBLISHED
    due_at = (date.today() + timedelta(days=10)).isoformat() + "T17:00:00+07:00"
    login(client, {"username": "hr.lock@company.vn"}, password="Enterprise#LockPass123")
    created_post = client.post(
        "/api/v1/internship-postings",
        json={
            "title": "Thực tập Backend FastAPI",
            "position_name": "Backend Intern",
            "quota": 2,
            "due_at": due_at,
        },
    )
    assert created_post.status_code == 201, created_post.text
    posting_id = created_post.json()["data"]["id"]
    assert client.post(f"/api/v1/internship-postings/{posting_id}/submit").status_code == 200

    login(client, faculty_user)
    mod_res = client.patch(
        f"/api/v1/internship-postings/{posting_id}/moderate",
        json={"decision": "APPROVE", "reason": "Duyệt đăng tuyển"},
    )
    assert mod_res.status_code == 200, mod_res.text

    # Sinh viên nhìn thấy tin đang mở
    login(client, student)
    visible = client.get("/api/v1/internship-postings", params={"status": "PUBLISHED"}).json()
    assert any(row["id"] == posting_id for row in visible["data"])

    # Admin khóa tài khoản DN -> khóa luôn DN, partnership và đóng/ẩn bài đăng
    login(client, admin)
    lock_res = client.patch(
        f"/api/v1/admin/users/{ent_uid}/status",
        json={"status": "DISABLED", "reason": "Doanh nghiệp ngừng hợp tác thực tập"},
    )
    assert lock_res.status_code == 200, lock_res.text

    ent_status = db.scalar(
        text("SELECT status FROM enterprises WHERE id=:eid"),
        {"eid": p["enterprise_id"]},
    )
    part_status = db.scalar(
        text("SELECT status FROM enterprise_partnerships WHERE id=:pid"),
        {"pid": p["id"]},
    )
    post_status = db.scalar(
        text("SELECT status FROM internship_postings WHERE id=:pid"),
        {"pid": posting_id},
    )
    assert ent_status == "SUSPENDED"
    assert part_status == "SUSPENDED"
    assert post_status == "CLOSED"

    # Sinh viên không còn thấy tin đã ẩn
    login(client, student)
    visible_after = client.get("/api/v1/internship-postings", params={"status": "PUBLISHED"}).json()
    assert not any(row["id"] == posting_id for row in visible_after["data"])

    # Admin mở khóa lại tài khoản -> khôi phục DN và partnership (tin vẫn CLOSED)
    login(client, admin)
    unlock_res = client.patch(
        f"/api/v1/admin/users/{ent_uid}/status",
        json={"status": "ACTIVE", "reason": "Gia hạn hợp tác lại"},
    )
    assert unlock_res.status_code == 200, unlock_res.text
    assert (
        db.scalar(text("SELECT status FROM enterprises WHERE id=:eid"), {"eid": p["enterprise_id"]})
        == "ACTIVE"
    )
    assert (
        db.scalar(
            text("SELECT status FROM enterprise_partnerships WHERE id=:pid"), {"pid": p["id"]}
        )
        == "ACTIVE"
    )
    assert (
        db.scalar(text("SELECT status FROM internship_postings WHERE id=:pid"), {"pid": posting_id})
        == "CLOSED"
    )
