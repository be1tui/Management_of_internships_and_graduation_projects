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
