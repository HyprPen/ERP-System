from __future__ import annotations

import io
from typing import Any
from uuid import UUID

import pandas as pd
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.models import (
    Course,
    CourseOffering,
    Department,
    Exam,
    ExamComponent,
    ExamRegistration,
    Mark,
    Program,
    RankingEntry,
    RankingRun,
    Result,
    ResultSubject,
    Semester,
    Student,
)


def _collect_export_rows(db: Session, payload: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    scope = payload.get("export_scope", "RESULTS")
    exam_id = UUID(payload["exam_id"]) if payload.get("exam_id") else None
    department_id = UUID(payload["department_id"]) if payload.get("department_id") else None
    program_id = UUID(payload["program_id"]) if payload.get("program_id") else None
    academic_year_id = UUID(payload["academic_year_id"]) if payload.get("academic_year_id") else None
    semester_id = UUID(payload["semester_id"]) if payload.get("semester_id") else None
    course_offering_id = (
        UUID(payload["course_offering_id"]) if payload.get("course_offering_id") else None
    )
    ranking_run_id = UUID(payload["ranking_run_id"]) if payload.get("ranking_run_id") else None
    allowed_department_ids = (
        [UUID(d) for d in payload["allowed_department_ids"]]
        if payload.get("allowed_department_ids")
        else None
    )
    allowed_offering_ids = (
        [UUID(o) for o in payload["allowed_offering_ids"]]
        if payload.get("allowed_offering_ids")
        else None
    )
    allowed_faculty_id = (
        UUID(payload["allowed_faculty_id"])
        if payload.get("allowed_faculty_id")
        else None
    )

    if scope == "MERIT_LIST":
        conds = []
        if ranking_run_id:
            conds.append(RankingRun.id == ranking_run_id)
        else:
            conds.append(RankingRun.is_official.is_(True))
            if exam_id:
                conds.append(RankingRun.exam_id == exam_id)
            if allowed_department_ids:
                conds.append(RankingRun.scope_type == "DEPARTMENT")
                conds.append(RankingRun.scope_id.in_(allowed_department_ids))
        run = db.scalars(
            select(RankingRun).where(and_(*conds)).order_by(RankingRun.computed_at.desc()).limit(1)
        ).first()
        rows: list[dict[str, Any]] = []
        if run:
            entry_conds = [RankingEntry.ranking_run_id == run.id]
            if allowed_department_ids:
                entry_conds.append(Student.department_id.in_(allowed_department_ids))
            items = db.execute(
                select(RankingEntry, Student, Department, Program)
                .join(Student, Student.id == RankingEntry.student_id)
                .join(Department, Department.id == Student.department_id)
                .join(Program, Program.id == Student.program_id)
                .where(and_(*entry_conds))
                .order_by(RankingEntry.rank_position.asc())
            ).all()
            for e, s, d, p in items:
                rows.append(
                    {
                        "rank_position": e.rank_position,
                        "roll_number": s.roll_number,
                        "student_uid": s.student_uid,
                        "full_name": s.full_name,
                        "department": d.code,
                        "program": p.code,
                        "criteria": run.criteria,
                        "score_value": float(e.score_value),
                        "tie_count": e.tie_count,
                    }
                )
        return rows, "merit_list"

    if scope == "MARKS":
        conds = []
        if exam_id:
            conds.append(ExamRegistration.exam_id == exam_id)
        if course_offering_id:
            conds.append(ExamRegistration.course_offering_id == course_offering_id)
        if department_id:
            conds.append(CourseOffering.department_id == department_id)
        if allowed_department_ids:
            conds.append(CourseOffering.department_id.in_(allowed_department_ids))
        if allowed_offering_ids:
            conds.append(ExamRegistration.course_offering_id.in_(allowed_offering_ids))
        if allowed_faculty_id:
            conds.append(
                or_(
                    CourseOffering.faculty_id == allowed_faculty_id,
                    ExamComponent.assigned_faculty_id == allowed_faculty_id,
                )
            )
        items = db.execute(
            select(Mark, ExamRegistration, Student, Course, ExamComponent, Exam)
            .join(ExamRegistration, ExamRegistration.id == Mark.exam_registration_id)
            .join(Student, Student.id == ExamRegistration.student_id)
            .join(CourseOffering, CourseOffering.id == ExamRegistration.course_offering_id)
            .join(Course, Course.id == CourseOffering.course_id)
            .join(ExamComponent, ExamComponent.id == Mark.exam_component_id)
            .join(Exam, Exam.id == ExamRegistration.exam_id)
            .where(and_(*conds) if conds else True)
            .order_by(Student.roll_number.asc(), Course.code.asc())
        ).all()
        rows = [
            {
                "exam_code": ex.exam_code,
                "roll_number": s.roll_number,
                "student_name": s.full_name,
                "course_code": c.code,
                "course_title": c.title,
                "component": comp.name,
                "marks_obtained": float(m.marks_obtained) if m.marks_obtained is not None else None,
                "max_marks": float(comp.max_marks),
                "is_absent": m.is_absent,
                "workflow_status": m.workflow_status,
            }
            for m, _reg, s, c, comp, ex in items
        ]
        return rows, "marks_export"

    # RESULTS or EXAM_STATISTICS
    conds = []
    if exam_id:
        conds.append(Result.exam_id == exam_id)
    if department_id:
        conds.append(Result.department_id == department_id)
    if program_id:
        conds.append(Result.program_id == program_id)
    if academic_year_id:
        conds.append(Result.academic_year_id == academic_year_id)
    if semester_id:
        conds.append(Result.semester_id == semester_id)
    if allowed_department_ids:
        conds.append(Result.department_id.in_(allowed_department_ids))
    if course_offering_id:
        conds.append(
            Result.id.in_(
                select(ResultSubject.result_id).where(
                    ResultSubject.course_offering_id == course_offering_id
                )
            )
        )
    elif allowed_offering_ids:
        conds.append(
            Result.id.in_(
                select(ResultSubject.result_id).where(
                    ResultSubject.course_offering_id.in_(allowed_offering_ids)
                )
            )
        )

    items = db.execute(
        select(Result, Student, Department, Program, Semester, Exam)
        .join(Student, Student.id == Result.student_id)
        .join(Department, Department.id == Result.department_id)
        .join(Program, Program.id == Result.program_id)
        .join(Semester, Semester.id == Result.semester_id)
        .join(Exam, Exam.id == Result.exam_id)
        .where(and_(*conds) if conds else True)
        .order_by(Student.roll_number.asc())
    ).all()
    rows = [
        {
            "exam_code": ex.exam_code,
            "roll_number": s.roll_number,
            "student_uid": s.student_uid,
            "student_name": s.full_name,
            "department": d.code,
            "program": p.code,
            "semester": sem.name,
            "total_marks_obtained": float(r.total_marks_obtained),
            "max_total_marks": float(r.max_total_marks),
            "percentage": float(r.percentage),
            "sgpa": float(r.sgpa),
            "cgpa": float(r.cgpa),
            "credits_attempted": float(r.credits_attempted),
            "credits_earned": float(r.credits_earned),
            "backlog_count": r.backlog_count,
            "result_status": r.result_status,
            "lifecycle_status": r.lifecycle_status,
            "is_published": r.is_published,
        }
        for r, s, d, p, sem, ex in items
    ]
    return rows, "results_export"


def generate_export_bytes(
    db: Session,
    *,
    fmt: str,
    payload: dict[str, Any],
) -> tuple[bytes, str, str]:
    rows, base_name = _collect_export_rows(db, payload)
    df = pd.DataFrame(rows)
    if fmt == "CSV":
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        return csv_bytes, f"{base_name}.csv", "text/csv"

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Report")
    return (
        buf.getvalue(),
        f"{base_name}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
