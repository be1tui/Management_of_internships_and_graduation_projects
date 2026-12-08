from datetime import timedelta

import pytest
from sqlalchemy import text

from app.core.security import now
from tests.test_auth import PASSWORD, email_token, login


def post(client, path, payload):
    response = client.post("/api/v1/academic/" + path, json=payload)
    assert response.status_code in {200, 201}, response.text
    return response.json()["data"]


@pytest.fixture
def school(client, create_user, smtp):
    trainer = create_user("TRAINING")
    login(client, trainer)
    faculties = [
        post(client, "faculties", {"code": f"TEST_F{i}", "name": f"Khoa kiểm thử {i}"})
        for i in range(2)
    ]
    program = post(
        client,
        "programs",
        {"faculty_id": faculties[0]["id"], "code": "TEST_P", "name": "Chương trình kiểm thử"},
    )
    cls = post(client, "classes", {"program_id": program["id"], "code": "TEST_C", "cohort": "TEST"})
    term = post(
        client,
        "terms",
        {
            "academic_year": "TEST_YEAR",
            "semester": 1,
            "start_date": now().date().isoformat(),
            "end_date": (now() + timedelta(days=180)).date().isoformat(),
        },
    )
    offer_payload = {
        "term_id": term["id"],
        "faculty_id": faculties[0]["id"],
        "name": "Đợt kiểm thử",
        "start_at": (now() - timedelta(days=1)).isoformat(),
        "end_at": (now() + timedelta(days=90)).isoformat(),
        "enrollment_deadline": (now() + timedelta(days=10)).isoformat(),
    }
    offering = post(client, "offerings", offer_payload)
    student = post(
        client,
        "students",
        {
            "username": "official_test_student",
            "email": "official_test_student@example.org",
            "student_code": "TEST_SV",
            "full_name": "Tên, Sinh viên kiểm thử",
            "class_id": cls["id"],
            "reason": "Danh sách chính thức dành kiểm thử",
        },
    )
    token = email_token(smtp)
    assert (
        client.post(
            "/api/v1/auth/accept-invitation", json={"token": token, "new_password": PASSWORD}
        ).status_code
        == 200
    )
    response = client.patch(
        f"/api/v1/academic/offerings/{offering['id']}/status",
        json={"expected_status": "DRAFT", "status": "OPEN", "reason": "Quyết định mở đợt kiểm thử"},
    )
    assert response.status_code == 200, response.text
    return {
        "trainer": trainer,
        "faculties": faculties,
        "program": program,
        "class": cls,
        "term": term,
        "offering": offering,
        "offer_payload": offer_payload,
        "student": student,
    }


def preview_commit(client, path, payload):
    preview = post(client, path, {**payload, "mode": "PREVIEW"})
    assert preview["error_count"] == 0, preview
    return post(
        client, path, {**payload, "mode": "COMMIT", "preview_token": preview["preview_token"]}
    )


def approve_student(client, school):
    return preview_commit(
        client,
        "eligibility/import",
        {
            "offering_id": school["offering"]["id"],
            "rows": [
                {
                    "student_code": "TEST_SV",
                    "status": "APPROVED",
                    "reason": "Đã xác minh hồ sơ học vụ chính thức",
                }
            ],
        },
    )


def test_catalog_offering_policy_real_and_decimal_validation(client, db, school):
    data = client.get("/api/v1/academic/catalog").json()["data"]
    assert len(data["faculties"]) == 2
    assert len(data["classes"]) == 1
    oid = school["offering"]["id"]
    first = post(client, "policies", {"offering_id": oid, "activate": True})
    second = post(
        client,
        "policies",
        {"offering_id": oid, "activate": True, "weight_tt": "0.3000", "weight_datn": "0.7000"},
    )
    assert first["version"] == 1 and second["version"] == 2
    assert (
        db.scalar(text("SELECT status FROM grading_policies WHERE id=:id"), {"id": first["id"]})
        == "FROZEN"
    )
    assert (
        client.post(
            "/api/v1/academic/policies",
            json={"offering_id": oid, "weight_tt": "0.4", "weight_datn": "0.7"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/academic/policies", json={"offering_id": oid, "policy_json": {"digits": 2}}
        ).status_code
        == 422
    )
    rows = client.get("/api/v1/academic/offerings").json()["data"]["offerings"]
    assert rows[0]["academic_year"] == "TEST_YEAR"
    assert (
        client.patch(
            f"/api/v1/academic/offerings/{oid}/status",
            json={
                "expected_status": "OPEN",
                "status": "ACTIVE",
                "reason": "Kích hoạt theo quyết định",
            },
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/academic/offerings/{oid}/status",
            json={
                "expected_status": "OPEN",
                "status": "ACTIVE",
                "reason": "Request cũ không hợp lệ",
            },
        ).status_code
        == 409
    )


def test_enrollment_requires_explicit_eligibility_and_signed_preview(client, db, school):
    payload = {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]}
    preview = post(client, "enrollments/import", payload)
    assert preview["error_count"] == 1 and preview["preview_token"] is None
    assert (
        client.post(
            "/api/v1/academic/enrollments/import", json={**payload, "mode": "COMMIT"}
        ).status_code
        == 409
    )
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 0
    approve_student(client, school)
    result = preview_commit(client, "enrollments/import", payload)
    assert result["imported_count"] == 1
    assert db.scalar(text("SELECT status FROM course_enrollments")) == "ACTIVE"
    result = preview_commit(client, "enrollments/import", payload)
    assert result["imported_count"] == 0 and result["skipped_count"] == 1
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 1


