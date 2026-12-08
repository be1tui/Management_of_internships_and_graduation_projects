"""Create the AI schema without altering the public baseline."""

from pathlib import Path

from alembic import op

revision = "0002_ai_corpus"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade():
    ddl = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)


def downgrade():
    raise RuntimeError(
        "Migration AI không tự xóa dữ liệu. Tắt flag hoặc khôi phục backup đã kiểm chứng."
    )
