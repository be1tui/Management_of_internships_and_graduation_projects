"""Strict request and public response contracts for the similarity API."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

Reason = Annotated[str, Field(min_length=5, max_length=1000)]
CheckScope = Literal["INTERNAL", "EXTERNAL", "FULL"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Precheck(Input):
    file_id: UUID


class ReasonPayload(Input):
    reason: Reason


class Recheck(ReasonPayload):
    version_ids: Annotated[list[UUID], Field(min_length=1, max_length=50)]
    check_scope: CheckScope = "INTERNAL"

    @field_validator("version_ids")
    @classmethod
    def unique_versions(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Danh sách phiên bản có giá trị lặp")
        return values


class Reconcile(ReasonPayload):
    offering_id: UUID
    check_scope: CheckScope = "INTERNAL"


class RecalculateFilter(Input):
    exclude_categories: list[Literal["INTERNAL", "ACADEMIC", "INTERNET"]] = Field(
        default_factory=list, max_length=3
    )
    exclude_match_types: list[Literal["EXACT", "NEAR_EXACT", "SEMANTIC"]] = Field(
        default_factory=list, max_length=3
    )
    min_match_tokens: Annotated[int, Field(ge=1, le=5000)] = 1
    exclude_source_labels: list[
        Annotated[str, Field(pattern=r"^(Nguon|Ext)-[a-f0-9]{16}$")]
    ] = Field(default_factory=list, max_length=100)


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
    evidence_ref: Annotated[str, Field(min_length=3, max_length=120, pattern=r"^[A-Z0-9_.-]+$")] = (
        "SEED_KHOA_2026"
    )
    expires_at: AwareDatetime | None = None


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
    original_name: str | None = None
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
    source_category: Literal["INTERNAL", "ACADEMIC", "INTERNET"] = "INTERNAL"
    source_title: str | None = None
    source_url: str | None = None
    source_doi: str | None = None
    source_domain: str | None = None
    source_provider: str | None = None
    verification_status: str | None = None
    public_source_excerpt: str | None = None
    target_token_span: tuple[int, int]
    target_intervals: list[tuple[int, int]]
    target_locations: list[tuple[str, int, int]]
    target_excerpt: str | None
    matched_tokens: int
    ai_classification: str | None = None
    ai_confidence: str | None = None
    ai_explanation: str | None = None


ReportState = Literal[
    "NOT_RUN", "QUEUED", "RUNNING", "SUCCEEDED", "PARTIAL", "FAILED", "CANCELLED", "STALE"
]


class FacultyOfferingView(BaseModel):
    id: UUID
    name: str
    faculty_id: UUID
    thesis_submission_deadline: AwareDatetime | None
    can_manage_history: bool


class FacultySubmissionView(BaseModel):
    assignment_id: UUID
    submission_id: UUID
    submission_status: str
    version_id: UUID
    revision_no: int
    submitted_at: AwareDatetime
    is_current: bool
    student_name: str
    student_code: str
    topic_title: str
    state: ReportState


class PanelSummaryView(BaseModel):
    version_id: UUID | None = None
    state: Literal["NOT_RUN", "PENDING"] | None = None
    lexical_percent: float | None = None
    lexical_status: str | None = None
    semantic_only_percent: float | None = None
    freshness: Literal["FRESH", "STALE"] | None = None
    redacted: bool | None = None
    review_state: Literal["REVIEWED", "PENDING_REVIEW", "NEEDS_REVIEW"] | None = None
