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
    CourseOffering,
    Department,
    Enrollment,
    ExamComponent,
    Institution,
    Program,
    Section,
    Semester,
    Student,
    StudentAcademicHistory,
)
from app.core.security import CurrentUser
from app.students.schemas import StudentOut


def serialize_student(db: Session, student: Student) -> dict:
    data = StudentOut.model_validate(student).model_dump(mode="json")
    dept = db.get(Department, student.department_id)
    prog = db.get(Program, student.program_id)
    ay = db.get(AcademicYear, student.academic_year_id)
    sem = db.get(Semester, student.current_semester_id)
    batch = db.get(Batch, student.batch_id)
    sec = db.get(Section, student.section_id) if student.section_id else None
    data.update(
        {
            "department_code": dept.code if dept else None,
            "department_name": dept.name if dept else None,
            "program_code": prog.code if prog else None,
            "program_name": prog.name if prog else None,
            "academic_year_name": ay.name if ay else None,
            "semester_name": sem.name if sem else None,
            "semester_number": sem.semester_number if sem else None,
            "batch_name": batch.name if batch else None,
            "section_name": sec.name if sec else None,
        }
    )
    return data


def get_faculty_accessible_student_ids(db: Session, faculty_id: UUID) -> list[UUID]:
    offering_ids_direct = list(
        db.scalars(select(CourseOffering.id).where(CourseOffering.faculty_id == faculty_id)).all()
    )
    offering_ids_comp = list(
        db.scalars(select(ExamComponent.course_offering_id).where(ExamComponent.assigned_faculty_id == faculty_id)).all()
    )
    offering_ids = list(set(offering_ids_direct + offering_ids_comp))
    if not offering_ids:
        return []
    return list(
        db.scalars(
            select(Enrollment.student_id).where(Enrollment.course_offering_id.in_(offering_ids)).distinct()
        ).all()
    )


def assert_can_read_student(db: Session, user: CurrentUser, student: Student) -> None:
    if user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor():
        return
    if user.is_hod():
        if student.department_id in user.hod_department_ids:
            return
    if user.is_faculty() and user.faculty_id:
        allowed_ids = get_faculty_accessible_student_ids(db, user.faculty_id)
        if student.id in allowed_ids:
            return
    if user.is_student():
        if student.profile_id == user.profile_id:
            return
    if user.is_guardian():
        if student.id in user.guardian_student_ids:
            return
    raise ForbiddenError("You do not have permission to access this student record")


def assert_can_manage_student(user: CurrentUser, department_id: UUID) -> None:
    if user.is_super_admin() or user.is_college_admin():
        return
    if user.is_hod() and department_id in user.hod_department_ids:
        return
    raise ForbiddenError("Not authorized to create or modify students in this department")


def parse_students_dataframe(raw_bytes: bytes, filename: str) -> pd.DataFrame:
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
    return df


