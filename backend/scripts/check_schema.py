"""Run from backend: python scripts/check_schema.py. Read-only catalog comparison."""

from app.db.schema_verification import verify_schema
from app.db.session import get_engine

with get_engine().connect() as connection:
    snapshot = verify_schema(connection)
    print(f"PASS: {len(snapshot['tables'])} bảng và toàn bộ catalog khớp baseline")
