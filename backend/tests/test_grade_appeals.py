import json
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.core.security import now
from tests.test_academic import approve_student, preview_commit
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login

APPEALS = "/api/v1/grades"


@pytest.fixture
def grade_context(request, client, db):
    school = request.getfixturevalue("school_fixture")
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    enrollment_id = db.scalar(
        text(
            """SELECT e.id FROM course_enrollments e
            JOIN student_profiles s ON s.user_id=e.student_id
            WHERE e.offering_id=:offering_id AND s.student_code='TEST_SV'"""
        ),
        {"offering_id": school["offering"]["id"]},
    )

    def publish_grade(
        window_days=14,
        days_ago=1,
        status="PUBLISHED",
        current=True,
        version=1,
        snapshot=None,
        final_score=7,
        final_display_score=7,
    ):
        login(client, school["trainer"])
        policy_response = client.post(
            "/api/v1/academic/policies",
            json={
                "offering_id": school["offering"]["id"],
                "activate": True,
                "policy_json": (
                    {"appeal_window_days": window_days} if window_days is not None else {}
                ),
            },
        )
        assert policy_response.status_code == 201, policy_response.text
        policy = policy_response.json()["data"]
        assert policy["policy_json"]["appeal_window_days"] == window_days
        published_at = now() - timedelta(days=days_ago)
        grade = (
            db.execute(
                text(
                    """INSERT INTO final_grades
                    (enrollment_id,policy_version,policy_snapshot,tt_score,advisor_score,council_score,
                     datn_score,final_score,final_display_score,grade_status,is_current,version,
                     locked_at,published_at)
                    VALUES(:enrollment_id,:policy_version,CAST(:snapshot AS jsonb),7,7,7,7,
                           :final_score,:final_display_score,
                           :status,:current,:version,:published_at,:published_at) RETURNING id"""
                ),
                {
                    "enrollment_id": enrollment_id,
                    "policy_version": policy["version"],
                    "snapshot": json.dumps(policy if snapshot is None else snapshot),
                    "status": status,
                    "current": current,
                    "version": version,
                    "final_score": final_score,
                    "final_display_score": final_display_score,
                    "published_at": published_at,
                },
            )
            .mappings()
            .one()
        )
        db.commit()
        login(client, {"username": "official_test_student"})
        return {"grade_id": grade["id"]}

    return {"offering_id": school["offering"]["id"], "publish_grade": publish_grade}


def appeal(client, grade_id, reason="Đề nghị kiểm tra lại điểm tổng kết", grade_type="FINAL"):
    return client.post(
        f"{APPEALS}/{grade_id}/appeals", json={"reason": reason, "grade_type": grade_type}
    )


def test_student_reads_own_published_grade_history_and_appeals(client, db, grade_context, create_user):
    historical = grade_context["publish_grade"](days_ago=7, current=False, version=1)
    current = grade_context["publish_grade"](days_ago=1, version=2)
    unpublished = db.scalar(
        text(
            """INSERT INTO final_grades
            (enrollment_id,policy_version,policy_snapshot,tt_score,advisor_score,council_score,
             datn_score,final_score,final_display_score,grade_status,is_current,version)
            SELECT enrollment_id,policy_version,policy_snapshot,7,7,7,7,7,7,
                   'CALCULATED',false,3
            FROM final_grades WHERE id=:grade_id RETURNING id"""
        ),
        {"grade_id": current["grade_id"]},
    )
    db.commit()

    assert appeal(client, current["grade_id"]).status_code == 201
    response = client.get("/api/v1/grades/me")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["current"]["id"] == str(current["grade_id"])
    assert data["current"]["student_code"] == "TEST_SV"
    assert data["current"]["class_code"]
    assert data["current"]["policy_snapshot"]["min_pass_final"] == 5
    assert data["current"]["passed"] is True
    assert [row["id"] for row in data["history"]] == [str(historical["grade_id"])]
    visible_ids = [data["current"]["id"], *[row["id"] for row in data["history"]]]
    assert str(unpublished) not in visible_ids
    assert len(data["appeals"]) == 1
    assert data["appeals"][0]["grade_type"] == "FINAL"

    other_student = create_user("STUDENT")
    login(client, other_student)
    empty = client.get("/api/v1/grades/me").json()["data"]
    assert empty == {"current": None, "history": [], "appeals": []}


