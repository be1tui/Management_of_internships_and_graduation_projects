"""Schemas cho enterprise partnership API."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, EmailStr, Field, field_validator, model_validator

from app.modules.auth.schemas import Input


class PartnershipCreate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    enterprise_name: str = Field(min_length=2, max_length=255)
    tax_code: str | None = Field(default=None, max_length=30, pattern=r"^[0-9A-Za-z\-]+$")
    address: str | None = Field(default=None, max_length=2000)
    website: str | None = Field(default=None, max_length=500)
    contact_name: str | None = Field(default=None, max_length=200)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=30)
    reference_no: str = Field(min_length=2, max_length=80)
    signed_at: date | None = None
    valid_from: date
    valid_to: date
    document_file_id: UUID | None = None
    reason: str = Field(min_length=5, max_length=2000)

    @field_validator(
        "tax_code", "address", "website", "contact_name", "contact_phone", mode="before"
    )
    @classmethod
    def blanks(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("valid_to")
    @classmethod
    def dates(cls, v, info):
        valid_from = info.data.get("valid_from")
        if valid_from and v < valid_from:
            raise ValueError("valid_to phải không nhỏ hơn valid_from")
        return v


class PartnershipApprove(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=5, max_length=2000)


class MemberInvite(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    user_id: UUID | None = None
    email: EmailStr | None = None
    username: str | None = Field(default=None, min_length=3, max_length=60, pattern=r"^[A-Za-z0-9_.\-]+$")
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    member_role: Literal["ADMIN", "RECRUITER", "SUPERVISOR", "VIEWER"] = "RECRUITER"

    @field_validator("username", "full_name", mode="before")
    @classmethod
    def blanks(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @model_validator(mode="after")
    def require_user_or_email(self):
        if self.user_id is None and self.email is None:
            raise ValueError("Cần cung cấp user_id hoặc email người được mời")
        return self


class MemberActivate(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    token: str = Field(min_length=16, max_length=255)
