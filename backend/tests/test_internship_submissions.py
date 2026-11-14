from datetime import timedelta

import pytest
from sqlalchemy import text

from app.core.security import now
from tests.test_auth import login
from tests.test_external_requests import context as context_fixture  # noqa: F401
from tests.test_external_requests import decide, file_services_fixture, school_fixture, submit  # noqa: F401
from tests.test_files import upload

BASE = "/api/v1/internship-placements"


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def placement_context(request, client, db):
    context = request.getfixturevalue("context_fixture")
    row = submit(client, context)
    login(client, context["faculty"])
    verifying = decide(client, row, "START_VERIFYING").json()["data"]
    assert decide(client, verifying, "APPROVE").status_code == 200
    login(client, {"username": "official_test_student"})
    response = client.get(BASE)
    assert response.status_code == 200, response.text
    placement = response.json()["data"][0]
    report = upload(client, name="Báo cáo.pdf", category="REPORT").json()["data"]
    evaluation = upload(client, name="Phiếu đánh giá.pdf", category="COMPANY_FORM").json()["data"]
    evidence = upload(client, name="Minh chứng.pdf", category="WEEKLY_EVIDENCE").json()["data"]
    return {
        **context,
        "placement": placement,
        "report": report,
        "evaluation": evaluation,
        "evidence": evidence,
    }


def body(context):
    return {
        "expected_revision": context["placement"]["revision"],
        "report_file_id": context["report"]["id"],
        "evaluation_file_id": context["evaluation"]["id"],
        "evaluation_score": "0.00",
        "evidences": [
            {
                "evidence_type": "CERTIFICATE",
                "file_id": context["evidence"]["id"],
                "description": "Giấy xác nhận công việc",
            },
            {"evidence_type": "PRODUCT", "url": "https://example.org/product"},
        ],
    }


def send(client, context, **changes):
    return client.post(
        BASE + "/" + context["placement"]["id"] + "/final-submission",
        json={**body(context), **changes},
    )


def review(client, row, decision="CHANGES_REQUESTED", **changes):
    return client.patch(
        "/api/v1/internship-submissions/" + row["id"] + "/verify",
        json={
            "decision": decision,
            "expected_revision": row["revision"],
            "reason": "Đã kiểm tra nội dung và đối chiếu minh chứng thực tế",
            **changes,
        },
    )


def faculty_submission(client, context):
    login(client, context["faculty"])
    return client.get(BASE, params={"scope": "faculty"}).json()["data"][0]["submission"]


def test_real_final_submission_nullable_official_score_and_persistent_history(
    client, db, placement_context
):
    c = placement_context
    response = send(client, c)
    assert response.status_code == 201, response.text
    row = response.json()["data"]
    assert row["status"] == "SUBMITTED" and row["version"] == 1 and len(row["evidences"]) == 2
    assert row["report_file_name"] == c["report"]["original_name"]
    assert (
        row["company_evaluation"]["score"] is None
        and row["company_evaluation"]["status"] == "PENDING"
    )
    assert row["company_evaluation"]["self_declared_score"] == "0.00"
    assert db.scalar(text("SELECT score FROM company_evaluations")) is None
    assert db.scalar(text("SELECT count(*) FROM internship_grades")) == 0
    assert db.scalar(text("SELECT count(*) FROM final_grades")) == 0
    loaded = client.get(BASE).json()["data"][0]
    assert (
        loaded["submission"]["id"] == row["id"]
        and loaded["company_evaluation"]["signed_file_id"] == c["evaluation"]["id"]
    )
    assert loaded["internship_grade"] is None
    assert send(client, c).status_code == 409
    current = faculty_submission(client, c)
    result = review(client, current)
    assert result.status_code == 200, result.text
    first = result.json()["data"]
    login(client, {"username": "official_test_student"})
    fresh = client.get(BASE).json()["data"][0]
    second = send(client, c, expected_revision=fresh["revision"], evaluation_score=None)
    assert second.status_code == 201, second.text
    history = client.get(BASE + "/" + c["placement"]["id"] + "/submissions").json()["data"]
    assert [r["version"] for r in history] == [2, 1]
    assert (
        history[1]["status"] == "CHANGES_REQUESTED"
        and history[1]["review_note"] == first["review_note"]
    )
    assert history[1]["evaluation_id"] != history[0]["evaluation_id"]
    assert db.scalar(text("SELECT count(*) FROM company_evaluations")) == 2
    assert (
        db.scalar(
            text("SELECT count(*) FROM notifications WHERE type='INTERNSHIP_SUBMISSION_REVIEWED'")
        )
        == 1
    )


@pytest.mark.parametrize(
    "change",
    [
        {"report_file_name": "fake.pdf"},
        {"evaluation_file_name": "fake.pdf"},
        {"evaluation_score": 11},
        {"evaluation_score": "NaN"},
        {"evaluation_score": -1},
        {"evidences": []},
        {"evidences": [{"evidence_type": "PRODUCT", "url": "javascript:alert(1)"}]},
        {"evidences": [{"evidence_type": "PHOTO", "description": "Không có tệp"}]},
    ],
)
def test_invalid_submission_never_creates_partial_business_rows(
    client, db, placement_context, change
):
    assert send(client, placement_context, **change).status_code == 422
    assert db.scalar(text("SELECT count(*) FROM internship_submissions")) == 0
    assert db.scalar(text("SELECT count(*) FROM internship_evidences")) == 0
    assert db.scalar(text("SELECT count(*) FROM company_evaluations")) == 0


def test_scope_exact_related_files_and_ticket_role_expiration(
    client, db, placement_context, create_user
):
    c = placement_context
    response = send(client, c)
    assert response.status_code == 201, response.text
    for role in ["ADMIN", "TRAINING", "ENTERPRISE", "STUDENT", "FACULTY"]:
        login(client, create_user(role, faculty=c["faculties"][1]["id"]))
        assert client.get(BASE, params={"scope": "faculty"}).json().get("data", []) == []
        assert client.get(BASE + "/" + c["placement"]["id"] + "/submissions").status_code in {
            403,
            404,
        }
        assert send(client, c).status_code in {403, 404}
        for kind in ["report", "evaluation", "evidence"]:
            assert client.get("/api/v1/files/" + c[kind]["id"] + "/download").status_code == 404
    login(client, c["faculty"])
    tickets = [
        client.get("/api/v1/files/" + c[kind]["id"] + "/download").json()["data"]["url"]
        for kind in ["report", "evaluation", "evidence"]
    ]
    assert all(client.get(ticket).status_code == 200 for ticket in tickets)
    assert (
        client.get("/api/v1/files/" + c["file"]["id"]).status_code == 200
    )  # external evidence remains readable
    db.execute(
        text("UPDATE user_roles SET valid_to=now()-interval '1 second' WHERE user_id=:id"),
        {"id": c["faculty"]["id"]},
    )
    db.commit()
    assert all(client.get(ticket).status_code == 404 for ticket in tickets)


def test_stale_review_reason_recheck_files_and_verified_is_terminal(client, db, placement_context):
    c = placement_context
    assert send(client, c).status_code == 201
    row = faculty_submission(client, c)
    assert review(client, row, reason="   ").status_code == 422
    db.execute(
        text("UPDATE files SET status='FAILED',scanned_at=NULL WHERE id=:id"),
        {"id": c["evidence"]["id"]},
    )
    db.commit()
    assert review(client, row, "VERIFIED").json()["error"]["code"] == "STALE_SUBMISSION"
    fresh = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]["submission"]
    assert review(client, fresh, "VERIFIED").json()["error"]["code"] == "FILE_NOT_READY"
    # Actual retry scans the restored unchanged bytes in MinIO.
    login(client, {"username": "official_test_student"})
    assert (
        client.post("/api/v1/files/" + c["evidence"]["id"] + "/scan").json()["data"]["status"]
        == "READY"
    )
    row = faculty_submission(client, c)
    result = review(client, row, "VERIFIED")
    assert result.status_code == 200, result.text
    assert review(client, result.json()["data"]).status_code == 409
    assert db.scalar(text("SELECT status FROM company_evaluations")) == "PENDING"
    assert db.scalar(text("SELECT count(*) FROM internship_grades")) == 0


