from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MarkGridEntryInput(BaseModel):
    exam_registration_id: UUID
    exam_component_id: UUID
    marks_obtained: Decimal | None = None
    is_absent: bool = False
    remarks: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_absent_invariant(self) -> "MarkGridEntryInput":
        if self.is_absent and self.marks_obtained is not None:
            raise ValueError("marks_obtained must be null when is_absent is true")
        if self.marks_obtained is not None and self.marks_obtained < Decimal("0"):
            raise ValueError("marks_obtained cannot be negative")
        return self


class MarksGridSaveRequest(BaseModel):
    exam_id: UUID
    course_offering_id: UUID
    entries: list[MarkGridEntryInput] = Field(min_length=1)


class MarksImportStageRequest(BaseModel):
    column_mapping: dict[str, str] = Field(default_factory=dict)


class MarksWorkflowRequest(BaseModel):
    exam_id: UUID | None = None
    course_offering_id: UUID | None = None
    exam_component_id: UUID | None = None
    mark_ids: list[UUID] | None = None
    reason: str | None = Field(default=None, max_length=500)


class MarksCorrectRequest(BaseModel):
    mark_id: UUID | None = None
    exam_registration_id: UUID | None = None
    exam_component_id: UUID | None = None
    marks_obtained: Decimal | None = None
    is_absent: bool = False
    remarks: str | None = Field(default=None, max_length=500)
    reason: str = Field(min_length=10, max_length=500)

    @model_validator(mode="after")
    def validate_target_and_absent(self) -> "MarksCorrectRequest":
        if not self.mark_id and not (self.exam_registration_id and self.exam_component_id):
            raise ValueError(
                "Either mark_id or (exam_registration_id and exam_component_id) is required"
            )
        if self.is_absent and self.marks_obtained is not None:
            raise ValueError("marks_obtained must be null when is_absent is true")
        if self.marks_obtained is not None and self.marks_obtained < Decimal("0"):
            raise ValueError("marks_obtained cannot be negative")
        return self


class MarkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    exam_registration_id: UUID
    exam_component_id: UUID
    marks_obtained: Decimal | None
    is_absent: bool
    remarks: str | None
    workflow_status: str
    entered_by: UUID | None
    submitted_by: UUID | None
    submitted_at: datetime | None
    verified_by: UUID | None
    verified_at: datetime | None
    locked_by: UUID | None
    locked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MarksStagingRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    batch_id: UUID
    row_number: int
    raw_payload: dict[str, Any]
    resolved_student_id: UUID | None
    resolved_registration_id: UUID | None
    resolved_component_id: UUID | None
    parsed_marks: Decimal | None
    is_absent: bool
    validation_status: str
    validation_errors: list[Any]
