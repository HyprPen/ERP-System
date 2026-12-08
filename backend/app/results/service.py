from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import and_, delete, select, text
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.models import (
    AcademicYear,
    Batch,
    Course,
    CourseOffering,
    Department,
    Exam,
    ExamComponent,
    ExamRegistration,
    GradeBand,
    GradeScheme,
    Mark,
    MarksChangeHistory,
    Program,
    Result,
    ResultPublication,
    ResultRevision,
    ResultSubject,
    Section,
    Semester,
    Student,
    StudentGuardian,
)
from app.core.security import CurrentUser
from app.marks.service import append_marks_history
from app.notifications.service import create_notification
from app.results.engine import (
    ComponentMarkInput,
    GradeBandSpec,
    GradeSchemeSpec,
    HistoricalAttempt,
    SubjectCalculationInput,
    compute_student_exam_result,
    validate_grade_bands,
)
from app.results.schemas import SubjectMarkRevisionInput


def load_grade_scheme_spec(db: Session, scheme: GradeScheme) -> GradeSchemeSpec:
    bands = list(
        db.scalars(
            select(GradeBand)
            .where(GradeBand.grade_scheme_id == scheme.id)
            .order_by(GradeBand.min_percentage.asc())
        ).all()
    )
    band_specs = [
        GradeBandSpec(
            min_percentage=Decimal(b.min_percentage),
            max_percentage=Decimal(b.max_percentage),
            grade_letter=b.grade_letter,
            grade_point=Decimal(b.grade_point),
            is_pass=b.is_pass,
            display_order=b.display_order,
        )
        for b in bands
    ]
    errs = validate_grade_bands(band_specs)
    if errs:
        raise ValidationAppError(
            f"Grade scheme '{scheme.code}' has invalid grade bands: {'; '.join(errs)}",
            details=errs,
        )
    return GradeSchemeSpec(
        scheme_id=scheme.id,
        version=scheme.version,
        rounding_scale=scheme.rounding_scale,
        pass_percentage=Decimal(scheme.pass_percentage),
        bands=band_specs,
    )


def resolve_grade_scheme(
    db: Session,
    *,
    institution_id: UUID,
    program_id: UUID | None = None,
    academic_year_id: UUID | None = None,
    explicit_scheme_id: UUID | None = None,
) -> GradeScheme:
    if explicit_scheme_id:
        scheme = db.get(GradeScheme, explicit_scheme_id)
        if not scheme:
            raise NotFoundError("Grade scheme not found")
        return scheme

    candidates: list[Any] = []
    if program_id and academic_year_id:
        candidates.append(
            select(GradeScheme).where(
                GradeScheme.institution_id == institution_id,
                GradeScheme.program_id == program_id,
                GradeScheme.academic_year_id == academic_year_id,
                GradeScheme.is_active.is_(True),
            )
        )
    if program_id:
        candidates.append(
            select(GradeScheme).where(
                GradeScheme.institution_id == institution_id,
                GradeScheme.program_id == program_id,
                GradeScheme.academic_year_id.is_(None),
                GradeScheme.is_active.is_(True),
            )
        )
    candidates.append(
        select(GradeScheme).where(
            GradeScheme.institution_id == institution_id,
            GradeScheme.is_default.is_(True),
            GradeScheme.is_active.is_(True),
        )
    )
    candidates.append(
        select(GradeScheme).where(
            GradeScheme.institution_id == institution_id,
            GradeScheme.is_active.is_(True),
        )
    )

    for stmt in candidates:
        found = db.scalars(stmt.order_by(GradeScheme.version.desc()).limit(1)).first()
        if found:
            return found

    raise NotFoundError("No active grading scheme configured for institution")


