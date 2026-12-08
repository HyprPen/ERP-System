from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StudentCreate(BaseModel):
    institution_id: UUID | None = None
    profile_id: UUID | None = None
    student_uid: str = Field(min_length=2, max_length=64)
    registration_number: str = Field(min_length=2, max_length=64)
    roll_number: str = Field(min_length=1, max_length=64)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=32)
    department_id: UUID
    program_id: UUID
    academic_year_id: UUID
    current_semester_id: UUID
    batch_id: UUID
    section_id: UUID | None = None
    enrollment_status: Literal["ACTIVE", "PROBATION", "GRADUATED", "SUSPENDED", "ARCHIVED"] = "ACTIVE"
    admission_date: date | None = None


class StudentUpdate(BaseModel):
    roll_number: str | None = Field(default=None, min_length=1, max_length=64)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=32)
    department_id: UUID | None = None
    program_id: UUID | None = None
    academic_year_id: UUID | None = None
    current_semester_id: UUID | None = None
    batch_id: UUID | None = None
    section_id: UUID | None = None
    enrollment_status: Literal["ACTIVE", "PROBATION", "GRADUATED", "SUSPENDED", "ARCHIVED"] | None = None
    admission_date: date | None = None


class StudentProgressionCreate(BaseModel):
    academic_year_id: UUID
    semester_id: UUID
    program_id: UUID | None = None
    batch_id: UUID | None = None
    section_id: UUID | None = None
    progression_status: Literal["ENROLLED", "PROMOTED", "DETAINED", "GRADUATED", "WITHDRAWN"]
    remarks: str | None = None


class StudentGuardianCreate(BaseModel):
    guardian_profile_id: UUID
    relationship: Literal["FATHER", "MOTHER", "GUARDIAN"] = "GUARDIAN"
    is_verified: bool = True


class StudentGuardianUpdate(BaseModel):
    relationship: Literal["FATHER", "MOTHER", "GUARDIAN"] | None = None
    is_verified: bool | None = None


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    profile_id: UUID | None
    student_uid: str
    registration_number: str
    roll_number: str
    full_name: str
    email: str
    phone: str | None
    date_of_birth: date | None
    gender: str | None
    photo_file_id: UUID | None
    department_id: UUID
    program_id: UUID
    academic_year_id: UUID
    current_semester_id: UUID
    batch_id: UUID
    section_id: UUID | None
    enrollment_status: str
    admission_date: date | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime
