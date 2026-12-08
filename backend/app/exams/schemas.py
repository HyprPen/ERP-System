from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

EXAM_TYPES = ("REGULAR", "MID_SEM", "END_SEM", "SUPPLEMENTARY", "SPECIAL")
EXAM_STATUSES = (
    "DRAFT",
    "SCHEDULED",
    "ONGOING",
    "MARKS_ENTRY",
    "VERIFICATION",
    "COMPLETED",
    "ARCHIVED",
)
COMPONENT_TYPES = (
    "INTERNAL_ASSESSMENT",
    "MID_SEMESTER",
    "END_SEMESTER",
    "PRACTICAL",
    "LABORATORY",
    "VIVA",
    "PROJECT",
)
REGISTRATION_STATUSES = (
    "REGISTERED",
    "DEBARRED",
    "ABSENT",
    "MALPRACTICE",
    "WITHHELD",
)


class ExamCreate(BaseModel):
    institution_id: UUID | None = None
    name: str = Field(min_length=2, max_length=200)
    exam_code: str = Field(min_length=2, max_length=64)
    exam_type: Literal["REGULAR", "MID_SEM", "END_SEM", "SUPPLEMENTARY", "SPECIAL"]
    academic_year_id: UUID
    semester_id: UUID
    department_id: UUID | None = None
    program_id: UUID | None = None
    course_offering_id: UUID | None = None
    marks_entry_deadline: datetime | None = None
    eligibility_min_attendance_pct: Decimal = Field(
        default=Decimal("0.00"), ge=0, le=100
    )
    status: Literal[
        "DRAFT",
        "SCHEDULED",
        "ONGOING",
        "MARKS_ENTRY",
        "VERIFICATION",
        "COMPLETED",
        "ARCHIVED",
    ] = "DRAFT"


class ExamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    exam_code: str | None = Field(default=None, min_length=2, max_length=64)
    exam_type: (
        Literal["REGULAR", "MID_SEM", "END_SEM", "SUPPLEMENTARY", "SPECIAL"] | None
    ) = None
    academic_year_id: UUID | None = None
    semester_id: UUID | None = None
    department_id: UUID | None = None
    program_id: UUID | None = None
    course_offering_id: UUID | None = None
    marks_entry_deadline: datetime | None = None
    eligibility_min_attendance_pct: Decimal | None = Field(
        default=None, ge=0, le=100
    )
    status: (
        Literal[
            "DRAFT",
            "SCHEDULED",
            "ONGOING",
            "MARKS_ENTRY",
            "VERIFICATION",
            "COMPLETED",
            "ARCHIVED",
        ]
        | None
    ) = None


class ExamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    name: str
    exam_code: str
    exam_type: str
    academic_year_id: UUID
    semester_id: UUID
    department_id: UUID | None
    program_id: UUID | None
    course_offering_id: UUID | None
    marks_entry_deadline: datetime | None
    eligibility_min_attendance_pct: Decimal
    status: str
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime


class ExamComponentInput(BaseModel):
    course_offering_id: UUID
    component_type: Literal[
        "INTERNAL_ASSESSMENT",
        "MID_SEMESTER",
        "END_SEMESTER",
        "PRACTICAL",
        "LABORATORY",
        "VIVA",
        "PROJECT",
    ]
    name: str = Field(min_length=1, max_length=120)
    max_marks: Decimal = Field(gt=0, le=10000)
    passing_marks: Decimal = Field(default=Decimal("0.00"), ge=0)
    weight_percentage: Decimal = Field(default=Decimal("0.00"), ge=0, le=100)
    is_mandatory_to_pass: bool = True
    assigned_faculty_id: UUID | None = None
    display_order: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_marks_bounds(self) -> "ExamComponentInput":
        if self.passing_marks > self.max_marks:
            raise ValueError("passing_marks cannot exceed max_marks")
        return self


class ExamComponentBatchCreate(BaseModel):
    course_offering_id: UUID | None = None
    components: list[ExamComponentInput] = Field(min_length=1)


class ExamComponentUpdate(BaseModel):
    component_type: (
        Literal[
            "INTERNAL_ASSESSMENT",
            "MID_SEMESTER",
            "END_SEMESTER",
            "PRACTICAL",
            "LABORATORY",
            "VIVA",
            "PROJECT",
        ]
        | None
    ) = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    max_marks: Decimal | None = Field(default=None, gt=0, le=10000)
    passing_marks: Decimal | None = Field(default=None, ge=0)
    weight_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    is_mandatory_to_pass: bool | None = None
    assigned_faculty_id: UUID | None = None
    display_order: int | None = Field(default=None, ge=1)


class ExamComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    exam_id: UUID
    course_offering_id: UUID
    component_type: str
    name: str
    max_marks: Decimal
    passing_marks: Decimal
    weight_percentage: Decimal
    is_mandatory_to_pass: bool
    assigned_faculty_id: UUID | None
    display_order: int
    created_at: datetime
    updated_at: datetime


class ExamRegistrationCreate(BaseModel):
    auto_sync: bool = False
    student_id: UUID | None = None
    course_offering_id: UUID | None = None
    hall_ticket_number: str | None = Field(default=None, max_length=64)
    is_eligible: bool = True
    ineligibility_reason: str | None = None
    registration_status: Literal[
        "REGISTERED", "DEBARRED", "ABSENT", "MALPRACTICE", "WITHHELD"
    ] = "REGISTERED"


class ExamRegistrationUpdate(BaseModel):
    registration_id: UUID | None = None
    hall_ticket_number: str | None = Field(default=None, max_length=64)
    is_eligible: bool | None = None
    ineligibility_reason: str | None = None
    registration_status: (
        Literal["REGISTERED", "DEBARRED", "ABSENT", "MALPRACTICE", "WITHHELD"] | None
    ) = None


class EligibilityRecordInput(BaseModel):
    registration_id: UUID | None = None
    student_id: UUID | None = None
    course_offering_id: UUID | None = None
    attendance_pct: Decimal | None = Field(default=None, ge=0, le=100)
    is_eligible: bool | None = None
    ineligibility_reason: str | None = None
    registration_status: (
        Literal["REGISTERED", "DEBARRED", "ABSENT", "MALPRACTICE", "WITHHELD"] | None
    ) = None


class ExamEligibilityRequest(BaseModel):
    course_offering_id: UUID | None = None
    min_attendance_pct: Decimal | None = Field(default=None, ge=0, le=100)
    records: list[EligibilityRecordInput] = Field(default_factory=list)


class ExamRegistrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    exam_id: UUID
    student_id: UUID
    course_offering_id: UUID
    hall_ticket_number: str | None
    is_eligible: bool
    ineligibility_reason: str | None
    registration_status: str
    created_at: datetime
    updated_at: datetime