def serialize_result(
    db: Session,
    result: Result,
    *,
    include_subjects: bool = True,
    faculty_offering_ids: set[UUID] | None = None,
) -> dict[str, Any]:
    student = db.get(Student, result.student_id)
    exam = db.get(Exam, result.exam_id)
    dept = db.get(Department, result.department_id)
    prog = db.get(Program, result.program_id)
    ay = db.get(AcademicYear, result.academic_year_id)
    sem = db.get(Semester, result.semester_id)
    batch = db.get(Batch, result.batch_id)
    sec = db.get(Section, result.section_id) if result.section_id else None

    payload: dict[str, Any] = {
        "id": str(result.id),
        "institution_id": str(result.institution_id),
        "student_id": str(result.student_id),
        "student_uid": student.student_uid if student else None,
        "roll_number": student.roll_number if student else None,
        "registration_number": student.registration_number if student else None,
        "student_name": student.full_name if student else None,
        "exam_id": str(result.exam_id),
        "exam_code": exam.exam_code if exam else None,
        "exam_name": exam.name if exam else None,
        "academic_year_id": str(result.academic_year_id),
        "academic_year_name": ay.name if ay else None,
        "semester_id": str(result.semester_id),
        "semester_name": sem.name if sem else None,
        "semester_number": sem.semester_number if sem else None,
        "department_id": str(result.department_id),
        "department_code": dept.code if dept else None,
        "department_name": dept.name if dept else None,
        "program_id": str(result.program_id),
        "program_code": prog.code if prog else None,
        "program_name": prog.name if prog else None,
        "batch_id": str(result.batch_id),
        "batch_name": batch.name if batch else None,
        "section_id": str(result.section_id) if result.section_id else None,
        "section_name": sec.name if sec else None,
        "publication_id": str(result.publication_id) if result.publication_id else None,
        "total_marks_obtained": str(result.total_marks_obtained),
        "max_total_marks": str(result.max_total_marks),
        "percentage": str(result.percentage),
        "sgpa": str(result.sgpa),
        "cgpa": str(result.cgpa),
        "credits_attempted": str(result.credits_attempted),
        "credits_earned": str(result.credits_earned),
        "backlog_count": result.backlog_count,
        "result_status": result.result_status,
        "lifecycle_status": result.lifecycle_status,
        "is_published": result.is_published,
        "published_at": result.published_at.isoformat() if result.published_at else None,
        "calculation_version": result.calculation_version,
        "grading_scheme_id": str(result.grading_scheme_id) if result.grading_scheme_id else None,
        "grading_scheme_version": result.grading_scheme_version,
        "calculated_at": result.calculated_at.isoformat(),
        "academic_context": result.academic_context,
        "current_revision_no": result.current_revision_no,
    }

    if include_subjects:
        subj_stmt = select(ResultSubject).where(ResultSubject.result_id == result.id)
        if faculty_offering_ids is not None:
            subj_stmt = subj_stmt.where(
                ResultSubject.course_offering_id.in_(faculty_offering_ids)
                if faculty_offering_ids
                else ResultSubject.id.is_(None)
            )
        subjects = list(db.scalars(subj_stmt).all())
        subj_list = []
        for rs in subjects:
            course = db.get(Course, rs.course_id)
            subj_list.append(
                {
                    "id": str(rs.id),
                    "course_offering_id": str(rs.course_offering_id),
                    "course_id": str(rs.course_id),
                    "course_code": course.code if course else None,
                    "course_title": course.title if course else None,
                    "exam_registration_id": str(rs.exam_registration_id),
                    "raw_marks_obtained": str(rs.raw_marks_obtained),
                    "raw_max_marks": str(rs.raw_max_marks),
                    "weighted_percentage": str(rs.weighted_percentage),
                    "grade_letter": rs.grade_letter,
                    "grade_point": str(rs.grade_point),
                    "credits": str(rs.credits),
                    "credits_earned": str(rs.credits_earned),
                    "component_breakdown": rs.component_breakdown,
                    "subject_status": rs.subject_status,
                    "is_backlog": rs.is_backlog,
                }
            )
        payload["subjects"] = subj_list
    return payload


def _gather_historical_attempts(
    db: Session, student_id: UUID, exclude_exam_id: UUID
) -> list[HistoricalAttempt]:
    rows = db.execute(
        select(ResultSubject, Result, AcademicYear, Semester)
        .join(Result, Result.id == ResultSubject.result_id)
        .join(AcademicYear, AcademicYear.id == Result.academic_year_id)
        .join(Semester, Semester.id == Result.semester_id)
        .where(
            Result.student_id == student_id,
            Result.is_published.is_(True),
            Result.exam_id != exclude_exam_id,
        )
    ).all()
    attempts: list[HistoricalAttempt] = []
    for rs, res, ay, sem in rows:
        attempts.append(
            HistoricalAttempt(
                course_id=rs.course_id,
                academic_year_start_date=ay.start_date,
                semester_number=sem.semester_number,
                calculated_at=res.calculated_at,
                credits=Decimal(rs.credits),
                grade_point=Decimal(rs.grade_point),
                subject_status=rs.subject_status,
            )
        )
    return attempts


