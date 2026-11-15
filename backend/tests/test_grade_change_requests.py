from sqlalchemy import text

from tests.test_academic import (
    approve_student,
    preview_commit,
    school,  # noqa: F401
)
from tests.test_auth import login


def test_grade_appeal_resolve_and_change_request_apply(client, db, school):  # noqa: F811
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    enrollment_row = (
        db.execute(
            text(
                """SELECT e.id, e.student_id, u.username AS student_username
                FROM course_enrollments e
                JOIN student_profiles s ON s.user_id=e.student_id
                JOIN users u ON u.id=e.student_id
                WHERE e.offering_id=:oid AND s.student_code='TEST_SV'"""
            ),
            {"oid": school["offering"]["id"]},
        )
        .mappings()
        .one()
    )
    enrollment_id = enrollment_row["id"]
    student_username = enrollment_row["student_username"]
    offering_id = school["offering"]["id"]
    trainer_id = school["trainer"]["id"]

    # Seed published v1 final grade with appeal_window_days=14
    grade_v1_id = db.scalar(
        text(
            """INSERT INTO final_grades(
                enrollment_id, policy_version, policy_snapshot,
                tt_score, advisor_score, council_score, datn_score,
                final_score, final_display_score, is_current, version,
                grade_status, calculated_at, approved_by, approved_at,
                locked_by, locked_at, published_at
            ) VALUES(
                :eid, 1,
                '{"weight_tt": 0.4, "weight_datn": 0.6, "advisor_weight": 0.4, "council_weight": 0.6, "policy_json": {"digits": 1, "round_mode": "ROUND_HALF_UP", "min_pass_final": 5.0, "appeal_window_days": 14}}'::jsonb,
                8.0, 8.0, 7.0, 7.4, 7.64, 7.6, TRUE, 1,
                'PUBLISHED', now(), :uid, now(), :uid, now(), now()
            ) RETURNING id"""
        ),
        {"eid": enrollment_id, "uid": trainer_id},
    )
    db.commit()

    # Student submits two appeals (INTERNSHIP -> rejected, FINAL -> accepted)
    login(client, {"username": student_username})
    r_app_rej = client.post(
        f"/api/v1/grades/{grade_v1_id}/appeals",
        json={"grade_type": "INTERNSHIP", "reason": "Đề nghị kiểm tra lại điểm thực tập"},
    )
    assert r_app_rej.status_code == 201
    rej_appeal_id = r_app_rej.json()["data"]["id"]

    r_app_acc = client.post(
        f"/api/v1/grades/{grade_v1_id}/appeals",
        json={"grade_type": "FINAL", "reason": "Đề nghị phúc khảo điểm hội đồng ĐATN"},
    )
    assert r_app_acc.status_code == 201
    acc_appeal_id = r_app_acc.json()["data"]["id"]

    # Student cannot list all appeals
    assert client.get("/api/v1/grade-appeals").status_code == 403

    # Trainer lists and resolves appeals
    login(client, school["trainer"])
    r_list = client.get(f"/api/v1/grade-appeals?offering_id={offering_id}")
    assert r_list.status_code == 200
    assert r_list.json()["meta"]["total"] == 2

    # Reject first appeal
    r_rej = client.patch(
        f"/api/v1/grade-appeals/{rej_appeal_id}/resolve",
        json={"status": "REJECTED", "decision": "Điểm thực tập đã đối chiếu đúng"},
    )
    assert r_rej.status_code == 200
    assert r_rej.json()["data"]["status"] == "REJECTED"
    assert r_rej.json()["data"]["change_request_id"] is None

    # Cannot resolve twice
    assert (
        client.patch(
            f"/api/v1/grade-appeals/{rej_appeal_id}/resolve",
            json={"status": "ACCEPTED", "decision": "Thử lại"},
        ).json()["error"]["code"]
        == "APPEAL_ALREADY_RESOLVED"
    )

    # Accept second appeal -> creates grade_change_request
    r_acc = client.patch(
        f"/api/v1/grade-appeals/{acc_appeal_id}/resolve",
        json={"status": "ACCEPTED", "decision": "Hội đồng điều chỉnh điểm lên 9.5"},
    )
    assert r_acc.status_code == 200
    assert r_acc.json()["data"]["status"] == "ACCEPTED"
    cr_id = r_acc.json()["data"]["change_request_id"]
    assert cr_id is not None

    # List grade change requests
    r_cr_list = client.get(f"/api/v1/grade-change-requests?offering_id={offering_id}")
    assert r_cr_list.status_code == 200
    assert r_cr_list.json()["meta"]["total"] == 1
    assert r_cr_list.json()["data"][0]["status"] == "APPROVED"

    # Apply change request with council_score=9.5
    # datn = 8.0*0.4 + 9.5*0.6 = 3.2 + 5.7 = 8.9; final = 8.0*0.4 + 8.9*0.6 = 3.2 + 5.34 = 8.54 -> 8.5
    r_apply = client.post(
        f"/api/v1/grade-change-requests/{cr_id}/apply",
        json={"council_score": "9.5"},
    )
    assert r_apply.status_code == 200
    applied = r_apply.json()["data"]
    assert applied["change_request"]["status"] == "APPLIED"
    new_grade = applied["new_grade"]
    assert new_grade["version"] == 2
    assert new_grade["is_current"] is True
    assert new_grade["grade_status"] == "PUBLISHED"
    assert float(new_grade["council_score"]) == 9.5
    assert float(new_grade["final_score"]) == 8.54
    assert float(new_grade["final_display_score"]) == 8.5

    # Cannot apply twice
    assert (
        client.post(f"/api/v1/grade-change-requests/{cr_id}/apply").json()["error"]["code"]
        == "INVALID_CHANGE_REQUEST_STATUS"
    )

    # Old v1 is preserved with is_current=False
    old_row = (
        db.execute(
            text("SELECT is_current, final_display_score FROM final_grades WHERE id=:id"),
            {"id": grade_v1_id},
        )
        .mappings()
        .one()
    )
    assert old_row["is_current"] is False
    assert float(old_row["final_display_score"]) == 7.6

    # Student sees v2 as current and v1 in history
    login(client, {"username": student_username})
    r_me = client.get("/api/v1/grades/me")
    assert r_me.status_code == 200
    me = r_me.json()["data"]
    assert me["current"]["id"] == new_grade["id"]
    assert me["current"]["version"] == 2
    assert len(me["history"]) == 1
    assert me["history"][0]["id"] == str(grade_v1_id)
