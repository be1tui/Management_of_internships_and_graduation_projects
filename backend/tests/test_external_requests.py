from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from app.core.security import now
from tests.test_academic import approve_student, preview_commit
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import file_services as file_services_fixture  # noqa: F401
from tests.test_files import upload

BASE = "/api/v1/external-company-requests"


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def context(request, client, db, create_user, file_services):
    school = request.getfixturevalue("school_fixture")
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    faculty = create_user("FACULTY", faculty=school["faculties"][0]["id"])
    login(client, {"username": "official_test_student"})
    enrollment = client.get(BASE + "/enrollments").json()["data"][0]
    file = upload(client, name="Giấy tiếp nhận.pdf", category="COMPANY_FORM").json()["data"]
    return {**school, "faculty": faculty, "enrollment": enrollment, "file": file}


def payload(context):
    return {
        "enrollment_id": context["enrollment"]["id"],
        "evidence_file_id": context["file"]["id"],
        "company_name": "Công ty kiểm thử chính thức",
        "tax_code": "TEST-001",
        "website": "https://example.org",
        "address": "Địa chỉ kiểm thử chính thức",
        "contact_name": "Người hướng dẫn",
        "contact_position": "Trưởng nhóm",
        "contact_email": "mentor@example.org",
        "contact_phone": "0900123456",
        "position_name": "Backend Intern",
        "work_mode": "HYBRID",
        "job_description": "Thực hiện công việc chuyên môn có hướng dẫn",
        "start_date": now().date().isoformat(),
        "end_date": (now() + timedelta(days=30)).date().isoformat(),
        "privacy_consent": True,
        "privacy_notice_version": "external-placement-v1",
    }


def submit(client, context, **changes):
    response = client.post(BASE, json={**payload(context), **changes})
    assert response.status_code == 201, response.text
    return response.json()["data"]


def decide(client, row, decision, **changes):
    return client.patch(
        BASE + "/" + row["id"] + "/review",
        json={
            "decision": decision,
            "expected_revision": row["revision"],
            "reason": "Đã đối chiếu giấy tiếp nhận và liên hệ xác minh",
            **changes,
        },
    )


def test_external_verified_approval_creates_exactly_one_placement_and_no_enterprise_account(
    client, db, context
):
    initial_users = db.scalar(text("SELECT count(*) FROM users"))
    row = submit(client, context)
    assert row["status"] == "SUBMITTED" and row["privacy_consent_at"]
    assert row["work_mode"] == "HYBRID" and row["contact_position"] == "Trưởng nhóm"
    assert row["evidence_file_name"] == "Giấy tiếp nhận.pdf"
    assert db.scalar(text("SELECT count(*) FROM internship_placements")) == 0
    login(client, context["faculty"])
    assert decide(client, row, "APPROVE").status_code == 409
    response = decide(client, row, "START_VERIFYING")
    assert response.status_code == 200, response.text
    verifying = response.json()["data"]
    assert verifying["status"] == "VERIFYING"
    assert decide(client, row, "APPROVE").json()["error"]["code"] == "STALE_REQUEST"
    response = decide(client, verifying, "APPROVE")
    assert response.status_code == 200, response.text
    approved = response.json()["data"]
    assert approved["status"] == "APPROVED" and approved["reviewed_by"] == str(
        context["faculty"]["id"]
    )
    placement = db.execute(text("SELECT * FROM internship_placements")).mappings().one()
    assert placement["source"] == "EXTERNAL" and placement["status"] == "ACTIVE"
    assert str(placement["request_id"]) == row["id"] and placement["faculty_approved_at"]
    assert decide(client, approved, "REJECT").status_code == 409
    assert db.scalar(text("SELECT count(*) FROM internship_placements")) == 1
    assert db.scalar(text("SELECT count(*) FROM enterprise_members")) == 0
    assert db.scalar(text("SELECT count(*) FROM enterprise_partnerships")) == 0
    assert db.scalar(text("SELECT count(*) FROM users")) == initial_users
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM approval_events WHERE entity_type='external_company_requests'"
            )
        )
        == 2
    )
    assert (
        db.scalar(text("SELECT count(*) FROM notifications WHERE type='EXTERNAL_REQUEST_CHANGED'"))
        == 2
    )


