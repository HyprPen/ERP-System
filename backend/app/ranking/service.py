from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.core.database import session_as_service_role
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.core.models import (
    AcademicYear,
    Batch,
    Department,
    Exam,
    Program,
    RankingEntry,
    RankingRun,
    Result,
    ResultSubject,
    Section,
    Semester,
    Student,
)
from app.core.security import CurrentUser
from app.ranking.schemas import RankingComputeRequest


@dataclass
class _CandidateRow:
    student: Student
    result: Result
    score_value: Decimal
    secondary_pct: Decimal
    metadata: dict[str, Any]


def assign_ranks(
    candidates: list[_CandidateRow],
    tie_break_policy: str,
) -> list[tuple[_CandidateRow, int, int]]:
    """Pure ranking & tie-breaking engine returning (candidate, rank_position, tie_count)."""
    if not candidates:
        return []

    if tie_break_policy == "SECONDARY_PERCENTAGE":
        sorted_rows = sorted(
            candidates,
            key=lambda c: (-c.score_value, -c.secondary_pct, c.student.roll_number),
        )
        key_fn = lambda c: (c.score_value, c.secondary_pct)
    else:
        sorted_rows = sorted(
            candidates,
            key=lambda c: (-c.score_value, -c.secondary_pct, c.student.roll_number),
        )
        key_fn = lambda c: c.score_value

    # Count group sizes for tie_count
    group_counts: dict[Any, int] = {}
    for c in sorted_rows:
        k = key_fn(c)
        group_counts[k] = group_counts.get(k, 0) + 1

    ranked: list[tuple[_CandidateRow, int, int]] = []
    if tie_break_policy == "DENSE":
        current_rank = 0
        prev_key = None
        for c in sorted_rows:
            k = key_fn(c)
            if k != prev_key:
                current_rank += 1
                prev_key = k
            ranked.append((c, current_rank, group_counts[k]))
    else:
        # COMPETITION (1, 1, 3) and SECONDARY_PERCENTAGE
        current_rank = 0
        prev_key = None
        for idx, c in enumerate(sorted_rows, start=1):
            k = key_fn(c)
            if k != prev_key:
                current_rank = idx
                prev_key = k
            ranked.append((c, current_rank, group_counts[k]))

    return ranked


def serialize_ranking_run(
    db: Session,
    run: RankingRun,
    include_entries: bool = True,
    *,
    project_merit_via_service_role: bool = False,
) -> dict[str, Any]:
    exam = db.get(Exam, run.exam_id) if run.exam_id else None
    ay = db.get(AcademicYear, run.academic_year_id)
    sem = db.get(Semester, run.semester_id) if run.semester_id else None

    data: dict[str, Any] = {
        "id": str(run.id),
        "institution_id": str(run.institution_id),
        "exam_id": str(run.exam_id) if run.exam_id else None,
        "exam_code": exam.exam_code if exam else None,
        "exam_name": exam.name if exam else None,
        "academic_year_id": str(run.academic_year_id),
        "academic_year_name": ay.name if ay else None,
        "semester_id": str(run.semester_id) if run.semester_id else None,
        "semester_name": sem.name if sem else None,
        "scope_type": run.scope_type,
        "scope_id": str(run.scope_id) if run.scope_id else None,
        "criteria": run.criteria,
        "tie_break_policy": run.tie_break_policy,
        "is_preview": run.is_preview,
        "is_official": run.is_official,
        "computed_by": str(run.computed_by) if run.computed_by else None,
        "computed_at": run.computed_at.isoformat(),
    }

    if include_entries:
        stmt = (
            select(
                RankingEntry.id,
                RankingEntry.student_id,
                RankingEntry.result_id,
                RankingEntry.rank_position,
                RankingEntry.score_value,
                RankingEntry.tie_count,
                RankingEntry.metadata_,
                Student.student_uid,
                Student.roll_number,
                Student.full_name,
                Department.code.label("department_code"),
                Program.code.label("program_code"),
                Batch.name.label("batch_name"),
                Section.name.label("section_name"),
            )
            .join(Student, Student.id == RankingEntry.student_id)
            .join(Department, Department.id == Student.department_id)
            .join(Program, Program.id == Student.program_id)
            .join(Batch, Batch.id == Student.batch_id)
            .outerjoin(Section, Section.id == Student.section_id)
            .where(RankingEntry.ranking_run_id == run.id)
            .order_by(RankingEntry.rank_position.asc(), Student.roll_number.asc())
        )
        if project_merit_via_service_role and run.is_official and not run.is_preview:
            with session_as_service_role() as sdb:
                entries = list(sdb.execute(stmt).all())
        else:
            entries = list(db.execute(stmt).all())

        data["entries"] = [
            {
                "id": str(row.id),
                "student_id": str(row.student_id),
                "student_uid": row.student_uid,
                "roll_number": row.roll_number,
                "student_name": row.full_name,
                "department_code": row.department_code,
                "program_code": row.program_code,
                "batch_name": row.batch_name,
                "section_name": row.section_name,
                "result_id": str(row.result_id) if row.result_id else None,
                "rank_position": row.rank_position,
                "score_value": str(row.score_value),
                "tie_count": row.tie_count,
                "metadata": row.metadata_,
            }
            for row in entries
        ]
        data["entry_count"] = len(entries)
    return data