def test_import_tampering_unknown_student_and_atomic_rollback(client, db, school):
    approve_student(client, school)
    payload = {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]}
    preview = post(client, "enrollments/import", payload)
    tampered = {
        **payload,
        "rows": [{"student_code": "NONEXISTENT"}],
        "mode": "COMMIT",
        "preview_token": preview["preview_token"],
    }
    assert client.post("/api/v1/academic/enrollments/import", json=tampered).status_code == 409
    invalid = post(
        client,
        "enrollments/import",
        {**payload, "rows": [{"student_code": "TEST_SV"}, {"student_code": "NONEXISTENT"}]},
    )
    assert invalid["error_count"] == 1
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 0
    assert db.scalar(text("SELECT count(*) FROM users")) == 2


def test_csv_quoted_name_bytes_server_preview_commit(client, db, school):
    approve_student(client, school)
    csv_bytes = '\ufeffTEST_SV,"Tên, Sinh viên kiểm thử",TEST_C\r\n'.encode()
    endpoint = "/api/v1/academic/enrollments/import-file"
    form = {"offering_id": school["offering"]["id"], "mode": "PREVIEW"}
    preview = client.post(
        endpoint, data=form, files={"file": ("official.csv", csv_bytes, "text/csv")}
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["data"]["error_count"] == 0
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 0
    form.update(mode="COMMIT", preview_token=preview.json()["data"]["preview_token"])
    response = client.post(
        endpoint, data=form, files={"file": ("official.csv", csv_bytes, "text/csv")}
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["imported_count"] == 1
    row = client.get("/api/v1/academic/enrollments").json()["data"][0]
    assert (
        row["student_name"] == "Tên, Sinh viên kiểm thử" and row["eligibility_status"] == "APPROVED"
    )


def test_training_cannot_cross_faculty_or_offering_scopes(client, db, school, create_user):
    own_faculty = school["faculties"][1]["id"]
    scoped = create_user("TRAINING", faculty=own_faculty)
    login(client, scoped)
    assert client.get("/api/v1/academic/offerings").json()["data"]["offerings"] == []
    catalog = client.get("/api/v1/academic/catalog").json()["data"]
    assert [r["id"] for r in catalog["faculties"]] == [own_faculty]
    response = client.post(
        "/api/v1/academic/enrollments/import",
        json={"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    assert response.status_code == 404
    assert (
        client.post("/api/v1/academic/offerings", json=school["offer_payload"]).status_code == 403
    )
    assert (
        client.post(
            "/api/v1/academic/faculties", json={"code": "BAD", "name": "Không được tạo"}
        ).status_code
        == 403
    )


def test_eligibility_override_reason_and_student_ownership(client, db, school):
    preview_commit(
        client,
        "eligibility/import",
        {
            "offering_id": school["offering"]["id"],
            "rows": [
                {
                    "student_code": "TEST_SV",
                    "status": "PENDING",
                    "reason": "Chờ đối chiếu học vụ chính thức",
                }
            ],
        },
    )
    eid = db.scalar(text("SELECT id FROM student_eligibility_checks"))
    endpoint = f"/api/v1/academic/eligibility/{eid}/review"
    assert (
        client.patch(
            endpoint, json={"expected_status": "PENDING", "status": "OVERRIDDEN", "reason": ""}
        ).status_code
        == 422
    )
    assert (
        client.patch(
            endpoint,
            json={
                "expected_status": "PENDING",
                "status": "OVERRIDDEN",
                "reason": "Quyết định ngoại lệ có phê duyệt",
            },
        ).status_code
        == 200
    )
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM approval_events WHERE entity_id=:id AND action='OVERRIDDEN'"
            ),
            {"id": eid},
        )
        == 1
    )
    login(client, {"username": "official_test_student"})
    own = client.get("/api/v1/academic/eligibility/me").json()["data"]
    assert len(own) == 1 and own[0]["status"] == "OVERRIDDEN"
    assert client.get("/api/v1/academic/offerings").status_code == 403
    assert (
        client.patch(
            endpoint,
            json={
                "expected_status": "OVERRIDDEN",
                "status": "APPROVED",
                "reason": "Không được tự phê duyệt",
            },
        ).status_code
        == 403
    )


def test_import_revalidates_decision_after_preview(client, db, school):
    approve_student(client, school)
    payload = {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]}
    preview = post(client, "enrollments/import", payload)
    db.execute(text("UPDATE student_eligibility_checks SET status='REJECTED'"))
    db.commit()
    response = client.post(
        "/api/v1/academic/enrollments/import",
        json={**payload, "mode": "COMMIT", "preview_token": preview["preview_token"]},
    )
    assert response.status_code == 422
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 0