def test_evidence_acl_only_owner_and_exact_faculty_assignment_rechecked_for_ticket(
    client, db, context, create_user
):
    unlinked = upload(client).json()["data"]
    row = submit(client, context)
    file_path = "/api/v1/files/" + row["evidence_file_id"]
    for role in ["ADMIN", "TRAINING", "ENTERPRISE", "STUDENT", "FACULTY"]:
        other = create_user(role, faculty=context["faculties"][1]["id"])
        login(client, other)
        assert client.get(file_path).status_code == 404
        assert client.get(file_path + "/download").status_code == 404
        assert decide(client, row, "START_VERIFYING").status_code in {403, 404}
    login(client, context["faculty"])
    assert client.get("/api/v1/files/" + unlinked["id"] + "/download").status_code == 404
    assert client.post(file_path + "/scan").status_code == 404
    assert client.get(file_path).status_code == 200
    ticket = client.get(file_path + "/download").json()["data"]["url"]
    assert client.get(ticket).status_code == 200
    db.execute(
        text("UPDATE user_roles SET valid_to=now()-interval '1 second' WHERE user_id=:id"),
        {"id": context["faculty"]["id"]},
    )
    db.commit()
    assert client.get(ticket).status_code == 404
    assert client.get(BASE, params={"scope": "faculty"}).status_code == 403


def test_changes_resubmission_preserves_original_file_decisions_and_consent(client, db, context):
    original = submit(client, context)
    login(client, context["faculty"])
    verifying = decide(client, original, "START_VERIFYING").json()["data"]
    requested = decide(client, verifying, "CHANGES_REQUESTED").json()["data"]
    login(client, {"username": "official_test_student"})
    assert client.post(BASE, json=payload(context)).status_code == 409
    updated_file = upload(client).json()["data"]
    replacement = submit(
        client, context, replaces_request_id=original["id"], evidence_file_id=updated_file["id"]
    )
    assert replacement["id"] != original["id"] and replacement["status"] == "SUBMITTED"
    history = client.get(BASE).json()["data"]
    old = next(r for r in history if r["id"] == original["id"])
    assert old["status"] == "WITHDRAWN" and old["evidence_file_id"] == original["evidence_file_id"]
    assert old["decision_reason"] == requested["decision_reason"]
    assert old["privacy_notice_version"] == "external-placement-v1"
    assert db.scalar(text("SELECT count(*) FROM enterprises")) == 1
    assert replacement["matched_existing_enterprise_id"] == original["enterprise_id"]
    assert db.scalar(text("SELECT count(*) FROM internship_placements")) == 0


@pytest.mark.parametrize(
    "change",
    [
        {"privacy_consent": False},
        {"privacy_consent": 1},
        {"privacy_notice_version": "old"},
        {"contact_email": "invalid"},
        {"company_name": "   "},
        {"evidence_file_name": "fake.pdf"},
        {"student_id": "00000000-0000-0000-0000-000000000000"},
        {"start_date": "2000-01-01"},
    ],
)
def test_invalid_or_spoofed_external_payload_atomic(client, db, context, change):
    response = client.post(BASE, json={**payload(context), **change})
    assert response.status_code == 422, response.text
    assert db.scalar(text("SELECT count(*) FROM external_company_requests")) == 0
    assert db.scalar(text("SELECT count(*) FROM enterprises")) == 0


def test_foreign_or_unready_file_and_inactive_enrollment_rejected(client, db, context, create_user):
    login(client, create_user())
    foreign = upload(client).json()["data"]
    assert client.post(BASE, json=payload(context)).status_code == 404
    login(client, {"username": "official_test_student"})
    assert (
        client.post(BASE, json={**payload(context), "evidence_file_id": foreign["id"]}).status_code
        == 404
    )
    db.execute(
        text("UPDATE files SET status='FAILED',scanned_at=NULL WHERE id=:id"),
        {"id": context["file"]["id"]},
    )
    db.commit()
    assert client.post(BASE, json=payload(context)).status_code == 409
    db.execute(
        text("UPDATE course_enrollments SET status='WITHDRAWN' WHERE id=:id"),
        {"id": context["enrollment"]["id"]},
    )
    db.commit()
    assert client.post(BASE, json=payload(context)).json()["error"]["code"] == "ENROLLMENT_INACTIVE"


