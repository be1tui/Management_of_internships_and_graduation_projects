"""Schemas cho module Hội đồng bảo vệ ĐATN (Phase 6)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.modules.auth.schemas import Input
from app.modules.theses.schemas import RubricItemInput


class PanelMemberInput(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    staff_id: UUID
    role: Literal["CHAIR", "SECRETARY", "REVIEWER", "MEMBER"]


class PanelCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    offering_id: UUID | None = None
    name: str = Field(min_length=3, max_length=255)
    location: str = Field(min_length=2, max_length=500)
    session_at: datetime
    member_ids: list[PanelMemberInput] = Field(min_length=1, max_length=15)

    @model_validator(mode="after")
    def unique_staff(self):
        ids = [m.staff_id for m in self.member_ids]
        if len(ids) != len(set(ids)):
            raise ValueError("Danh sách thành viên hội đồng bị trùng")
        return self


class ScheduleCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    panel_id: UUID
    assignment_id: UUID
    start_at: datetime
    end_at: datetime
    room: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_times(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at phải lớn hơn start_at")
        return self


class ScheduleReschedule(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal[
        "SCHEDULED",
        "IN_PROGRESS",
        "POSTPONED",
        "CANCELLED",
        "ABSENT_EXCUSED",
        "ABSENT_UNEXCUSED",
    ]
    reason: str = Field(min_length=5, max_length=2000)


class CouncilScoreCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rubric_items: list[RubricItemInput] = Field(min_length=1, max_length=30)
    notes: str = Field(default="", max_length=5000)
    confirm: bool = True


class DefenseMinutesSave(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    conclusion: Literal["PASS", "FAIL", "NEEDS_REVISION", "POSTPONED"]
    notes: str = Field(min_length=3, max_length=10000)
    signed_file_id: UUID | None = None

    @field_validator("notes", mode="before")
    @classmethod
    def strip_notes(cls, v):
        return v.strip() if isinstance(v, str) else v
