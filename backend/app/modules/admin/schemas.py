from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, EmailStr, Field, field_validator, model_validator

from app.modules.auth.schemas import Input, RoleRead, UserRead

UserSort = Literal[
    "created_at",
    "-created_at",
    "full_name",
    "-full_name",
    "email",
    "-email",
    "username",
    "-username",
    "last_login_at",
    "-last_login_at",
    "status",
    "-status",
]
AuditSort = Literal[
    "created_at",
    "-created_at",
    "action",
    "-action",
    "entity",
    "-entity",
    "actor_name",
    "-actor_name",
]
UserStatusFilter = Literal["INVITED", "ACTIVE", "LOCKED", "SUSPENDED", "DISABLED"]


class UserStatusUpdate(Input):
    status: Literal["ACTIVE", "LOCKED", "SUSPENDED", "DISABLED"]
    reason: str = Field(min_length=5, max_length=2000)


class RoleGrant(Input):
    role_code: Literal["ADMIN", "TRAINING", "FACULTY", "ADVISOR", "REVIEWER", "PANEL", "STUDENT"]
    faculty_id: UUID | None = None
    offering_id: UUID | None = None
    valid_from: AwareDatetime | None = None
    valid_to: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.valid_from and self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("Thời hạn kết thúc phải sau thời điểm bắt đầu")
        return self


class RoleDecision(Input):
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    reason: str = Field(min_length=5, max_length=2000)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value):
        return value.strip() if isinstance(value, str) else value


class AssignRole(RoleGrant, RoleDecision):
    pass


class RolePeriod(RoleDecision):
    valid_from: AwareDatetime | None
    valid_to: AwareDatetime | None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.valid_from and self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("Thời hạn kết thúc phải sau thời điểm bắt đầu")
        return self


class InviteUser(Input):
    email: EmailStr
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    reason: str = Field(min_length=5, max_length=2000)
    roles: list[RoleGrant] = Field(min_length=1, max_length=20)

    @field_validator("reason", "username", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class AdminUserRead(UserRead):
    roles: list[RoleRead]