def _build_student_inputs_for_exam(
    db: Session,
    *,
    exam: Exam,
    department_id: UUID | None = None,
    program_id: UUID | None = None,
    student_ids: list[UUID] | None = None,
    require_verified_marks: bool = True,
) -> tuple[dict[UUID, Student], dict[UUID, list[SubjectCalculationInput]]]:
    stmt = (
        select(ExamRegistration, Student, CourseOffering, Course)
        .join(Student, Student.id == ExamRegistration.student_id)
        .join(CourseOffering, CourseOffering.id == ExamRegistration.course_offering_id)
        .join(Course, Course.id == CourseOffering.course_id)
        .where(ExamRegistration.exam_id == exam.id)
    )
    if department_id:
        stmt = stmt.where(CourseOffering.department_id == department_id)
    if program_id:
        stmt = stmt.where(CourseOffering.program_id == program_id)
    if student_ids:
        stmt = stmt.where(ExamRegistration.student_id.in_(student_ids))

    reg_rows = db.execute(stmt.order_by(Student.roll_number.asc(), Course.code.asc())).all()
    if not reg_rows:
        raise ValidationAppError("No exam registrations found for the target scope")

    reg_ids = [r.id for r, _, _, _ in reg_rows]
    offering_ids = list({co.id for _, _, co, _ in reg_rows})

    all_components = list(
        db.scalars(
            select(ExamComponent)
            .where(
                ExamComponent.exam_id == exam.id,
                ExamComponent.course_offering_id.in_(offering_ids),
            )
            .order_by(ExamComponent.display_order.asc())
        ).all()
    )
    comps_by_offering: dict[UUID, list[ExamComponent]] = {}
    for comp in all_components:
        comps_by_offering.setdefault(comp.course_offering_id, []).append(comp)

    all_marks = list(
        db.scalars(
            select(Mark).where(Mark.exam_registration_id.in_(reg_ids))
        ).all()
    )
    if require_verified_marks:
        unverified = [m for m in all_marks if m.workflow_status not in {"VERIFIED", "LOCKED"}]
        if unverified:
            raise ValidationAppError(
                f"{len(unverified)} mark record(s) are not yet VERIFIED or LOCKED. Verify all marks before calculation.",
                code="UNVERIFIED_MARKS",
            )
        if not all_marks:
            raise ValidationAppError(
                "No verified marks found for the target examination scope",
                code="NO_MARKS_FOUND",
            )

    marks_map: dict[tuple[UUID, UUID], Mark] = {
        (m.exam_registration_id, m.exam_component_id): m for m in all_marks
    }

    students_map: dict[UUID, Student] = {}
    inputs_by_student: dict[UUID, list[SubjectCalculationInput]] = {}

    for reg, student, offering, course in reg_rows:
        students_map[student.id] = student
        comps = comps_by_offering.get(offering.id, [])
        comp_inputs: list[ComponentMarkInput] = []
        for comp in comps:
            m = marks_map.get((reg.id, comp.id))
            comp_inputs.append(
                ComponentMarkInput(
                    component_id=comp.id,
                    component_type=comp.component_type,
                    name=comp.name,
                    max_marks=Decimal(comp.max_marks),
                    passing_marks=Decimal(comp.passing_marks),
                    weight_percentage=Decimal(comp.weight_percentage),
                    is_mandatory_to_pass=comp.is_mandatory_to_pass,
                    marks_obtained=Decimal(m.marks_obtained)
                    if (m and m.marks_obtained is not None)
                    else None,
                    is_absent=m.is_absent if m else False,
                    has_mark_record=m is not None,
                )
            )
        subj_in = SubjectCalculationInput(
            course_offering_id=offering.id,
            course_id=course.id,
            course_code=course.code,
            course_title=course.title,
            credits=Decimal(course.credits),
            exam_registration_id=reg.id,
            registration_status=reg.registration_status,
            is_eligible=reg.is_eligible,
            components=comp_inputs,
        )
        inputs_by_student.setdefault(student.id, []).append(subj_in)

    return students_map, inputs_by_student


