"""Strict request and public response contracts for the similarity API."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

Reason = Annotated[str, Field(min_length=5, max_length=1000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Precheck(Input):
    file_id: UUID


class ReasonPayload(Input):
    reason: Reason


class Recheck(ReasonPayload):
    version_ids: Annotated[list[UUID], Field(min_length=1, max_length=50)]

    @field_validator("version_ids")
    @classmethod
    def unique_versions(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Danh sách phiên bản có giá trị lặp")
        return values


class Reconcile(ReasonPayload):
    offering_id: UUID


class Review(Input):
    action: Literal[
        "STUDENT_EXPLANATION", "ADVISOR_COMMENT", "REVIEWER_COMMENT", "FACULTY_CONCLUSION"
    ]
    text: Annotated[str, Field(min_length=3, max_length=2000)]
    supersedes_id: UUID | None = None


class PanelBinding(Input):
    version_id: UUID


class Seed(Input):
    file_id: UUID
    faculty_id: UUID
    offering_id: UUID | None = None
    policy_revision: Literal["synthetic-qa-v1"] = "synthetic-qa-v1"
    processing_basis: Literal["QA_FIXTURE"] = "QA_FIXTURE"
    confidentiality: Literal["INTERNAL"] = "INTERNAL"
    evidence_ref: Annotated[str, Field(min_length=3, max_length=120, pattern=r"^[A-Z0-9_.-]+$")]
    expires_at: AwareDatetime


class Envelope[T](BaseModel):
    data: T


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int


class Paged[T](Envelope[T]):
    meta: PageMeta


class JobView(BaseModel):
    id: UUID
    status: Literal["QUEUED", "RUNNING", "FAILED", "PARTIAL", "SUCCEEDED", "CANCELLED"]
    job_type: Literal["INDEX_DOCUMENT", "CHECK_SIMILARITY"]
    generation: int | None
    progress: str | None
    error_code: str | None
    attempts: int
    created_at: AwareDatetime
    finished_at: AwareDatetime | None


class JobWithReport(JobView):
    report_id: UUID | None


class QuotaView(BaseModel):
    limit: int
    reserved: int
    charged: int
    remaining: int


class DraftAccepted(QuotaView):
    job_id: UUID
    state: str


class DraftHistory(BaseModel):
    quota: QuotaView
    items: list[JobWithReport]


class MatchView(BaseModel):
    id: UUID
    type: Literal["EXACT", "NEAR_EXACT", "SEMANTIC"]
    alignment_score: float
    source_label: str
    target_token_span: tuple[int, int]
    target_intervals: list[tuple[int, int]]
    target_locations: list[tuple[str, int, int]]
    target_excerpt: str | None
    matched_tokens: int