def import_students_from_bytes(
    db: Session,
    *,
    raw_bytes: bytes,
    filename: str,
    actor: CurrentUser,
) -> dict:
    df = parse_students_dataframe(raw_bytes, filename)
    required_cols = {"student_uid", "registration_number", "roll_number", "full_name", "email"}
    missing_cols = sorted(required_cols - set(df.columns))
    if missing_cols:
        raise ValidationAppError(
            f"Missing required columns: {', '.join(missing_cols)}",
            details=[{"missing_columns": missing_cols}],
        )

    inst = db.scalar(select(Institution).where(Institution.is_active.is_(True)).limit(1))
    if not inst:
        raise NotFoundError("No active institution found")

    depts = {d.code.upper(): d for d in db.scalars(select(Department)).all()}
    progs = {p.code.upper(): p for p in db.scalars(select(Program)).all()}
    years = {y.code.upper(): y for y in db.scalars(select(AcademicYear)).all()}
    years_by_name = {y.name: y for y in years.values()}

    errors: list[dict] = []
    prepared: list[tuple[Student, StudentAcademicHistory]] = []
    seen_uids: set[str] = set()
    seen_regs: set[str] = set()

    for idx, row in df.iterrows():
        row_num = int(idx) + 2
        uid = str(row.get("student_uid") or "").strip()
        reg = str(row.get("registration_number") or "").strip()
        roll = str(row.get("roll_number") or "").strip()
        name = str(row.get("full_name") or "").strip()
        email = str(row.get("email") or "").strip().lower()
        dept_code = str(row.get("department_code") or "").strip().upper()
        prog_code = str(row.get("program_code") or "").strip().upper()
        ay_key = str(row.get("academic_year_code") or row.get("academic_year") or "").strip()
        sem_num_raw = str(row.get("semester_number") or "").strip()
        batch_name = str(row.get("batch_name") or "").strip()
        section_name = str(row.get("section_name") or "").strip().upper()

        row_errs = []
        if not uid or uid == "nan":
            row_errs.append("student_uid is required")
        elif uid in seen_uids:
            row_errs.append(f"Duplicate student_uid '{uid}' in file")
        seen_uids.add(uid)

        if not reg or reg == "nan":
            row_errs.append("registration_number is required")
        elif reg in seen_regs:
            row_errs.append(f"Duplicate registration_number '{reg}' in file")
        seen_regs.add(reg)

        if not roll or roll == "nan":
            row_errs.append("roll_number is required")
        if not name or name == "nan":
            row_errs.append("full_name is required")
        if not email or "@" not in email:
            row_errs.append("Valid email is required")

        dept = depts.get(dept_code)
        if not dept:
            row_errs.append(f"Unknown department_code '{dept_code}'")
        elif actor.is_hod() and not (actor.is_super_admin() or actor.is_college_admin()) and dept.id not in actor.hod_department_ids:
            row_errs.append(f"HOD cannot import students into department '{dept_code}'")

        prog = progs.get(prog_code)
        if not prog:
            row_errs.append(f"Unknown program_code '{prog_code}'")

        ay = years.get(ay_key.upper()) or years_by_name.get(ay_key)
        if not ay:
            row_errs.append(f"Unknown academic_year_code '{ay_key}'")

        sem = None
        if ay and prog and sem_num_raw.isdigit():
            sem = db.scalars(
                select(Semester)
                .where(
                    Semester.academic_year_id == ay.id,
                    Semester.semester_number == int(sem_num_raw),
                    (Semester.program_id == prog.id) | (Semester.program_id.is_(None)),
                )
                .order_by(Semester.program_id.is_(None).asc())
            ).first()
        elif ay and not prog and sem_num_raw.isdigit():
            sem = db.scalars(
                select(Semester).where(
                    Semester.academic_year_id == ay.id,
                    Semester.semester_number == int(sem_num_raw),
                    Semester.program_id.is_(None),
                )
            ).first()
        if not sem:
            row_errs.append(f"Could not resolve semester_number '{sem_num_raw}' for academic year '{ay_key}'")

        batch = None
        if prog and batch_name and batch_name != "nan":
            batch = db.scalar(
                select(Batch).where(Batch.program_id == prog.id, Batch.name == batch_name)
            )
        if not batch:
            row_errs.append(f"Unknown batch_name '{batch_name}' for program '{prog_code}'")

        sec = None
        if batch and section_name and section_name != "NAN":
            sec = db.scalar(
                select(Section).where(Section.batch_id == batch.id, Section.name == section_name)
            )
            if not sec:
                row_errs.append(f"Unknown section_name '{section_name}' for batch '{batch_name}'")

        if uid and db.scalar(select(Student.id).where(Student.institution_id == inst.id, Student.student_uid == uid)):
            row_errs.append(f"student_uid '{uid}' already exists")
        if reg and db.scalar(select(Student.id).where(Student.institution_id == inst.id, Student.registration_number == reg)):
            row_errs.append(f"registration_number '{reg}' already exists")

        if row_errs:
            errors.append({"row": row_num, "errors": row_errs})
            continue

        phone_val = str(row.get("phone") or "").strip()
        if phone_val.lower() == "nan":
            phone_val = ""
        gender_val = str(row.get("gender") or "").strip()
        if gender_val.lower() == "nan":
            gender_val = ""

        student = Student(
            institution_id=inst.id,
            student_uid=uid,
            registration_number=reg,
            roll_number=roll,
            full_name=name,
            email=email,
            phone=phone_val or None,
            gender=gender_val or None,
            department_id=dept.id,
            program_id=prog.id,
            academic_year_id=ay.id,
            current_semester_id=sem.id,
            batch_id=batch.id,
            section_id=sec.id if sec else None,
            enrollment_status="ACTIVE",
        )
        history = StudentAcademicHistory(
            student_id=student.id,  # populated after flush
            academic_year_id=ay.id,
            semester_id=sem.id,
            program_id=prog.id,
            batch_id=batch.id,
            section_id=sec.id if sec else None,
            progression_status="ENROLLED",
            remarks="Bulk CSV/Excel import",
            recorded_by=actor.profile_id,
        )
        prepared.append((student, history))

    if errors:
        raise ValidationAppError(
            f"Student import validation failed for {len(errors)} row(s); zero records imported.",
            details=errors,
        )

    created_ids: list[str] = []
    for student, history in prepared:
        db.add(student)
        db.flush()
        history.student_id = student.id
        db.add(history)
        created_ids.append(str(student.id))
    db.flush()

    return {"imported_count": len(created_ids), "student_ids": created_ids}