def preview_results(
    db: Session,
    *,
    exam: Exam,
    department_id: UUID | None = None,
    program_id: UUID | None = None,
    student_ids: list[UUID] | None = None,
    grade_scheme_id: UUID | None = None,
) -> dict[str, Any]:
    students_map, inputs_by_student = _build_student_inputs_for_exam(
        db,
        exam=exam,
        department_id=department_id,
        program_id=program_id,
        student_ids=student_ids,
        require_verified_marks=False,
    )
    ay = db.get(AcademicYear, exam.academic_year_id)
    sem = db.get(Semester, exam.semester_id)
    now = datetime.now(timezone.utc)

    scheme = resolve_grade_scheme(
        db,
        institution_id=exam.institution_id,
        program_id=program_id or exam.program_id,
        academic_year_id=exam.academic_year_id,
        explicit_scheme_id=grade_scheme_id,
    )
    scheme_spec = load_grade_scheme_spec(db, scheme)

    previews = []
    for sid, subj_inputs in inputs_by_student.items():
        student = students_map[sid]
        hist = _gather_historical_attempts(db, sid, exam.id)
        calc = compute_student_exam_result(
            subj_inputs,
            scheme_spec,
            current_ay_start_date=ay.start_date if ay else date.today(),
            current_semester_number=sem.semester_number if sem else 1,
            current_calculated_at=now,
            historical_attempts=hist,
        )
        previews.append(
            {
                "student_id": str(student.id),
                "roll_number": student.roll_number,
                "student_name": student.full_name,
                "total_marks_obtained": str(calc.total_marks_obtained),
                "max_total_marks": str(calc.max_total_marks),
                "percentage": str(calc.percentage),
                "sgpa": str(calc.sgpa),
                "cgpa": str(calc.cgpa),
                "credits_attempted": str(calc.credits_attempted),
                "credits_earned": str(calc.credits_earned),
                "backlog_count": calc.backlog_count,
                "result_status": calc.result_status,
                "subjects": [
                    {
                        "course_offering_id": str(s.course_offering_id),
                        "course_id": str(s.course_id),
                        "raw_marks_obtained": str(s.raw_marks_obtained),
                        "raw_max_marks": str(s.raw_max_marks),
                        "weighted_percentage": str(s.weighted_percentage),
                        "grade_letter": s.grade_letter,
                        "grade_point": str(s.grade_point),
                        "credits": str(s.credits),
                        "credits_earned": str(s.credits_earned),
                        "subject_status": s.subject_status,
                        "is_backlog": s.is_backlog,
                    }
                    for s in calc.subjects
                ],
            }
        )

    return {
        "is_preview": True,
        "exam_id": str(exam.id),
        "exam_code": exam.exam_code,
        "grading_scheme_id": str(scheme.id),
        "grading_scheme_version": scheme.version,
        "calculation_version": "1.0.0",
        "student_count": len(previews),
        "results": previews,
    }


def calculate_results(
    db: Session,
    *,
    exam: Exam,
    actor: CurrentUser,
    department_id: UUID | None = None,
    program_id: UUID | None = None,
    student_ids: list[UUID] | None = None,
    grade_scheme_id: UUID | None = None,
    publication_id: UUID | None = None,
    publication_title: str | None = None,
) -> tuple[ResultPublication, list[Result]]:
    students_map, inputs_by_student = _build_student_inputs_for_exam(
        db,
        exam=exam,
        department_id=department_id,
        program_id=program_id,
        student_ids=student_ids,
        require_verified_marks=True,
    )
    ay = db.get(AcademicYear, exam.academic_year_id)
    sem = db.get(Semester, exam.semester_id)
    now = datetime.now(timezone.utc)

    # Find or create publication
    pub: ResultPublication | None = None
    if publication_id:
        pub = db.get(ResultPublication, publication_id)
        if not pub or pub.exam_id != exam.id:
            raise NotFoundError("Result publication not found for this exam")
    else:
        pub_conditions = [
            ResultPublication.exam_id == exam.id,
            ResultPublication.lifecycle_status.notin_(["ARCHIVED"]),
        ]
        if department_id:
            pub_conditions.append(ResultPublication.department_id == department_id)
        else:
            pub_conditions.append(ResultPublication.department_id.is_(None))
        if program_id:
            pub_conditions.append(ResultPublication.program_id == program_id)
        else:
            pub_conditions.append(ResultPublication.program_id.is_(None))
        pub = db.scalars(select(ResultPublication).where(and_(*pub_conditions)).limit(1)).first()

    if pub is None:
        pub = ResultPublication(
            institution_id=exam.institution_id,
            exam_id=exam.id,
            academic_year_id=exam.academic_year_id,
            semester_id=exam.semester_id,
            department_id=department_id or exam.department_id,
            program_id=program_id or exam.program_id,
            title=publication_title or f"{exam.name} Results",
            lifecycle_status="CALCULATED",
        )
        db.add(pub)
        db.flush()
    else:
        if pub.lifecycle_status in {"PUBLISHED", "ARCHIVED"}:
            raise ConflictError(
                "Publication is already published or archived; cannot overwrite via calculate"
            )
        pub.lifecycle_status = "CALCULATED"

    persisted_results: list[Result] = []
    for sid, subj_inputs in inputs_by_student.items():
        student = students_map[sid]
        scheme = resolve_grade_scheme(
            db,
            institution_id=exam.institution_id,
            program_id=program_id or student.program_id,
            academic_year_id=exam.academic_year_id,
            explicit_scheme_id=grade_scheme_id,
        )
        scheme_spec = load_grade_scheme_spec(db, scheme)
        hist = _gather_historical_attempts(db, sid, exam.id)
        calc = compute_student_exam_result(
            subj_inputs,
            scheme_spec,
            current_ay_start_date=ay.start_date if ay else date.today(),
            current_semester_number=sem.semester_number if sem else 1,
            current_calculated_at=now,
            historical_attempts=hist,
        )

        existing = db.scalar(
            select(Result).where(Result.student_id == sid, Result.exam_id == exam.id)
        )
        if existing and existing.is_published:
            raise ConflictError(
                f"Result for student {student.roll_number} is already published; use revision workflow"
            )

        prog = db.get(Program, student.program_id)
        sec = db.get(Section, student.section_id) if student.section_id else None
        context_payload = {
            "academic_year": ay.name if ay else None,
            "semester_number": sem.semester_number if sem else None,
            "program": prog.name if prog else None,
            "section": sec.name if sec else None,
            "exam_code": exam.exam_code,
        }

        if existing:
            res = existing
            res.publication_id = pub.id
            res.total_marks_obtained = calc.total_marks_obtained
            res.max_total_marks = calc.max_total_marks
            res.percentage = calc.percentage
            res.sgpa = calc.sgpa
            res.cgpa = calc.cgpa
            res.credits_attempted = calc.credits_attempted
            res.credits_earned = calc.credits_earned
            res.backlog_count = calc.backlog_count
            res.result_status = calc.result_status
            res.lifecycle_status = "CALCULATED"
            res.is_published = False
            res.calculation_version = calc.calculation_version
            res.grading_scheme_id = scheme.id
            res.grading_scheme_version = scheme.version
            res.calculated_at = now
            res.academic_context = context_payload
            db.execute(delete(ResultSubject).where(ResultSubject.result_id == res.id))
            db.flush()
        else:
            res = Result(
                institution_id=exam.institution_id,
                student_id=student.id,
                exam_id=exam.id,
                academic_year_id=exam.academic_year_id,
                semester_id=exam.semester_id,
                department_id=student.department_id,
                program_id=student.program_id,
                batch_id=student.batch_id,
                section_id=student.section_id,
                publication_id=pub.id,
                total_marks_obtained=calc.total_marks_obtained,
                max_total_marks=calc.max_total_marks,
                percentage=calc.percentage,
                sgpa=calc.sgpa,
                cgpa=calc.cgpa,
                credits_attempted=calc.credits_attempted,
                credits_earned=calc.credits_earned,
                backlog_count=calc.backlog_count,
                result_status=calc.result_status,
                lifecycle_status="CALCULATED",
                is_published=False,
                calculation_version=calc.calculation_version,
                grading_scheme_id=scheme.id,
                grading_scheme_version=scheme.version,
                calculated_at=now,
                academic_context=context_payload,
                current_revision_no=1,
            )
            db.add(res)
            db.flush()

        for s_calc in calc.subjects:
            db.add(
                ResultSubject(
                    result_id=res.id,
                    course_offering_id=s_calc.course_offering_id,
                    course_id=s_calc.course_id,
                    exam_registration_id=s_calc.exam_registration_id,
                    raw_marks_obtained=s_calc.raw_marks_obtained,
                    raw_max_marks=s_calc.raw_max_marks,
                    weighted_percentage=s_calc.weighted_percentage,
                    grade_letter=s_calc.grade_letter,
                    grade_point=s_calc.grade_point,
                    credits=s_calc.credits,
                    credits_earned=s_calc.credits_earned,
                    component_breakdown=s_calc.component_breakdown,
                    subject_status=s_calc.subject_status,
                    is_backlog=s_calc.is_backlog,
                )
            )
        db.flush()
        persisted_results.append(res)

    return pub, persisted_results


