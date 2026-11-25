"""Browser QA with the real Vite, API, PostgreSQL, storage, scanner and parser."""

import hashlib
import json
import os
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import pytest
import uvicorn
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_db
from app.main import create_app
from tests.test_academic import post
from tests.test_ai_api import enqueue_seed, similarity_fixture, worker_for  # noqa: F401
from tests.test_auth import PASSWORD, login
from tests.test_files import pdf
from tests.test_thesis_submissions_review import (  # noqa: F401
    assigned_setup,
    assigned_setup_fixture,
    file_services,
    file_services_fixture,
    school,
    school_fixture,
    thesis_setup,
    thesis_setup_fixture,
)

ROOT = Path(__file__).resolve().parents[2]
WEB = "http://127.0.0.1:3007"
API = "http://127.0.0.1:8007"


def wait_http(url):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.2)
    pytest.fail(f"Server QA chưa sẵn sàng: {url}")


@pytest.mark.skipif(
    os.environ.get("DATN_AI_BROWSER_QA") != "1" or os.environ.get("DATN_AI_PARSER_QA") != "1",
    reason="requires real browser and isolated Docker parser",
)
def test_similarity_browser(client, db, similarity_fixture, create_user, monkeypatch, tmp_path):  # noqa: F811
    setup, assignment, offering, faculty, _, _, content = similarity_fixture
    blank_pdf = pdf()
    pdf_fixture = tmp_path / "trang-khong-co-van-ban.pdf"
    pdf_fixture.write_bytes(blank_pdf)
    monkeypatch.setenv(
        "AI_PARSER_QA_CHECKSUMS",
        json.dumps([hashlib.sha256(item).hexdigest() for item in (content, blank_pdf)]),
    )
    enqueue_seed(client, similarity_fixture)
    worker = worker_for(db)
    assert worker.run_once()
    trainer = setup["school"]["trainer"]
    reviewer = create_user("REVIEWER", faculty=faculty)
    panel_user = create_user("PANEL", faculty=faculty)
    admin = create_user("ADMIN")
    enterprise = create_user("ENTERPRISE")
    db.execute(
        text("""
        INSERT INTO user_roles(user_id,role_id)
        SELECT :actor,id FROM roles WHERE code='TRAINING'
    """),
        {"actor": setup["faculty"]["id"]},
    )
    db.commit()
    login(client, trainer)
    for code, actor in (("QA7REVIEWER", reviewer), ("QA7PANEL", panel_user)):
        post(
            client,
            "staff",
            {
                "user_id": str(actor["id"]),
                "staff_code": code,
                "full_name": code,
                "faculty_id": faculty,
                "reason": "Hồ sơ tổng hợp cho kiểm thử Phase 7",
            },
        )
    panel = db.scalar(
        text("""
        INSERT INTO public.defense_panels(offering_id,name,session_at,status)
        VALUES (:offering,'Hội đồng QA',now()+interval '1 day','CONFIRMED') RETURNING id
    """),
        {"offering": offering},
    )
    db.execute(
        text("""
        INSERT INTO public.panel_members(panel_id,staff_id,role) VALUES (:panel,:staff,'CHAIR')
    """),
        {"panel": panel, "staff": panel_user["id"]},
    )
    db.commit()

    monkeypatch.setenv("WEB_ORIGIN", WEB)
    get_settings.cache_clear()
    lock = threading.Lock()
    stop = threading.Event()
    failures = []
    app = create_app()

    def provide_db():
        with lock:
            try:
                yield db
            finally:
                db.rollback()

    def run_worker():
        try:
            while not stop.wait(0.25):
                with lock:
                    worker.run_once()
        except Exception as error:
            failures.append(error)

    app.dependency_overrides[get_db] = provide_db
    config = uvicorn.Config(app, host="127.0.0.1", port=8007, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, daemon=True)
    worker_thread = threading.Thread(target=run_worker, daemon=True)
    fixture = tmp_path / "baocao-phase7.docx"
    fixture.write_bytes(content)
    # The browser child needs only test actors and endpoints. Storage/DB credentials stay in Python.
    env = {
        key: os.environ[key]
        for key in (
            "PATH",
            "SYSTEMROOT",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "PROGRAMFILES",
            "PROGRAMFILES(X86)",
            "PROGRAMW6432",
        )
        if key in os.environ
    }
    env.update(
        {
            "API_PROXY_TARGET": API,
            "DISABLE_HMR": "true",
            "QA_WEB": WEB,
            "QA_FILE": str(fixture),
            "QA_PDF": str(pdf_fixture),
            "QA_PASSWORD": PASSWORD,
            "QA_ASSIGNMENT": assignment,
            "QA_OFFERING": offering,
            "QA_REVIEWER_ID": str(reviewer["id"]),
            "QA_PANEL_ID": str(panel),
            "QA_STUDENT": setup["student"]["username"],
            "QA_ADVISOR": setup["advisor1"]["username"],
            "QA_FACULTY": setup["faculty"]["username"],
            "QA_REVIEWER": reviewer["username"],
            "QA_PANEL": panel_user["username"],
            "QA_TRAINING": trainer["username"],
            "QA_ADMIN": admin["username"],
            "QA_ENTERPRISE": enterprise["username"],
        }
    )
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    server_thread.start()
    worker_thread.start()
    try:
        with (tmp_path / "vite.log").open("w+", encoding="utf-8") as log:
            vite = subprocess.Popen(
                [
                    "node",
                    "node_modules/vite/bin/vite.js",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "3007",
                    "--strictPort",
                ],
                cwd=ROOT / "frontend",
                env=env,
                stdout=log,
                stderr=log,
                creationflags=flags,
            )
            try:
                wait_http(API + "/health/live")
                wait_http(WEB)
                result = subprocess.run(
                    ["node", "similarity-smoke.mjs"],
                    cwd=ROOT / "tests/e2e",
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=190,
                    creationflags=flags,
                )
                print(result.stdout)
                assert result.returncode == 0, result.stderr
            except Exception:
                log.seek(0)
                print(log.read())
                raise
            finally:
                vite.terminate()
                vite.wait(timeout=10)
    finally:
        stop.set()
        worker_thread.join(timeout=45)
        server.should_exit = True
        server_thread.join(timeout=15)
        get_settings.cache_clear()
    assert not failures, failures
    assert not worker_thread.is_alive() and not server_thread.is_alive()
    assert set(db.scalars(text("SELECT DISTINCT action_type FROM ai.similarity_reviews"))) == {
        "STUDENT_EXPLANATION",
        "ADVISOR_COMMENT",
        "REVIEWER_COMMENT",
        "FACULTY_CONCLUSION",
    }
