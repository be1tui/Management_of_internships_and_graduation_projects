from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.modules.auth.schemas import Input


class GradeRecalculateRequest(Input):
    offering_id: UUID | None = None
    enrollment_id: UUID | None = None


class GradeAppealCreate(Input):
    grade_type: Literal["INTERNSHIP", "THESIS", "FINAL"] = "FINAL"
    reason: str = Field(min_length=10, max_length=2000)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value):
        return value.strip() if isinstance(value, str) else value


class GradeAppealResolve(Input):
    status: Literal["ACCEPTED", "REJECTED"]
    decision: str = Field(min_length=5, max_length=2000)

    @field_validator("decision", mode="before")
    @classmethod
    def trim_decision(cls, value):
        return value.strip() if isinstance(value, str) else value


class GradeChangeApply(Input):
    tt_score: Decimal | None = Field(default=None, ge=0, le=10)
    advisor_score: Decimal | None = Field(default=None, ge=0, le=10)
    reviewer_score: Decimal | None = Field(default=None, ge=0, le=10)
    council_score: Decimal | None = Field(default=None, ge=0, le=10)
