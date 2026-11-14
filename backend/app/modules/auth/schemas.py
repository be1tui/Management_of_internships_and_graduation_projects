from datetime import datetime
from typing import Generic, Literal, TypeVar
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.security import validate_password

T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    data: T


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    identifier: str = Field(min_length=1, max_length=250)
    password: str = Field(min_length=1, max_length=128)


class TokenRead(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class UserRead(BaseModel):
    id: UUID
    email: str
    username: str
    full_name: str
    status: str
    authz_version: int
    email_verified_at: datetime | None
    password_changed_at: datetime | None
    last_login_at: datetime | None
    avatar_file_id: UUID | None
    phone: str | None
    alternate_email: str | None
    contact_address: str | None
    bio: str | None
    created_at: datetime
    updated_at: datetime


class RoleRead(BaseModel):
    id: UUID
    user_id: UUID
    role_code: str
    role_name: str
    faculty_id: UUID | None
    faculty_name: str | None
    offering_id: UUID | None
    valid_from: datetime | None
    valid_to: datetime | None


class SettingsRead(BaseModel):
    user_id: UUID
    theme: Literal["SYSTEM", "LIGHT", "DARK"]
    preferred_language: str
    timezone: str
    email_notifications: bool
    security_notifications: bool
    updated_at: datetime


class MeRead(BaseModel):
    user: UserRead
    roles: list[RoleRead]
    field_editable: list[str]
    student_profile: dict | None
    staff_profile: dict | None
    enterprise_profile: dict | None
    settings: SettingsRead


class ProfileUpdate(Input):
    phone: str | None = Field(default=None, max_length=30)
    alternate_email: EmailStr | Literal[""] | None = None
    contact_address: str | None = Field(default=None, max_length=1000)
    bio: str | None = Field(default=None, max_length=2000)
    skills: str | None = Field(default=None, max_length=5000)


class SettingsUpdate(Input):
    theme: Literal["SYSTEM", "LIGHT", "DARK"] | None = None
    preferred_language: Literal["vi", "en"] | None = None
    timezone: str | None = Field(default=None, max_length=64)
    email_notifications: bool | None = None
    security_notifications: bool | None = None

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("Múi giờ không hợp lệ") from exc
        return value

    @model_validator(mode="after")
    def non_null_fields(self):
        if any(value is None for value in self.model_dump(exclude_unset=True).values()):
            raise ValueError("Cài đặt không được null")
        return self


class ChangePassword(Input):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str

    _password = field_validator("new_password")(validate_password)


class ResetPassword(Input):
    token: str = Field(min_length=32, max_length=200)
    new_password: str
    confirm_password: str

    _password = field_validator("new_password")(validate_password)

    @model_validator(mode="after")
    def same_password(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Xác nhận mật khẩu không khớp")
        return self


class AcceptInvitation(Input):
    token: str = Field(min_length=32, max_length=200)
    new_password: str

    _password = field_validator("new_password")(validate_password)


class ForgotPassword(Input):
    identifier: str = Field(min_length=1, max_length=250)


class EmailChange(Input):
    new_email: EmailStr


class ConfirmEmailChange(Input):
    token: str = Field(min_length=32, max_length=200)


class SessionRead(BaseModel):
    id: UUID
    user_id: UUID
    created_at: datetime
    expires_at: datetime
    last_seen_at: datetime | None
    revoked_at: datetime | None
    ip_address: str | None
    user_agent: str | None
    is_current: bool
