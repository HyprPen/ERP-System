from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

SCOPE_TYPES = (
    "OVERALL_SEMESTER",
    "DEPARTMENT",
    "PROGRAM_CLASS",
    "SECTION",
    "SUBJECT",
    "BATCH",
    "EXAM",
    "HISTORICAL",
)
CRITERIA_TYPES = ("SGPA", "CGPA", "PERCENTAGE", "TOTAL_MARKS", "SUBJECT_MARKS")
TIE_BREAK_POLICIES = ("COMPETITION", "DENSE", "SECONDARY_PERCENTAGE")


class RankingComputeRequest(BaseModel):
    exam_id: UUID | None = None
    academic_year_id: UUID
    semester_id: UUID | None = None
    scope_type: Literal[
        "OVERALL_SEMESTER",
        "DEPARTMENT",
        "PROGRAM_CLASS",
        "SECTION",
        "SUBJECT",
        "BATCH",
        "EXAM",
        "HISTORICAL",
    ] = "OVERALL_SEMESTER"
    scope_id: UUID | None = None
    criteria: Literal[
        "SGPA", "CGPA", "PERCENTAGE", "TOTAL_MARKS", "SUBJECT_MARKS"
    ] = "SGPA"
    tie_break_policy: Literal[
        "COMPETITION", "DENSE", "SECONDARY_PERCENTAGE"
    ] = "COMPETITION"
    preview: bool = False
    limit: int | None = Field(default=None, ge=1, le=5000)