def test_duplicate_student_and_profile_names_are_not_fabricated(client, db, school):
    approve_student(client, school)
    payload = {
        "offering_id": school["offering"]["id"],
        "rows": [{"student_code": "TEST_SV", "full_name": "Tên tự bịa"}],
    }
    assert post(client, "enrollments/import", payload)["error_count"] == 1
    payload["rows"] = [{"student_code": "TEST_SV"}, {"student_code": "TEST_SV"}]
    assert post(client, "enrollments/import", payload)["error_count"] == 1
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 0


def test_eligibility_import_cannot_overwrite_decision_changed_after_preview(client, db, school):
    approve_student(client, school)
    payload = {
        "offering_id": school["offering"]["id"],
        "rows": [
            {
                "student_code": "TEST_SV",
                "status": "APPROVED",
                "reason": "Danh sách đã đối chiếu chính thức",
            }
        ],
    }
    preview = post(client, "eligibility/import", payload)
    db.execute(text("UPDATE student_eligibility_checks SET status='REJECTED'"))
    db.commit()
    response = client.post(
        "/api/v1/academic/eligibility/import",
        json={**payload, "mode": "COMMIT", "preview_token": preview["preview_token"]},
    )
    assert response.status_code == 409
    assert db.scalar(text("SELECT status FROM student_eligibility_checks")) == "REJECTED"


def test_database_enforces_eligibility_and_partial_unique(client, db, school):
    from sqlalchemy.exc import IntegrityError

    params = {"oid": school["offering"]["id"], "sid": school["student"]["user_id"]}
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text(
                "INSERT INTO course_enrollments(offering_id,student_id,status) VALUES (:oid,:sid,'ACTIVE')"
            ),
            params,
        )
    approve_student(client, school)
    preview_commit(
        client,
        "enrollments/import",
        {"offering_id": params["oid"], "rows": [{"student_code": "TEST_SV"}]},
    )
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            text(
                "INSERT INTO course_enrollments(offering_id,student_id,attempt_no,status) VALUES (:oid,:sid,2,'ACTIVE')"
            ),
            params,
        )
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 1


