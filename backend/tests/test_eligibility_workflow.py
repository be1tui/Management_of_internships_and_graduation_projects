import pytest
from sqlalchemy import text

from tests.test_academic import approve_student, post, preview_commit
from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_import_files import workbook_bytes

ENDPOINT = "/api/v1/academic/eligibility"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


def upload(client, oid, content, filename="decisions.csv", **data):
    return client.post(
        ENDPOINT + "/import-file",
        data={"offering_id": oid, **data},
        files={"file": (filename, content)},
    )


@pytest.mark.parametrize("xlsx", [False, True])
def test_file_preview_commit_and_approval_trail(client, db, school, xlsx):
    # Real bytes parsed by server; preview never creates eligibility or enrollment.
    header = ["student_code", "status", "reason"]
    row = ["TEST_SV", "PENDING", "Đã đối chiếu danh sách nguồn"]
    if xlsx:
        import io

        from openpyxl import Workbook

        book = Workbook()
        book.active.append(header)
        book.active.append(row)
        output = io.BytesIO()
        book.save(output)
        content = output.getvalue()
    else:
        content = (",".join(header) + "\n" + ",".join(row)).encode()
    oid = school["offering"]["id"]
    filename = "official.xlsx" if xlsx else "official.csv"
    preview = upload(client, oid, content, filename)
    assert preview.status_code == 200, preview.text
    token = preview.json()["data"]["preview_token"]
    assert token
    assert db.scalar(text("SELECT count(*) FROM student_eligibility_checks")) == 0
    changed = (
        upload(
            client,
            oid,
            content.replace(b"PENDING", b"APPROVED"),
            filename,
            mode="COMMIT",
            preview_token=token,
        )
        if not xlsx
        else None
    )
    if changed is not None:
        assert changed.status_code == 409
    committed = upload(client, oid, content, filename, mode="COMMIT", preview_token=token)
    assert committed.status_code == 200, committed.text
    assert committed.json()["data"]["imported_count"] == 1
    assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 0
    check = db.execute(
        text("SELECT id,status,reviewed_by,reason FROM student_eligibility_checks")
    ).one()
    assert check.status == "PENDING" and str(check.reviewed_by) == str(school["trainer"]["id"])
    assert (
        db.scalar(
            text("SELECT count(*) FROM approval_events WHERE entity_id=:id AND reason=:reason"),
            {"id": check.id, "reason": row[2]},
        )
        == 1
    )
    response = client.patch(
        ENDPOINT + f"/{check.id}/review",
        json={
            "expected_status": "PENDING",
            "status": "OVERRIDDEN",
            "reason": "Quyết định ngoại lệ đã được xác minh",
        },
    )
    assert response.status_code == 200, response.text
    assert (
        db.scalar(text("SELECT count(*) FROM audit_logs WHERE action='ELIGIBILITY_REVIEWED'")) == 1
    )
    # Stale browser decision cannot overwrite a newer decision.
    assert (
        client.patch(
            ENDPOINT + f"/{check.id}/review",
            json={
                "expected_status": "PENDING",
                "status": "REJECTED",
                "reason": "Yêu cầu cũ không được ghi đè",
            },
        ).status_code
        == 409
    )
    preview_commit(
        client, "enrollments/import", {"offering_id": oid, "rows": [{"student_code": "TEST_SV"}]}
    )
    blocked = upload(
        client, oid, b"student_code,status,reason\nTEST_SV,REJECTED,Official decision withdrawn"
    )
    assert blocked.json()["data"]["error_count"] == 1
    assert blocked.json()["data"]["preview_token"] is None


def test_file_validation_and_atomic_unknown_student(client, db, school):
    oid = school["offering"]["id"]
    for content, name in [
        (b"TEST_SV,APPROVED,No header provided", "bad.csv"),
        (b"student_code,status,reason\nTEST_SV,OVERRIDDEN,No bulk override allowed", "bad.csv"),
        (b"student_code,status,reason\nTEST_SV,APPROVED,x", "bad.csv"),
        (workbook_bytes(["=1+1", "APPROVED", "Formula not allowed"]), "bad.xlsx"),
        (b"x" * (2 * 1024 * 1024 + 1), "huge.csv"),
    ]:
        assert upload(client, oid, content, name).status_code == 422
    content = b"student_code,status,reason\nTEST_SV,APPROVED,Verified official record\nUNKNOWN,APPROVED,Verified official record"
    response = upload(client, oid, content)
    assert response.json()["data"]["error_count"] == 1
    assert response.json()["data"]["preview_token"] is None
    assert upload(client, oid, content, mode="COMMIT").status_code == 409
    assert db.scalar(text("SELECT count(*) FROM student_eligibility_checks")) == 0


