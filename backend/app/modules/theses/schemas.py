"""Schemas cho module Đồ án tốt nghiệp (Phase 5A)."""

from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.modules.auth.schemas import Input


class ProposalCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    advisor_id: UUID
    proposed_title: str = Field(min_length=5, max_length=255)
    objectives: str = Field(min_length=10, max_length=5000)
    scope: str = Field(min_length=5, max_length=5000)
    features: str | None = Field(default=None, max_length=5000)
    technology_stack: str | None = Field(default=None, max_length=2000)
    docx_file_id: UUID
    enrollment_id: UUID | None = None
    submit_now: bool = True
    proposal_id: UUID | None = None

    @field_validator("features", "technology_stack", mode="before")
    @classmethod
    def blanks(cls, v):
        return None if isinstance(v, str) and not v.strip() else v


class AdvisorProposalReview(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["ADVISOR_APPROVED", "CHANGES_REQUESTED", "REJECTED"]
    reason: str | None = Field(default=None, max_length=2000)
    expected_revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @field_validator("reason", mode="before")
    @classmethod
    def blank_reason(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def require_reason_for_negative(self):
        if self.decision in {"CHANGES_REQUESTED", "REJECTED"} and (
            not self.reason or len(self.reason) < 5
        ):
            raise ValueError("Yêu cầu chỉnh sửa hoặc từ chối bắt buộc nhập lý do (>=5 ký tự)")
        return self


class FacultyProposalApprove(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["FACULTY_APPROVED", "REJECTED"]
    reason: str | None = Field(default=None, max_length=2000)
    expected_revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @field_validator("reason", mode="before")
    @classmethod
    def blank_reason(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def require_reason_for_reject(self):
        if self.decision == "REJECTED" and (not self.reason or len(self.reason) < 5):
            raise ValueError("Từ chối đề xuất bắt buộc nhập lý do (>=5 ký tự)")
        return self


class ReassignAdvisorInput(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    advisor_id: UUID
    reason: str = Field(default="Điều chỉnh giảng viên hướng dẫn", min_length=5, max_length=2000)


class DefenseEligibilityInput(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    defense_eligibility: Literal["READY", "NOT_READY"]
    reason: str = Field(min_length=5, max_length=2000)


class WeeklyEvidenceInput(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    type: Literal["FILE", "GITHUB"]
    file_id: UUID | None = None
    github_url: str | None = Field(default=None, max_length=1000)
    branch: str | None = Field(default=None, max_length=200)
    commit_sha: str | None = Field(default=None, max_length=100)
    pull_request_url: str | None = Field(default=None, max_length=1000)
    evidence_note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_evidence(self):
        if self.type == "FILE" and not self.file_id:
            raise ValueError("Minh chứng FILE bắt buộc có file_id")
        if self.type == "GITHUB" and not (self.github_url or self.pull_request_url):
            raise ValueError("Minh chứng GITHUB bắt buộc có github_url hoặc pull_request_url")
        return self


class WeeklyReportVersionCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    completed_tasks: str = Field(min_length=5, max_length=5000)
    issues: str = Field(default="", max_length=5000)
    next_plan: str = Field(min_length=5, max_length=5000)
    progress_percent: int = Field(ge=0, le=100)
    evidences: list[WeeklyEvidenceInput] = Field(default_factory=list, max_length=10)
    submit_now: bool = True


class WeeklyReviewInput(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["APPROVED", "NEEDS_REVISION", "REJECTED"]
    comment: str = Field(min_length=3, max_length=2000)
    revision_due_at: str | None = None


class ThesisSubmissionCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    report_file_id: UUID
    slide_file_id: UUID | None = None
    product_url: str | None = Field(default=None, max_length=1000)
    github_url: str | None = Field(default=None, max_length=1000)
    commit_sha: str | None = Field(default=None, max_length=100)

    @field_validator("product_url", "github_url", "commit_sha", mode="before")
    @classmethod
    def blanks(cls, v):
        return None if isinstance(v, str) and not v.strip() else v


class ThesisSubmissionVerify(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["VERIFIED", "CHANGES_REQUESTED"]
    reason: str = Field(min_length=5, max_length=2000)


class RubricItemInput(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    criterion_code: str | None = Field(default=None, max_length=60)
    criterion: str | None = Field(default=None, max_length=300)
    label: str | None = Field(default=None, max_length=300)
    max_score: float | None = Field(default=None, gt=0, le=10)
    score: float | None = Field(default=None, ge=0, le=10)
    raw_score: float | None = Field(default=None, ge=0, le=10)
    weight: float | None = Field(default=None, ge=0, le=1)
    achieved: bool | None = None
    clo_required: bool = False
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def check_bounds(self):
        resolved_criterion = (self.criterion or self.label or "").strip()
        if len(resolved_criterion) < 2:
            raise ValueError("Tên tiêu chí rubric phải có ít nhất 2 ký tự")
        self.criterion = resolved_criterion
        if not self.label:
            self.label = resolved_criterion

        if self.score is None:
            if self.achieved is not None:
                resolved_max = self.max_score if self.max_score is not None else 1.0
                self.max_score = resolved_max
                self.score = resolved_max if self.achieved else 0.0
            elif self.raw_score is not None:
                if self.weight is not None:
                    resolved_max = (
                        self.max_score if self.max_score is not None else round(self.weight * 10.0, 4)
                    )
                    self.max_score = resolved_max
                    self.score = round(self.raw_score * self.weight, 4)
                else:
                    resolved_max = self.max_score if self.max_score is not None else 10.0
                    self.max_score = resolved_max
                    self.score = self.raw_score
        elif self.max_score is None:
            self.max_score = round(self.weight * 10.0, 4) if self.weight is not None else 10.0

        if self.score is None or self.max_score is None or self.max_score <= 0:
            raise ValueError("Thiếu điểm hoặc điểm tối đa hợp lệ cho tiêu chí rubric")
        if self.score > self.max_score + 1e-6:
            raise ValueError("Điểm tiêu chí không được vượt quá điểm tối đa")
        self.score = min(float(self.score), float(self.max_score))
        if self.raw_score is None:
            self.raw_score = self.score
        if self.weight is None:
            self.weight = round(self.max_score / 10.0, 4)
        return self


class AdvisorEvaluationCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rubric_items: list[RubricItemInput] = Field(min_length=1, max_length=30)
    defense_recommendation: Literal["READY", "NOT_READY", "NEEDS_REVISION"]
    comments: str = Field(min_length=5, max_length=5000)


class ReviewerAssignCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    assignment_id: UUID
    reviewer_id: UUID


class ReviewerEvaluationCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    conclusion: Literal["ACCEPT", "REVISION_REQUIRED", "NOT_READY"]
    comments: str = Field(min_length=5, max_length=5000)
    rubric_items: list[RubricItemInput] = Field(default_factory=list, max_length=30)
