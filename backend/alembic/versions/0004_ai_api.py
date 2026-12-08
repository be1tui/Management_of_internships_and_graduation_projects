"""API idempotency, version binding and report export/retry audit."""

from pathlib import Path

from alembic import op

revision = "0004_ai_api"
down_revision = "0003_ai_worker"
branch_labels = None
depends_on = None


def upgrade():
    ddl = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)


def downgrade():
    raise RuntimeError("Tắt API AI và giữ dữ liệu. Không xóa nền tảng audit khi rollback.")
