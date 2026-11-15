"""Schemas cho internship applications API."""

from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, StrictBool, field_validator, model_validator

from app.modules.auth.schemas import Input

ApplicationStatus = Literal[
    "APPLIED",
    "IN_REVIEW",
    "INTERVIEW",
    "REJECTED",
    "RESERVED",
    "STUDENT_CONFIRMED",
    "STUDENT_DECLINED",
    "CONFIRMED_BY_FACULTY",
    "EXPIRED",
    "WITHDRAWN",
]


class ApplicationCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    cv_id: UUID
    cover_letter: str | None = Field(default=None, max_length=5000)
    consent_accepted: StrictBool
    enrollment_id: UUID | None = None

    @field_validator("cover_letter", mode="before")
    @classmethod
    def blanks(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def require_consent(self):
        if not self.consent_accepted:
            raise ValueError("Cần đồng ý chia sẻ CV cho doanh nghiệp")
        return self


class ApplicationDecision(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal["IN_REVIEW", "INTERVIEW", "REJECTED", "RESERVED"]
    note: str | None = Field(default=None, max_length=2000)
    expected_row_version: int | None = Field(default=None, ge=1)

    @field_validator("note", mode="before")
    @classmethod
    def blank_note(cls, v):
        return None if isinstance(v, str) and not v.strip() else v


class ApplicationConfirm(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["CONFIRM", "DECLINE"]
    expected_row_version: int | None = Field(default=None, ge=1)


class FacultyConfirmApplication(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reason: str | None = Field(default=None, max_length=2000)
    expected_row_version: int | None = Field(default=None, ge=1)
