from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import (
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    StrictBool,
    field_validator,
    model_validator,
)

from app.modules.auth.schemas import Input

PRIVACY_VERSION = "external-placement-v1"


class ExternalCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    enrollment_id: UUID
    evidence_file_id: UUID
    company_name: str = Field(min_length=3, max_length=255)
    tax_code: str | None = Field(default=None, max_length=30, pattern=r"^[0-9A-Za-z-]+$")
    website: HttpUrl | None = None
    address: str = Field(min_length=5, max_length=2000)
    contact_name: str = Field(min_length=2, max_length=200)
    contact_position: str | None = Field(default=None, max_length=200)
    contact_email: EmailStr = Field(max_length=250)
    contact_phone: str = Field(pattern=r"^(0|\+84)[0-9]{8,10}$", max_length=30)
    position_name: str = Field(min_length=2, max_length=200)
    work_mode: Literal["ONSITE", "HYBRID", "REMOTE"]
    job_description: str = Field(min_length=10, max_length=10000)
    start_date: date
    end_date: date
    privacy_consent: StrictBool
    privacy_notice_version: Literal["external-placement-v1"]
    replaces_request_id: UUID | None = None

    @field_validator("tax_code", "contact_position", "website", mode="before")
    @classmethod
    def blanks(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def dates(self):
        if not self.privacy_consent:
            raise ValueError("Cần xác nhận cam kết và quyền xử lý dữ liệu")
        if self.end_date < self.start_date:
            raise ValueError("Ngày kết thúc phải từ ngày bắt đầu trở đi")
        return self


class ExternalReview(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["START_VERIFYING", "APPROVE", "CHANGES_REQUESTED", "REJECT"]
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=3, max_length=2000)
