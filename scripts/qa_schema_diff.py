"""Compare a fresh PostgreSQL17 QA schema to the PG18 reference, rolling back DDL."""

import json
from pathlib import Path

from app.db.schema_verification import BASELINE_DIR, schema_snapshot
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

root = Path(__file__).resolve().parents[1]
env = dotenv_values(root / "tests/.runtime/qa.env")
assert env["POSTGRES_USER"] == "datn_test" and env["POSTGRES_DB"] == "datn_tests"
engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username="datn_test",
        password=env["POSTGRES_PASSWORD"],
        host="127.0.0.1",
        port=55433,
        database="datn_tests",
    ),
    hide_parameters=True,
)
with engine.connect() as conn:
    transaction = conn.begin()
    try:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM pg_tables WHERE schemaname='public'")
            )
            == 0
        )
        ddl = (
            (BASELINE_DIR / "DA.sql")
            .read_text(encoding="utf-8")
            .replace("\nBEGIN;", "", 1)
            .replace("\nCOMMIT;", "", 1)
        )
        conn.connection.driver_connection.execute(ddl, prepare=False)
        actual = schema_snapshot(conn)
        expected = json.loads(
            (BASELINE_DIR / "schema-manifest.json").read_text(encoding="utf-8")
        )
        for section in actual:
            if actual[section] != expected[section]:
                print("DIFF section:", section)
                before_rows = {
                    json.dumps(row, sort_keys=True) for row in expected[section]
                }
                after_rows = {
                    json.dumps(row, sort_keys=True) for row in actual[section]
                }
                print(
                    "Reference-only:",
                    len(before_rows - after_rows),
                    "QA-only:",
                    len(after_rows - before_rows),
                )
                for row in sorted(before_rows - after_rows)[:3]:
                    print("Reference-only example:", row)
                for row in sorted(after_rows - before_rows)[:3]:
                    print("QA-only example:", row)
    finally:
        transaction.rollback()
engine.dispose()
