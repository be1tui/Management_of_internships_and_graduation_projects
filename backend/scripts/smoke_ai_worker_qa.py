"""Run one real INDEX job in the QA worker container and roll back its fixture."""

import hashlib
import io
import json
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from docx import Document
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.permissions import Principal
from app.db.session import get_engine
from app.modules.ai.corpus import Corpus, Grant, require_qa
from app.modules.ai.jobs import Jobs
from app.modules.ai.parser_socket import SocketParser
from app.modules.ai.worker import Worker
from app.modules.files import service, storage
from app.modules.files.validation import MIMES


def main():
    if os.environ.get("DATN_AI_WORKER_QA") != "1":
        raise RuntimeError("QA container required")
    code = "qa-" + uuid4().hex[:10]
    doc = Document()
    doc.add_paragraph(" ".join(("Tai", "lieu", "tu", "tao", "kiem", "thu", "worker", "qa", code)))
    output = io.BytesIO()
    doc.save(output)
    data = output.getvalue()
    expiry = datetime.now(UTC) + timedelta(minutes=5)
    os.environ.update(
        AI_PLAGIARISM_ENABLED="true",
        AI_PARSER_QA_CHECKSUMS=json.dumps([hashlib.sha256(data).hexdigest()]),
        AI_PARSER_QA_EXPIRES_AT=expiry.isoformat(),
    )

    object_key = None
    engine = get_engine()
    try:
        with engine.connect() as connection, connection.begin() as outer:
            sessions = sessionmaker(bind=connection, join_transaction_mode="create_savepoint")
            with sessions() as db:
                require_qa(db)
                assert not db.scalar(
                    text("SELECT 1 FROM ai.jobs WHERE status IN ('QUEUED','RUNNING') LIMIT 1")
                )
                user = db.scalar(
                    text("""
                    INSERT INTO public.users(email,username,status,password_hash)
                    VALUES (:email,:code,'ACTIVE','unused-by-smoke') RETURNING id
                """),
                    {"code": code, "email": code + "@example.invalid"},
                )
                faculty = db.scalar(
                    text("""
                    INSERT INTO public.faculties(code,name) VALUES (:code,'Fixture QA') RETURNING id
                """),
                    {"code": code},
                )
                db.execute(
                    text("""
                    INSERT INTO public.user_roles(user_id,role_id,faculty_id)
                    SELECT :user,id,:faculty FROM public.roles WHERE code='FACULTY'
                """),
                    {"user": user, "faculty": faculty},
                )
                session_id = db.scalar(
                    text("""
                    INSERT INTO public.auth_sessions(user_id,refresh_token_hash,expires_at)
                    VALUES (:user,:digest,:expiry) RETURNING id
                """),
                    {
                        "user": user,
                        "digest": hashlib.sha256(code.encode()).hexdigest(),
                        "expiry": expiry,
                    },
                )
                db.commit()
                actor = Principal(user, session_id, 1, [])
                file = service.upload(db, actor, "worker-qa.docx", MIMES[".docx"], data, "REPORT")
                object_key = db.scalar(
                    text("SELECT object_key FROM public.files WHERE id=:id"), {"id": file["id"]}
                )
                assert file["status"] == "READY" and file["scanned_at"]
                source = Corpus(db, actor, uuid4()).add_seed(
                    faculty, None, file["id"], Grant(code, expiry)
                )
                job = Jobs(db).enqueue_index(actor, source, code)
                db.commit()
            assert Worker(sessions, SocketParser()).run_once()
            with sessions() as db:
                job_result = db.execute(
                    text("""
                    SELECT j.status,d.index_status,d.active,count(c.chunk_index)
                    FROM ai.jobs j JOIN ai.documents d ON d.id=j.document_id
                    LEFT JOIN ai.document_chunks c ON c.document_id=d.id AND c.index_revision=d.published_revision
                    WHERE j.id=:job GROUP BY j.status,d.index_status,d.active
                """),
                    {"job": job},
                ).one()
                assert job_result == ("SUCCEEDED", "READY", True, 1)
            outer.rollback()
        print("PASS QA PostgreSQL, MinIO, ClamAV, Unix socket parser, index publish and rollback")
    finally:
        if object_key:
            storage.remove(object_key)
        engine.dispose()


if __name__ == "__main__":
    main()
