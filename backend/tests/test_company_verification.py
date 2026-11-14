import pytest
from sqlalchemy import text

from tests.test_auth import login
from tests.test_internship_submissions import (  # noqa: F401
    context_fixture,
    faculty_submission,
    file_services_fixture,
    review,
    school_fixture,
    send,
)
from tests.test_internship_submissions import placement_context as placement_context_fixture  # noqa: F401

BASE = "/api/v1/internship-placements"


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def verified_context(request, client):
    c = request.getfixturevalue("placement_context_fixture")
    assert send(client, c).status_code == 201
    row = faculty_submission(client, c)
    response = review(client, row, "VERIFIED")
    assert response.status_code == 200, response.text
    return {**c, "submission": response.json()["data"]}


def verify(client, context, **changes):
    row = context["submission"]
    return client.patch(
        "/api/v1/company-evaluations/" + row["company_evaluation"]["id"] + "/verify",
        json={
            "decision": "VERIFIED",
            "score": "7.25",
            "evaluator_name": "Người đánh giá đã đối chiếu",
            "reason": "Liên hệ doanh nghiệp và đối chiếu điểm, chữ ký trên phiếu",
            "expected_revision": row["company_evaluation"]["revision"],
            "expected_submission_revision": row["revision"],
            **changes,
        },
    )


def test_company_official_verification_distinct_from_self_declaration_and_tt(
    client, db, verified_context
):
    c = verified_context
    result = verify(client, c)
    assert result.status_code == 200, result.text
    evaluation = result.json()["data"]
    assert evaluation["status"] == "VERIFIED" and float(evaluation["score"]) == 7.25
    assert evaluation["self_declared_score"] == "0.00" and evaluation["verified_by"] == str(
        c["faculty"]["id"]
    )
    assert evaluation["evaluator_name"] == "Người đánh giá đã đối chiếu"
    assert db.scalar(text("SELECT count(*) FROM internship_grades")) == 0
    assert db.scalar(text("SELECT count(*) FROM final_grades")) == 0
    assert (
        db.scalar(
            text("SELECT count(*) FROM approval_events WHERE entity_type='company_evaluations'")
        )
        == 1
    )
    assert (
        db.scalar(text("SELECT count(*) FROM notifications WHERE type='COMPANY_FORM_REVIEWED'"))
        == 1
    )
    assert verify(client, c).status_code == 409
    latest = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]["submission"]
    assert verify(client, {**c, "submission": latest}).json()["error"]["code"] == "EVALUATION_STATE"
    login(client, {"username": "official_test_student"})
    own = client.get(BASE).json()["data"][0]
    assert own["company_evaluation"]["score"] is None and own["internship_grade"] is None
    assert own["company_evaluation"]["self_declared_score"] == "0.00"


def test_zero_official_score_is_valid_and_never_coerced_to_missing(client, db, verified_context):
    response = verify(client, verified_context, score="0.00")
    assert response.status_code == 200, response.text
    assert float(response.json()["data"]["score"]) == 0
    assert db.scalar(text("SELECT score FROM company_evaluations")) == 0


@pytest.mark.parametrize(
    "change",
    [
        {"score": None},
        {"score": 11},
        {"score": -1},
        {"score": "NaN"},
        {"score": "1.234"},
        {"evaluator_name": "   "},
        {"reason": "  "},
        {"decision": "CHANGES_REQUESTED"},
    ],
)
def test_bad_decisions_do_not_change_pending_form(client, db, verified_context, change):
    response = verify(client, verified_context, **change)
    assert response.status_code == 422, response.text
    assert db.scalar(text("SELECT status FROM company_evaluations")) == "PENDING"
    assert db.scalar(text("SELECT score FROM company_evaluations")) is None


def test_scope_stale_and_signed_file_checked_again(client, db, verified_context, create_user):
    c = verified_context
    for role in ["ADMIN", "TRAINING", "STUDENT", "ENTERPRISE", "FACULTY"]:
        login(client, create_user(role, faculty=c["faculties"][1]["id"]))
        assert verify(client, c).status_code in {403, 404}
    login(client, c["faculty"])
    db.execute(
        text("UPDATE files SET status='FAILED',scanned_at=NULL WHERE id=:id"),
        {"id": c["evaluation"]["id"]},
    )
    db.commit()
    assert verify(client, c).json()["error"]["code"] == "STALE_EVALUATION"
    latest = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]["submission"]
    assert verify(client, {**c, "submission": latest}).json()["error"]["code"] == "FILE_NOT_READY"


def test_form_changes_reopen_submission_then_new_version_keeps_old_decision(
    client, db, verified_context
):
    c = verified_context
    response = verify(client, c, decision="CHANGES_REQUESTED", score=None, evaluator_name=None)
    assert response.status_code == 200, response.text
    assert response.json()["data"]["status"] == "CHANGES_REQUESTED"
    assert response.json()["data"]["verified_at"] is None and response.json()["data"]["verified_by"] is None
    assert db.scalar(text("SELECT status FROM internship_submissions")) == "CHANGES_REQUESTED"
    login(client, {"username": "official_test_student"})
    latest = client.get(BASE).json()["data"][0]
    resubmitted = send(client, c, expected_revision=latest["revision"])
    assert resubmitted.status_code == 201, resubmitted.text
    assert resubmitted.json()["data"]["version"] == 2
    assert resubmitted.json()["data"]["company_evaluation"]["status"] == "PENDING"
    assert db.scalar(text("SELECT count(*) FROM company_evaluations")) == 2
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM company_evaluations WHERE status='CHANGES_REQUESTED' AND score IS NULL"
            )
        )
        == 1
    )
    login(client, c["faculty"])
    assert verify(client, c).status_code == 409


def test_used_grade_sources_are_protected_for_both_form_and_report(client, db, verified_context):
    c = verified_context
    eid = c["submission"]["company_evaluation"]["id"]
    # Valid legacy calculated grade fixture, no publication/grading API claimed.
    db.execute(
        text("""INSERT INTO final_grades(enrollment_id,policy_version,policy_snapshot,tt_score,advisor_score,council_score,datn_score,final_score,final_display_score,grade_status)
        VALUES(:id,1,'{}',5,5,5,5,5,5,'CALCULATED')"""),
        {"id": c["enrollment"]["id"]},
    )
    db.commit()
    assert verify(client, c).json()["error"]["code"] == "GRADING_PROTECTED"
    assert (
        review(client, c["submission"], "CHANGES_REQUESTED").json()["error"]["code"]
        == "GRADING_PROTECTED"
    )
    assert (
        db.scalar(text("SELECT status FROM company_evaluations WHERE id=:id"), {"id": eid})
        == "PENDING"
    )
