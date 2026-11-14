"""Run integration tests against the separate PostgreSQL17 Docker QA database."""

import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import URL

root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / "tests/.runtime/qa.env")
assert values["POSTGRES_USER"] == "datn_test" and values["POSTGRES_DB"] == "datn_tests"
environment = os.environ.copy()
environment["TEST_DATABASE_URL"] = URL.create(
    "postgresql+psycopg",
    username="datn_test",
    password=values["POSTGRES_PASSWORD"],
    host="127.0.0.1",
    port=55433,
    database="datn_tests",
).render_as_string(hide_password=False)
result = subprocess.run(
    [sys.executable, "-X", "utf8", "-m", "pytest", "-q", *sys.argv[1:]],
    cwd=root / "backend",
    env=environment,
    check=False,
)
raise SystemExit(result.returncode)