def test_foreign_unready_duplicate_document_and_deadline_are_atomic(
    client, db, placement_context, create_user
):
    c = placement_context
    login(client, create_user())
    other = upload(client).json()["data"]
    login(client, {"username": "official_test_student"})
    assert send(client, c, report_file_id=other["id"]).status_code == 404
    assert send(client, c, evaluation_file_id=c["report"]["id"]).status_code == 422
    db.execute(
        text("UPDATE files SET status='FAILED',scanned_at=NULL WHERE id=:id"),
        {"id": c["report"]["id"]},
    )
    db.commit()
    assert send(client, c).status_code == 409
    db.execute(
        text("UPDATE course_offerings SET internship_submission_deadline=:deadline WHERE id=:id"),
        {"deadline": now() - timedelta(seconds=1), "id": c["offering"]["id"]},
    )
    db.commit()
    current = client.get(BASE).json()["data"][0]
    assert (
        send(client, c, expected_revision=current["revision"]).json()["error"]["code"]
        == "SUBMISSION_DEADLINE"
    )
    assert db.scalar(text("SELECT count(*) FROM internship_submissions")) == 0


def test_official_company_mark_and_approved_tt_never_leak_before_publication(
    client, db, placement_context
):
    c = placement_context
    response = send(client, c)
    assert response.status_code == 201
    evaluation_id = response.json()["data"]["evaluation_id"]
    # Valid SQL fixtures for a later phase; this test does not claim grading APIs exist.
    db.execute(
        text(
            "UPDATE company_evaluations SET score=0,status='VERIFIED',verified_by=:actor,verified_at=now() WHERE id=:id"
        ),
        {"id": evaluation_id, "actor": c["faculty"]["id"]},
    )
    db.execute(
        text("""INSERT INTO internship_grades(placement_id,company_evaluation_id,score,approver_id,status,approved_at)
        VALUES(:pid,:evaluation,0,:actor,'APPROVED',now())"""),
        {"pid": c["placement"]["id"], "evaluation": evaluation_id, "actor": c["faculty"]["id"]},
    )
    db.commit()
    student = client.get(BASE).json()["data"][0]
    assert student["internship_grade"] is None
    assert student["company_evaluation"]["score"] is None
    assert student["company_evaluation"]["self_declared_score"] == "0.00"
    login(client, c["faculty"])
    faculty = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    assert float(faculty["internship_grade"]["score"]) == 0


def test_placement_server_paging_search_and_empty_results(client, db, placement_context):
    c = placement_context
    # Historical fixture placements, never extra ACTIVE locations.
    for _ in range(26):
        db.execute(
            text("""INSERT INTO internship_placements(enrollment_id,enterprise_id,source,request_id,start_date,end_date,status)
            SELECT enrollment_id,enterprise_id,source,request_id,start_date,end_date,'CANCELLED' FROM internship_placements WHERE id=:id"""),
            {"id": c["placement"]["id"]},
        )
    db.commit()
    first = client.get(BASE, params={"page_size": 10}).json()
    last = client.get(BASE, params={"page_size": 10, "page": 3}).json()
    assert first["meta"]["total"] == 27 and len(first["data"]) == 10 and len(last["data"]) == 7
    assert not {r["id"] for r in first["data"]} & {r["id"] for r in last["data"]}
    assert client.get(BASE, params={"search": "%"}).json()["meta"]["total"] == 0
    assert client.get(BASE, params={"search": "TEST_SV"}).json()["meta"]["total"] == 27
