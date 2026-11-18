"""Schemas cho internship_postings API."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.modules.auth.schemas import Input

WorkMode = Literal["ONSITE", "HYBRID", "REMOTE"]
PostingStatus = Literal[
    "DRAFT",
    "PENDING_REVIEW",
    "PUBLISHED",
    "REJECTED",
    "CLOSED",
    "EXPIRED",
]


class PostingCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=255)
    position_name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    requirements: str | None = Field(default=None, max_length=10000)
    location: str | None = Field(default=None, max_length=500)
    work_mode: WorkMode = "ONSITE"
    allowance: str | None = Field(default=None, max_length=120)
    quota: int = Field(ge=1, le=500)
    due_at: datetime
    start_date: date | None = None
    end_date: date | None = None
    skills: list[str] | None = None
    partnership_id: UUID | None = None

    @field_validator("position_name", "description", "requirements", "location", "allowance", mode="before")
    @classmethod
    def blanks(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("skills", mode="before")
    @classmethod
    def normalize_skills(cls, v):
        if v is None:
            return []
        if isinstance(v, list):
            return [str(s).strip() for s in v if isinstance(s, str) and s.strip()][:20]
        return v

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date phải không nhỏ hơn start_date")
        return self


class PostingSubmit(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class PostingModerate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["APPROVE", "REJECT"]
    reason: str | None = Field(default=None, max_length=2000)
    expected_revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @field_validator("reason", mode="before")
    @classmethod
    def blank_reason(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def check_reject_reason(self):
        if self.decision == "REJECT" and (not self.reason or len(self.reason) < 5):
            raise ValueError("Từ chối tin tuyển bắt buộc nhập lý do tối thiểu 5 ký tự")
        return self