def test_list_pagination_scope_literal_search_and_permissions(client, db, school, create_user):
    oid = school["offering"]["id"]
    approve_student(client, school)
    for i in range(27):
        uid = db.scalar(
            text(
                "INSERT INTO users(username,email,status) VALUES (:name,:email,'INVITED') RETURNING id"
            ),
            {"name": f"elig_{i:02}", "email": f"elig_{i:02}@example.invalid"},
        )
        db.execute(
            text(
                "INSERT INTO student_profiles(user_id,student_code,full_name,class_id) VALUES (:id,:code,:name,:class)"
            ),
            {
                "id": uid,
                "code": f"ELIG_{i:02}",
                "name": f"Người kiểm thử {i}",
                "class": school["class"]["id"],
            },
        )
        db.execute(
            text(
                "INSERT INTO student_eligibility_checks(student_id,offering_id,source,status,reason) VALUES (:id,:oid,'IMPORT','PENDING','Official pending decision')"
            ),
            {"id": uid, "oid": oid},
        )
    db.commit()
    first = client.get(ENDPOINT, params={"offering_id": oid}).json()
    second = client.get(ENDPOINT, params={"offering_id": oid, "page": 2}).json()
    assert first["meta"]["total"] == 28 and len(first["data"]) == 25 and len(second["data"]) == 3
    assert not ({r["id"] for r in first["data"]} & {r["id"] for r in second["data"]})
    filtered = client.get(
        ENDPOINT, params={"offering_id": oid, "status": "APPROVED", "search": "TEST_SV"}
    ).json()
    assert filtered["meta"]["total"] == 1
    assert filtered["data"][0]["reviewer_name"]
    assert (
        client.get(ENDPOINT, params={"offering_id": oid, "search": "%"}).json()["meta"]["total"]
        == 0
    )
    assert (
        client.get(ENDPOINT, params={"offering_id": oid, "sort": "status;SELECT 1"}).status_code
        == 422
    )
    scoped = create_user("TRAINING", faculty=school["faculties"][1]["id"])
    login(client, scoped)
    assert client.get(ENDPOINT, params={"offering_id": oid}).status_code == 404
    # Even a globally identifiable student code must not expose another faculty's profile.
    other = post(
        client, "offerings", {**school["offer_payload"], "faculty_id": school["faculties"][1]["id"]}
    )
    client.patch(
        f"/api/v1/academic/offerings/{other['id']}/status",
        json={"expected_status": "DRAFT", "status": "OPEN", "reason": "Mở đợt khoa kiểm thử khác"},
    )
    preview = post(
        client,
        "eligibility/import",
        {
            "offering_id": other["id"],
            "rows": [
                {
                    "student_code": "TEST_SV",
                    "status": "APPROVED",
                    "reason": "Không được lộ hồ sơ khoa khác",
                }
            ],
        },
    )
    result = preview["rows"][0]
    assert result["errors"] and result["student_id"] is None and result["full_name"] is None
    assert result["class_code"] is None and result["prior_decision"] is None
    login(client, create_user("STUDENT"))
    assert client.get(ENDPOINT, params={"offering_id": oid}).status_code == 403
    assert (
        upload(
            client, oid, b"student_code,status,reason\nTEST_SV,PENDING,Forbidden decision"
        ).status_code
        == 403
    )


def test_closed_offering_review_is_rejected(client, db, school):
    approve_student(client, school)
    eid = db.scalar(text("SELECT id FROM student_eligibility_checks"))
    db.execute(text("UPDATE course_offerings SET status='CLOSED'"))
    db.commit()
    response = client.patch(
        ENDPOINT + f"/{eid}/review",
        json={
            "expected_status": "APPROVED",
            "status": "REJECTED",
            "reason": "Không được sửa sau khi đóng đợt",
        },
    )
    assert response.status_code == 409
    assert db.scalar(text("SELECT status FROM student_eligibility_checks")) == "APPROVED"
