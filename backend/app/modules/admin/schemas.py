from typing import Literal
from uuid import UUID

from pydantic import EmailStr, Field

from app.modules.auth.schemas import Input, RoleRead, UserRead


class UserStatusUpdate(Input):
    status: Literal["ACTIVE", "LOCKED", "SUSPENDED", "DISABLED"]
    reason: str = Field(min_length=5, max_length=2000)


class RoleGrant(Input):
    role_code: Literal["ADMIN", "TRAINING", "FACULTY", "ADVISOR", "REVIEWER", "PANEL", "STUDENT"]
    faculty_id: UUID | None = None
    offering_id: UUID | None = None


class InviteUser(Input):
    email: EmailStr
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    reason: str = Field(min_length=5, max_length=2000)
    roles: list[RoleGrant] = Field(min_length=1, max_length=20)


class AdminUserRead(UserRead):
    roles: list[RoleRead]
