"""Maintainer-only generator. Requires an empty, explicitly isolated reference DB.

Never run on app DB. Production migrations consume the committed manifest instead.
"""

import json
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.db.schema_verification import BASELINE_DIR, schema_snapshot

url = make_url(os.environ["TEST_DATABASE_URL"])
if url.username != "datn_test" or not url.database.startswith("datn_reference_"):
    raise RuntimeError("Cần user datn_test và DB datn_reference_* riêng, không dùng app DB")
engine = create_engine(url)
with engine.begin() as connection:
    if connection.scalar(text("SELECT count(*) FROM pg_tables WHERE schemaname='public'")):
        raise RuntimeError("Reference DB phải rỗng; không import lại")
    ddl = (BASELINE_DIR / "DA.sql").read_text(encoding="utf-8")
    ddl = ddl.replace("\nBEGIN;", "", 1).replace("\nCOMMIT;", "", 1)
    connection.connection.driver_connection.execute(ddl, prepare=False)
    snapshot = schema_snapshot(connection)
    assert len(snapshot["tables"]) == 57
    (BASELINE_DIR / "schema-manifest.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
print("Generated canonical manifest from isolated PostgreSQL reference; 57 tables")
