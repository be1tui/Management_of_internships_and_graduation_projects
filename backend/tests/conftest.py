import os
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from alembic import command

# Test-only credentials, never used by the application runtime.
os.environ.setdefault("JWT_SECRET", "test-only-secret-not-for-runtime-1234567890")
os.environ.setdefault("STORAGE_ACCESS_KEY", "test-storage")
os.environ.setdefault("STORAGE_SECRET_KEY", "test-only-storage-not-runtime")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("WEB_ORIGIN", "http://testserver")

from app.db.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
pytest_plugins = ["tests.test_auth"]


def migration_config(connection=None):
    config = Config(str(BACKEND / "alembic.ini"))
    if connection is not None:
        config.attributes["connection"] = connection
    return config


@pytest.fixture(scope="session")
def engine():
    value = os.environ.get("TEST_DATABASE_URL")
    if not value:
        pytest.skip("Cần TEST_DATABASE_URL trỏ DB datn_test riêng")
    url = make_url(value)
    if url.username != "datn_test" or not url.database.startswith("datn_"):
        pytest.fail("Từ chối dùng DB ngoài user datn_test/database datn_* trong kiểm thử")
    os.environ["DATABASE_URL"] = value
    engine = create_engine(url, hide_parameters=True)
    with engine.begin() as conn:
        command.upgrade(migration_config(conn), "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine):
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(db):
    app = create_app()
    if os.environ.get("DATN_TEST_RAISE") == "1":
        from sqlalchemy.exc import SQLAlchemyError

        async def reraise(request, exc):
            raise exc

        app.add_exception_handler(SQLAlchemyError, reraise)
        app.add_exception_handler(Exception, reraise)

    def override_db():
        try:
            yield db
        finally:
            db.rollback()

    app.dependency_overrides[get_db] = override_db
    with TestClient(
        app, raise_server_exceptions=os.environ.get("DATN_TEST_RAISE") == "1"
    ) as client:
        client.headers["X-DATN-CSRF"] = "1"
        yield client
