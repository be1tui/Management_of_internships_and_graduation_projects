"""Windows-only isolated test cluster, never connects to the host database.

Run with backend/.venv/Scripts/python.exe scripts/start_test_postgres.py.
Local trust auth is for this loopback-only test instance; no production credentials.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding="utf-8")
BIN = Path(os.environ.get("TEST_PG_BIN", "C:/Program Files/PostgreSQL/18/bin"))
DATA = ROOT / "tests/.runtime/pgdata"
DATA.parent.mkdir(parents=True, exist_ok=True)
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def run(name, *args, check=True):
    return subprocess.run(
        [str(BIN / name), *map(str, args)], check=check, creationflags=FLAGS
    )


if not (DATA / "PG_VERSION").exists():
    run(
        "initdb.exe",
        "-D",
        DATA,
        "-U",
        "datn_test",
        "-A",
        "trust",
        "--no-locale",
        "-E",
        "UTF8",
    )
if run("pg_ctl.exe", "-D", DATA, "status", check=False).returncode != 0:
    run(
        "pg_ctl.exe",
        "-D",
        DATA,
        "-l",
        DATA.parent / "postgres.log",
        "-o",
        "-p 55432 -h 127.0.0.1",
        "-w",
        "start",
    )
print("TEST_DATABASE_URL=postgresql+psycopg://datn_test@127.0.0.1:55432/postgres")
print("Stop: pg_ctl -D tests/.runtime/pgdata -m fast -w stop (không xóa dữ liệu)")
