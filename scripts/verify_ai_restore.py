"""QA-only recovery drill. Each run creates two new, isolated synthetic databases."""

import hashlib
import io
import subprocess
from uuid import uuid4

from alembic import command
from alembic.config import Config
from app.db.schema_verification import verify_schema
from minio import Minio
from minio.error import MinioException
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from urllib3.exceptions import HTTPError

from scripts.verify_backup_restore import ROOT, VALUES


def docker_pg(*args, data=None):
    return subprocess.run(
        ["docker", "exec", "-i", "datn-qa-db-1", *args],
        input=data,
        capture_output=True,
        check=True,
        timeout=120,
    ).stdout


def engine(database):
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            username="datn_test",
            password=VALUES["POSTGRES_PASSWORD"],
            host="127.0.0.1",
            port=55433,
            database=database,
        ),
        hide_parameters=True,
    )


def migrate(connection):
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
    return verify_schema(connection)


def fixture(connection, object_key, data):
    checksum = hashlib.sha256(data).hexdigest()
    actor = connection.scalar(
        text("""
        INSERT INTO public.users(email,username)
        VALUES ('restore-fixture@example.invalid','restore-fixture') RETURNING id
    """)
    )
    faculty = connection.scalar(
        text("""
        INSERT INTO public.faculties(code,name)
        VALUES ('QA_RESTORE','Khoa kiểm thử phục hồi') RETURNING id
    """)
    )
    scope = connection.scalar(
        text("""
        INSERT INTO ai.corpus_revisions(scope,faculty_id,revision)
        VALUES ('CORPUS_HISTORICAL',:faculty,1) RETURNING id
    """),
        {"faculty": faculty},
    )
    file_id = connection.scalar(
        text("""
        INSERT INTO public.files(owner_id,object_key,sha256,mime_type,size_bytes,status,scanned_at)
        VALUES (:actor,:key,:checksum,'application/pdf',:size,'READY',now()) RETURNING id
    """),
        {"actor": actor, "key": object_key, "checksum": checksum, "size": len(data)},
    )
    document = connection.scalar(
        text("""
        INSERT INTO ai.documents(source_type,scope_id,seed_file_id,checksum,processing_basis,
                policy_revision,evidence_ref,confidentiality,expires_at)
        VALUES ('CORPUS_SEED',:scope,:file,:checksum,'QA_FIXTURE','synthetic-qa-v1',
                'RECOVERY_TEST','INTERNAL',now()+interval '1 hour') RETURNING id
    """),
        {"scope": scope, "file": file_id, "checksum": checksum},
    )
    connection.execute(
        text("INSERT INTO ai.document_index_revisions VALUES (:id,1)"), {"id": document}
    )
    connection.execute(
        text("""
        INSERT INTO ai.document_chunks(document_id,index_revision,chunk_index,block_id,
           token_start,token_end,char_start,char_end,original_text,normalized_text,unaccented_text,token_mapping)
        VALUES (:id,1,0,'p1/b0',0,1,0,3,'tai','tai','tai','[[0,3]]')
    """),
        {"id": document},
    )
    connection.execute(
        text("""
        UPDATE ai.documents SET index_status='READY',active=true,published_revision=1 WHERE id=:id
    """),
        {"id": document},
    )
    return {
        "id": document,
        "actor": actor,
        "scope": scope,
        "file": file_id,
        "request": uuid4(),
    }


def replay(connection, marker, revoked_at):
    changed = connection.execute(
        text("""
        UPDATE ai.documents SET index_status='REVOKED',active=false,revoked_at=:revoked
        WHERE id=:id AND scope_id=:scope AND revoked_at IS NULL
    """),
        {**marker, "revoked": revoked_at},
    )
    if changed.rowcount:
        connection.execute(
            text("UPDATE ai.corpus_revisions SET revision=revision+1 WHERE id=:scope"),
            marker,
        )
        connection.execute(
            text("""
            INSERT INTO ai.audit_events(actor_id,object_id,scope_id,action,reason_code,request_id)
            VALUES (:actor,:id,:scope,'SOURCE_REVOKED','QA_RECOVERY_REPLAY',:request)
        """),
            marker,
        )


def state(connection, marker):
    return connection.execute(
        text("""
        SELECT d.active,d.index_status,s.revision,f.status FROM ai.documents d
        JOIN ai.corpus_revisions s ON d.scope_id=s.id
        JOIN public.files f ON f.id=d.seed_file_id WHERE d.id=:id
    """),
        marker,
    ).one()


