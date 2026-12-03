"""Canonical PostgreSQL catalog comparison, including triggers/functions, without writes."""

import json
from pathlib import Path

from sqlalchemy import text

BASELINE_DIR = Path(__file__).resolve().parents[2] / "alembic/baseline"
EXPECTED_ROLES = {
    "ADMIN",
    "TRAINING",
    "FACULTY",
    "ADVISOR",
    "REVIEWER",
    "PANEL",
    "STUDENT",
    "ENTERPRISE",
}

QUERIES = {
    "tables": """SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND c.relkind IN ('r','p') AND c.relname <> 'alembic_version'
        ORDER BY c.relname""",
    "columns": """SELECT c.relname, a.attname, a.attnum, format_type(a.atttypid,a.atttypmod),
        a.attnotnull, pg_get_expr(d.adbin,d.adrelid), a.attidentity, a.attgenerated,
        co.collname
        FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
        LEFT JOIN pg_collation co ON co.oid=a.attcollation
        WHERE n.nspname='public' AND c.relkind IN ('r','p') AND c.relname <> 'alembic_version'
        AND a.attnum>0 AND NOT a.attisdropped ORDER BY c.relname,a.attnum""",
    # PG18 also records NOT NULL in pg_constraint (contype=n); PG17 does not.
    # The columns section above verifies attnotnull on BOTH versions, without
    # weakening any physical NOT NULL, CHECK, FK, UNIQUE or exclusion constraint.
    "constraints": """SELECT c.relname, con.conname, con.contype, con.condeferrable,
        con.condeferred, con.convalidated, pg_get_constraintdef(con.oid, true)
        FROM pg_constraint con JOIN pg_class c ON c.oid=con.conrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND c.relname <> 'alembic_version' AND con.contype <> 'n'
        ORDER BY c.relname,con.conname""",
    "indexes": """SELECT tablename,indexname,indexdef FROM pg_indexes
        WHERE schemaname='public' AND tablename <> 'alembic_version' ORDER BY tablename,indexname""",
    "triggers": """SELECT c.relname,t.tgname,t.tgenabled,pg_get_triggerdef(t.oid,true)
        FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='public' AND NOT t.tgisinternal ORDER BY c.relname,t.tgname""",
    "functions": """SELECT p.proname, pg_get_function_identity_arguments(p.oid), pg_get_functiondef(p.oid)
        FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname='public' AND p.prokind='f'
        AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid='pg_proc'::regclass
            AND d.objid=p.oid AND d.deptype='e')
        ORDER BY p.proname,pg_get_function_identity_arguments(p.oid)""",
    "extensions": """SELECT extname FROM pg_extension
        WHERE extname IN ('pgcrypto','citext','btree_gist') ORDER BY extname""",
    "policies": """SELECT tablename,policyname,permissive,roles::text,cmd,qual,with_check
        FROM pg_policies WHERE schemaname='public' ORDER BY tablename,policyname""",
}


def schema_snapshot(connection):
    # Both schema creation and comparison must use the same name qualification.
    connection.execute(text("SET LOCAL search_path TO public"))
    return {
        name: [list(row) for row in connection.execute(text(query))]
        for name, query in QUERIES.items()
    }


def verify_schema(connection, manifest_name: str = "schema-manifest.json"):
    expected = json.loads((BASELINE_DIR / manifest_name).read_text(encoding="utf-8"))
    actual = schema_snapshot(connection)
    mismatches = [section for section in expected if expected[section] != actual[section]]
    if mismatches:
        raise RuntimeError(
            "Schema khác DA.sql; không tự stamp/migrate. Các mục lệch: " + ", ".join(mismatches)
        )
    roles = set(connection.execute(text("SELECT code FROM roles")).scalars())
    if not EXPECTED_ROLES.issubset(roles):
        raise RuntimeError("Thiếu danh mục role chuẩn; dừng migration")
    return actual
