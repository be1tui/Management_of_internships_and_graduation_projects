"""Baseline 57 bảng nguyên bản DA.sql, adoption chỉ sau kiểm catalog chính xác."""

import re

from sqlalchemy import text

from alembic import op
from app.db.schema_verification import BASELINE_DIR, verify_schema

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    tables = (
        connection.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'"
            )
        )
        .scalars()
        .all()
    )
    if tables:
        verify_schema(connection, manifest_name="da-baseline-manifest.json")
        return
    # Retain order, extensions, constraints, functions, DO blocks and role-only seed.
    # Alembic owns the transaction; strip only the outer transaction directives.
    ddl = (BASELINE_DIR / "DA.sql").read_text(encoding="utf-8")
    ddl = re.sub(r"(?m)^BEGIN;\s*$", "", ddl, count=1)
    ddl = re.sub(r"(?m)^COMMIT;\s*$", "", ddl, count=1)
    with connection.connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)
    verify_schema(connection, manifest_name="da-baseline-manifest.json")


def downgrade():
    raise RuntimeError(
        "Không xóa baseline. Khôi phục bằng backup đã kiểm chứng, không tự DROP bảng"
    )
