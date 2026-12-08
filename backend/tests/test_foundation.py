import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from alembic import command
from app.core.config import Settings
from app.core.pagination import Page
from app.db.base import get_models
from app.db.revision import migration_heads
from app.db.schema_verification import BASELINE_DIR, EXPECTED_ROLES, schema_snapshot, verify_schema
from app.main import create_app
from tests.conftest import migration_config


def test_liveness_without_database_configuration():
    with TestClient(create_app()) as client:
        response = client.get("/health/live", headers={"X-Request-ID": "test-request"})
        assert response.status_code == 200
        assert response.json() == {"data": {"status": "alive"}}
        assert response.headers["X-Request-ID"] == "test-request"
        missing = client.get("/api/v1/not-implemented")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "NOT_FOUND"
        assert missing.json()["error"]["request_id"]


def test_settings_reject_weak_secret_and_non_postgres():
    with pytest.raises(ValueError):
        Settings(
            database_url="sqlite://",
            jwt_secret="short",
            storage_access_key="x",
            storage_secret_key="x",
        )


def test_pagination_bounds():
    assert Page(page=2, page_size=10).offset == 10
    assert Page().meta(0) == {"page": 1, "page_size": 25, "total": 0}
    with pytest.raises(ValueError):
        Page(page_size=101)


@pytest.mark.integration
def test_exact_baseline_and_empty_business_data(db):
    snapshot = schema_snapshot(db.connection())
    assert len(snapshot["tables"]) == 57
    assert len(snapshot["triggers"]) > 60
    assert set(db.scalars(text("SELECT code FROM roles"))) == EXPECTED_ROLES
    for name, *_ in snapshot["tables"]:
        if name != "roles":
            assert db.scalar(text(f'SELECT count(*) FROM "{name}"')) == 0
    assert set(db.scalars(text("SELECT version_num FROM alembic_version"))) == migration_heads()
    cols = {(tbl, col) for tbl, col, *_ in snapshot["columns"]}
    assert ("reviewer_evaluations", "score") in cols
    assert ("grading_policies", "weight_advisor") in cols
    assert ("grading_policies", "weight_reviewer") in cols
    assert ("grading_policies", "weight_council") in cols
    assert ("final_grades", "reviewer_score") in cols
    assert ("final_grades", "a1_score") in cols
    assert ("final_grades", "a2_score") in cols
    assert ("final_grades", "letter_grade") in cols
    assert ("final_grades", "gpa_4") in cols
    assert ("final_grades", "clo_scores_json") in cols
    assert ("company_evaluations", "rubric_json") in cols


@pytest.mark.integration
def test_original_sql_is_byte_identical():
    original = Path(__file__).resolve().parents[2] / "docs/nguon/DA.sql"
    assert (
        hashlib.sha256(original.read_bytes()).digest()
        == hashlib.sha256((BASELINE_DIR / "DA.sql").read_bytes()).digest()
    )


@pytest.mark.integration
def test_models_map_all_physical_tables(engine):
    models = get_models(engine)
    assert len(models.classes.keys()) == 57
    assert "password_hash" in models.classes.users.__table__.columns
    assert "full_name" not in models.classes.users.__table__.columns


@pytest.mark.integration
@pytest.mark.parametrize(
    "change",
    [
        "ALTER TABLE users ADD COLUMN unexpected_field text",
        "ALTER TABLE users DISABLE TRIGGER trg_user_avatar_ready",
        "ALTER TABLE users ALTER COLUMN authz_version SET DEFAULT 2",
    ],
)
def test_schema_drift_rejected_without_stamp(engine, change):
    other = create_engine(engine.url.set(database="datn_adopt"))
    with other.connect() as connection:
        transaction = connection.begin()
        ddl = (
            (BASELINE_DIR / "DA.sql")
            .read_text(encoding="utf-8")
            .replace("\nBEGIN;", "", 1)
            .replace("\nCOMMIT;", "", 1)
        )
        connection.connection.driver_connection.execute(ddl, prepare=False)
        connection.execute(text(change))
        with pytest.raises(RuntimeError, match="Schema khác"):
            verify_schema(connection)
        transaction.rollback()
    other.dispose()


@pytest.mark.integration
def test_repeat_upgrade_is_idempotent(engine):
    with engine.begin() as connection:
        before = schema_snapshot(connection)
        command.upgrade(migration_config(connection), "head")
        assert schema_snapshot(connection) == before


@pytest.mark.integration
def test_adopt_existing_schema_preserves_records(engine):
    # Separate existing-import DB. Entire test including DDL rolls back; never DROP.
    other = create_engine(engine.url.set(database="datn_adopt"))
    with other.connect() as connection:
        transaction = connection.begin()
        ddl = (
            (BASELINE_DIR / "DA.sql")
            .read_text(encoding="utf-8")
            .replace("\nBEGIN;", "", 1)
            .replace("\nCOMMIT;", "", 1)
        )
        connection.connection.driver_connection.execute(ddl, prepare=False)
        marker = connection.scalar(
            text(
                "INSERT INTO faculties(code,name) VALUES ('TEST_ONLY','Dữ liệu cần bảo toàn') RETURNING id"
            )
        )
        command.upgrade(migration_config(connection), "head")
        assert (
            connection.scalar(text("SELECT count(*) FROM faculties WHERE id=:id"), {"id": marker})
            == 1
        )
        assert connection.scalar(text("SELECT count(*) FROM roles")) == 8
        transaction.rollback()
    other.dispose()


@pytest.mark.integration
def test_readiness_requires_real_storage(client, monkeypatch):
    monkeypatch.setattr("app.modules.health.router.check_storage", lambda: False)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["error"]["details"] == {
        "database": True,
        "schema": True,
        "storage": False,
    }