def _get_publication_results(db: Session, pub: ResultPublication) -> list[Result]:
    results = list(
        db.scalars(
            select(Result).where(Result.publication_id == pub.id)
        ).all()
    )
    if results:
        return results
    conditions = [Result.exam_id == pub.exam_id]
    if pub.department_id:
        conditions.append(Result.department_id == pub.department_id)
    if pub.program_id:
        conditions.append(Result.program_id == pub.program_id)
    return list(db.scalars(select(Result).where(and_(*conditions))).all())


def publish_publication(
    db: Session,
    pub: ResultPublication,
    *,
    actor_profile_id: UUID | None,
    actor_email: str | None = None,
    actor_role: str | None = None,
    notes: str | None = None,
) -> list[Result]:
    if pub.lifecycle_status != "APPROVED":
        raise ValidationAppError(
            f"Publication must be APPROVED before publishing (current: '{pub.lifecycle_status}')",
            code="INVALID_LIFECYCLE_STATE",
        )
    results = _get_publication_results(db, pub)
    if not results:
        raise ValidationAppError("No calculated/approved results found for publication")

    now = datetime.now(timezone.utc)
    pub.lifecycle_status = "PUBLISHED"
    pub.published_at = now
    if actor_profile_id:
        pub.published_by = actor_profile_id
    if notes:
        pub.notes = notes

    exam = db.get(Exam, pub.exam_id)
    exam_name = exam.name if exam else "Examination"

    notified_profiles: set[UUID] = set()
    for res in results:
        res.publication_id = pub.id
        res.lifecycle_status = "PUBLISHED"
        res.is_published = True
        res.published_at = now

        student = db.get(Student, res.student_id)
        if student and student.profile_id and student.profile_id not in notified_profiles:
            create_notification(
                recipient_profile_id=student.profile_id,
                title=f"Results Published: {exam_name}",
                message=f"Your official results for {exam_name} have been published (Status: {res.result_status}, SGPA: {res.sgpa}).",
                category="RESULT",
                link_url="/results",
            )
            notified_profiles.add(student.profile_id)

        if student:
            guardian_profiles = list(
                db.scalars(
                    select(StudentGuardian.guardian_profile_id).where(
                        StudentGuardian.student_id == student.id,
                        StudentGuardian.is_verified.is_(True),
                    )
                ).all()
            )
            for g_pid in guardian_profiles:
                if g_pid not in notified_profiles:
                    create_notification(
                        recipient_profile_id=g_pid,
                        title=f"Ward Result Published: {exam_name}",
                        message=f"Official results for {student.full_name} ({exam_name}) are now available.",
                        category="RESULT",
                        link_url="/results",
                    )
                    notified_profiles.add(g_pid)

    db.flush()
    log_audit_event(
        action="RESULT_PUBLISHED",
        resource_type="result_publication",
        resource_id=pub.id,
        actor_profile_id=actor_profile_id,
        actor_email=actor_email,
        actor_role=actor_role,
        department_id=pub.department_id,
        status="SUCCESS",
        metadata={
            "exam_id": str(pub.exam_id),
            "student_count": len(results),
            "notified_count": len(notified_profiles),
        },
    )
    return results


def _build_result_snapshot(db: Session, result: Result) -> dict[str, Any]:
    subjects = list(
        db.scalars(
            select(ResultSubject)
            .where(ResultSubject.result_id == result.id)
            .order_by(ResultSubject.course_id.asc())
        ).all()
    )
    return {
        "total_marks_obtained": str(result.total_marks_obtained),
        "max_total_marks": str(result.max_total_marks),
        "percentage": str(result.percentage),
        "sgpa": str(result.sgpa),
        "cgpa": str(result.cgpa),
        "credits_attempted": str(result.credits_attempted),
        "credits_earned": str(result.credits_earned),
        "backlog_count": result.backlog_count,
        "result_status": result.result_status,
        "current_revision_no": result.current_revision_no,
        "subjects": [
            {
                "id": str(s.id),
                "course_offering_id": str(s.course_offering_id),
                "raw_marks_obtained": str(s.raw_marks_obtained),
                "raw_max_marks": str(s.raw_max_marks),
                "weighted_percentage": str(s.weighted_percentage),
                "grade_letter": s.grade_letter,
                "grade_point": str(s.grade_point),
                "subject_status": s.subject_status,
            }
            for s in subjects
        ],
    }