def read_object(storage, bucket, key):
    response = storage.get_object(bucket, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def pdf_fixture():
    data = io.BytesIO()
    pdf = Canvas(data, invariant=True)
    pdf.drawString(30, 500, "tai")
    pdf.save()
    return data.getvalue()


def main():
    suffix = uuid4().hex[:10]
    source_name = f"datn_ai_recovery_src_{suffix}"
    restore_name = f"datn_ai_recovery_dst_{suffix}"
    buckets = (f"datn-ai-recovery-src-{suffix}", f"datn-ai-recovery-dst-{suffix}")
    key = "private/phase8-recovery-fixture.pdf"
    data = pdf_fixture()
    storage = Minio(
        "127.0.0.1:19000",
        access_key=VALUES["MINIO_ROOT_USER"],
        secret_key=VALUES["MINIO_ROOT_PASSWORD"],
        secure=False,
    )
    created_databases = []
    created_buckets = []
    source, restored = engine(source_name), engine(restore_name)
    try:
        for name in (source_name, restore_name):
            docker_pg("createdb", "-U", "datn_test", "-T", "template0", name)
            created_databases.append(name)
        for bucket in buckets:
            storage.make_bucket(bucket)
            created_buckets.append(bucket)
        storage.put_object(
            buckets[0], key, io.BytesIO(data), len(data), "application/pdf"
        )
        with source.begin() as connection:
            original_schema = migrate(connection)
            marker = fixture(connection, key, data)
        with restored.begin() as connection:
            assert migrate(connection) == original_schema
        archive = docker_pg(
            "pg_dump",
            "-U",
            "datn_test",
            "-Fc",
            "--data-only",
            "--exclude-table=public.alembic_version",
            source_name,
        )
        object_backup = read_object(storage, buckets[0], key)
        assert hashlib.sha256(object_backup).digest() == hashlib.sha256(data).digest()
        with source.begin() as connection:
            revoked_at = connection.scalar(text("SELECT clock_timestamp()"))
            replay(connection, marker, revoked_at)
        # Replace only the eight generated role rows in the newly created destination.
        # This restore must preserve source IDs, including role references.
        docker_pg(
            "psql",
            "-U",
            "datn_test",
            "-d",
            restore_name,
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            "DELETE FROM public.roles",
        )
        docker_pg(
            "pg_restore",
            "-U",
            "datn_test",
            "--data-only",
            "--single-transaction",
            "--disable-triggers",
            "--exit-on-error",
            "-d",
            restore_name,
            data=archive,
        )
        storage.put_object(
            buckets[1],
            key,
            io.BytesIO(object_backup),
            len(object_backup),
            "application/pdf",
        )
        with restored.begin() as connection:
            assert migrate(connection) == original_schema
            assert state(connection, marker) == (True, "READY", 1, "READY")
            # A read barrier keeps the scratch destination offline until journal replay finishes.
            replay(connection, marker, revoked_at)
            replay(connection, marker, revoked_at)
            assert state(connection, marker) == (False, "REVOKED", 2, "READY")
            restored_file = connection.execute(
                text(
                    "SELECT object_key,sha256,size_bytes FROM public.files WHERE id=:file"
                ),
                marker,
            ).one()
            restored_content = read_object(
                storage, buckets[1], restored_file.object_key
            )
            assert len(restored_content) == restored_file.size_bytes
            assert hashlib.sha256(restored_content).hexdigest() == restored_file.sha256
            assert (
                connection.scalar(
                    text("""
                SELECT count(*) FROM ai.audit_events WHERE object_id=:id AND action='SOURCE_REVOKED'
            """),
                    marker,
                )
                == 1
            )
        print(
            "PASS catalog 57 bảng, PostgreSQL restore, MinIO SHA-256 và áp lại revoke hai lần"
        )
    finally:
        source.dispose()
        restored.dispose()
        cleanup_errors = []
        for bucket in created_buckets:
            try:
                storage.remove_object(bucket, key)
                storage.remove_bucket(bucket)
            except (MinioException, HTTPError, OSError):
                cleanup_errors.append(bucket)
        for name in created_databases:
            try:
                docker_pg("dropdb", "-U", "datn_test", name)
            except subprocess.SubprocessError:
                cleanup_errors.append(name)
        if cleanup_errors:
            raise RuntimeError(f"Không dọn được tài nguyên fixture: {cleanup_errors}")


if __name__ == "__main__":
    main()
