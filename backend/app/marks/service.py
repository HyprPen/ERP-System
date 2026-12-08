from __future__ import annotations

import io
import math
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

import pandas as pd
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.core.models import (
    CourseOffering,
    ExamComponent,
    ExamRegistration,
    Mark,
    MarksChangeHistory,
    Student,
)
from app.core.security import CurrentUser


def assert_can_access_marks_module(user: CurrentUser) -> None:
    if user.is_student() or user.is_guardian():
        raise ForbiddenError(
            "Students and guardians cannot access raw marks or marks history",
            code="FORBIDDEN",
        )


def get_faculty_offering_ids(db: Session, faculty_id: UUID) -> set[UUID]:
    direct = set(
        db.scalars(
            select(CourseOffering.id).where(CourseOffering.faculty_id == faculty_id)
        ).all()
    )
    via_comp = set(
        db.scalars(
            select(ExamComponent.course_offering_id).where(
                ExamComponent.assigned_faculty_id == faculty_id
            )
        ).all()
    )
    return direct | via_comp


def assert_offering_scope(
    db: Session,
    user: CurrentUser,
    offering: CourseOffering,
    component: ExamComponent | None = None,
) -> None:
    assert_can_access_marks_module(user)
    if user.is_super_admin() or user.is_college_admin() or user.is_exam_controller():
        return
    if user.is_auditor():
        return
    if user.is_hod():
        if offering.department_id not in user.hod_department_ids:
            raise ForbiddenError(
                "HOD access is restricted to assigned department(s)",
                code="DEPARTMENT_SCOPE_DENIED",
            )
        return
    if user.is_faculty():
        if not user.faculty_id:
            raise ForbiddenError("Faculty profile is not linked")
        if component is not None:
            is_comp_assigned = component.assigned_faculty_id == user.faculty_id
            is_off_assigned = offering.faculty_id == user.faculty_id
            if not (is_comp_assigned or is_off_assigned):
                raise ForbiddenError(
                    "Faculty is not assigned to this exam component or course offering",
                    code="FACULTY_SCOPE_DENIED",
                )
            return
        allowed = get_faculty_offering_ids(db, user.faculty_id)
        if offering.id not in allowed:
            raise ForbiddenError(
                "Faculty is not assigned to this course offering",
                code="FACULTY_SCOPE_DENIED",
            )
        return
    raise ForbiddenError("Not authorized for this marks operation")


def clean_cell_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    if pd.isna(val):
        return None
    return val


def parse_marks_file_to_records(
    raw_bytes: bytes, filename: str
) -> tuple[list[str], list[dict[str, Any]]]:
    lower = filename.lower()
    try:
        if lower.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(raw_bytes), dtype=str, keep_default_na=False)
        elif lower.endswith(".xlsx") or lower.endswith(".xls"):
            df = pd.read_excel(io.BytesIO(raw_bytes), dtype=str, keep_default_na=False)
        else:
            raise ValidationAppError("Only .csv, .xlsx, and .xls files are supported")
    except ValidationAppError:
        raise
    except Exception as exc:
        raise ValidationAppError(f"Failed to parse uploaded marks file: {exc}") from exc

    headers = [str(c).strip() for c in df.columns]
    if not headers:
        raise ValidationAppError("Uploaded file contains no columns")
    df.columns = headers
    if df.empty:
        raise ValidationAppError("Uploaded file contains zero data rows")

    records: list[dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        cleaned = {
            str(k): (None if clean_cell_value(v) is None else str(v).strip())
            for k, v in row.items()
        }
        records.append(cleaned)
    return headers, records


def parse_absent_flag(raw: Any) -> tuple[bool, bool]:
    """Returns (is_absent, valid)."""
    if raw is None:
        return False, True
    s = str(raw).strip().lower()
    if s in {"", "0", "false", "no", "n", "present", "p"}:
        return False, True
    if s in {"1", "true", "yes", "y", "absent", "ab"}:
        return True, True
    return False, False


def parse_decimal_marks(raw: Any) -> tuple[Decimal | None, str | None]:
    if raw is None or str(raw).strip() == "":
        return None, "Missing marks when is_absent is false"
    try:
        val = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError):
        return None, f"Non-numeric marks value: '{raw}'"
    if not val.is_finite():
        return None, f"Invalid marks value: '{raw}'"
    return val.quantize(Decimal("0.01")), None


def append_marks_history(
    db: Session,
    *,
    mark: Mark,
    action: str,
    old_marks: Decimal | None,
    new_marks: Decimal | None,
    old_is_absent: bool | None,
    new_is_absent: bool | None,
    old_status: str | None,
    new_status: str | None,
    reason: str | None,
    changed_by: UUID,
) -> MarksChangeHistory:
    hist = MarksChangeHistory(
        mark_id=mark.id,
        exam_registration_id=mark.exam_registration_id,
        exam_component_id=mark.exam_component_id,
        action=action,
        old_marks=old_marks,
        new_marks=new_marks,
        old_is_absent=old_is_absent,
        new_is_absent=new_is_absent,
        old_status=old_status,
        new_status=new_status,
        reason=reason,
        changed_by=changed_by,
    )
    db.add(hist)
    return hist


def resolve_student_lookup(
    students: list[Student], identifier: str | None, mapping_key: str
) -> Student | None:
    if not identifier:
        return None
    norm = identifier.strip().lower()
    for s in students:
        if mapping_key in {"roll_number", "roll_no"} and s.roll_number.lower() == norm:
            return s
        if mapping_key == "student_uid" and s.student_uid.lower() == norm:
            return s
        if mapping_key == "registration_number" and s.registration_number.lower() == norm:
            return s
        if mapping_key == "email" and s.email.lower() == norm:
            return s
        if mapping_key in {"student_identifier", "identifier", "student"}:
            if (
                s.roll_number.lower() == norm
                or s.student_uid.lower() == norm
                or s.registration_number.lower() == norm
                or s.email.lower() == norm
            ):
                return s
    return None
