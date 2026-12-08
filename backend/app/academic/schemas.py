from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InstitutionCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=200)
    short_name: str | None = Field(default=None, max_length=64)
    address: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    website: str | None = None
    grading_policy_notes: str | None = None
    is_active: bool = True


class InstitutionUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    short_name: str | None = Field(default=None, max_length=64)
    address: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    website: str | None = None
    grading_policy_notes: str | None = None
    is_active: bool | None = None


class InstitutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    name: str
    short_name: str | None
    address: str | None
    contact_email: str | None
    contact_phone: str | None
    website: str | None
    logo_file_id: UUID | None
    grading_policy_notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DepartmentCreate(BaseModel):
    institution_id: UUID | None = None
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=200)
    hod_profile_id: UUID | None = None
    is_active: bool = True


class DepartmentUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    hod_profile_id: UUID | None = None
    is_active: bool | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    code: str
    name: str
    hod_profile_id: UUID | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProgramCreate(BaseModel):
    institution_id: UUID | None = None
    department_id: UUID
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=200)
    degree_type: Literal["UG", "PG", "DIPLOMA", "PHD"]
    duration_semesters: int = Field(ge=1, le=20)
    total_credits: Decimal = Field(default=Decimal("0.00"), ge=0)
    is_active: bool = True


class ProgramUpdate(BaseModel):
    department_id: UUID | None = None
    code: str | None = Field(default=None, min_length=2, max_length=32)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    degree_type: Literal["UG", "PG", "DIPLOMA", "PHD"] | None = None
    duration_semesters: int | None = Field(default=None, ge=1, le=20)
    total_credits: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ProgramOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    department_id: UUID
    code: str
    name: str
    degree_type: str
    duration_semesters: int
    total_credits: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AcademicYearCreate(BaseModel):
    institution_id: UUID | None = None
    name: str = Field(min_length=2, max_length=64)
    code: str = Field(min_length=2, max_length=32)
    start_date: date
    end_date: date
    is_current: bool = False
    is_active: bool = True


class AcademicYearUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=64)
    code: str | None = Field(default=None, min_length=2, max_length=32)
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool | None = None
    is_active: bool | None = None


class AcademicYearOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    name: str
    code: str
    start_date: date
    end_date: date
    is_current: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SemesterCreate(BaseModel):
    institution_id: UUID | None = None
    academic_year_id: UUID
    program_id: UUID | None = None
    semester_number: int = Field(ge=1, le=20)
    name: str = Field(min_length=2, max_length=120)
    start_date: date | None = None
    end_date: date | None = None
    status: Literal["PLANNED", "ACTIVE", "CLOSED"] = "PLANNED"


class SemesterUpdate(BaseModel):
    program_id: UUID | None = None
    semester_number: int | None = Field(default=None, ge=1, le=20)
    name: str | None = Field(default=None, min_length=2, max_length=120)
    start_date: date | None = None
    end_date: date | None = None
    status: Literal["PLANNED", "ACTIVE", "CLOSED"] | None = None


class SemesterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    academic_year_id: UUID
    program_id: UUID | None
    semester_number: int
    name: str
    start_date: date | None
    end_date: date | None
    status: str
    created_at: datetime
    updated_at: datetime


class BatchCreate(BaseModel):
    institution_id: UUID | None = None
    program_id: UUID
    name: str = Field(min_length=2, max_length=64)
    admission_year: int = Field(ge=1950, le=2100)
    is_active: bool = True


class BatchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=64)
    admission_year: int | None = Field(default=None, ge=1950, le=2100)
    is_active: bool | None = None


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    program_id: UUID
    name: str
    admission_year: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SectionCreate(BaseModel):
    batch_id: UUID
    name: str = Field(min_length=1, max_length=32)
    capacity: int | None = Field(default=None, gt=0, le=1000)
    is_active: bool = True


class SectionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=32)
    capacity: int | None = Field(default=None, gt=0, le=1000)
    is_active: bool | None = None


class SectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    batch_id: UUID
    name: str
    capacity: int | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CourseCreate(BaseModel):
    institution_id: UUID | None = None
    department_id: UUID
    code: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=2, max_length=200)
    credits: Decimal = Field(gt=0, le=30)
    course_type: Literal["CORE", "ELECTIVE", "LAB", "PROJECT"] = "CORE"
    max_marks: Decimal = Field(default=Decimal("100.00"), gt=0)
    passing_percentage: Decimal = Field(default=Decimal("40.00"), ge=0, le=100)
    is_active: bool = True


class CourseUpdate(BaseModel):
    department_id: UUID | None = None
    code: str | None = Field(default=None, min_length=2, max_length=32)
    title: str | None = Field(default=None, min_length=2, max_length=200)
    credits: Decimal | None = Field(default=None, gt=0, le=30)
    course_type: Literal["CORE", "ELECTIVE", "LAB", "PROJECT"] | None = None
    max_marks: Decimal | None = Field(default=None, gt=0)
    passing_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    is_active: bool | None = None


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    department_id: UUID
    code: str
    title: str
    credits: Decimal
    course_type: str
    max_marks: Decimal
    passing_percentage: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CourseOfferingCreate(BaseModel):
    institution_id: UUID | None = None
    course_id: UUID
    department_id: UUID
    program_id: UUID
    academic_year_id: UUID
    semester_id: UUID
    batch_id: UUID
    section_id: UUID | None = None
    faculty_id: UUID | None = None
    grade_scheme_id: UUID | None = None
    is_active: bool = True


class CourseOfferingUpdate(BaseModel):
    faculty_id: UUID | None = None
    grade_scheme_id: UUID | None = None
    section_id: UUID | None = None
    is_active: bool | None = None


class CourseOfferingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    course_id: UUID
    department_id: UUID
    program_id: UUID
    academic_year_id: UUID
    semester_id: UUID
    batch_id: UUID
    section_id: UUID | None
    faculty_id: UUID | None
    grade_scheme_id: UUID | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
