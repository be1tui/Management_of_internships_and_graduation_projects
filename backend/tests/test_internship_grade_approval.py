from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.core.security import now
from app.modules.files import storage
from tests.test_academic import post
from tests.test_auth import login
from tests.test_company_verification import (  # noqa: F401
    context_fixture,
    file_services_fixture,
    placement_context_fixture,
    school_fixture,
    verify,
)
from tests.test_company_verification import verified_context as verified_context_fixture  # noqa: F401

BASE = "/api/v1/internship-placements"


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def grade_context(request, client):
    c = request.getfixturevalue("verified_context_fixture")
    assert verify(client, c).status_code == 200
    login(client, c["trainer"])
    policy = post(client, "policies", {"offering_id": c["offering"]["id"], "activate": True})
    login(client, c["faculty"])
    placement = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    return {**c, "policy": policy, "current": placement}


def approve(client, context, **changes):
    row = context["current"]
    return client.post(
        BASE + "/" + row["id"] + "/grade",
        json={
            "score": "8.25",
            "reason": "Đối chiếu chất lượng báo cáo và phiếu DN, phê duyệt điểm TT",
            "expected_revision": row["revision"],
            "expected_policy_revision": row["grading_policy"]["revision"],
            **changes,
        },
    )


def correct(client, context, **changes):
    row = context["current"]
    return client.post(
        BASE + "/" + row["id"] + "/grade-corrections",
        json={
            "score": "9.00",
            "reason": "Đính chính điểm sau khi đối soát lại căn cứ phê duyệt",
            "expected_revision": row["revision"],
            **changes,
        },
    )


def test_grade_approval_captures_real_sources_policy_and_does_not_publish(
    client, db, grade_context
):
    c = grade_context
    response = approve(client, c)
    assert response.status_code == 201, response.text
    grade = response.json()["data"]
    assert grade["status"] == "APPROVED" and float(grade["score"]) == 8.25
    assert grade["approver_id"] == str(c["faculty"]["id"]) and grade["approved_at"]
    source = grade["approval_source"]
    assert source["submission_id"] == c["current"]["submission"]["id"]
    assert source["evaluation_id"] == c["current"]["company_evaluation"]["id"]
    assert source["company_score"] == "7.25" and source["score"] == "8.25"
    assert (
        source["policy_snapshot"]["id"] == c["policy"]["id"]
        and source["policy_snapshot"]["version"] == 1
    )
    history = client.get(BASE + "/" + grade["placement_id"] + "/grades").json()
    assert history["meta"]["total"] == 1 and history["data"][0]["approval_source"] == source
    assert history["data"][0]["approver_name"] == c["faculty"]["username"]
    assert (
        db.scalar(
            text("SELECT count(*) FROM approval_events WHERE entity_type='internship_grades'")
        )
        == 1
    )
    assert db.scalar(text("SELECT count(*) FROM final_grades")) == 0
    assert db.scalar(text("SELECT status FROM internship_placements")) == "ACTIVE"
    assert approve(client, c).json()["error"]["code"] == "GRADE_ALREADY_APPROVED"
    login(client, c["trainer"])
    post(
        client,
        "policies",
        {
            "offering_id": c["offering"]["id"],
            "activate": True,
            "weight_tt": "0.30",
            "weight_datn": "0.70",
        },
    )
    login(client, c["faculty"])
    preserved = client.get(BASE + "/" + grade["placement_id"] + "/grades").json()["data"][0]
    assert preserved["approval_source"] == source
    login(client, {"username": "official_test_student"})
    student = client.get(BASE).json()["data"][0]
    assert student["internship_grade"] is None and student["company_evaluation"]["score"] is None
    assert "grading_policy" not in student
    assert client.get(BASE + "/" + grade["placement_id"] + "/grades").status_code == 403
    message = db.execute(
        text("SELECT payload_json FROM notifications WHERE type='INTERNSHIP_GRADE_APPROVED'")
    ).scalar_one()
    assert not any(k in message for k in ["score", "company_score", "reason", "policy_snapshot"])


