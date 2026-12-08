import io

import pytest
from openpyxl import Workbook
from sqlalchemy import text

from tests.test_academic import school  # noqa: F401
from tests.test_auth import PASSWORD, email_token, login

BASE = "/api/v1/academic/student-accounts"


@pytest.fixture
def accounts_school(request):
    return request.getfixturevalue("school")


def payload(scope, rows=None):
    return {
        "class_id": scope["class"]["id"],
        "source_verified": True,
        "reason": "Đã đối chiếu danh sách sinh viên chính thức",
        "rows": rows
        if rows is not None
        else [
            {
                "student_code": "IMPORT001",
                "full_name": "Người học nhập chính thức",
                "email": "official_import@example.org",
                "username": "official_import",
            }
        ],
    }


def preview_commit(client, body):
    preview = client.post(BASE + "/import", json=body)
    assert preview.status_code == 200, preview.text
    assert preview.json()["data"]["error_count"] == 0
    response = client.post(
        BASE + "/import",
        json={**body, "mode": "COMMIT", "preview_token": preview.json()["data"]["preview_token"]},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_accounts_preview_commit_then_explicit_smtp_activation(client, db, accounts_school, smtp):
    body = payload(accounts_school)
    before_users = db.scalar(text("SELECT count(*) FROM users"))
    before_mail = len(smtp)
    preview = client.post(BASE + "/import", json=body).json()["data"]
    assert preview["rows"][0]["action"] == "CREATE"
    assert db.scalar(text("SELECT count(*) FROM users")) == before_users
    assert len(smtp) == before_mail
    result = preview_commit(client, body)
    uid = result["created_user_ids"][0]
    assert result["imported_count"] == 1 and result["invitations_sent"] == 0
    row = db.execute(
        text("SELECT status,password_hash,email_verified_at FROM users WHERE id=:uid"), {"uid": uid}
    ).one()
    assert row == ("INVITED", None, None)
    assert len(smtp) == before_mail
    assert db.scalar(text("SELECT count(*) FROM student_eligibility_checks")) == 0
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 0
    assert (
        db.scalar(text("SELECT count(*) FROM auth_action_tokens WHERE user_id=:id"), {"id": uid})
        == 0
    )
    assert client.post(BASE + f"/{uid}/send-invite").status_code == 200
    assert len(smtp) == before_mail + 1
    token = email_token(smtp)
    assert (
        client.post(
            "/api/v1/auth/accept-invitation", json={"token": token, "new_password": PASSWORD}
        ).status_code
        == 200
    )
    login(client, {"username": "official_import"})
    me = client.get("/api/v1/me").json()["data"]
    assert me["student_profile"]["full_name"] == body["rows"][0]["full_name"]
    assert {r["role_code"] for r in me["roles"]} == {"STUDENT"}
    assert me["roles"][0]["faculty_id"] == accounts_school["faculties"][0]["id"]


def test_exact_reimport_preserves_identity_status_and_does_not_send_mail(
    client, db, accounts_school, smtp
):
    body = payload(accounts_school)
    first = preview_commit(client, body)
    uid = first["created_user_ids"][0]
    db.execute(text("UPDATE users SET status='DISABLED' WHERE id=:id"), {"id": uid})
    db.commit()
    count = len(smtp)
    second = preview_commit(client, body)
    assert second["imported_count"] == 0 and second["skipped_count"] == 1
    assert db.scalar(text("SELECT count(*) FROM users WHERE username='official_import'")) == 1
    assert db.scalar(text("SELECT status FROM users WHERE id=:id"), {"id": uid}) == "DISABLED"
    assert len(smtp) == count
    assert client.post(BASE + f"/{uid}/send-invite").status_code == 409


def test_per_line_errors_duplicates_and_source_confirmation(client, db, accounts_school):
    body = payload(accounts_school)
    body["rows"] += [
        {**body["rows"][0], "student_code": "IMPORT002", "email": "OFFICIAL_IMPORT@example.org"},
        {"student_code": "", "full_name": "", "username": "bad@name", "email": "invalid"},
    ]
    response = client.post(BASE + "/import", json=body)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["error_count"] == 2 and data["preview_token"] is None
    assert len(data["rows"][2]["errors"]) >= 4
    assert client.post(BASE + "/import", json={**body, "mode": "COMMIT"}).status_code == 409
    assert client.post(BASE + "/import", json={**body, "source_verified": False}).status_code == 422
    assert db.scalar(text("SELECT count(*) FROM users WHERE username='official_import'")) == 0


def test_actor_scope_tamper_and_other_faculty_identity_are_not_exposed(
    client, db, accounts_school, create_user
):
    body = payload(accounts_school)
    token = client.post(BASE + "/import", json=body).json()["data"]["preview_token"]
    other = create_user("TRAINING", faculty=accounts_school["faculties"][1]["id"])
    login(client, other)
    assert client.post(BASE + "/import", json=body).status_code == 404
    assert (
        client.post(
            BASE + "/import", json={**body, "mode": "COMMIT", "preview_token": token}
        ).status_code
        == 409
    )
    assert (
        client.post(BASE + f"/{accounts_school['student']['user_id']}/send-invite").status_code
        == 404
    )
    login(client, accounts_school["trainer"])
    changed = {
        **body,
        "rows": [{**body["rows"][0], "email": "changed@example.org"}],
        "mode": "COMMIT",
        "preview_token": token,
    }
    assert client.post(BASE + "/import", json=changed).status_code == 409
    # Reusing a staff/other identity must never attach a student profile or grant STUDENT.
    conflict = {
        **body,
        "rows": [{**body["rows"][0], "username": other["username"], "email": other["email"]}],
    }
    result = client.post(BASE + "/import", json=conflict).json()["data"]
    assert result["error_count"] == 1 and result["rows"][0]["user_id"] is None
    assert str(other["id"]) not in str(result)


def test_stale_preview_rejected_after_another_import(client, db, accounts_school):
    body = payload(accounts_school)
    token = client.post(BASE + "/import", json=body).json()["data"]["preview_token"]
    preview_commit(client, body)
    response = client.post(
        BASE + "/import", json={**body, "mode": "COMMIT", "preview_token": token}
    )
    assert response.status_code == 409 and response.json()["error"]["code"] == "PREVIEW_STALE"
    assert db.scalar(text("SELECT count(*) FROM users WHERE username='official_import'")) == 1


def test_database_failure_on_last_row_rolls_back_entire_batch(client, db, accounts_school):
    db.execute(
        text(
            "ALTER TABLE student_profiles ADD CONSTRAINT test_import_reject_last CHECK(student_code <> 'REJECT_LAST')"
        )
    )
    db.commit()
    body = payload(accounts_school)
    body["rows"].append(
        {
            "student_code": "REJECT_LAST",
            "full_name": "Hồ sơ bị constraint chặn",
            "email": "reject_last@example.org",
            "username": "reject_last",
        }
    )
    token = client.post(BASE + "/import", json=body).json()["data"]["preview_token"]
    before = db.scalar(text("SELECT count(*) FROM approval_events"))
    response = client.post(
        BASE + "/import", json={**body, "mode": "COMMIT", "preview_token": token}
    )
    assert response.status_code == 409, response.text
    assert (
        db.scalar(
            text("SELECT count(*) FROM users WHERE username IN ('official_import','reject_last')")
        )
        == 0
    )
    assert db.scalar(text("SELECT count(*) FROM approval_events")) == before


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_actual_file_bytes_import_contract(client, db, accounts_school, extension):
    data = {
        "class_id": accounts_school["class"]["id"],
        "source_verified": "true",
        "reason": "Danh sách chính thức đã được đối chiếu",
        "mode": "PREVIEW",
    }
    header = ["student_code", "full_name", "email", "username"]
    row = ["00123", "Tên, Học viên", "import_file@example.org", "import_file"]
    if extension == "csv":
        content = (
            "\ufeff"
            + ",".join(header)
            + '\r\n00123,"Tên, Học viên",import_file@example.org,import_file\r\n'
        ).encode()
    else:
        book = Workbook()
        book.active.append(header)
        book.active.append(row)
        output = io.BytesIO()
        book.save(output)
        book.close()
        content = output.getvalue()
    files = {"file": ("official." + extension, content)}
    preview = client.post(BASE + "/import-file", data=data, files=files)
    assert preview.status_code == 200, preview.text
    assert preview.json()["data"]["rows"][0]["student_code"] == "00123"
    data.update(mode="COMMIT", preview_token=preview.json()["data"]["preview_token"])
    response = client.post(BASE + "/import-file", data=data, files=files)
    assert response.status_code == 200, response.text
    assert (
        db.scalar(text("SELECT full_name FROM student_profiles WHERE student_code='00123'"))
        == row[1]
    )


def test_invitation_failure_leaves_imported_account_invited_without_fake_success(
    client, db, accounts_school, monkeypatch
):
    from app.core.exceptions import DomainError
    from app.modules.admin import service

    uid = preview_commit(client, payload(accounts_school))["created_user_ids"][0]

    def fail(*args):
        raise DomainError(503, "SMTP_UNAVAILABLE", "Không gửi được email")

    monkeypatch.setattr(service, "send_action_email", fail)
    assert client.post(BASE + f"/{uid}/send-invite").status_code == 503
    assert db.scalar(text("SELECT status FROM users WHERE id=:id"), {"id": uid}) == "INVITED"
    assert (
        db.scalar(text("SELECT count(*) FROM auth_action_tokens WHERE user_id=:id"), {"id": uid})
        == 0
    )


def test_student_cannot_import_and_invalid_file_is_not_a_server_error(client, accounts_school):
    body = payload(accounts_school)
    data = {"class_id": body["class_id"], "source_verified": "false", "reason": body["reason"]}
    assert (
        client.post(
            BASE + "/import-file",
            data=data,
            files={"file": ("wrong.csv", b"student_code,full_name,email,username")},
        ).status_code
        == 422
    )
    data["source_verified"] = "true"
    assert (
        client.post(
            BASE + "/import-file",
            data=data,
            files={"file": ("wrong.csv", b"wrong,header,format,columns\na,b,c,d")},
        ).status_code
        == 422
    )
    login(client, {"username": "official_test_student"})
    assert client.post(BASE + "/import", json=body).status_code == 403


def test_accounts_import_with_gpa_template_and_me_readonly_display(
    client, db, accounts_school, smtp
):
    tpl = client.get(BASE + "/template")
    assert tpl.status_code == 200
    assert (
        tpl.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    body = payload(
        accounts_school,
        rows=[
            {
                "student_code": "GPA_ACC_01",
                "full_name": "Học viên Có GPA",
                "email": "gpa_acc01@example.org",
                "username": "gpa_acc01",
                "gpa": "3.55",
            },
            {
                "student_code": "GPA_ACC_02",
                "full_name": "Học viên Lỗi GPA",
                "email": "gpa_acc02@example.org",
                "username": "gpa_acc02",
                "gpa": "4.20",
            },
        ],
    )
    bad_prev = client.post(BASE + "/import", json=body).json()["data"]
    assert bad_prev["error_count"] == 1
    assert bad_prev["rows"][0]["gpa"] == 3.55
    assert bad_prev["rows"][1]["errors"]

    good_body = payload(
        accounts_school,
        rows=[
            {
                "student_code": "GPA_ACC_01",
                "full_name": "Học viên Có GPA",
                "email": "gpa_acc01@example.org",
                "username": "gpa_acc01",
                "gpa": "3.55",
            }
        ],
    )
    res = preview_commit(client, good_body)
    uid = res["created_user_ids"][0]
    assert float(db.scalar(text("SELECT gpa FROM student_profiles WHERE user_id=:id"), {"id": uid})) == 3.55

    # Re-import updates GPA cleanly when new GPA is provided
    updated_body = payload(
        accounts_school,
        rows=[
            {
                "student_code": "GPA_ACC_01",
                "full_name": "Học viên Có GPA",
                "email": "gpa_acc01@example.org",
                "username": "gpa_acc01",
                "gpa": "3.80",
            }
        ],
    )
    re_res = preview_commit(client, updated_body)
    assert re_res["imported_count"] == 0 and re_res["skipped_count"] == 1
    assert float(db.scalar(text("SELECT gpa FROM student_profiles WHERE user_id=:id"), {"id": uid})) == 3.80

    # Student activates account and sees GPA in /api/v1/me
    assert client.post(BASE + f"/{uid}/send-invite").status_code == 200
    token = email_token(smtp)
    assert (
        client.post(
            "/api/v1/auth/accept-invitation", json={"token": token, "new_password": PASSWORD}
        ).status_code
        == 200
    )
    login(client, {"username": "gpa_acc01"})
    me = client.get("/api/v1/me").json()["data"]
    assert me["student_profile"]["gpa"] == 3.8
    assert "gpa" not in me["field_editable"]
