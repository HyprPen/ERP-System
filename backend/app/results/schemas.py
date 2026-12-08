from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GradeBandInput(BaseModel):
    min_percentage: Decimal = Field(ge=0, le=100)
    max_percentage: Decimal = Field(ge=0, le=100)
    grade_letter: str = Field(min_length=1, max_length=12)
    grade_point: Decimal = Field(ge=0, le=100)
    is_pass: bool
    remarks: str | None = Field(default=None, max_length=120)
    display_order: int = Field(default=1, ge=1)


class GradeSchemeCreate(BaseModel):
    institution_id: UUID | None = None
    program_id: UUID | None = None
    academic_year_id: UUID | None = None
    name: str = Field(min_length=2, max_length=160)
    code: str = Field(min_length=2, max_length=64)
    version: int = Field(default=1, ge=1)
    rounding_scale: int = Field(default=2, ge=0, le=6)
    rounding_mode: Literal["ROUND_HALF_UP"] = "ROUND_HALF_UP"
    pass_percentage: Decimal = Field(default=Decimal("40.00"), ge=0, le=100)
    is_default: bool = False
    is_active: bool = True
    bands: list[GradeBandInput] | None = None


class GradeSchemeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    pass_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    rounding_scale: int | None = Field(default=None, ge=0, le=6)
    is_default: bool | None = None
    is_active: bool | None = None


class GradeBandsReplaceRequest(BaseModel):
    bands: list[GradeBandInput] = Field(min_length=1)


class GradeBandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    grade_scheme_id: UUID
    min_percentage: Decimal
    max_percentage: Decimal
    grade_letter: str
    grade_point: Decimal
    is_pass: bool
    remarks: str | None
    display_order: int


class GradeSchemeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    institution_id: UUID
    program_id: UUID | None
    academic_year_id: UUID | None
    name: str
    code: str
    version: int
    rounding_scale: int
    rounding_mode: str
    pass_percentage: Decimal
    is_default: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ResultComputeRequest(BaseModel):
    exam_id: UUID
    department_id: UUID | None = None
    program_id: UUID | None = None
    student_ids: list[UUID] | None = None
    grade_scheme_id: UUID | None = None
    publication_id: UUID | None = None
    publication_title: str | None = Field(default=None, max_length=200)


class ResultLifecycleRequest(BaseModel):
    publication_id: UUID | None = None
    exam_id: UUID | None = None
    department_id: UUID | None = None
    program_id: UUID | None = None
    scheduled_publish_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class ResultPublicationCreate(BaseModel):
    institution_id: UUID | None = None
    exam_id: UUID
    department_id: UUID | None = None
    program_id: UUID | None = None
    title: str = Field(min_length=2, max_length=200)
    scheduled_publish_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class ResultPublicationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    scheduled_publish_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class SubjectMarkRevisionInput(BaseModel):
    result_subject_id: UUID | None = None
    course_offering_id: UUID | None = None
    exam_component_id: UUID | None = None
    marks_obtained: Decimal | None = Field(default=None, ge=0)
    is_absent: bool = False
    remarks: str | None = None

    @model_validator(mode="after")
    def validate_target(self) -> "SubjectMarkRevisionInput":
        if not self.result_subject_id and not self.course_offering_id:
            raise ValueError("Either result_subject_id or course_offering_id is required")
        if self.is_absent and self.marks_obtained is not None:
            raise ValueError("marks_obtained must be null when is_absent is true")
        return self


class ResultReviseRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    revaluation_request_id: UUID | None = None
    mark_updates: list[SubjectMarkRevisionInput] = Field(min_length=1)


class RevaluationCreateRequest(BaseModel):
    result_id: UUID
    result_subject_id: UUID | None = None
    request_type: Literal["REVALUATION", "RETOTALING", "CORRECTION"] = "REVALUATION"
    reason: str = Field(min_length=5, max_length=1000)


class RevaluationActionRequest(BaseModel):
    reviewer_remarks: str | None = Field(default=None, max_length=500)
    revised_marks_payload: dict[str, Any] | None = None


class RevaluationApplyRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    mark_updates: list[SubjectMarkRevisionInput] | None = None