def test_grade_correction_preserves_previous_version_and_source(client, db, grade_context):
    c = grade_context
    approved = approve(client, c)
    assert approved.status_code == 201, approved.text
    original = approved.json()["data"]
    login(client, c["trainer"])
    post(
        client,
        "policies",
        {
            "offering_id": c["offering"]["id"],
            "activate": True,
            "weight_tt": "0.30",
            "weight_datn": "0.70",
        },
    )
    login(client, c["faculty"])
    current = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]

    response = correct(client, {**c, "current": current})
    assert response.status_code == 201, response.text
    corrected = response.json()["data"]
    assert corrected["status"] == "APPROVED" and float(corrected["score"]) == 9
    assert corrected["approver_id"] == str(c["faculty"]["id"])
    assert corrected["approval_source"]["previous_grade_id"] == original["id"]
    assert corrected["approval_source"]["previous_score"] == str(original["score"])
    assert corrected["approval_source"]["correction_reason"] == (
        "Đính chính điểm sau khi đối soát lại căn cứ phê duyệt"
    )
    for key in ["placement_id", "submission_id", "evaluation_id", "company_score", "policy_snapshot"]:
        assert corrected["approval_source"][key] == original["approval_source"][key]

    current_after_correction = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    second_response = correct(
        client,
        {**c, "current": current_after_correction},
        score="9.50",
        reason="Đính chính lần hai sau rà soát quyết định của Khoa",
    )
    assert second_response.status_code == 201, second_response.text
    second = second_response.json()["data"]
    assert second["approval_source"]["previous_grade_id"] == corrected["id"]
    assert Decimal(second["approval_source"]["previous_score"]) == Decimal(
        str(corrected["score"])
    )
    assert second["approval_source"]["policy_snapshot"] == original["approval_source"]["policy_snapshot"]

    history = client.get(BASE + "/" + original["placement_id"] + "/grades").json()
    assert history["meta"]["total"] == 3
    history_by_id = {row["id"]: row for row in history["data"]}
    assert history_by_id[original["id"]]["status"] == "SUPERSEDED"
    assert history_by_id[original["id"]]["score"] == original["score"]
    assert history_by_id[original["id"]]["approval_source"] == original["approval_source"]
    assert history_by_id[corrected["id"]]["status"] == "SUPERSEDED"
    assert history_by_id[corrected["id"]]["approval_source"] == corrected["approval_source"]
    assert history_by_id[second["id"]]["status"] == "APPROVED"
    assert history_by_id[second["id"]]["approval_source"] == second["approval_source"]
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM internship_grades WHERE placement_id=:id AND status='APPROVED'"
            ),
            {"id": original["placement_id"]},
        )
        == 1
    )
    assert db.scalar(text("SELECT count(*) FROM final_grades")) == 0
    assert (
        db.scalar(
            text("SELECT count(*) FROM approval_events WHERE entity_type='internship_grades'")
        )
        == 5
    )
    messages = db.execute(
        text(
            "SELECT payload_json FROM notifications WHERE type='INTERNSHIP_GRADE_CORRECTED'"
        )
    ).scalars()
    messages = list(messages)
    assert len(messages) == 2
    assert all(
        not any(k in message for k in ["score", "company_score", "reason", "policy_snapshot"])
        for message in messages
    )

    assert correct(client, {**c, "current": current}).json()["error"]["code"] == "STALE_PLACEMENT"
    login(client, {"username": "official_test_student"})
    student = client.get(BASE).json()["data"][0]
    assert student["internship_grade"] is None


def test_grade_correction_requires_approved_grade_and_blocks_locked_workflow(
    client, db, grade_context
):
    c = grade_context
    assert correct(client, c).json()["error"]["code"] == "GRADE_NOT_APPROVED"
    assert approve(client, c).status_code == 201
    current = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    context = {**c, "current": current}
    assert correct(client, context, score="8.25").json()["error"]["code"] == "GRADE_UNCHANGED"
    assert correct(client, context, score="11").status_code == 422
    assert correct(client, context, reason="   ").status_code == 422
    assert db.scalar(text("SELECT count(*) FROM internship_grades WHERE status='APPROVED'")) == 1
    assert db.scalar(text("SELECT count(*) FROM notifications WHERE type='INTERNSHIP_GRADE_CORRECTED'")) == 0

    db.execute(
        text(
            """INSERT INTO final_grades
            (enrollment_id,policy_version,policy_snapshot,tt_score,advisor_score,council_score,
             datn_score,final_score,final_display_score,grade_status)
            VALUES(:id,1,'{}'::jsonb,8.25,8.25,8.25,8.25,8.25,8.3,'CALCULATED')"""
        ),
        {"id": c["enrollment"]["id"]},
    )
    db.commit()
    assert (
        correct(client, context).json()["error"]["code"] == "FINAL_GRADE_WORKFLOW_REQUIRED"
    )
    assert db.scalar(text("SELECT count(*) FROM internship_grades WHERE status='APPROVED'")) == 1


def test_grade_correction_rejects_out_of_scope_and_self_approver(
    client, db, grade_context, create_user
):
    c = grade_context
    assert approve(client, c).status_code == 201
    current = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    context = {**c, "current": current}
    for role in ["ADMIN", "TRAINING", "STUDENT", "ENTERPRISE", "FACULTY"]:
        login(client, create_user(role, faculty=c["faculties"][1]["id"]))
        assert correct(client, context).status_code in {403, 404}

    db.execute(
        text(
            "INSERT INTO user_roles(user_id,role_id,faculty_id) SELECT :uid,id,:fid FROM roles WHERE code='FACULTY'"
        ),
        {"uid": c["student"]["user_id"], "fid": c["faculties"][0]["id"]},
    )
    db.commit()
    login(client, {"username": "official_test_student"})
    assert correct(client, context).json()["error"]["code"] == "SELF_GRADING_FORBIDDEN"
    assert db.scalar(text("SELECT count(*) FROM internship_grades WHERE status='APPROVED'")) == 1
    assert db.scalar(text("SELECT count(*) FROM notifications WHERE type='INTERNSHIP_GRADE_CORRECTED'")) == 0


