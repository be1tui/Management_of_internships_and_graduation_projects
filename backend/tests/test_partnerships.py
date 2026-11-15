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


def test_approve_requires_second_trainer_revision_and_pending(client, db, create_user, trainer):
    row = create(client)
    payload = {"expected_revision": row["revision"], "reason": "Đã đối chiếu hồ sơ pháp lý"}
    own = client.patch(f"{BASE}/{row['id']}/approve", json=payload)
    assert own.status_code == 403 and own.json()["error"]["code"] == "SELF_APPROVAL"
    login(client, create_user("TRAINING"))
    stale = client.patch(
        f"{BASE}/{row['id']}/approve", json={**payload, "expected_revision": "0" * 64}
    )
    assert stale.status_code == 409
    ok = client.patch(f"{BASE}/{row['id']}/approve", json=payload)
    assert ok.status_code == 200, ok.text
    data = ok.json()["data"]
    assert data["status"] == "ACTIVE" and data["verified_by"] and data["verified_at"]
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
    login(client, create_user("TRAINING"))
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


def active_partnership(client, create_user):
    row = create(client)
    login(client, create_user("TRAINING"))
    response = client.patch(
        f"{BASE}/{row['id']}/approve",
        json={"expected_revision": row["revision"], "reason": "Đã đối chiếu hồ sơ pháp lý"},
    )
    assert response.status_code == 200, response.text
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
