from typing import Literal

from pydantic import Field, field_validator

from app.modules.auth.schemas import Input


class GradeAppealCreate(Input):
    grade_type: Literal["INTERNSHIP", "THESIS", "FINAL"] = "FINAL"
    reason: str = Field(min_length=10, max_length=2000)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value):
        return value.strip() if isinstance(value, str) else value
