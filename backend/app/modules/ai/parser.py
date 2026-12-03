"""Trusted QA supervisor. The API never needs a Docker socket or a parser route."""

import hashlib
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import text

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.core.permissions import Principal
from app.modules.ai.document import ParsedDocument, ParserError
from app.modules.files import service
from app.modules.files.validation import MIMES, RULES

DEV_EXPIRES_AT = datetime(2099, 12, 31, 23, 59, 59, tzinfo=UTC)


class QAParserSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, frozen=True, env_parse_none_str="null")

    ai_plagiarism_enabled: bool = False
    ai_auto_check_on_submit: bool = True
    ai_auto_index_on_verify: bool = True
    ai_student_precheck_enabled: bool = True
    ai_require_review_before_verify: bool = False
    ai_allow_all_dev_files: bool = False
    ai_allow_app_database: bool = False
    ai_parser_qa_checksums: frozenset[str] = Field(default_factory=frozenset)
    ai_parser_qa_checksums_file: Path | None = None
    ai_parser_qa_expires_at: AwareDatetime | None = None
    ai_exclude_quoted_citations: bool = False
    ai_ocr_enabled: bool = False
    ai_semantic_enabled: bool = False
    ai_semantic_provider: Literal["local", "gemini", "openai_compatible"] = "local"
    ai_semantic_threshold: float = 0.50
    ai_semantic_api_threshold: float = 0.84
    ai_llm_explanation_enabled: bool = False
    ai_llm_provider: Literal["auto", "gemini", "groq", "openrouter", "none"] = "auto"
    ai_llm_model: str | None = None
    ai_default_official_scope: Literal["INTERNAL", "EXTERNAL", "FULL"] = "INTERNAL"
    ai_external_academic_enabled: bool = True
    ai_external_web_enabled: bool = True
    ai_external_max_queries: int = 5
    ai_external_timeout_seconds: float = 8.0
    ai_external_mailto: str | None = None
    brave_search_api_key: str | None = None
    gemini_api_key: str | None = None

    @property
    def effective_expires_at(self) -> AwareDatetime | None:
        if self.ai_parser_qa_expires_at is not None:
            return self.ai_parser_qa_expires_at
        if self.ai_allow_all_dev_files:
            return DEV_EXPIRES_AT
        return None

    @model_validator(mode="after")
    def load_checksum_file(self):
        path = self.ai_parser_qa_checksums_file
        if not self.ai_plagiarism_enabled or path is None:
            return self
        if self.ai_parser_qa_checksums:
            raise ValueError("Chỉ cấu hình một nguồn allowlist QA")
        max_lines = 10_001
        max_bytes = max_lines * 66  # 64 hex digits and optional CRLF.
        try:
            if not path.is_file():
                raise OSError
            with path.open("rb") as stream:
                data = stream.read(max_bytes + 1)
        except OSError:
            raise ValueError("Không đọc được allowlist QA") from None
        lines = data.splitlines()
        if (
            not 0 < len(lines) <= max_lines
            or len(data) > max_bytes
            or any(not re.fullmatch(rb"[a-f0-9]{64}", checksum) for checksum in lines)
        ):
            raise ValueError("Allowlist QA phải gồm tối đa 10.001 dòng SHA-256")
        object.__setattr__(
            self, "ai_parser_qa_checksums", frozenset(line.decode("ascii") for line in lines)
        )
        return self

    def require_checksum(self, checksum):
        if not self.ai_plagiarism_enabled:
            raise ParserError("NOT_ENABLED")
        if self.ai_allow_all_dev_files:
            if not re.fullmatch(r"[a-f0-9]{64}", checksum or ""):
                raise ParserError("POLICY_BLOCKED")
            return
        if (
            checksum not in self.ai_parser_qa_checksums
            or self.ai_parser_qa_expires_at is None
            or self.ai_parser_qa_expires_at <= datetime.now(UTC)
        ):
            raise ParserError("POLICY_BLOCKED")


class FileTarget(BaseModel):
    """Server-resolved identity, never built from a client-supplied storage key."""

    file_id: UUID
    owner_id: UUID
    checksum: str


