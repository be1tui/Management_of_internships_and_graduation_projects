from datetime import timedelta

from sqlalchemy import text

from app.core.security import now
from tests.test_academic import (
    approve_student,
    preview_commit,
    school,  # noqa: F401
)
from tests.test_auth import login


def test_enterprise_member_submits_company_evaluation(client, db, create_user, school):  # noqa: F811
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    enrollment_row = (
        db.execute(
            text(
                """SELECT e.id, e.student_id
                FROM course_enrollments e
                JOIN student_profiles s ON s.user_id=e.student_id
                WHERE e.offering_id=:oid AND s.student_code='TEST_SV'"""
            ),
            {"oid": school["offering"]["id"]},
        )
        .mappings()
        .one()
    )
    enrollment_id = enrollment_row["id"]
    student_id = enrollment_row["student_id"]
    mentor = create_user("ENTERPRISE_MENTOR")
    outsider = create_user("ENTERPRISE_MENTOR")

    enterprise_id = db.scalar(
        text(
            """INSERT INTO enterprises(legal_name, tax_code, address, status)
            VALUES('Partner Eval Co', '0108887776', 'HN', 'ACTIVE') RETURNING id"""
        )
    )
    db.execute(
        text(
            """INSERT INTO enterprise_members(enterprise_id, user_id, member_role, active)
            VALUES(:eid, :uid, 'SUPERVISOR', TRUE)"""
        ),
        {"eid": enterprise_id, "uid": mentor["id"]},
    )
    file_id = db.scalar(
        text(
            """INSERT INTO files(owner_id, object_key, sha256, mime_type, size_bytes, status)
            VALUES(:uid, 'test/partner_eval.pdf', :sha, 'application/pdf', 256, 'READY') RETURNING id"""
        ),
        {"uid": mentor["id"], "sha": "b" * 64},
    )
    req_id = db.scalar(
        text(
            """INSERT INTO external_company_requests(
                enrollment_id, enterprise_id, evidence_file_id, status
            ) VALUES(:eid, :cid, :fid, 'APPROVED') RETURNING id"""
        ),
        {"eid": enrollment_id, "cid": enterprise_id, "fid": file_id},
    )
    placement_id = db.scalar(
        text(
            """INSERT INTO internship_placements(
                enrollment_id, enterprise_id, source, request_id, start_date, end_date,
                status, faculty_approved_by, faculty_approved_at
            ) VALUES(:eid, :cid, 'EXTERNAL', :rid, :sd, :ed, 'ACTIVE', :uid, :ts) RETURNING id"""
        ),
        {
            "eid": enrollment_id,
            "cid": enterprise_id,
            "rid": req_id,
            "sd": now().date(),
            "ed": (now() + timedelta(days=60)).date(),
            "uid": school["trainer"]["id"],
            "ts": now(),
        },
    )
    db.commit()

    # Outsider cannot submit
    login(client, outsider)
    r_403 = client.post(
        f"/api/v1/internship-placements/{placement_id}/evaluation",
        json={
            "score": "8.50",
            "evaluator_notes": "Hoàn thành tốt công việc được giao",
            "signed_file_id": str(file_id),
        },
    )
    assert r_403.status_code == 403

    # Missing signed_file_id without prior submission -> 422
    login(client, mentor)
    r_422 = client.post(
        f"/api/v1/internship-placements/{placement_id}/evaluation",
        json={
            "score": "8.50",
            "evaluator_notes": "Hoàn thành tốt công việc được giao",
        },
    )
    assert r_422.status_code == 422
    assert r_422.json()["error"]["code"] == "EVALUATION_FILE_REQUIRED"

    # Active member submits valid evaluation -> 201
    r_ok = client.post(
        f"/api/v1/internship-placements/{placement_id}/evaluation",
        json={
            "score": "8.50",
            "evaluator_notes": "Hoàn thành tốt công việc được giao",
            "signed_file_id": str(file_id),
        },
    )
    assert r_ok.status_code == 201
    data = r_ok.json()["data"]
    assert data["status"] == "SUBMITTED"
    assert float(data["score"]) == 8.5

    # Duplicate submission -> 409
    r_dup = client.post(
        f"/api/v1/internship-placements/{placement_id}/evaluation",
        json={
            "score": "9.00",
            "evaluator_notes": "Nộp lại lần hai không hợp lệ",
            "signed_file_id": str(file_id),
        },
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["code"] == "EVALUATION_ALREADY_SUBMITTED"

    # Student notification created
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM notifications WHERE recipient_id=:uid AND type='COMPANY_EVALUATION_SUBMITTED'"
            ),
            {"uid": student_id},
        )
        == 1
    )
