from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class FacultyCreate(BaseModel):
    institution_id: UUID | None = None
    profile_id: UUID | None = None
    faculty_code: str = Field(min_length=2, max_length=64)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)
    department_id: UUID
    designation: str = Field(min_length=2, max_length=120)
    qualification: str | None = Field(default=None, max_length=200)
    account_status: Literal["ACTIVE", "INACTIVE", "ARCHIVED"] = "ACTIVE"


class FacultyUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    department_id: UUID | None = None
    designation: str | None = Field(default=None, min_length=2, max_length=120)
    qualification: str | None = Field(default=None, max_length=200)
    account_status: Literal["ACTIVE", "INACTIVE", "ARCHIVED"] | None = None


class FacultyAssignmentCreate(BaseModel):
    course_offering_id: UUID


class FacultyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    profile_id: UUID | None
    faculty_code: str
    full_name: str
    email: str
    phone: str | None
    department_id: UUID
    designation: str
    qualification: str | None
    account_status: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime
