from __future__ import annotations

from decimal import Decimal
from typing import Union
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, delete, func, select
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.core.models import (
    AcademicYear,
    CourseOffering,
    Department,
    Exam,
    ExamComponent,
    ExamRegistration,
    Faculty,
    Program,
    Semester,
    Student,
)
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, require_permissions
from app.exams.schemas import (
    ExamComponentBatchCreate,
    ExamComponentInput,
    ExamComponentUpdate,
    ExamCreate,
    ExamEligibilityRequest,
    ExamRegistrationCreate,
    ExamRegistrationUpdate,
    ExamUpdate,
)
from app.exams.service import (
    resolve_institution_id,
    serialize_component,
    serialize_exam,
    serialize_registration,
    sync_registrations_from_enrollments,
    validate_component_weights,
)

router = APIRouter(prefix="/exams", tags=["Examinations"])


def _audit(
    db: Session,
    actor: CurrentUser,
    request: Request,
    action: str,
    rtype: str,
    rid: UUID,
    dept_id: UUID | None = None,
    metadata: dict | None = None,
) -> None:
    log_audit_event(
        action=action,
        resource_type=rtype,
        resource_id=rid,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=dept_id,
        status="SUCCESS",
        metadata=metadata,
        request=request,
        db=db,
    )


def _get_exam_or_404(db: Session, exam_id: UUID) -> Exam:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise NotFoundError("Examination not found", code="EXAM_NOT_FOUND")
    return exam


