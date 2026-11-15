"""Diễn tập backup pg_dump custom-format và restore vào DB mới trên Docker QA."""

import json
import re
import subprocess
from pathlib import Path

from app.db.schema_verification import BASELINE_DIR, schema_snapshot
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
VALUES = dotenv_values(ROOT / "tests/.runtime/qa.env")
assert VALUES["POSTGRES_USER"] == "datn_test" and VALUES["POSTGRES_DB"] == "datn_tests"

DUMP_IN_CONTAINER = "/tmp/datn_qa_backup.dump"
RESTORE_DB = "datn_restore_check"


def run_docker_pg(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "exec", "datn-qa-db-1", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=check,
    )


def _normalize_pgdump_cast(expr: str) -> str:
    # pg_dump deparse IN (...) thành từng phần tử (::character varying)::text thay vì ::text[]
    s = re.sub(r"\('([^']*)'::character varying\)::text", r"'\1'::character varying", expr)
    s = re.sub(r"'([^']*)'::character varying::text", r"'\1'::character varying", s)
    s = re.sub(r"\((ARRAY\[[^\]]+\])\)::text\[\]", r"\1", s)
    s = re.sub(r"\]::text\[\]", "]", s)
    return s


def main():
    print("1. Tạo backup custom-format (pg_dump -Fc) từ datn_tests...")
    run_docker_pg(["pg_dump", "-U", "datn_test", "-Fc", "-f", DUMP_IN_CONTAINER, "datn_tests"])

    print(f"2. Tạo database sạch {RESTORE_DB} và phục hồi (pg_restore)...")
    run_docker_pg(["dropdb", "-U", "datn_test", "--if-exists", RESTORE_DB])
    run_docker_pg(["createdb", "-U", "datn_test", RESTORE_DB])
    try:
        run_docker_pg(
            [
                "pg_restore",
                "-U",
                "datn_test",
                "-d",
                RESTORE_DB,
                "--no-owner",
                "--no-privileges",
                DUMP_IN_CONTAINER,
            ]
        )

        print("3. Xác minh schema (57 bảng, constraints, indexes, triggers, functions) & roles...")
        url = URL.create(
            "postgresql+psycopg",
            username="datn_test",
            password=VALUES["POSTGRES_PASSWORD"],
            host="127.0.0.1",
            port=55433,
            database=RESTORE_DB,
        )
        engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
        with engine.connect() as conn:
            expected = json.loads((BASELINE_DIR / "schema-manifest.json").read_text(encoding="utf-8"))
            actual = schema_snapshot(conn)
            for sec in ("tables", "columns", "triggers", "functions", "extensions", "policies"):
                assert expected[sec] == actual[sec], f"Mismatch in {sec}"

            exp_con = [(*r[:-1], _normalize_pgdump_cast(r[-1])) for r in expected["constraints"]]
            act_con = [(*r[:-1], _normalize_pgdump_cast(r[-1])) for r in actual["constraints"]]
            assert exp_con == act_con, "Mismatch in normalized constraints"

            exp_idx = [(*r[:-1], _normalize_pgdump_cast(r[-1])) for r in expected["indexes"]]
            act_idx = [(*r[:-1], _normalize_pgdump_cast(r[-1])) for r in actual["indexes"]]
            assert exp_idx == act_idx, "Mismatch in normalized indexes"

            assert len(actual["tables"]) == 57
            roles_count = conn.scalar(text("SELECT count(*) FROM roles"))
            assert roles_count == 8, f"Expected 8 roles, got {roles_count}"
        engine.dispose()
        print("PASS: Backup & Restore xác minh đủ 57 bảng, constraints, indexes, triggers, functions và 8 roles!")
    finally:
        run_docker_pg(["dropdb", "-U", "datn_test", "--if-exists", RESTORE_DB], check=False)
        run_docker_pg(["rm", "-f", DUMP_IN_CONTAINER], check=False)


if __name__ == "__main__":
    main()