def test_xlsx_bytes_preview_and_commit_use_same_contract(client, db, school):
    from tests.test_import_files import workbook_bytes

    approve_student(client, school)
    content = workbook_bytes(["TEST_SV", "Tên, Sinh viên kiểm thử", "TEST_C"])
    endpoint = "/api/v1/academic/enrollments/import-file"
    data = {"offering_id": school["offering"]["id"], "mode": "PREVIEW"}
    file = {
        "file": (
            "official.xlsx",
            content,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }
    preview = client.post(endpoint, data=data, files=file)
    assert preview.status_code == 200, preview.text
    assert preview.json()["data"]["error_count"] == 0
    data.update(mode="COMMIT", preview_token=preview.json()["data"]["preview_token"])
    response = client.post(endpoint, data=data, files=file)
    assert response.status_code == 200, response.text
    assert db.scalar(text("SELECT count(*) FROM course_enrollments WHERE status='ACTIVE'")) == 1


def test_second_offering_reuses_official_user_and_keeps_attempt_history(client, db, school):
    approve_student(client, school)
    first = {"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]}
    preview_commit(client, "enrollments/import", first)
    db.execute(text("UPDATE course_enrollments SET status='FAILED'"))
    db.commit()
    second = post(client, "offerings", {**school["offer_payload"], "name": "Đợt học lại kiểm thử"})
    assert (
        client.patch(
            f"/api/v1/academic/offerings/{second['id']}/status",
            json={
                "expected_status": "DRAFT",
                "status": "OPEN",
                "reason": "Mở đợt học lại chính thức",
            },
        ).status_code
        == 200
    )
    preview_commit(
        client,
        "eligibility/import",
        {
            "offering_id": second["id"],
            "rows": [
                {
                    "student_code": "TEST_SV",
                    "status": "APPROVED",
                    "reason": "Đủ điều kiện học lại đợt mới",
                }
            ],
        },
    )
    preview_commit(client, "enrollments/import", {**first, "offering_id": second["id"]})
    assert db.scalar(text("SELECT count(*) FROM users")) == 2
    history = db.execute(
        text("SELECT attempt_no,status FROM course_enrollments ORDER BY attempt_no")
    ).all()
    assert history == [(1, "FAILED"), (2, "ACTIVE")]


def test_enrollment_deadline_and_staff_profile_rules(client, db, school, create_user):
    db.execute(text("UPDATE course_offerings SET enrollment_deadline=now()-interval '1 day'"))
    db.commit()
    response = client.post(
        "/api/v1/academic/enrollments/import",
        json={"offering_id": school["offering"]["id"], "rows": [{"student_code": "TEST_SV"}]},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ENROLLMENT_DEADLINE"
    advisor = create_user("ADVISOR", faculty=school["faculties"][0]["id"])
    payload = {
        "user_id": str(advisor["id"]),
        "staff_code": "TEST_STAFF",
        "reason": "Tạo hồ sơ cán bộ từ nguồn chính thức",
        "full_name": "Giảng viên kiểm thử",
        "faculty_id": school["faculties"][0]["id"],
        "max_supervisions": 5,
    }
    assert client.post("/api/v1/academic/staff", json=payload).status_code == 201
    assert (
        db.scalar(
            text("SELECT full_name FROM staff_profiles WHERE user_id=:id"), {"id": advisor["id"]}
        )
        == payload["full_name"]
    )


def test_unified_one_file_student_onboarding_preview_commit_and_idempotent(client, db, school):
    csv_text = (
        "student_code,full_name,email,username,class_code,eligible_status,reason\n"
        "UNIFIED_01,Nguyễn Văn Một,u01@example.com,sv_u01,TEST_C,APPROVED,Đủ điều kiện tham gia đợt\n"
        "UNIFIED_02,Trần Thị Hai,u02@example.com,sv_u02,TEST_C,REJECTED,Chưa đủ tín chỉ tích lũy\n"
    ).encode("utf-8")
    endpoint = "/api/v1/academic/student-onboarding/import-file"
    data = {
        "offering_id": school["offering"]["id"],
        "source_verified": "true",
        "mode": "PREVIEW",
    }
    files = {"file": ("onboarding.csv", csv_text, "text/csv")}

    preview = client.post(endpoint, data=data, files=files)
    assert preview.status_code == 200, preview.text
    pdata = preview.json()["data"]
    assert pdata["error_count"] == 0, pdata["rows"]
    assert pdata["preview_token"]
    assert [r["enrollment_action"] for r in pdata["rows"]] == ["CREATE", "ELIGIBILITY_ONLY"]

    data.update(mode="COMMIT", preview_token=pdata["preview_token"])
    commit = client.post(endpoint, data=data, files=files)
    assert commit.status_code == 200, commit.text
    cdata = commit.json()["data"]
    assert cdata["imported_count"] == 2
    assert cdata["enrolled_count"] == 1
    assert len(cdata["created_user_ids"]) == 2
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM student_profiles WHERE student_code IN ('UNIFIED_01','UNIFIED_02')"
            )
        )
        == 2
    )
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM course_enrollments e JOIN student_profiles sp ON sp.user_id=e.student_id WHERE sp.student_code='UNIFIED_01' AND e.status='ACTIVE'"
            )
        )
        == 1
    )
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM course_enrollments e JOIN student_profiles sp ON sp.user_id=e.student_id WHERE sp.student_code='UNIFIED_02'"
            )
        )
        == 0
    )

    # Re-import same file: keeps existing users & active enrollment, updates eligibility safely
    repreview = client.post(
        endpoint,
        data={"offering_id": school["offering"]["id"], "source_verified": "true", "mode": "PREVIEW"},
        files=files,
    )
    assert repreview.status_code == 200, repreview.text
    assert [r["account_action"] for r in repreview.json()["data"]["rows"]] == [
        "SKIP_EXISTING",
        "SKIP_EXISTING",
    ]