def test_review_reason_scope_offering_and_file_revalidation(client, db, context, create_user):
    row = submit(client, context)
    faculty = create_user("FACULTY", faculty=context["faculties"][0]["id"])
    db.execute(
        text("UPDATE user_roles SET offering_id=:oid WHERE user_id=:uid"),
        {"oid": context["offering"]["id"], "uid": faculty["id"]},
    )
    db.commit()
    login(client, faculty)
    assert client.get(BASE, params={"scope": "faculty", "search": "%"}).json()["meta"]["total"] == 0
    assert (
        client.get(BASE, params={"scope": "faculty", "page_size": 1}).json()["meta"]["total"] == 1
    )
    assert decide(client, row, "START_VERIFYING", reason="   ").status_code == 422
    verifying = decide(client, row, "START_VERIFYING").json()["data"]
    db.execute(
        text("UPDATE files SET status='FAILED',scanned_at=NULL WHERE id=:id"),
        {"id": context["file"]["id"]},
    )
    db.commit()
    fresh = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    assert decide(client, verifying, "APPROVE").json()["error"]["code"] == "STALE_REQUEST"
    assert decide(client, fresh, "APPROVE").json()["error"]["code"] == "FILE_NOT_READY"
    assert db.scalar(text("SELECT count(*) FROM internship_placements")) == 0


def test_rejection_allows_new_request_tax_reuse_without_overwriting_enterprise(client, db, context):
    row = submit(client, context)
    login(client, context["faculty"])
    verifying = decide(client, row, "START_VERIFYING").json()["data"]
    rejected = decide(client, verifying, "REJECT").json()["data"]
    assert rejected["status"] == "REJECTED"
    login(client, {"username": "official_test_student"})
    response = client.post(BASE, json={**payload(context), "company_name": "Tên doanh nghiệp khác"})
    assert response.status_code == 409 and response.json()["error"]["code"] == "ENTERPRISE_IDENTITY"
    assert db.scalar(text("SELECT count(*) FROM external_company_requests")) == 1
    new = submit(client, context, website="https://other.example.org")
    assert new["matched_existing_enterprise_id"] == row["enterprise_id"]
    assert new["website"] == row["website"]
    assert db.scalar(text("SELECT count(*) FROM enterprises")) == 1
    assert db.scalar(text("SELECT count(*) FROM internship_placements")) == 0


def test_approved_placement_prevents_another_external_submission(client, db, context):
    row = submit(client, context)
    login(client, context["faculty"])
    verifying = decide(client, row, "START_VERIFYING").json()["data"]
    assert decide(client, verifying, "APPROVE").status_code == 200
    login(client, {"username": "official_test_student"})
    response = client.post(BASE, json=payload(context))
    assert response.status_code == 409 and response.json()["error"]["code"] == "PLACEMENT_EXISTS"
    assert db.scalar(text("SELECT count(*) FROM external_company_requests")) == 1
    assert db.scalar(text("SELECT count(*) FROM internship_placements")) == 1


def test_offering_date_bounds_use_vietnam_calendar_not_utc_date(client, db, context):
    start = (
        now()
        .astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
        .replace(hour=0, minute=0, second=0, microsecond=0)
    )
    end = start + timedelta(days=20, hours=23)
    db.execute(
        text("UPDATE course_offerings SET start_at=:start,end_at=:end WHERE id=:id"),
        {"id": context["offering"]["id"], "start": start, "end": end},
    )
    db.commit()
    invalid = {
        **payload(context),
        "start_date": (start.date() - timedelta(days=1)).isoformat(),
        "end_date": start.date().isoformat(),
    }
    assert client.post(BASE, json=invalid).status_code == 422
    row = submit(
        client, context, start_date=start.date().isoformat(), end_date=end.date().isoformat()
    )
    assert row["status"] == "SUBMITTED"
