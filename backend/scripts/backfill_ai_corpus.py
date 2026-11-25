"""Read-only inventory of proposed backfill or retention work on the fixture QA DB."""

import argparse
import json
import os
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.modules.ai.corpus import QA_DATABASE
from app.modules.ai.parser import QAParserSettings


def plan(connection, offering, limit, mode):
    policy = QAParserSettings()
    if not policy.ai_plagiarism_enabled or not policy.ai_parser_qa_expires_at:
        return {"mode": mode, "dry_run": True, "status": "POLICY_BLOCKED", "count": 0}
    params = {
        "offering": offering,
        "limit": limit,
        "until": policy.ai_parser_qa_expires_at,
        "allow": sorted(policy.ai_parser_qa_checksums),
    }
    if mode == "expire":
        query = """
            SELECT 1 FROM ai.documents d JOIN ai.corpus_revisions sc ON sc.id=d.scope_id
            WHERE sc.offering_id=:offering AND d.revoked_at IS NULL
              AND d.expires_at<=statement_timestamp()
              AND d.checksum=ANY(CAST(:allow AS text[]))
            ORDER BY d.expires_at,d.id LIMIT :limit
        """
    else:
        query = """
            SELECT 1 FROM public.thesis_submissions s
            JOIN public.thesis_assignments a ON a.id=s.assignment_id
            JOIN public.thesis_submission_versions v ON v.id=s.current_version_id
            JOIN public.files f ON f.id=v.report_file_id
            WHERE a.offering_id=:offering AND s.status='VERIFIED'
              AND f.status='READY' AND f.scanned_at IS NOT NULL
              AND f.mime_type IN ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document')
              AND f.sha256=ANY(CAST(:allow AS text[]))
              AND NOT EXISTS (
                SELECT 1 FROM ai.targets t JOIN ai.documents d ON d.target_id=t.id
                JOIN ai.corpus_revisions sc ON sc.id=d.scope_id
                WHERE t.submission_version_id=v.id AND sc.scope='CORPUS_HISTORICAL')
            ORDER BY v.id LIMIT :limit
        """
    valid = connection.scalar(text("SELECT statement_timestamp()<:until"), params)
    count = 0
    if valid or mode == "expire":
        count = connection.scalar(
            text("SELECT count(*) FROM (" + query + ") AS candidates"), params
        )
    return {
        "mode": mode,
        "dry_run": True,
        "status": "OK" if valid or mode == "expire" else "POLICY_BLOCKED",
        "count": min(count, limit - 1),
        "truncated": count == limit,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offering-id", required=True, type=UUID)
    parser.add_argument("--mode", choices=("backfill", "expire"), default="backfill")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--dry-run", action="store_true", help="Default and only mode in Phase 3")
    options = parser.parse_args(argv)
    if not 1 <= options.limit <= 500:
        parser.error("--limit phải nằm trong 1..500")
    try:
        url = make_url(os.environ.get("TEST_DATABASE_URL", ""))
    except SQLAlchemyError:
        parser.error("Cần TEST_DATABASE_URL của QA")
    if (
        url.drivername != "postgresql+psycopg"
        or (url.host, url.port, url.username, url.database) != QA_DATABASE
    ):
        parser.error("Chỉ chấp nhận DB datn_tests của Docker QA")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            result = plan(connection, options.offering_id, options.limit + 1, options.mode)
        print(json.dumps(result))
    except SQLAlchemyError:
        print(json.dumps({"dry_run": True, "status": "DATABASE_UNAVAILABLE"}))
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
