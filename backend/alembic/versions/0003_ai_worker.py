"""Persist worker heartbeat and the authority delegated when a job is enqueued."""

from alembic import op

revision = "0003_ai_worker"
down_revision = "0002_ai_corpus"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE ai.jobs
            ADD COLUMN request_session_id uuid REFERENCES public.auth_sessions(id),
            ADD COLUMN request_authz_version integer,
            ADD COLUMN dependency_deadline timestamptz,
            ADD COLUMN progress text CHECK (progress IN ('CLAIMED','READING','PARSING','RETRIEVING','ALIGNING','FINALIZING')),
            ADD CONSTRAINT job_session_pair CHECK (
                (request_session_id IS NULL)=(request_authz_version IS NULL)
                AND (request_session_id IS NULL OR requested_by IS NOT NULL)),
            ADD CONSTRAINT job_dependency_expiry CHECK (
                dependency_deadline IS NULL OR depends_on IS NOT NULL)
    """)
    op.execute("""
        CREATE TABLE ai.worker_heartbeat (
            worker_id uuid PRIMARY KEY,
            state text NOT NULL CHECK (state IN ('IDLE','BUSY','STOPPING')),
            heartbeat_at timestamptz NOT NULL
        )
    """)


def downgrade():
    raise RuntimeError("Tắt worker và giữ dữ liệu. Quy trình phục hồi cần backup QA đã kiểm chứng.")