def test_my_grades_requires_student_role(client, create_user):
    training_user = create_user("TRAINING")
    login(client, training_user)
    assert client.get("/api/v1/grades/me").status_code == 403


def test_my_grades_rejects_published_grade_with_invalid_snapshot(client, grade_context):
    grade_context["publish_grade"](snapshot={"policy_json": {"appeal_window_days": 14}})
    response = client.get("/api/v1/grades/me")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "GRADE_POLICY_SNAPSHOT_INVALID"


def test_published_pass_status_uses_rounded_display_score(client, grade_context):
    grade_context["publish_grade"](final_score=4.96, final_display_score=5.0)
    data = client.get("/api/v1/grades/me").json()["data"]["current"]
    assert data["final_score"] == 4.96
    assert data["final_display_score"] == 5.0
    assert data["passed"] is True


@pytest.mark.parametrize("grade_type", ["INTERNSHIP", "THESIS", "FINAL"])
def test_student_submits_owned_published_grade_appeal_with_audit_and_no_duplicate(
    client, db, grade_context, grade_type
):
    grade = grade_context["publish_grade"]()
    response = appeal(client, grade["grade_id"], grade_type=grade_type)
    assert response.status_code == 201, response.text
    result = response.json()["data"]
    assert result["grade_id"] == str(grade["grade_id"])
    assert result["status"] == "SUBMITTED" and result["grade_type"] == grade_type
    assert result["reason"] == "Đề nghị kiểm tra lại điểm tổng kết"

    event = (
        db.execute(
            text(
                """SELECT * FROM approval_events
                WHERE entity_type='grade_appeals' AND entity_id=:appeal_id"""
            ),
            {"appeal_id": result["id"]},
        )
        .mappings()
        .one()
    )
    assert str(event["entity_version_id"]) == str(grade["grade_id"])
    assert event["after_json"]["grade_id"] == str(grade["grade_id"])
    assert event["after_json"]["grade_type"] == grade_type
    assert (
        db.scalar(
            text(
                "SELECT action FROM audit_logs WHERE entity='grade_appeals' AND entity_id=:id"
            ),
            {"id": result["id"]},
        )
        == "GRADE_APPEAL_SUBMITTED"
    )
    assert (
        appeal(client, grade["grade_id"], grade_type=grade_type).json()["error"]["code"]
        == "GRADE_APPEAL_PENDING"
    )
    other_type = next(
        kind for kind in ("INTERNSHIP", "THESIS", "FINAL") if kind != grade_type
    )
    other = appeal(client, grade["grade_id"], grade_type=other_type)
    assert other.status_code == 201, other.text


@pytest.mark.parametrize(
    ("window_days", "days_ago", "status", "current", "code"),
    [
        (None, 1, "PUBLISHED", True, "APPEAL_WINDOW_NOT_CONFIGURED"),
        (14, 15, "PUBLISHED", True, "APPEAL_DEADLINE_PASSED"),
        (14, 1, "LOCKED", True, "GRADE_NOT_PUBLISHED"),
        (14, 1, "PUBLISHED", False, "GRADE_NOT_CURRENT"),
    ],
)
def test_appeal_requires_published_grade_and_active_deadline(
    client, db, grade_context, window_days, days_ago, status, current, code
):
    grade = grade_context["publish_grade"](
        window_days=window_days, days_ago=days_ago, status=status, current=current
    )
    assert appeal(client, grade["grade_id"]).json()["error"]["code"] == code
    assert db.scalar(text("SELECT count(*) FROM grade_appeals")) == 0


def test_appeal_is_owner_only_and_validates_reason(client, grade_context, create_user):
    grade = grade_context["publish_grade"]()
    other_student = create_user("STUDENT")
    login(client, other_student)
    assert appeal(client, grade["grade_id"]).status_code == 404

    login(client, {"username": "official_test_student"})
    assert appeal(client, grade["grade_id"], reason="   ").status_code == 422
    assert appeal(client, grade["grade_id"], reason="ngắn").status_code == 422


def test_policy_rejects_invalid_appeal_window_without_creating_policy(client, db, grade_context):
    response = client.post(
        "/api/v1/academic/policies",
        json={
            "offering_id": grade_context["offering_id"],
            "activate": True,
            "policy_json": {"appeal_window_days": 0},
        },
    )
    assert response.status_code == 422
    assert db.scalar(text("SELECT count(*) FROM grading_policies")) == 0
