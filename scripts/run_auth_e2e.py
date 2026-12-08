"""Run the existing frontend against a real API/PG, rollback ALL browser data on exit.

Requires tests/e2e npm dependencies + installed Edge; uses isolated test cluster only.
"""

import os
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import timedelta
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
test_url = make_url(
    os.environ.get(
        "TEST_DATABASE_URL", "postgresql+psycopg://datn_test@127.0.0.1:55432/datn_tests"
    )
)
if test_url.username != "datn_test" or not test_url.database.startswith("datn_"):
    raise RuntimeError("E2E chỉ chấp nhận database/user kiểm thử riêng")
os.environ["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
from dotenv import dotenv_values

qa_values = dotenv_values(ROOT / "tests/.runtime/qa.env")
assert qa_values["POSTGRES_USER"] == "datn_test"
os.environ["STORAGE_ENDPOINT"] = "127.0.0.1:19000"
os.environ["STORAGE_ACCESS_KEY"] = qa_values["MINIO_ROOT_USER"]
os.environ["STORAGE_SECRET_KEY"] = qa_values["MINIO_ROOT_PASSWORD"]
os.environ["STORAGE_BUCKET"] = "datn-file-tests"
os.environ["STORAGE_SECURE"] = "false"
os.environ["SCANNER_HOST"] = "127.0.0.1"
os.environ["SCANNER_PORT"] = "13310"
os.environ["COOKIE_SECURE"] = "false"
os.environ["WEB_ORIGIN"] = "http://127.0.0.1:3001"
os.environ["API_PROXY_TARGET"] = "http://127.0.0.1:8001"
os.environ["DATN_E2E_PASSWORD"] = "E2eTestOnly!" + secrets.token_hex(12)

from app.core.security import now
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
    # Test-only fixtures inside the outer rollback transaction.
    trainer = db.scalar(
        text(
            "INSERT INTO users(username,email,password_hash,status,email_verified_at) SELECT 'e2e_training','e2e_training@example.org',password_hash,'ACTIVE',now() FROM users WHERE id=:id RETURNING id"
        ),
        {"id": uid},
    )
    db.execute(
        text(
            "INSERT INTO user_roles(user_id,role_id) SELECT :uid,id FROM roles WHERE code='TRAINING'"
        ),
        {"uid": trainer},
    )
    db.execute(
        text("INSERT INTO user_settings(user_id) VALUES (:uid)"), {"uid": trainer}
    )
    student = db.scalar(
        text(
            "INSERT INTO users(username,email,status) VALUES ('e2e_student','e2e_student@example.org','INVITED') RETURNING id"
        )
    )
    db.commit()
    os.environ["DATN_E2E_START"] = now().date().isoformat()
    os.environ["DATN_E2E_END"] = (now() + timedelta(days=90)).date().isoformat()
    os.environ["DATN_E2E_DEADLINE"] = (now() + timedelta(days=10)).date().isoformat()
    # Actual local SMTP receiver for browser invitation tests; no external emails.
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.config import get_settings
    from tests.test_auth import SMTPHandler

    smtp_sink = socketserver.ThreadingTCPServer(("127.0.0.1", 0), SMTPHandler)
    smtp_sink.messages = []
    smtp_thread = threading.Thread(target=smtp_sink.serve_forever, daemon=True)
    smtp_thread.start()
    os.environ["SMTP_HOST"] = "127.0.0.1"
    os.environ["SMTP_PORT"] = str(smtp_sink.server_address[1])
    os.environ["SMTP_SECURITY"] = "NONE"
    os.environ["SMTP_USERNAME"] = ""
    os.environ["SMTP_PASSWORD"] = ""
    get_settings.cache_clear()
    from app.modules.files import scanner, storage

    s3 = storage.client()
    if not s3.bucket_exists(get_settings().storage_bucket):
        s3.make_bucket(get_settings().storage_bucket)
    assert scanner.command(b"PING") == "PONG"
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
            subprocess.run(
                ["node", "catalog-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            for table in ["faculties", "programs", "student_classes", "academic_terms"]:
                assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 1
            cls = db.scalar(
                text("SELECT id FROM student_classes WHERE code='E2E_CLASS'")
            )
            db.execute(
                text(
                    "INSERT INTO student_profiles(user_id,student_code,full_name,class_id) VALUES (:id,'E2E_SV','Tên, Sinh viên E2E',:class)"
                ),
                {"id": student, "class": cls},
            )
            db.commit()
            academic_result = subprocess.run(
                ["node", "academic-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                creationflags=flags,
            )
            assert academic_result.returncode == 0, academic_result.stderr
            assert (
                db.scalar(
                    text(
                        "SELECT count(*) FROM course_enrollments WHERE status='ACTIVE'"
                    )
                )
                == 1
            )
            assert (
                db.scalar(
                    text("SELECT count(*) FROM grading_policies WHERE status='ACTIVE'")
                )
                == 1
            )
            assert db.scalar(text("SELECT status FROM course_offerings")) == "ACTIVE"
            subprocess.run(
                ["node", "student-accounts-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            bulk = db.execute(
                text(
                    "SELECT u.status,u.password_hash,sp.student_code FROM users u JOIN student_profiles sp ON sp.user_id=u.id WHERE u.username='e2e_bulk_student'"
                )
            ).one()
            assert bulk == ("INVITED", None, "00077")
            assert len(smtp_sink.messages) == 1
            assert db.scalar(text("SELECT count(*) FROM course_enrollments")) == 1
            subprocess.run(
                ["node", "student-profiles-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            assert (
                db.scalar(
                    text(
                        "SELECT full_name FROM student_profiles WHERE student_code='00077'"
                    )
                )
                == "Họ tên đã đính chính E2E"
            )
            assert len(smtp_sink.messages) == 2
            subprocess.run(
                ["node", "staff-profiles-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            assert db.execute(
                text(
                    "SELECT staff_code,max_supervisions,expertise FROM staff_profiles WHERE user_id=:id"
                ),
                {"id": trainer},
            ).one() == ("000GV", 0, "Quản lý học vụ chính thức")
            assert len(smtp_sink.messages) == 2
            # More than the old 25-record API default to catch client-only pagination.
            for index in range(31):
                pager_id = db.scalar(
                    text(
                        "INSERT INTO users(username,email,status) VALUES (:name,:email,'INVITED') RETURNING id"
                    ),
                    {
                        "name": f"pager_{index:02}",
                        "email": f"pager_{index:02}@example.org",
                    },
                )
                db.execute(
                    text(
                        "INSERT INTO user_roles(user_id,role_id) SELECT :id,id FROM roles WHERE code='STUDENT'"
                    ),
                    {"id": pager_id},
                )
                db.execute(
                    text(
                        "INSERT INTO audit_logs(actor_id,entity,entity_id,action) VALUES (:actor,'users',:id,:action)"
                    ),
                    {"actor": uid, "id": pager_id, "action": f"QA_PAGE_{index:02}"},
                )
            db.commit()
            subprocess.run(
                ["node", "admin-pagination-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            subprocess.run(
                ["node", "admin-access-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            assert len(smtp_sink.messages) == 3
            invited_id = db.scalar(
                text("SELECT id FROM users WHERE username='e2e_invited_staff'")
            )
            assert (
                db.scalar(
                    text("SELECT status FROM users WHERE id=:id"), {"id": invited_id}
                )
                == "INVITED"
            )
            assert (
                db.scalar(
                    text(
                        "SELECT count(*) FROM notifications WHERE recipient_id=:id AND type='ACCOUNT_ROLES_CHANGED'"
                    ),
                    {"id": invited_id},
                )
                == 4
            )
            import httpx
            from tests.test_auth import email_token

            activation = httpx.post(
                "http://127.0.0.1:8001/api/v1/auth/accept-invitation",
                json={
                    "token": email_token(smtp_sink.messages),
                    "new_password": os.environ["DATN_E2E_PASSWORD"],
                },
                headers={"X-DATN-CSRF": "1", "Origin": os.environ["WEB_ORIGIN"]},
            )
            assert activation.status_code == 200, activation.status_code
            subprocess.run(
                ["node", "invited-login-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            assert (
                db.scalar(
                    text(
                        "SELECT count(*) FROM notifications WHERE recipient_id=:id AND read_at IS NOT NULL"
                    ),
                    {"id": invited_id},
                )
                == 4
            )
            print(
                "PASS PostgreSQL persisted browser profile mutation inside isolated outer transaction"
            )
            activation = httpx.post(
                "http://127.0.0.1:8001/api/v1/auth/accept-invitation",
                json={
                    "token": email_token(smtp_sink.messages[:2]),
                    "new_password": os.environ["DATN_E2E_PASSWORD"],
                },
                headers={"X-DATN-CSRF": "1", "Origin": os.environ["WEB_ORIGIN"]},
            )
            assert activation.status_code == 200, activation.status_code
            from tests.test_files import pdf

            pdf_path = ROOT / "tests/.runtime/e2e-cv.pdf"
            pdf_path.write_bytes(pdf())
            os.environ["DATN_E2E_CV_PATH"] = str(pdf_path)
            subprocess.run(
                ["node", "student-cvs-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                check=True,
                creationflags=flags,
            )
            assert db.scalar(text("SELECT count(*) FROM student_cvs")) == 1
            assert db.scalar(text("SELECT status FROM files")) == "READY"
            # Extend the official student through existing eligibility/enrollment APIs.
            origin_headers = {"X-DATN-CSRF": "1", "Origin": os.environ["WEB_ORIGIN"]}
            with httpx.Client(
                base_url="http://127.0.0.1:8001", headers=origin_headers
            ) as academic_client:
                auth = academic_client.post(
                    "/api/v1/auth/login",
                    json={
                        "identifier": "e2e_training",
                        "password": os.environ["DATN_E2E_PASSWORD"],
                    },
                )
                assert auth.status_code == 200
                academic_client.headers["Authorization"] = (
                    "Bearer " + auth.json()["data"]["access_token"]
                )
                with lock:
                    offering_id = str(
                        db.scalar(text("SELECT id FROM course_offerings"))
                    )
                for path, rows in [
                    (
                        "eligibility/import",
                        [
                            {
                                "student_code": "00077",
                                "status": "APPROVED",
                                "reason": "Nguồn học vụ chính thức trong kiểm thử E2E",
                            }
                        ],
                    ),
                    ("enrollments/import", [{"student_code": "00077"}]),
                ]:
                    body = {"offering_id": offering_id, "rows": rows, "mode": "PREVIEW"}
                    preview = academic_client.post(
                        "/api/v1/academic/" + path, json=body
                    )
                    assert (
                        preview.status_code == 200
                        and preview.json()["data"]["error_count"] == 0
                    )
                    committed = academic_client.post(
                        "/api/v1/academic/" + path,
                        json={
                            **body,
                            "mode": "COMMIT",
                            "preview_token": preview.json()["data"]["preview_token"],
                        },
                    )
                    assert committed.status_code == 200, committed.status_code
            # Test-only faculty actor; never inserted into the normal runtime database.
            with lock:
                faculty_actor = db.scalar(
                    text("""INSERT INTO users(username,email,password_hash,status,email_verified_at)
                    SELECT 'e2e_external_faculty','e2e_external_faculty@example.org',password_hash,'ACTIVE',now() FROM users WHERE id=:id RETURNING id"""),
                    {"id": uid},
                )
                db.execute(
                    text("""INSERT INTO user_roles(user_id,role_id,faculty_id,offering_id)
                    SELECT :uid,r.id,o.faculty_id,o.id FROM roles r CROSS JOIN course_offerings o WHERE r.code='FACULTY'"""),
                    {"uid": faculty_actor},
                )
                db.commit()
            external_result = subprocess.run(
                ["node", "external-company-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                capture_output=True,
                check=False,
                text=True,
                encoding="utf-8",
                creationflags=flags,
            )
            (ROOT / "tests/.runtime/external-company-browser.log").write_text(
                external_result.stdout + external_result.stderr, encoding="utf-8"
            )
            assert external_result.returncode == 0, (
                "See tests/.runtime/external-company-browser.log"
            )
            with lock:
                assert (
                    db.scalar(
                        text(
                            "SELECT count(*) FROM internship_placements WHERE status='ACTIVE' AND source='EXTERNAL'"
                        )
                    )
                    == 1
                )
                assert db.scalar(text("SELECT count(*) FROM enterprise_members")) == 0
                assert (
                    db.scalar(text("SELECT count(*) FROM enterprise_partnerships")) == 0
                )
            assert len(smtp_sink.messages) == 3
            submission_result = subprocess.run(
                ["node", "internship-submission-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                capture_output=True,
                check=False,
                text=True,
                encoding="utf-8",
                creationflags=flags,
            )
            (ROOT / "tests/.runtime/internship-submission-browser.log").write_text(
                submission_result.stdout + submission_result.stderr, encoding="utf-8"
            )
            assert submission_result.returncode == 0, (
                "See tests/.runtime/internship-submission-browser.log"
            )
            with lock:
                assert list(
                    db.scalars(
                        text(
                            "SELECT status FROM internship_submissions ORDER BY version"
                        )
                    )
                ) == ["CHANGES_REQUESTED", "VERIFIED"]
                assert (
                    db.scalar(
                        text(
                            "SELECT count(*) FROM company_evaluations WHERE status='PENDING' AND score IS NULL"
                        )
                    )
                    == 2
                )
                assert db.scalar(text("SELECT count(*) FROM internship_grades")) == 0
                assert db.scalar(text("SELECT count(*) FROM final_grades")) == 0
            assert len(smtp_sink.messages) == 3
            verification_result = subprocess.run(
                ["node", "company-verification-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                capture_output=True,
                check=False,
                text=True,
                encoding="utf-8",
                creationflags=flags,
            )
            (ROOT / "tests/.runtime/company-verification-browser.log").write_text(
                verification_result.stdout + verification_result.stderr,
                encoding="utf-8",
            )
            assert verification_result.returncode == 0, (
                "See tests/.runtime/company-verification-browser.log"
            )
            with lock:
                assert (
                    db.scalar(
                        text(
                            "SELECT count(*) FROM company_evaluations WHERE status='VERIFIED' AND score=0"
                        )
                    )
                    == 1
                )
                assert (
                    db.scalar(
                        text(
                            "SELECT count(*) FROM company_evaluations WHERE status='PENDING' AND score IS NULL"
                        )
                    )
                    == 1
                )
                assert db.scalar(text("SELECT count(*) FROM internship_grades")) == 0
                assert db.scalar(text("SELECT count(*) FROM final_grades")) == 0
            assert len(smtp_sink.messages) == 3
            grade_result = subprocess.run(
                ["node", "internship-grade-approval-smoke.mjs"],
                cwd=ROOT / "tests/e2e",
                env=os.environ.copy(),
                capture_output=True,
                check=False,
                text=True,
                encoding="utf-8",
                creationflags=flags,
            )
            (ROOT / "tests/.runtime/internship-grade-approval-browser.log").write_text(
                grade_result.stdout + grade_result.stderr, encoding="utf-8"
            )
            assert grade_result.returncode == 0, (
                "See tests/.runtime/internship-grade-approval-browser.log"
            )
            with lock:
                assert (
                    db.scalar(
                        text(
                            "SELECT count(*) FROM internship_grades WHERE status='APPROVED' AND score=0"
                        )
                    )
                    == 1
                )
                assert (
                    db.scalar(
                        text(
                            "SELECT count(*) FROM approval_events WHERE entity_type='internship_grades'"
                        )
                    )
                    == 1
                )
                assert db.scalar(text("SELECT count(*) FROM final_grades")) == 0
                assert (
                    db.scalar(text("SELECT status FROM internship_placements"))
                    == "ACTIVE"
                )
            assert len(smtp_sink.messages) == 3
        finally:
            vite.terminate()
            vite.wait(timeout=10)
            server.should_exit = True
            thread.join(timeout=10)
            smtp_sink.shutdown()
            smtp_sink.server_close()
            smtp_thread.join(timeout=2)
            try:
                for key in db.scalars(text("SELECT object_key FROM files")):
                    s3.remove_object(get_settings().storage_bucket, key)
            finally:
                db.close()
                transaction.rollback()
engine.dispose()
print("All E2E users/sessions/audit rolled back; production database untouched")
