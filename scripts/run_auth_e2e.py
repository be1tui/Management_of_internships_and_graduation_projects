"""Run the existing frontend against a real API/PG, rollback ALL browser data on exit.

Requires tests/e2e npm dependencies + installed Edge; uses isolated test cluster only.
"""

import os
import secrets
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
os.environ["DATABASE_URL"] = "postgresql+psycopg://datn_test@127.0.0.1:55432/datn_tests"
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["STORAGE_ACCESS_KEY"] = "test-only-storage"
os.environ["STORAGE_SECRET_KEY"] = secrets.token_urlsafe(32)
os.environ["COOKIE_SECURE"] = "false"
os.environ["WEB_ORIGIN"] = "http://127.0.0.1:3001"
os.environ["API_PROXY_TARGET"] = "http://127.0.0.1:8001"
os.environ["DATN_E2E_PASSWORD"] = "E2eTestOnly!" + secrets.token_hex(12)

from app.db.session import get_db
from app.main import create_app
from app.modules.auth.bootstrap import bootstrap_admin

engine = create_engine(os.environ["DATABASE_URL"], hide_parameters=True)
with engine.begin() as conn:
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.attributes["connection"] = conn
    command.upgrade(config, "head")


def wait_http(url):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            if urllib.request.urlopen(url, timeout=1).status == 200:
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError("Test server did not become ready: " + url)


with engine.connect() as connection:
    transaction = connection.begin()
    db = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    uid = bootstrap_admin(
        db, "e2e_admin", "e2e_admin@example.org", os.environ["DATN_E2E_PASSWORD"]
    )
    app = create_app()

    def override_db():
        # Serializes the shared connection for parallel browser requests; app services still commit savepoints.
        with lock:
            try:
                yield db
            finally:
                db.rollback()

    lock = threading.Lock()
    app.dependency_overrides[get_db] = override_db
    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=8001, access_log=False, log_level="warning"
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    log_path = ROOT / "tests/.runtime/e2e-vite.log"
    with log_path.open("w", encoding="utf-8") as log:
        vite = subprocess.Popen(
            [
                "node",
                "node_modules/vite/bin/vite.js",
                "--host",
                "127.0.0.1",
                "--port",
                "3001",
                "--strictPort",
            ],
            cwd=ROOT / "frontend",
            env=os.environ.copy(),
            stdout=log,
            stderr=log,
            creationflags=flags,
        )
        try:
            wait_http("http://127.0.0.1:8001/health/live")
            wait_http("http://127.0.0.1:3001")
            subprocess.run(
                ["node", "auth-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            assert (
                db.scalar(text("SELECT phone FROM users WHERE id=:uid"), {"uid": uid})
                == "0900123456"
            )
            print(
                "PASS PostgreSQL persisted browser profile mutation inside isolated outer transaction"
            )
        finally:
            vite.terminate()
            vite.wait(timeout=10)
            server.should_exit = True
            thread.join(timeout=10)
            db.close()
            transaction.rollback()
engine.dispose()
print("All E2E users/sessions/audit rolled back; production database untouched")