def test_zero_school_score_preserved_and_tied_to_verified_company_source(client, db, grade_context):
    response = approve(client, grade_context, score="0.00")
    assert response.status_code == 201, response.text
    assert float(response.json()["data"]["score"]) == 0
    assert db.scalar(text("SELECT score FROM internship_grades")) == 0
    assert db.scalar(text("SELECT score FROM company_evaluations")) == pytest.approx(7.25)


@pytest.mark.parametrize(
    "changes",
    [
        {"score": None},
        {"score": -1},
        {"score": 11},
        {"score": "NaN"},
        {"score": "1.234"},
        {"reason": "   "},
        {"company_evaluation_id": "00000000-0000-0000-0000-000000000000"},
    ],
)
def test_invalid_grade_request_has_no_partial_approval(client, db, grade_context, changes):
    assert approve(client, grade_context, **changes).status_code == 422
    assert db.scalar(text("SELECT count(*) FROM internship_grades")) == 0
    assert (
        db.scalar(text("SELECT count(*) FROM notifications WHERE type='INTERNSHIP_GRADE_APPROVED'"))
        == 0
    )


def test_scope_and_self_grading_rejected(client, db, grade_context, create_user):
    c = grade_context
    for role in ["ADMIN", "TRAINING", "STUDENT", "ENTERPRISE", "FACULTY"]:
        login(client, create_user(role, faculty=c["faculties"][1]["id"]))
        assert approve(client, c).status_code in {403, 404}
        assert client.get(BASE + "/" + c["current"]["id"] + "/grades").status_code in {403, 404}
    db.execute(
        text(
            "INSERT INTO user_roles(user_id,role_id,faculty_id) SELECT :uid,id,:fid FROM roles WHERE code='FACULTY'"
        ),
        {"uid": c["student"]["user_id"], "fid": c["faculties"][0]["id"]},
    )
    db.commit()
    login(client, {"username": "official_test_student"})
    assert approve(client, c).json()["error"]["code"] == "SELF_GRADING_FORBIDDEN"


def test_policy_stale_missing_and_future_effective_block_approval(client, db, grade_context):
    c = grade_context
    login(client, c["trainer"])
    post(
        client,
        "policies",
        {
            "offering_id": c["offering"]["id"],
            "activate": True,
            "weight_tt": "0.30",
            "weight_datn": "0.70",
        },
    )
    login(client, c["faculty"])
    assert approve(client, c).json()["error"]["code"] == "STALE_POLICY"
    current = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    db.execute(
        text("UPDATE grading_policies SET effective_at=:at WHERE status='ACTIVE'"),
        {"at": now() + timedelta(days=1)},
    )
    db.commit()
    assert (
        approve(client, {**c, "current": current}).json()["error"]["code"] == "POLICY_NOT_EFFECTIVE"
    )
    db.execute(text("UPDATE grading_policies SET status='FROZEN' WHERE status='ACTIVE'"))
    db.commit()
    assert approve(client, c).json()["error"]["code"] == "POLICY_REQUIRED"
    assert db.scalar(text("SELECT count(*) FROM internship_grades")) == 0


def test_unverified_source_stale_and_unavailable_bytes_are_blocked(client, db, grade_context):
    c = grade_context
    eid = c["current"]["company_evaluation"]["id"]
    db.execute(
        text(
            "UPDATE company_evaluations SET status='PENDING',score=NULL,verified_by=NULL,verified_at=NULL WHERE id=:id"
        ),
        {"id": eid},
    )
    db.commit()
    assert approve(client, c).json()["error"]["code"] == "STALE_PLACEMENT"
    fresh = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    assert (
        approve(client, {**c, "current": fresh}).json()["error"]["code"]
        == "GRADE_SOURCE_INCOMPLETE"
    )
    db.execute(
        text(
            "UPDATE company_evaluations SET status='VERIFIED',score=7.25,verified_by=:actor,verified_at=now() WHERE id=:id"
        ),
        {"id": eid, "actor": c["faculty"]["id"]},
    )
    db.commit()
    fresh = client.get(BASE, params={"scope": "faculty"}).json()["data"][0]
    key = db.scalar(text("SELECT object_key FROM files WHERE id=:id"), {"id": c["report"]["id"]})
    storage.remove(key)
    assert (
        approve(client, {**c, "current": fresh}).json()["error"]["code"] == "GRADE_FILE_UNAVAILABLE"
    )
    assert db.scalar(text("SELECT count(*) FROM internship_grades")) == 0
