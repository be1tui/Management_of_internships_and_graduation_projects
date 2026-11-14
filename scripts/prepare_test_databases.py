"""Create named empty test databases only, without DROP or production connections."""

import sys

import psycopg
from psycopg import sql

names = sys.argv[1:]
if not names or any(
    not n.startswith("datn_") or not n.replace("_", "").isalnum() for n in names
):
    raise SystemExit("Only datn_* test database names are accepted")
with psycopg.connect(
    "host=127.0.0.1 port=55432 user=datn_test dbname=postgres", autocommit=True
) as conn:
    for name in names:
        if not conn.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (name,)
        ).fetchone():
            conn.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(
                    sql.Identifier(name)
                )
            )
        print("Test DB ready:", name)
