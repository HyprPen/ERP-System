from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.models import (
    AcademicYear,
    Course,
    CourseOffering,
    Department,
    Enrollment,
    Exam,
    ExamComponent,
    ExamRegistration,
    Faculty,
    Institution,
    Program,
    Semester,
    Student,
)
from app.core.security import CurrentUser
from app.exams.schemas import ExamComponentOut, ExamOut, ExamRegistrationOut


def resolve_institution_id(
    db: Session, requested_id: UUID | None, actor: CurrentUser
) -> UUID:
    if requested_id:
        inst = db.get(Institution, requested_id)
        if not inst:
            raise NotFoundError("Institution not found")
        return inst.id
    if actor.institution_id:
        return actor.institution_id
    inst = db.scalar(select(Institution).where(Institution.is_active.is_(True)).limit(1))
    if not inst:
        raise NotFoundError("No active institution configured")
    return inst.id


def serialize_exam(db: Session, exam: Exam) -> dict:
    data = ExamOut.model_validate(exam).model_dump(mode="json")
    ay = db.get(AcademicYear, exam.academic_year_id)
    sem = db.get(Semester, exam.semester_id)
    dept = db.get(Department, exam.department_id) if exam.department_id else None
    prog = db.get(Program, exam.program_id) if exam.program_id else None
    data.update(
        {
            "academic_year_name": ay.name if ay else None,
            "semester_name": sem.name if sem else None,
            "semester_number": sem.semester_number if sem else None,
            "department_code": dept.code if dept else None,
            "department_name": dept.name if dept else None,
            "program_code": prog.code if prog else None,
            "program_name": prog.name if prog else None,
        }
    )
    return data


def serialize_component(db: Session, comp: ExamComponent) -> dict:
    data = ExamComponentOut.model_validate(comp).model_dump(mode="json")
    offering = db.get(CourseOffering, comp.course_offering_id)
    course = db.get(Course, offering.course_id) if offering else None
    fac_id = comp.assigned_faculty_id or (offering.faculty_id if offering else None)
    faculty = db.get(Faculty, fac_id) if fac_id else None
    data.update(
        {
            "course_code": course.code if course else None,
            "course_title": course.title if course else None,
            "assigned_faculty_name": faculty.full_name if faculty else None,
        }
    )
    return data


def serialize_registration(db: Session, reg: ExamRegistration) -> dict:
    data = ExamRegistrationOut.model_validate(reg).model_dump(mode="json")
    student = db.get(Student, reg.student_id)
    offering = db.get(CourseOffering, reg.course_offering_id)
    course = db.get(Course, offering.course_id) if offering else None
    data.update(
        {
            "student_uid": student.student_uid if student else None,
            "roll_number": student.roll_number if student else None,
            "student_name": student.full_name if student else None,
            "course_code": course.code if course else None,
            "course_title": course.title if course else None,
        }
    )
    return data


def validate_component_weights(weights: list[Decimal]) -> None:
    if not weights:
        return
    total = sum((Decimal(str(w)) for w in weights), Decimal("0.00"))
    total_q = total.quantize(Decimal("0.01"))
    if total_q not in (Decimal("0.00"), Decimal("100.00")):
        raise ValidationAppError(
            f"Component weights for a course offering must sum to 100.00 (weighted mode) or 0.00 (raw mode); got {total_q}",
            details=[{"field": "weight_percentage", "sum": str(total_q)}],
        )


def sync_registrations_from_enrollments(
    db: Session,
    exam: Exam,
    course_offering_id: UUID | None = None,
) -> list[ExamRegistration]:
    conditions = [
        Enrollment.academic_year_id == exam.academic_year_id,
        Enrollment.semester_id == exam.semester_id,
        Enrollment.status.in_(["ENROLLED", "COMPLETED"]),
    ]
    target_offering_id = course_offering_id or exam.course_offering_id
    if target_offering_id:
        conditions.append(Enrollment.course_offering_id == target_offering_id)

    stmt = (
        select(Enrollment, Student, CourseOffering)
        .join(Student, Student.id == Enrollment.student_id)
        .join(CourseOffering, CourseOffering.id == Enrollment.course_offering_id)
        .where(and_(*conditions), Student.is_archived.is_(False))
    )
    if exam.department_id:
        stmt = stmt.where(CourseOffering.department_id == exam.department_id)
    if exam.program_id:
        stmt = stmt.where(CourseOffering.program_id == exam.program_id)

    rows = db.execute(stmt).all()
    existing_pairs = set(
        db.execute(
            select(ExamRegistration.student_id, ExamRegistration.course_offering_id).where(
                ExamRegistration.exam_id == exam.id
            )
        ).all()
    )

    created: list[ExamRegistration] = []
    for _enr, student, offering in rows:
        pair = (student.id, offering.id)
        if pair in existing_pairs:
            continue
        ht = f"HT-{exam.exam_code[:8].upper()}-{student.roll_number}"
        reg = ExamRegistration(
            exam_id=exam.id,
            student_id=student.id,
            course_offering_id=offering.id,
            hall_ticket_number=ht,
            is_eligible=True,
            registration_status="REGISTERED",
        )
        db.add(reg)
        created.append(reg)
        existing_pairs.add(pair)

    db.flush()
    return created