def test_update_offering_details_and_state_locks(client, db, school):
    offering = school["offering"]
    patch_url = f"/api/v1/academic/offerings/{offering['id']}"
    payload = {
        "name": "Đợt kiểm thử đã chỉnh sửa",
        "start_at": offering["start_at"],
        "end_at": offering["end_at"],
        "enrollment_deadline": offering["enrollment_deadline"],
        "reviewer_required": False,
        "offer_reservation_hours": 96,
        "reason": "Gia hạn và cập nhật thông tin đợt học phần",
    }
    res = client.patch(patch_url, json=payload)
    assert res.status_code == 200, res.text
    updated = res.json()["data"]
    assert updated["name"] == "Đợt kiểm thử đã chỉnh sửa"
    assert updated["offer_reservation_hours"] == 96
    assert updated["reviewer_required"] is False
    assert (
        db.scalar(
            text(
                "SELECT count(*) FROM approval_events WHERE entity_type='course_offerings' AND entity_id=:id AND action='UPDATE'"
            ),
            {"id": offering["id"]},
        )
        == 1
    )

    # Lock reviewer_required change when ACTIVE, and lock all edits when CLOSED
    db.execute(
        text("UPDATE course_offerings SET status='ACTIVE' WHERE id=:id"),
        {"id": offering["id"]},
    )
    db.commit()
    locked_reviewer = client.patch(patch_url, json={**payload, "reviewer_required": True})
    assert locked_reviewer.status_code == 409
    assert locked_reviewer.json()["error"]["code"] == "REVIEWER_RULE_LOCKED"

    db.execute(
        text("UPDATE course_offerings SET status='CLOSED' WHERE id=:id"),
        {"id": offering["id"]},
    )
    db.commit()
    locked_closed = client.patch(patch_url, json=payload)
    assert locked_closed.status_code == 409
    assert locked_closed.json()["error"]["code"] == "OFFERING_LOCKED"