class IsolatedParser:
    """One offline container at a time per Docker host, private stdin and bounded stdout."""

    timeout = 30
    output_limit = 48 * 1024**2
    image = "datn-ai-parser:phase2"

    def parse(self, content: bytes, mime_type: str) -> ParsedDocument:
        if len(content) > RULES["REPORT"][1]:
            raise ParserError("FILE_SIZE")
        checksum = hashlib.sha256(content).hexdigest()
        policy = QAParserSettings()
        policy.require_checksum(checksum)
        ext = next((e for e in (".pdf", ".docx") if MIMES[e] == mime_type), None)
        if ext is None:
            raise ParserError("UNSUPPORTED_MIME")
        create = [
            "docker",
            "create",
            "--rm",
            "--pull=never",
            "--name",
            "datn-phase2-qa-parser",
            "--network=none",
            "--read-only",
            "--user=10001:10001",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=16",
            "--cpus=2",
            "--memory=512000000",
            "--memory-swap=512000000",
            "--ulimit",
            "cpu=30:30",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,nodev,size=128m,mode=1777",
            "--log-driver=none",
            "--interactive",
            self.image,
            "python",
            "-m",
            "app.modules.ai.parser_child",
            ext,
            "exclude" if policy.ai_exclude_quoted_citations else "keep",
        ]
        try:
            result = subprocess.run(create, capture_output=True, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ParserError("SANDBOX_UNAVAILABLE") from exc
        if result.returncode:
            busy = b"already in use" in result.stderr
            raise ParserError("PARSER_BUSY" if busy else "SANDBOX_UNAVAILABLE")
        cid = result.stdout.decode("ascii").strip()
        if not re.fullmatch("[a-f0-9]{64}", cid):
            raise ParserError("SANDBOX_UNAVAILABLE")
        try:
            output, code = self._run(cid, content)
        finally:
            # Use only our immutable ID. A competing caller cannot remove this slot.
            cleaned = subprocess.run(
                ["docker", "rm", "-f", cid], capture_output=True, check=False, timeout=20
            )
            if cleaned.returncode and b"No such container" not in cleaned.stderr:
                # The daemon may already be processing automatic removal after exit.
                gone = subprocess.run(
                    ["docker", "wait", "--condition=removed", cid],
                    capture_output=True,
                    check=False,
                    timeout=20,
                )
                if gone.returncode and b"No such container" not in gone.stderr:
                    raise ParserError("SANDBOX_CLEANUP_FAILED")
        if code:
            if code == 2 and re.fullmatch(rb"[A-Z_]{1,64}", output):
                raise ParserError(output.decode("ascii"))
            raise ParserError(
                "PARSER_RESOURCE_LIMIT" if code in {137, 142, 152} else "PARSER_FAILED"
            )
        QAParserSettings().require_checksum(checksum)
        try:
            return ParsedDocument.model_validate_json(output)
        except ValidationError:
            raise ParserError("INVALID_PARSER_OUTPUT") from None

    def _run(self, cid, content):
        with subprocess.Popen(
            ["docker", "start", "-ai", cid],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as proc:

            def write_input():
                try:
                    proc.stdin.write(content)
                except BrokenPipeError:
                    pass
                finally:
                    proc.stdin.close()

            with ThreadPoolExecutor(max_workers=2) as pool:
                pool.submit(write_input)
                read = pool.submit(proc.stdout.read, self.output_limit + 1)
                try:
                    output = read.result(timeout=self.timeout)
                    if len(output) > self.output_limit:
                        raise ParserError("OUTPUT_LIMIT")
                    return output, proc.wait(timeout=3)
                except (TimeoutError, subprocess.TimeoutExpired) as exc:
                    raise ParserError("PARSER_TIMEOUT") from exc
                finally:
                    proc.kill()
                    proc.wait()


def parse_ready_file(target: FileTarget, authorized_row, parser: IsolatedParser) -> ParsedDocument:
    """authorized_row must re-resolve current assignment/scope/grant from trusted storage.

    The supervisor owns this lookup. It must return None for expired/revoked targets
    and use a fresh read at each call. No NLP runs while a row lock is held.
    """

    def current():
        QAParserSettings().require_checksum(target.checksum)
        row = authorized_row(target)
        if not row or row["id"] != target.file_id or row["owner_id"] != target.owner_id:
            raise ParserError("FILE_FORBIDDEN")
        if row["status"] != "READY" or row["scanned_at"] is None:
            raise ParserError("FILE_NOT_READY")
        if row["sha256"] != target.checksum:
            raise ParserError("FILE_INTEGRITY")
        if not 0 < row["size_bytes"] <= RULES["REPORT"][1]:
            raise ParserError("FILE_SIZE")
        return row

    row = current()
    try:
        content = service.checked_content(row)
    except DomainError as exc:
        raise ParserError(exc.code) from exc
    current()
    result = parser.parse(content, row["mime_type"])
    current()
    return result


def parse_student_report(
    session_factory, principal: Principal, assignment_id: UUID, target: FileTarget
) -> ParsedDocument:
    """Internal QA entry. Each read closes its transaction before Docker or S3 I/O."""

    def authorized_row(target):
        with session_factory() as db:
            url = db.get_bind().engine.url
            storage = get_settings()
            # This phase is authorized only on the existing local datn-qa deployment.
            if (
                (url.host, url.port, url.username, url.database)
                != ("127.0.0.1", 55433, "datn_test", "datn_tests")
                or storage.storage_endpoint != "127.0.0.1:19000"
                or storage.storage_bucket != "datn-file-tests"
            ):
                raise ParserError("POLICY_BLOCKED")
            return (
                db.execute(
                    text("""
                SELECT f.* FROM files f
                JOIN course_enrollments ce ON ce.student_id=f.owner_id
                JOIN thesis_assignments a ON a.enrollment_id=ce.id AND a.offering_id=ce.offering_id
                JOIN users u ON u.id=f.owner_id
                JOIN auth_sessions s ON s.user_id=u.id
                WHERE a.id=:assignment AND a.status='ACTIVE'
                  AND f.id=:file AND f.owner_id=:actor AND u.status='ACTIVE'
                  AND s.id=:sid AND s.revoked_at IS NULL AND s.expires_at>now()
                  AND u.authz_version=:authz AND EXISTS (
                    SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                    JOIN course_offerings o ON o.id=a.offering_id
                    WHERE ur.user_id=u.id AND r.code='STUDENT'
                      AND (ur.offering_id IS NULL OR ur.offering_id=a.offering_id)
                      AND (ur.faculty_id IS NULL OR ur.faculty_id=o.faculty_id)
                      AND (ur.valid_from IS NULL OR ur.valid_from<=now())
                      AND (ur.valid_to IS NULL OR ur.valid_to>now()))
            """),
                    {
                        "assignment": assignment_id,
                        "file": target.file_id,
                        "actor": principal.user_id,
                        "sid": principal.session_id,
                        "authz": principal.authz_version,
                    },
                )
                .mappings()
                .first()
            )

    return parse_ready_file(target, authorized_row, IsolatedParser())