def revise_published_result(
    db: Session,
    *,
    result: Result,
    reason: str,
    mark_updates: list[SubjectMarkRevisionInput],
    actor: CurrentUser,
    revaluation_request_id: UUID | None = None,
) -> tuple[Result, ResultRevision]:
    if not result.is_published:
        raise ValidationAppError(
            "Only published results use post-publication revision; recalculate unpublished results instead",
            code="RESULT_NOT_PUBLISHED",
        )

    previous_snapshot = _build_result_snapshot(db, result)

    # Enable transaction-local published result mutation guard
    db.execute(text("SELECT set_config('app.allow_published_revision', 'true', true)"))

    result_subjects = list(
        db.scalars(
            select(ResultSubject).where(ResultSubject.result_id == result.id)
        ).all()
    )
    rs_by_id = {rs.id: rs for rs in result_subjects}
    rs_by_offering = {rs.course_offering_id: rs for rs in result_subjects}

    for upd in mark_updates:
        rs = (
            rs_by_id.get(upd.result_subject_id)
            if upd.result_subject_id
            else rs_by_offering.get(upd.course_offering_id)  # type: ignore[arg-type]
        )
        if not rs:
            raise NotFoundError("Target result subject not found for this result")

        if upd.exam_component_id:
            comp = db.get(ExamComponent, upd.exam_component_id)
            if (
                not comp
                or comp.exam_id != result.exam_id
                or comp.course_offering_id != rs.course_offering_id
            ):
                raise NotFoundError("Exam component not found for subject offering")
        else:
            comps = list(
                db.scalars(
                    select(ExamComponent)
                    .where(
                        ExamComponent.exam_id == result.exam_id,
                        ExamComponent.course_offering_id == rs.course_offering_id,
                    )
                    .order_by(ExamComponent.display_order.desc())
                ).all()
            )
            if not comps:
                raise NotFoundError("No exam components found for offering")
            comp = comps[0]

        if not upd.is_absent and upd.marks_obtained is not None:
            if upd.marks_obtained < Decimal("0") or upd.marks_obtained > comp.max_marks:
                raise ValidationAppError(
                    f"marks_obtained ({upd.marks_obtained}) must be between 0 and {comp.max_marks}"
                )

        mark = db.scalar(
            select(Mark).where(
                Mark.exam_registration_id == rs.exam_registration_id,
                Mark.exam_component_id == comp.id,
            )
        )
        if not mark:
            mark = Mark(
                exam_registration_id=rs.exam_registration_id,
                exam_component_id=comp.id,
                marks_obtained=None if upd.is_absent else upd.marks_obtained,
                is_absent=upd.is_absent,
                remarks=upd.remarks,
                workflow_status="LOCKED",
                entered_by=actor.profile_id,
                locked_by=actor.profile_id,
                locked_at=datetime.now(timezone.utc),
            )
            db.add(mark)
            db.flush()
            append_marks_history(
                db,
                mark=mark,
                action="CORRECT",
                old_marks=None,
                new_marks=mark.marks_obtained,
                old_is_absent=None,
                new_is_absent=mark.is_absent,
                old_status=None,
                new_status="LOCKED",
                reason=reason,
                changed_by=actor.profile_id,
            )
        else:
            old_m = mark.marks_obtained
            old_a = mark.is_absent
            old_s = mark.workflow_status
            mark.marks_obtained = None if upd.is_absent else upd.marks_obtained
            mark.is_absent = upd.is_absent
            if upd.remarks is not None:
                mark.remarks = upd.remarks
            db.flush()
            append_marks_history(
                db,
                mark=mark,
                action="CORRECT",
                old_marks=old_m,
                new_marks=mark.marks_obtained,
                old_is_absent=old_a,
                new_is_absent=mark.is_absent,
                old_status=old_s,
                new_status=mark.workflow_status,
                reason=reason,
                changed_by=actor.profile_id,
            )

    # Recompute student's result deterministically
    exam = db.get(Exam, result.exam_id)
    assert exam is not None
    ay = db.get(AcademicYear, result.academic_year_id)
    sem = db.get(Semester, result.semester_id)
    now = datetime.now(timezone.utc)

    _, inputs_by_student = _build_student_inputs_for_exam(
        db,
        exam=exam,
        student_ids=[result.student_id],
        require_verified_marks=False,
    )
    scheme = resolve_grade_scheme(
        db,
        institution_id=result.institution_id,
        program_id=result.program_id,
        academic_year_id=result.academic_year_id,
        explicit_scheme_id=result.grading_scheme_id,
    )
    scheme_spec = load_grade_scheme_spec(db, scheme)
    hist = _gather_historical_attempts(db, result.student_id, exam.id)
    calc = compute_student_exam_result(
        inputs_by_student[result.student_id],
        scheme_spec,
        current_ay_start_date=ay.start_date if ay else date.today(),
        current_semester_number=sem.semester_number if sem else 1,
        current_calculated_at=now,
        historical_attempts=hist,
    )

    result.total_marks_obtained = calc.total_marks_obtained
    result.max_total_marks = calc.max_total_marks
    result.percentage = calc.percentage
    result.sgpa = calc.sgpa
    result.cgpa = calc.cgpa
    result.credits_attempted = calc.credits_attempted
    result.credits_earned = calc.credits_earned
    result.backlog_count = calc.backlog_count
    result.result_status = calc.result_status
    result.calculated_at = now
    result.current_revision_no = result.current_revision_no + 1

    for s_calc in calc.subjects:
        rs = rs_by_offering.get(s_calc.course_offering_id)
        if rs:
            rs.raw_marks_obtained = s_calc.raw_marks_obtained
            rs.raw_max_marks = s_calc.raw_max_marks
            rs.weighted_percentage = s_calc.weighted_percentage
            rs.grade_letter = s_calc.grade_letter
            rs.grade_point = s_calc.grade_point
            rs.credits = s_calc.credits
            rs.credits_earned = s_calc.credits_earned
            rs.component_breakdown = s_calc.component_breakdown
            rs.subject_status = s_calc.subject_status
            rs.is_backlog = s_calc.is_backlog

    db.flush()
    new_snapshot = _build_result_snapshot(db, result)

    revision = ResultRevision(
        result_id=result.id,
        revision_no=result.current_revision_no,
        previous_snapshot=previous_snapshot,
        new_snapshot=new_snapshot,
        reason=reason,
        revaluation_request_id=revaluation_request_id,
        changed_by=actor.profile_id,
    )
    db.add(revision)
    db.flush()

    student = db.get(Student, result.student_id)
    if student and student.profile_id:
        create_notification(
            recipient_profile_id=student.profile_id,
            title=f"Result Revised (Rev #{result.current_revision_no})",
            message=f"Your published result for {exam.name} has been revised: {reason}",
            category="RESULT",
            link_url="/results",
        )

    log_audit_event(
        action="RESULT_REVISED",
        resource_type="result",
        resource_id=result.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=result.department_id,
        status="SUCCESS",
        metadata={
            "revision_no": result.current_revision_no,
            "reason": reason,
            "revaluation_request_id": str(revaluation_request_id) if revaluation_request_id else None,
        },
    )
    return result, revision


def process_due_scheduled_publications(
    db: Session,
    *,
    actor_profile_id: UUID | None = None,
    actor_email: str | None = None,
    actor_role: str | None = None,
) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    due_pubs = list(
        db.scalars(
            select(ResultPublication).where(
                ResultPublication.lifecycle_status == "APPROVED",
                ResultPublication.scheduled_publish_at.is_not(None),
                ResultPublication.scheduled_publish_at <= now,
            )
        ).all()
    )
    published_summary: list[dict[str, Any]] = []
    for pub in due_pubs:
        results = publish_publication(
            db,
            pub,
            actor_profile_id=actor_profile_id,
            actor_email=actor_email,
            actor_role=actor_role or "System Scheduler",
            notes=pub.notes or "Published automatically on schedule",
        )
        published_summary.append(
            {
                "publication_id": str(pub.id),
                "exam_id": str(pub.exam_id),
                "title": pub.title,
                "published_result_count": len(results),
                "published_at": pub.published_at.isoformat() if pub.published_at else None,
            }
        )
    return published_summary