@router.get("")
def list_exams(
    search: str | None = Query(None),
    exam_type: str | None = Query(None),
    status: str | None = Query(None),
    academic_year_id: UUID | None = Query(None),
    semester_id: UUID | None = Query(None),
    department_id: UUID | None = Query(None),
    program_id: UUID | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("exams.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if search:
        term = f"%{search.strip()}%"
        conditions.append((Exam.name.ilike(term)) | (Exam.exam_code.ilike(term)))
    if exam_type:
        conditions.append(Exam.exam_type == exam_type.strip().upper())
    if status:
        conditions.append(Exam.status == status.strip().upper())
    if academic_year_id:
        conditions.append(Exam.academic_year_id == academic_year_id)
    if semester_id:
        conditions.append(Exam.semester_id == semester_id)
    if department_id:
        conditions.append(Exam.department_id == department_id)
    if program_id:
        conditions.append(Exam.program_id == program_id)

    if user.is_hod() and user.hod_department_ids and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        conditions.append(
            (Exam.department_id.in_(user.hod_department_ids)) | (Exam.department_id.is_(None))
        )

    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Exam).where(where_clause)) or 0
    rows = db.scalars(
        select(Exam)
        .where(where_clause)
        .order_by(Exam.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [serialize_exam(db, r) for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("", status_code=201)
def create_exam(
    body: ExamCreate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    inst_id = resolve_institution_id(db, body.institution_id, user)
    if not db.get(AcademicYear, body.academic_year_id):
        raise NotFoundError("Academic year not found")
    if not db.get(Semester, body.semester_id):
        raise NotFoundError("Semester not found")
    if body.department_id and not db.get(Department, body.department_id):
        raise NotFoundError("Department not found")
    if body.program_id and not db.get(Program, body.program_id):
        raise NotFoundError("Program not found")
    if body.course_offering_id and not db.get(CourseOffering, body.course_offering_id):
        raise NotFoundError("Course offering not found")

    exam = Exam(
        institution_id=inst_id,
        name=body.name.strip(),
        exam_code=body.exam_code.strip().upper(),
        exam_type=body.exam_type,
        academic_year_id=body.academic_year_id,
        semester_id=body.semester_id,
        department_id=body.department_id,
        program_id=body.program_id,
        course_offering_id=body.course_offering_id,
        marks_entry_deadline=body.marks_entry_deadline,
        eligibility_min_attendance_pct=body.eligibility_min_attendance_pct,
        status=body.status,
        created_by=user.profile_id,
    )
    db.add(exam)
    db.flush()
    _audit(db, user, request, "EXAM_CREATED", "exam", exam.id, exam.department_id)
    return ok(serialize_exam(db, exam))


@router.get("/{exam_id}")
def get_exam(
    exam_id: UUID,
    _user: CurrentUser = Depends(require_permissions("exams.read")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    payload = serialize_exam(db, exam)
    comps = db.scalars(
        select(ExamComponent)
        .where(ExamComponent.exam_id == exam.id)
        .order_by(ExamComponent.course_offering_id, ExamComponent.display_order.asc())
    ).all()
    reg_count = (
        db.scalar(
            select(func.count())
            .select_from(ExamRegistration)
            .where(ExamRegistration.exam_id == exam.id)
        )
        or 0
    )
    payload["components"] = [serialize_component(db, c) for c in comps]
    payload["registration_count"] = reg_count
    return ok(payload)


@router.patch("/{exam_id}")
def update_exam(
    exam_id: UUID,
    body: ExamUpdate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    updates = body.model_dump(exclude_unset=True)
    if "exam_code" in updates and updates["exam_code"]:
        updates["exam_code"] = updates["exam_code"].strip().upper()
    if "name" in updates and updates["name"]:
        updates["name"] = updates["name"].strip()
    for field, val in updates.items():
        setattr(exam, field, val)
    db.flush()
    _audit(db, user, request, "EXAM_UPDATED", "exam", exam.id, exam.department_id)
    return ok(serialize_exam(db, exam))


# --- Exam Components ---
@router.get("/{exam_id}/components")
def list_exam_components(
    exam_id: UUID,
    course_offering_id: UUID | None = Query(None),
    _user: CurrentUser = Depends(require_permissions("exams.read")),
    db: Session = Depends(get_db),
):
    _get_exam_or_404(db, exam_id)
    conditions = [ExamComponent.exam_id == exam_id]
    if course_offering_id:
        conditions.append(ExamComponent.course_offering_id == course_offering_id)
    rows = db.scalars(
        select(ExamComponent)
        .where(and_(*conditions))
        .order_by(ExamComponent.course_offering_id, ExamComponent.display_order.asc())
    ).all()
    return ok([serialize_component(db, c) for c in rows])


@router.post("/{exam_id}/components", status_code=201)
def create_exam_components(
    exam_id: UUID,
    body: Union[ExamComponentBatchCreate, list[ExamComponentInput], ExamComponentInput],
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    if isinstance(body, ExamComponentBatchCreate):
        items = body.components
    elif isinstance(body, list):
        items = body
    else:
        items = [body]

    if not items:
        raise ValidationAppError("At least one exam component is required")

    by_offering: dict[UUID, list[ExamComponentInput]] = {}
    for item in items:
        offering = db.get(CourseOffering, item.course_offering_id)
        if not offering:
            raise NotFoundError(f"Course offering {item.course_offering_id} not found")
        if item.assigned_faculty_id and not db.get(Faculty, item.assigned_faculty_id):
            raise NotFoundError(f"Assigned faculty {item.assigned_faculty_id} not found")
        by_offering.setdefault(item.course_offering_id, []).append(item)

    created: list[ExamComponent] = []
    for offering_id, group in by_offering.items():
        existing_weights = list(
            db.scalars(
                select(ExamComponent.weight_percentage).where(
                    ExamComponent.exam_id == exam_id,
                    ExamComponent.course_offering_id == offering_id,
                )
            ).all()
        )
        new_weights = [Decimal(str(g.weight_percentage)) for g in group]
        validate_component_weights(existing_weights + new_weights)

        for g in group:
            comp = ExamComponent(
                exam_id=exam_id,
                course_offering_id=g.course_offering_id,
                component_type=g.component_type,
                name=g.name.strip(),
                max_marks=g.max_marks,
                passing_marks=g.passing_marks,
                weight_percentage=g.weight_percentage,
                is_mandatory_to_pass=g.is_mandatory_to_pass,
                assigned_faculty_id=g.assigned_faculty_id,
                display_order=g.display_order,
            )
            db.add(comp)
            created.append(comp)

    db.flush()
    _audit(
        db,
        user,
        request,
        "EXAM_COMPONENTS_CREATED",
        "exam",
        exam.id,
        exam.department_id,
        metadata={"count": len(created)},
    )
    if isinstance(body, ExamComponentInput) and len(created) == 1:
        return ok(serialize_component(db, created[0]))
    return ok([serialize_component(db, c) for c in created])


@router.put("/{exam_id}/components")
def replace_offering_components(
    exam_id: UUID,
    body: ExamComponentBatchCreate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    if body.course_offering_id:
        for c in body.components:
            if c.course_offering_id != body.course_offering_id:
                raise ValidationAppError(
                    f"Component course_offering_id ({c.course_offering_id}) must match request course_offering_id ({body.course_offering_id})"
                )
    for c in body.components:
        if c.assigned_faculty_id and not db.get(Faculty, c.assigned_faculty_id):
            raise NotFoundError(f"Assigned faculty {c.assigned_faculty_id} not found")

    offering_ids = {c.course_offering_id for c in body.components}
    if body.course_offering_id:
        offering_ids.add(body.course_offering_id)

    for offering_id in offering_ids:
        if not db.get(CourseOffering, offering_id):
            raise NotFoundError(f"Course offering {offering_id} not found")
        group = [c for c in body.components if c.course_offering_id == offering_id]
        validate_component_weights([Decimal(str(g.weight_percentage)) for g in group])
        db.execute(
            delete(ExamComponent).where(
                ExamComponent.exam_id == exam_id,
                ExamComponent.course_offering_id == offering_id,
            )
        )

    created: list[ExamComponent] = []
    for g in body.components:
        comp = ExamComponent(
            exam_id=exam_id,
            course_offering_id=g.course_offering_id,
            component_type=g.component_type,
            name=g.name.strip(),
            max_marks=g.max_marks,
            passing_marks=g.passing_marks,
            weight_percentage=g.weight_percentage,
            is_mandatory_to_pass=g.is_mandatory_to_pass,
            assigned_faculty_id=g.assigned_faculty_id,
            display_order=g.display_order,
        )
        db.add(comp)
        created.append(comp)

    db.flush()
    _audit(
        db,
        user,
        request,
        "EXAM_COMPONENTS_REPLACED",
        "exam",
        exam.id,
        exam.department_id,
        metadata={"count": len(created)},
    )
    return ok([serialize_component(db, c) for c in created])


@router.patch("/{exam_id}/components/{component_id}")
def update_exam_component(
    exam_id: UUID,
    component_id: UUID,
    body: ExamComponentUpdate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    comp = db.get(ExamComponent, component_id)
    if not comp or comp.exam_id != exam_id:
        raise NotFoundError("Exam component not found")

    updates = body.model_dump(exclude_unset=True)
    new_max = updates.get("max_marks", comp.max_marks)
    new_pass = updates.get("passing_marks", comp.passing_marks)
    if Decimal(str(new_pass)) > Decimal(str(new_max)):
        raise ValidationAppError("passing_marks cannot exceed max_marks")

    if "assigned_faculty_id" in updates and updates["assigned_faculty_id"] is not None:
        if not db.get(Faculty, updates["assigned_faculty_id"]):
            raise NotFoundError("Assigned faculty not found")

    for field, val in updates.items():
        setattr(comp, field, val.strip() if isinstance(val, str) else val)
    db.flush()

    sibling_weights = list(
        db.scalars(
            select(ExamComponent.weight_percentage).where(
                ExamComponent.exam_id == exam_id,
                ExamComponent.course_offering_id == comp.course_offering_id,
            )
        ).all()
    )
    validate_component_weights(sibling_weights)

    _audit(db, user, request, "EXAM_COMPONENT_UPDATED", "exam_component", comp.id, exam.department_id)
    return ok(serialize_component(db, comp))


@router.delete("/{exam_id}/components/{component_id}")
def delete_exam_component(
    exam_id: UUID,
    component_id: UUID,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    comp = db.get(ExamComponent, component_id)
    if not comp or comp.exam_id != exam_id:
        raise NotFoundError("Exam component not found")
    offering_id = comp.course_offering_id
    db.delete(comp)
    db.flush()

    remaining_weights = list(
        db.scalars(
            select(ExamComponent.weight_percentage).where(
                ExamComponent.exam_id == exam_id,
                ExamComponent.course_offering_id == offering_id,
            )
        ).all()
    )
    if remaining_weights:
        validate_component_weights(remaining_weights)

    _audit(db, user, request, "EXAM_COMPONENT_DELETED", "exam_component", component_id, exam.department_id)
    return ok({"deleted": True, "id": str(component_id)})


# --- Exam Registrations & Eligibility ---
@router.get("/{exam_id}/registrations")
def list_exam_registrations(
    exam_id: UUID,
    course_offering_id: UUID | None = Query(None),
    registration_status: str | None = Query(None),
    is_eligible: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("exams.read")),
    db: Session = Depends(get_db),
):
    _get_exam_or_404(db, exam_id)
    conditions = [ExamRegistration.exam_id == exam_id]
    if course_offering_id:
        conditions.append(ExamRegistration.course_offering_id == course_offering_id)
    if registration_status:
        conditions.append(
            ExamRegistration.registration_status == registration_status.strip().upper()
        )
    if is_eligible is not None:
        conditions.append(ExamRegistration.is_eligible.is_(is_eligible))
    if user.is_student():
        if not user.student_id:
            conditions.append(ExamRegistration.id.is_(None))
        else:
            conditions.append(ExamRegistration.student_id == user.student_id)
    elif user.is_guardian():
        if not user.guardian_student_ids:
            conditions.append(ExamRegistration.id.is_(None))
        else:
            conditions.append(ExamRegistration.student_id.in_(user.guardian_student_ids))

    where_clause = and_(*conditions)
    total = (
        db.scalar(select(func.count()).select_from(ExamRegistration).where(where_clause)) or 0
    )
    rows = db.scalars(
        select(ExamRegistration)
        .where(where_clause)
        .order_by(ExamRegistration.created_at.asc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [serialize_registration(db, r) for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/{exam_id}/registrations", status_code=201)
def create_or_sync_exam_registrations(
    exam_id: UUID,
    body: ExamRegistrationCreate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    if body.auto_sync:
        created = sync_registrations_from_enrollments(
            db, exam, course_offering_id=body.course_offering_id
        )
        _audit(
            db,
            user,
            request,
            "EXAM_REGISTRATIONS_SYNCED",
            "exam",
            exam.id,
            exam.department_id,
            metadata={"created_count": len(created)},
        )
        return ok(
            {
                "synced": True,
                "created_count": len(created),
                "registrations": [serialize_registration(db, r) for r in created],
            }
        )

    if not body.student_id or not body.course_offering_id:
        raise ValidationAppError(
            "student_id and course_offering_id are required when auto_sync is false"
        )
    student = db.get(Student, body.student_id)
    if not student:
        raise NotFoundError("Student not found")
    offering = db.get(CourseOffering, body.course_offering_id)
    if not offering:
        raise NotFoundError("Course offering not found")

    ht = body.hall_ticket_number or f"HT-{exam.exam_code[:8].upper()}-{student.roll_number}"
    reg = ExamRegistration(
        exam_id=exam.id,
        student_id=body.student_id,
        course_offering_id=body.course_offering_id,
        hall_ticket_number=ht,
        is_eligible=body.is_eligible,
        ineligibility_reason=body.ineligibility_reason,
        registration_status=body.registration_status,
    )
    db.add(reg)
    db.flush()
    _audit(
        db,
        user,
        request,
        "EXAM_REGISTRATION_CREATED",
        "exam_registration",
        reg.id,
        offering.department_id,
    )
    return ok(serialize_registration(db, reg))


@router.patch("/{exam_id}/registrations/{registration_id}")
def update_exam_registration_by_id(
    exam_id: UUID,
    registration_id: UUID,
    body: ExamRegistrationUpdate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    reg = db.get(ExamRegistration, registration_id)
    if not reg or reg.exam_id != exam_id:
        raise NotFoundError("Exam registration not found")
    updates = body.model_dump(exclude_unset=True, exclude={"registration_id"})
    for field, val in updates.items():
        setattr(reg, field, val)
    db.flush()
    _audit(
        db,
        user,
        request,
        "EXAM_REGISTRATION_UPDATED",
        "exam_registration",
        reg.id,
        exam.department_id,
    )
    return ok(serialize_registration(db, reg))


@router.patch("/{exam_id}/registrations")
def update_exam_registration(
    exam_id: UUID,
    body: ExamRegistrationUpdate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    if not body.registration_id:
        raise ValidationAppError("registration_id is required in request body")
    return update_exam_registration_by_id(
        exam_id=exam_id,
        registration_id=body.registration_id,
        body=body,
        request=request,
        user=user,
        db=db,
    )


@router.get("/{exam_id}/eligibility")
def get_exam_eligibility(
    exam_id: UUID,
    course_offering_id: UUID | None = Query(None),
    _user: CurrentUser = Depends(require_permissions("exams.read")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    conditions = [ExamRegistration.exam_id == exam_id]
    if course_offering_id:
        conditions.append(ExamRegistration.course_offering_id == course_offering_id)
    regs = db.scalars(select(ExamRegistration).where(and_(*conditions))).all()
    eligible_count = sum(1 for r in regs if r.is_eligible)
    ineligible_count = len(regs) - eligible_count
    return ok(
        {
            "exam_id": str(exam.id),
            "min_attendance_pct": str(exam.eligibility_min_attendance_pct),
            "total_registrations": len(regs),
            "eligible_count": eligible_count,
            "ineligible_count": ineligible_count,
            "registrations": [serialize_registration(db, r) for r in regs],
        }
    )


@router.post("/{exam_id}/eligibility")
def evaluate_exam_eligibility(
    exam_id: UUID,
    body: ExamEligibilityRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    exam = _get_exam_or_404(db, exam_id)
    threshold = (
        body.min_attendance_pct
        if body.min_attendance_pct is not None
        else exam.eligibility_min_attendance_pct
    )
    if body.min_attendance_pct is not None:
        exam.eligibility_min_attendance_pct = body.min_attendance_pct

    updated_regs: list[ExamRegistration] = []
    for rec in body.records:
        reg = None
        if rec.registration_id:
            reg = db.get(ExamRegistration, rec.registration_id)
        elif rec.student_id and (rec.course_offering_id or body.course_offering_id):
            off_id = rec.course_offering_id or body.course_offering_id
            reg = db.scalar(
                select(ExamRegistration).where(
                    ExamRegistration.exam_id == exam_id,
                    ExamRegistration.student_id == rec.student_id,
                    ExamRegistration.course_offering_id == off_id,
                )
            )
        if not reg or reg.exam_id != exam_id:
            raise NotFoundError("Matching exam registration not found for eligibility record")

        if rec.is_eligible is not None:
            reg.is_eligible = rec.is_eligible
        elif rec.attendance_pct is not None:
            reg.is_eligible = rec.attendance_pct >= threshold

        if not reg.is_eligible:
            reg.ineligibility_reason = (
                rec.ineligibility_reason
                or f"Attendance below minimum {threshold}%"
            )
            reg.registration_status = rec.registration_status or "DEBARRED"
        else:
            reg.ineligibility_reason = rec.ineligibility_reason
            if rec.registration_status:
                reg.registration_status = rec.registration_status
            elif reg.registration_status == "DEBARRED":
                reg.registration_status = "REGISTERED"
        updated_regs.append(reg)

    db.flush()
    _audit(
        db,
        user,
        request,
        "EXAM_ELIGIBILITY_EVALUATED",
        "exam",
        exam.id,
        exam.department_id,
        metadata={"updated_count": len(updated_regs), "min_attendance_pct": str(threshold)},
    )
    return get_exam_eligibility(
        exam_id=exam_id,
        course_offering_id=body.course_offering_id,
        _user=user,
        db=db,
    )
