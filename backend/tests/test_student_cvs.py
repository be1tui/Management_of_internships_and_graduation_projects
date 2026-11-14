import pytest
from sqlalchemy import text

from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_files import file_services as file_services_fixture  # noqa: F401
from tests.test_files import upload

BASE = "/api/v1/student-cvs"


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


def test_cv_versions_real_file_metadata_idempotent_and_reload(client, db, school, file_services):
    login(client, {"username": "official_test_student"})
    assert client.get(BASE).json()["data"] == []
    for version in [1, 2]:
        file = upload(client).json()["data"]
        response = client.post(BASE, json={"file_id": file["id"]})
        assert response.status_code == 201, response.text
        cv = response.json()["data"]
        assert cv["version"] == version and cv["visibility"] == "PRIVATE"
        assert cv["file_name"] == file["original_name"] and cv["size_bytes"] == file["size_bytes"]
        assert "is_default" not in cv and "object_key" not in cv
        assert client.post(BASE, json={"file_id": file["id"]}).json()["data"]["id"] == cv["id"]
    login(client, {"username": "official_test_student"})
    assert [cv["version"] for cv in client.get(BASE).json()["data"]] == [2, 1]
    assert db.scalar(text("SELECT count(*) FROM student_cvs")) == 2
    assert db.scalar(text("SELECT count(*) FROM audit_logs WHERE action='CV_VERSION_CREATED'")) == 2


def test_cv_rejects_foreign_unscanned_metadata_spoof_and_missing_profile(
    client, db, school, create_user, file_services
):
    login(client, school["trainer"])
    foreign = upload(client).json()["data"]
    assert client.get(BASE).status_code == 403
    login(client, {"username": "official_test_student"})
    assert client.post(BASE, json={"file_id": foreign["id"]}).status_code == 404
    own = upload(client).json()["data"]
    assert (
        client.post(BASE, json={"file_id": own["id"], "file_name": "fake.pdf"}).status_code == 422
    )
    assert client.post(BASE, json={"file_id": own["id"], "make_default": True}).status_code == 422
    db.execute(
        text("UPDATE files SET status='FAILED',scanned_at=NULL WHERE id=:id"), {"id": own["id"]}
    )
    db.commit()
    assert client.post(BASE, json={"file_id": own["id"]}).status_code == 409
    assert db.scalar(text("SELECT count(*) FROM student_cvs")) == 0
    login(client, create_user())
    assert client.get(BASE).status_code == 409
    assert client.post(BASE, json={"file_id": own["id"]}).status_code == 409
