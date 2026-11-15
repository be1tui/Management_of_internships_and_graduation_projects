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
