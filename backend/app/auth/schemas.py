from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    account_type: str = Field(default="Student")


class RefreshRequest(BaseModel):
    refresh_token: str | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    preferred_theme: Literal["light", "dark", "system"] | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class AdminUserCreateRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    institution_id: UUID | None = None
    role_id: UUID | None = None
    role_name: str | None = None
    department_id: UUID | None = None
    status: Literal["ACTIVE", "INACTIVE", "SUSPENDED"] = "ACTIVE"
    email_verified: bool = True


class AdminUserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    status: Literal["ACTIVE", "INACTIVE", "SUSPENDED"] | None = None
    preferred_theme: Literal["light", "dark", "system"] | None = None
    institution_id: UUID | None = None
    email_verified: bool | None = None


class AssignUserRoleRequest(BaseModel):
    role_id: UUID | None = None
    role_name: str | None = None
    institution_id: UUID | None = None
    department_id: UUID | None = None


class UserMeOut(BaseModel):
    id: UUID
    email: str
    full_name: str
    phone: str | None = None
    institution_id: UUID | None = None
    status: str
    email_verified: bool
    preferred_theme: str
    avatar_file_id: UUID | None = None
    roles: list[str]
    role_slugs: list[str]
    permissions: list[str]
    hod_department_ids: list[UUID]
    faculty_id: UUID | None = None
    student_id: UUID | None = None
    guardian_student_ids: list[UUID]


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    description: str | None
    is_system: bool


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    module: str
    description: str | None


class UserRoleOut(BaseModel):
    id: UUID
    role_id: UUID
    role_name: str
    role_slug: str
    institution_id: UUID | None
    department_id: UUID | None
    is_active: bool
    created_at: datetime