def test_unified_import_with_gpa_validation_update_and_template(client, db, school):
    import io

    from openpyxl import Workbook

    endpoint = "/api/v1/academic/student-onboarding/import-file"

    # 1. Template download returns valid xlsx containing GPA column
    tpl_resp = client.get("/api/v1/academic/student-onboarding/template")
    assert tpl_resp.status_code == 200
    assert (
        tpl_resp.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert len(tpl_resp.content) > 500

    # 2. Invalid GPA values produce per-row errors and never set preview_token
    bad_csv = (
        "student_code,full_name,email,username,class_code,eligible_status,reason,gpa\n"
        "UGPA_BAD1,SV Một,ugpa_b1@example.com,sv_ugpa_b1,TEST_C,APPROVED,Đủ điều kiện,4.50\n"
        "UGPA_BAD2,SV Hai,ugpa_b2@example.com,sv_ugpa_b2,TEST_C,APPROVED,Đủ điều kiện,-0.10\n"
        "UGPA_BAD3,SV Ba,ugpa_b3@example.com,sv_ugpa_b3,TEST_C,APPROVED,Đủ điều kiện,3.456\n"
        "UGPA_BAD4,SV Bốn,ugpa_b4@example.com,sv_ugpa_b4,TEST_C,APPROVED,Đủ điều kiện,abc\n"
    ).encode("utf-8")
    bad_preview = client.post(
        endpoint,
        data={"offering_id": school["offering"]["id"], "source_verified": "true", "mode": "PREVIEW"},
        files={"file": ("bad_gpa.csv", bad_csv, "text/csv")},
    )
    assert bad_preview.status_code == 200, bad_preview.text
    bad_data = bad_preview.json()["data"]
    assert bad_data["error_count"] == 4
    assert bad_data["preview_token"] is None
    assert all(r["errors"] for r in bad_data["rows"])

    # 3. Valid XLSX with numeric float GPA + high GPA REJECTED (never inferred to APPROVED)
    book = Workbook()
    book.active.append(
        [
            "student_code",
            "full_name",
            "email",
            "username",
            "class_code",
            "eligible_status",
            "reason",
            "gpa",
        ]
    )
    book.active.append(
        [
            "00901",
            "Nguyễn Văn Giỏi",
            "ugpa01@example.com",
            "sv_ugpa01",
            "TEST_C",
            "APPROVED",
            "Đủ điều kiện tham gia đợt",
            3.65,
        ]
    )
    book.active.append(
        [
            "00902",
            "Trần Thị Không Đạt",
            "ugpa02@example.com",
            "sv_ugpa02",
            "TEST_C",
            "REJECTED",
            "Nợ học phần tiên quyết",
            3.95,
        ]
    )
    buf = io.BytesIO()
    book.save(buf)
    book.close()

    data = {"offering_id": school["offering"]["id"], "source_verified": "true", "mode": "PREVIEW"}
    files = {"file": ("with_gpa.xlsx", buf.getvalue())}
    prev = client.post(endpoint, data=data, files=files)
    assert prev.status_code == 200, prev.text
    pdata = prev.json()["data"]
    assert pdata["error_count"] == 0
    assert [r["gpa"] for r in pdata["rows"]] == [3.65, 3.95]

    data.update(mode="COMMIT", preview_token=pdata["preview_token"])
    com = client.post(endpoint, data=data, files=files)
    assert com.status_code == 200, com.text
    assert float(db.scalar(text("SELECT gpa FROM student_profiles WHERE student_code='00901'"))) == 3.65
    assert float(db.scalar(text("SELECT gpa FROM student_profiles WHERE student_code='00902'"))) == 3.95
    assert (
        db.scalar(
            text(
                "SELECT e.status FROM student_eligibility_checks e JOIN student_profiles sp ON sp.user_id=e.student_id WHERE sp.student_code='00902'"
            )
        )
        == "REJECTED"
    )

    # 4. Re-import 8-col CSV updates GPA & audits; re-import 7-col CSV preserves existing GPA
    update_csv = (
        "student_code,full_name,email,username,class_code,eligible_status,reason,gpa\n"
        '00901,Nguyễn Văn Giỏi,ugpa01@example.com,sv_ugpa01,TEST_C,APPROVED,Cập nhật GPA mới,"3,78"\n'
    ).encode("utf-8")
    up_prev = client.post(
        endpoint,
        data={"offering_id": school["offering"]["id"], "source_verified": "true", "mode": "PREVIEW"},
        files={"file": ("update_gpa.csv", update_csv, "text/csv")},
    ).json()["data"]
    assert up_prev["rows"][0]["gpa"] == 3.78
    up_com = client.post(
        endpoint,
        data={
            "offering_id": school["offering"]["id"],
            "source_verified": "true",
            "mode": "COMMIT",
            "preview_token": up_prev["preview_token"],
        },
        files={"file": ("update_gpa.csv", update_csv, "text/csv")},
    )
    assert up_com.status_code == 200, up_com.text
    assert float(db.scalar(text("SELECT gpa FROM student_profiles WHERE student_code='00901'"))) == 3.78
    assert (
        db.scalar(text("SELECT count(*) FROM audit_logs WHERE action='STUDENT_GPA_UPDATED'"))
        == 1
    )

    legacy_csv = (
        "student_code,full_name,email,username,class_code,eligible_status,reason\n"
        "00901,Nguyễn Văn Giỏi,ugpa01@example.com,sv_ugpa01,TEST_C,APPROVED,Giữ nguyên GPA cũ\n"
    ).encode("utf-8")
    leg_prev = client.post(
        endpoint,
        data={"offering_id": school["offering"]["id"], "source_verified": "true", "mode": "PREVIEW"},
        files={"file": ("legacy.csv", legacy_csv, "text/csv")},
    ).json()["data"]
    assert leg_prev["rows"][0]["gpa"] is None
    leg_com = client.post(
        endpoint,
        data={
            "offering_id": school["offering"]["id"],
            "source_verified": "true",
            "mode": "COMMIT",
            "preview_token": leg_prev["preview_token"],
        },
        files={"file": ("legacy.csv", legacy_csv, "text/csv")},
    )
    assert leg_com.status_code == 200
    assert float(db.scalar(text("SELECT gpa FROM student_profiles WHERE student_code='00901'"))) == 3.78

    # 5. Single student creation accepts GPA
    created_sv = post(
        client,
        "students",
        {
            "username": "single_gpa_sv",
            "email": "single_gpa_sv@example.org",
            "student_code": "SINGLE_GPA",
            "full_name": "Sinh viên GPA lẻ",
            "class_id": school["class"]["id"],
            "gpa": "3.12",
            "reason": "Nhập hồ sơ chính thức kèm GPA",
        },
    )
    assert created_sv["gpa"] == 3.12
