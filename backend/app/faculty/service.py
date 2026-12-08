from __future__ import annotations

import io
from uuid import UUID

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.core.models import (
    AcademicYear,
    Batch,
    Course,
    CourseOffering,
    Department,
    Faculty,
    Institution,
    Program,
    Section,
    Semester,
)
from app.core.security import CurrentUser
from app.faculty.schemas import FacultyOut


def serialize_faculty(db: Session, fac: Faculty) -> dict:
    data = FacultyOut.model_validate(fac).model_dump(mode="json")
    dept = db.get(Department, fac.department_id)
    offerings = db.scalars(
        select(CourseOffering).where(CourseOffering.faculty_id == fac.id, CourseOffering.is_active.is_(True))
    ).all()
    data.update(
        {
            "department_code": dept.code if dept else None,
            "department_name": dept.name if dept else None,
            "assigned_offerings_count": len(offerings),
        }
    )
    return data


def serialize_faculty_assignment(db: Session, off: CourseOffering) -> dict:
    course = db.get(Course, off.course_id)
    dept = db.get(Department, off.department_id)
    prog = db.get(Program, off.program_id)
    ay = db.get(AcademicYear, off.academic_year_id)
    sem = db.get(Semester, off.semester_id)
    batch = db.get(Batch, off.batch_id)
    sec = db.get(Section, off.section_id) if off.section_id else None
    return {
        "course_offering_id": str(off.id),
        "course_id": str(off.course_id),
        "course_code": course.code if course else None,
        "course_title": course.title if course else None,
        "credits": float(course.credits) if course else None,
        "department_id": str(off.department_id),
        "department_code": dept.code if dept else None,
        "program_id": str(off.program_id),
        "program_code": prog.code if prog else None,
        "academic_year_id": str(off.academic_year_id),
        "academic_year_name": ay.name if ay else None,
        "semester_id": str(off.semester_id),
        "semester_name": sem.name if sem else None,
        "batch_id": str(off.batch_id),
        "batch_name": batch.name if batch else None,
        "section_id": str(off.section_id) if off.section_id else None,
        "section_name": sec.name if sec else None,
        "faculty_id": str(off.faculty_id) if off.faculty_id else None,
        "is_active": off.is_active,
    }


def assert_can_read_faculty(user: CurrentUser, fac: Faculty) -> None:
    if user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor():
        return
    if user.is_hod() and fac.department_id in user.hod_department_ids:
        return
    if user.is_faculty() and fac.profile_id == user.profile_id:
        return
    raise ForbiddenError("Not authorized to view this faculty record")


def assert_can_manage_faculty(user: CurrentUser, department_id: UUID) -> None:
    if user.is_super_admin() or user.is_college_admin():
        return
    if user.is_hod() and department_id in user.hod_department_ids:
        return
    raise ForbiddenError("Not authorized to create or modify faculty in this department")


def import_faculty_from_bytes(
    db: Session,
    *,
    raw_bytes: bytes,
    filename: str,
    actor: CurrentUser,
) -> dict:
    lower = filename.lower()
    try:
        if lower.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(raw_bytes), dtype=str)
        elif lower.endswith(".xlsx") or lower.endswith(".xls"):
            df = pd.read_excel(io.BytesIO(raw_bytes), dtype=str)
        else:
            raise ValidationAppError("Only .csv, .xlsx, and .xls files are supported")
    except ValidationAppError:
        raise
    except Exception as exc:
        raise ValidationAppError(f"Failed to parse import file: {exc}") from exc

    if df.empty:
        raise ValidationAppError("Uploaded file contains zero rows")
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    required = {"faculty_code", "full_name", "email", "department_code", "designation"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValidationAppError(
            f"Missing required columns: {', '.join(missing)}",
            details=[{"missing_columns": missing}],
        )

    inst = db.scalar(select(Institution).where(Institution.is_active.is_(True)).limit(1))
    if not inst:
        raise NotFoundError("No active institution found")

    depts = {d.code.upper(): d for d in db.scalars(select(Department)).all()}
    errors: list[dict] = []
    prepared: list[Faculty] = []
    seen_codes: set[str] = set()

    for idx, row in df.iterrows():
        row_num = int(idx) + 2
        code = str(row.get("faculty_code") or "").strip()
        name = str(row.get("full_name") or "").strip()
        email = str(row.get("email") or "").strip().lower()
        dept_code = str(row.get("department_code") or "").strip().upper()
        desig = str(row.get("designation") or "").strip()

        row_errs = []
        if not code or code == "nan":
            row_errs.append("faculty_code is required")
        elif code in seen_codes:
            row_errs.append(f"Duplicate faculty_code '{code}' in file")
        seen_codes.add(code)

        if not name or name == "nan":
            row_errs.append("full_name is required")
        if not email or "@" not in email:
            row_errs.append("Valid email is required")
        if not desig or desig == "nan":
            row_errs.append("designation is required")

        dept = depts.get(dept_code)
        if not dept:
            row_errs.append(f"Unknown department_code '{dept_code}'")
        elif actor.is_hod() and not (actor.is_super_admin() or actor.is_college_admin()) and dept.id not in actor.hod_department_ids:
            row_errs.append(f"HOD cannot import faculty into department '{dept_code}'")

        if code and db.scalar(select(Faculty.id).where(Faculty.institution_id == inst.id, Faculty.faculty_code == code)):
            row_errs.append(f"faculty_code '{code}' already exists")

        if row_errs:
            errors.append({"row": row_num, "errors": row_errs})
            continue

        phone_val = str(row.get("phone") or "").strip()
        if phone_val.lower() == "nan":
            phone_val = ""
        qual_val = str(row.get("qualification") or "").strip()
        if qual_val.lower() == "nan":
            qual_val = ""

        prepared.append(
            Faculty(
                institution_id=inst.id,
                faculty_code=code,
                full_name=name,
                email=email,
                phone=phone_val or None,
                department_id=dept.id,
                designation=desig,
                qualification=qual_val or None,
                account_status="ACTIVE",
            )
        )

    if errors:
        raise ValidationAppError(
            f"Faculty import validation failed for {len(errors)} row(s); zero records imported.",
            details=errors,
        )

    created_ids: list[str] = []
    for fac in prepared:
        db.add(fac)
        db.flush()
        created_ids.append(str(fac.id))
    return {"imported_count": len(created_ids), "faculty_ids": created_ids}