def compute_and_persist_ranking(
    db: Session,
    *,
    req: RankingComputeRequest,
    user: CurrentUser,
) -> dict[str, Any]:
    if req.preview:
        if not user.has_permission("rankings.preview"):
            raise ForbiddenError("Missing permission rankings.preview")
        if user.is_hod() and not (
            user.is_super_admin() or user.is_college_admin() or user.is_exam_controller()
        ):
            if req.scope_type != "DEPARTMENT" or req.scope_id not in user.hod_department_ids:
                raise ForbiddenError(
                    "HOD preview rankings are restricted to your assigned department(s)"
                )
    else:
        if not user.has_permission("rankings.compute"):
            raise ForbiddenError("Missing permission rankings.compute")

    ay = db.get(AcademicYear, req.academic_year_id)
    if not ay:
        raise NotFoundError("Academic year not found")
    institution_id = ay.institution_id

    if req.scope_type in {
        "DEPARTMENT",
        "PROGRAM_CLASS",
        "SECTION",
        "SUBJECT",
        "BATCH",
    } and not req.scope_id:
        raise ValidationAppError(f"scope_id is required for scope_type '{req.scope_type}'")

    if req.scope_type == "DEPARTMENT" and not db.get(Department, req.scope_id):
        raise NotFoundError("Department not found")

    # Build result filters
    conditions = [
        Result.academic_year_id == req.academic_year_id,
        Result.result_status == "PASS",
    ]
    if not req.preview:
        conditions.append(Result.is_published.is_(True))
    else:
        conditions.append(
            Result.lifecycle_status.in_(["CALCULATED", "APPROVED", "PUBLISHED", "ARCHIVED"])
        )

    if req.semester_id:
        conditions.append(Result.semester_id == req.semester_id)

    target_exam_id = req.exam_id or (req.scope_id if req.scope_type == "EXAM" else None)
    if target_exam_id:
        conditions.append(Result.exam_id == target_exam_id)

    if req.scope_type == "DEPARTMENT":
        conditions.append(Result.department_id == req.scope_id)
    elif req.scope_type == "PROGRAM_CLASS":
        conditions.append(Result.program_id == req.scope_id)
    elif req.scope_type == "SECTION":
        conditions.append(Result.section_id == req.scope_id)
    elif req.scope_type == "BATCH":
        conditions.append(Result.batch_id == req.scope_id)

    candidates: list[_CandidateRow] = []
    if req.scope_type == "SUBJECT" or req.criteria == "SUBJECT_MARKS":
        if not req.scope_id:
            raise ValidationAppError("scope_id (course_id or course_offering_id) is required for subject ranking")
        subj_stmt = (
            select(ResultSubject, Result, Student)
            .join(Result, Result.id == ResultSubject.result_id)
            .join(Student, Student.id == Result.student_id)
            .where(
                and_(*conditions),
                ResultSubject.subject_status == "PASS",
                (ResultSubject.course_id == req.scope_id)
                | (ResultSubject.course_offering_id == req.scope_id),
            )
            .order_by(Result.calculated_at.desc())
        )
        seen_students: set[UUID] = set()
        for rs, res, student in db.execute(subj_stmt).all():
            if student.id in seen_students:
                continue
            seen_students.add(student.id)
            score = Decimal(rs.raw_marks_obtained)
            candidates.append(
                _CandidateRow(
                    student=student,
                    result=res,
                    score_value=score,
                    secondary_pct=Decimal(rs.weighted_percentage),
                    metadata={
                        "roll_number": student.roll_number,
                        "percentage": float(rs.weighted_percentage),
                        "grade_letter": rs.grade_letter,
                    },
                )
            )
    else:
        res_stmt = (
            select(Result, Student)
            .join(Student, Student.id == Result.student_id)
            .where(and_(*conditions))
            .order_by(Result.calculated_at.desc())
        )
        seen_students = set()
        for res, student in db.execute(res_stmt).all():
            if student.id in seen_students:
                continue
            seen_students.add(student.id)
            if req.criteria == "CGPA":
                score = Decimal(res.cgpa)
            elif req.criteria == "PERCENTAGE":
                score = Decimal(res.percentage)
            elif req.criteria == "TOTAL_MARKS":
                score = Decimal(res.total_marks_obtained)
            else:
                score = Decimal(res.sgpa)

            candidates.append(
                _CandidateRow(
                    student=student,
                    result=res,
                    score_value=score,
                    secondary_pct=Decimal(res.percentage),
                    metadata={
                        "roll_number": student.roll_number,
                        "percentage": float(res.percentage),
                        "sgpa": float(res.sgpa),
                        "cgpa": float(res.cgpa),
                    },
                )
            )

    ranked = assign_ranks(candidates, req.tie_break_policy)
    if req.limit:
        ranked = ranked[: req.limit]

    def _persist(session: Session) -> RankingRun:
        run = RankingRun(
            institution_id=institution_id,
            exam_id=target_exam_id,
            academic_year_id=req.academic_year_id,
            semester_id=req.semester_id,
            scope_type=req.scope_type,
            scope_id=req.scope_id,
            criteria=req.criteria,
            tie_break_policy=req.tie_break_policy,
            is_preview=req.preview,
            is_official=not req.preview,
            computed_by=user.profile_id,
        )
        session.add(run)
        session.flush()
        for cand, pos, tie_cnt in ranked:
            session.add(
                RankingEntry(
                    ranking_run_id=run.id,
                    student_id=cand.student.id,
                    result_id=cand.result.id,
                    rank_position=pos,
                    score_value=cand.score_value,
                    tie_count=tie_cnt,
                    metadata_=cand.metadata,
                )
            )
        session.flush()
        return run

    if user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller()
    ):
        with session_as_service_role() as sdb:
            run = _persist(sdb)
            payload = serialize_ranking_run(sdb, run, include_entries=True)
    else:
        run = _persist(db)
        payload = serialize_ranking_run(db, run, include_entries=True)

    if req.preview:
        log_audit_event(
            action="RANKING_PREVIEW_COMPUTED",
            resource_type="ranking_run",
            resource_id=run.id,
            actor_profile_id=user.profile_id,
            actor_email=user.email,
            actor_role=", ".join(user.roles),
            department_id=req.scope_id if req.scope_type == "DEPARTMENT" else None,
            status="SUCCESS",
            metadata={
                "scope_type": req.scope_type,
                "criteria": req.criteria,
                "tie_break_policy": req.tie_break_policy,
                "entry_count": len(ranked),
            },
        )
    else:
        log_audit_event(
            action="RANKING_OFFICIAL_COMPUTED",
            resource_type="ranking_run",
            resource_id=run.id,
            actor_profile_id=user.profile_id,
            actor_email=user.email,
            actor_role=", ".join(user.roles),
            department_id=req.scope_id if req.scope_type == "DEPARTMENT" else None,
            status="SUCCESS",
            metadata={
                "scope_type": req.scope_type,
                "criteria": req.criteria,
                "tie_break_policy": req.tie_break_policy,
                "entry_count": len(ranked),
            },
        )

    return payload
