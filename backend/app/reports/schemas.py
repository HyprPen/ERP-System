from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

REPORT_TEMPLATES = (
    "INDIVIDUAL_MARKSHEET",
    "SEMESTER_TRANSCRIPT",
    "ACADEMIC_PERFORMANCE_REPORT",
    "DEPARTMENT_SUMMARY",
    "MERIT_LIST",
    "EXAM_STATISTICS",
)


class ReportGenerateRequest(BaseModel):
    template_type: Literal[
        "INDIVIDUAL_MARKSHEET",
        "SEMESTER_TRANSCRIPT",
        "ACADEMIC_PERFORMANCE_REPORT",
        "DEPARTMENT_SUMMARY",
        "MERIT_LIST",
        "EXAM_STATISTICS",
    ]
    exam_id: UUID | None = None
    student_id: UUID | None = None
    result_id: UUID | None = None
    department_id: UUID | None = None
    program_id: UUID | None = None
    academic_year_id: UUID | None = None
    semester_id: UUID | None = None
    ranking_run_id: UUID | None = None
    title: str | None = Field(default=None, max_length=200)


class ReportExportRequest(BaseModel):
    export_scope: Literal[
        "RESULTS",
        "MARKS",
        "MERIT_LIST",
        "EXAM_STATISTICS",
    ] = "RESULTS"
    exam_id: UUID | None = None
    department_id: UUID | None = None
    program_id: UUID | None = None
    academic_year_id: UUID | None = None
    semester_id: UUID | None = None
    course_offering_id: UUID | None = None
    ranking_run_id: UUID | None = None
    title: str | None = Field(default=None, max_length=200)
