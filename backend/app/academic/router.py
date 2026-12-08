from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session

from app.academic.schemas import (
    AcademicYearCreate,
    AcademicYearOut,
    AcademicYearUpdate,
    BatchCreate,
    BatchOut,
    BatchUpdate,
    CourseCreate,
    CourseOfferingCreate,
    CourseOfferingOut,
    CourseOfferingUpdate,
    CourseOut,
    CourseUpdate,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    InstitutionCreate,
    InstitutionOut,
    InstitutionUpdate,
    ProgramCreate,
    ProgramOut,
    ProgramUpdate,
    SectionCreate,
    SectionOut,
    SectionUpdate,
    SemesterCreate,
    SemesterOut,
    SemesterUpdate,
)
from app.audit.service import log_audit_event
from app.core.database import get_db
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
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, require_permissions

router = APIRouter(prefix="/academic", tags=["Academic Structure"])


def _default_institution_id(db: Session, requested_id: UUID | None, actor: CurrentUser) -> UUID:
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


def _audit(db: Session, actor: CurrentUser, request: Request, action: str, rtype: str, rid: UUID, dept_id: UUID | None = None) -> None:
    db.commit()
    log_audit_event(
        action=action,
        resource_type=rtype,
        resource_id=rid,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=dept_id,
        status="SUCCESS",
        request=request,
        db=db,
    )


# --- Institutions ---
@router.get("/institutions")
def list_institutions(
    search: str | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if search:
        term = f"%{search.strip()}%"
        conditions.append((Institution.name.ilike(term)) | (Institution.code.ilike(term)))
    if is_active is not None:
        conditions.append(Institution.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Institution).where(where_clause)) or 0
    rows = db.scalars(
        select(Institution)
        .where(where_clause)
        .order_by(Institution.name.asc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [InstitutionOut.model_validate(r).model_dump(mode="json") for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/institutions", status_code=201)
def create_institution(
    body: InstitutionCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    inst = Institution(**body.model_dump())
    inst.code = inst.code.strip().upper()
    db.add(inst)
    db.flush()
    _audit(db, actor, request, "INSTITUTION_CREATED", "institution", inst.id)
    return ok(InstitutionOut.model_validate(inst).model_dump(mode="json"))


@router.get("/institutions/{institution_id}")
def get_institution(
    institution_id: UUID,
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    inst = db.get(Institution, institution_id)
    if not inst:
        raise NotFoundError("Institution not found")
    return ok(InstitutionOut.model_validate(inst).model_dump(mode="json"))


@router.patch("/institutions/{institution_id}")
def update_institution(
    institution_id: UUID,
    body: InstitutionUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    inst = db.get(Institution, institution_id)
    if not inst:
        raise NotFoundError("Institution not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(inst, k, v.strip().upper() if k == "code" and isinstance(v, str) else v)
    db.flush()
    _audit(db, actor, request, "INSTITUTION_UPDATED", "institution", inst.id)
    return ok(InstitutionOut.model_validate(inst).model_dump(mode="json"))


# --- Departments ---
@router.get("/departments")
def list_departments(
    institution_id: UUID | None = Query(None),
    search: str | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if institution_id:
        conditions.append(Department.institution_id == institution_id)
    if search:
        term = f"%{search.strip()}%"
        conditions.append((Department.name.ilike(term)) | (Department.code.ilike(term)))
    if is_active is not None:
        conditions.append(Department.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Department).where(where_clause)) or 0
    rows = db.scalars(
        select(Department)
        .where(where_clause)
        .order_by(Department.code.asc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [DepartmentOut.model_validate(r).model_dump(mode="json") for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/departments", status_code=201)
def create_department(
    body: DepartmentCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    inst_id = _default_institution_id(db, body.institution_id, actor)
    dept = Department(
        institution_id=inst_id,
        code=body.code.strip().upper(),
        name=body.name.strip(),
        hod_profile_id=body.hod_profile_id,
        is_active=body.is_active,
    )
    db.add(dept)
    db.flush()
    _audit(db, actor, request, "DEPARTMENT_CREATED", "department", dept.id, dept.id)
    return ok(DepartmentOut.model_validate(dept).model_dump(mode="json"))


@router.get("/departments/{department_id}")
def get_department(
    department_id: UUID,
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    dept = db.get(Department, department_id)
    if not dept:
        raise NotFoundError("Department not found")
    return ok(DepartmentOut.model_validate(dept).model_dump(mode="json"))


@router.patch("/departments/{department_id}")
def update_department(
    department_id: UUID,
    body: DepartmentUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    dept = db.get(Department, department_id)
    if not dept:
        raise NotFoundError("Department not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "code" and isinstance(v, str):
            v = v.strip().upper()
        setattr(dept, k, v)
    db.flush()
    _audit(db, actor, request, "DEPARTMENT_UPDATED", "department", dept.id, dept.id)
    return ok(DepartmentOut.model_validate(dept).model_dump(mode="json"))


# --- Programs ---
@router.get("/programs")
def list_programs(
    department_id: UUID | None = Query(None),
    degree_type: str | None = Query(None),
    search: str | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if department_id:
        conditions.append(Program.department_id == department_id)
    if degree_type:
        conditions.append(Program.degree_type == degree_type.strip().upper())
    if search:
        term = f"%{search.strip()}%"
        conditions.append((Program.name.ilike(term)) | (Program.code.ilike(term)))
    if is_active is not None:
        conditions.append(Program.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Program).where(where_clause)) or 0
    rows = db.scalars(
        select(Program)
        .where(where_clause)
        .order_by(Program.code.asc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [ProgramOut.model_validate(r).model_dump(mode="json") for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/programs", status_code=201)
def create_program(
    body: ProgramCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    dept = db.get(Department, body.department_id)
    if not dept:
        raise NotFoundError("Department not found")
    inst_id = _default_institution_id(db, body.institution_id or dept.institution_id, actor)
    prog = Program(
        institution_id=inst_id,
        department_id=body.department_id,
        code=body.code.strip().upper(),
        name=body.name.strip(),
        degree_type=body.degree_type,
        duration_semesters=body.duration_semesters,
        total_credits=body.total_credits,
        is_active=body.is_active,
    )
    db.add(prog)
    db.flush()
    _audit(db, actor, request, "PROGRAM_CREATED", "program", prog.id, prog.department_id)
    return ok(ProgramOut.model_validate(prog).model_dump(mode="json"))


@router.get("/programs/{program_id}")
def get_program(
    program_id: UUID,
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    prog = db.get(Program, program_id)
    if not prog:
        raise NotFoundError("Program not found")
    return ok(ProgramOut.model_validate(prog).model_dump(mode="json"))


@router.patch("/programs/{program_id}")
def update_program(
    program_id: UUID,
    body: ProgramUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    prog = db.get(Program, program_id)
    if not prog:
        raise NotFoundError("Program not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "code" and isinstance(v, str):
            v = v.strip().upper()
        setattr(prog, k, v)
    db.flush()
    _audit(db, actor, request, "PROGRAM_UPDATED", "program", prog.id, prog.department_id)
    return ok(ProgramOut.model_validate(prog).model_dump(mode="json"))


# --- Academic Years ---
@router.get("/academic-years")
def list_academic_years(
    is_current: bool | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if is_current is not None:
        conditions.append(AcademicYear.is_current.is_(is_current))
    if is_active is not None:
        conditions.append(AcademicYear.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(AcademicYear).where(where_clause)) or 0
    rows = db.scalars(
        select(AcademicYear)
        .where(where_clause)
        .order_by(AcademicYear.start_date.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [AcademicYearOut.model_validate(r).model_dump(mode="json") for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/academic-years", status_code=201)
def create_academic_year(
    body: AcademicYearCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    if body.end_date < body.start_date:
        raise ValidationAppError("end_date must be on or after start_date")
    inst_id = _default_institution_id(db, body.institution_id, actor)
    if body.is_current:
        db.execute(
            update(AcademicYear)
            .where(AcademicYear.institution_id == inst_id)
            .values(is_current=False)
        )
    ay = AcademicYear(
        institution_id=inst_id,
        name=body.name.strip(),
        code=body.code.strip().upper(),
        start_date=body.start_date,
        end_date=body.end_date,
        is_current=body.is_current,
        is_active=body.is_active,
    )
    db.add(ay)
    db.flush()
    _audit(db, actor, request, "ACADEMIC_YEAR_CREATED", "academic_year", ay.id)
    return ok(AcademicYearOut.model_validate(ay).model_dump(mode="json"))


@router.patch("/academic-years/{year_id}")
def update_academic_year(
    year_id: UUID,
    body: AcademicYearUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    ay = db.get(AcademicYear, year_id)
    if not ay:
        raise NotFoundError("Academic year not found")
    updates = body.model_dump(exclude_unset=True)
    new_start = updates.get("start_date", ay.start_date)
    new_end = updates.get("end_date", ay.end_date)
    if new_end < new_start:
        raise ValidationAppError("end_date must be on or after start_date")
    if updates.get("is_current") is True:
        db.execute(
            update(AcademicYear)
            .where(AcademicYear.institution_id == ay.institution_id, AcademicYear.id != ay.id)
            .values(is_current=False)
        )
    for k, v in updates.items():
        if k == "code" and isinstance(v, str):
            v = v.strip().upper()
        setattr(ay, k, v)
    db.flush()
    _audit(db, actor, request, "ACADEMIC_YEAR_UPDATED", "academic_year", ay.id)
    return ok(AcademicYearOut.model_validate(ay).model_dump(mode="json"))


# --- Semesters ---
@router.get("/semesters")
def list_semesters(
    academic_year_id: UUID | None = Query(None),
    program_id: UUID | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if academic_year_id:
        conditions.append(Semester.academic_year_id == academic_year_id)
    if program_id:
        conditions.append(Semester.program_id == program_id)
    if status_filter:
        conditions.append(Semester.status == status_filter.strip().upper())
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Semester).where(where_clause)) or 0
    rows = db.scalars(
        select(Semester)
        .where(where_clause)
        .order_by(Semester.semester_number.asc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [SemesterOut.model_validate(r).model_dump(mode="json") for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/semesters", status_code=201)
def create_semester(
    body: SemesterCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    ay = db.get(AcademicYear, body.academic_year_id)
    if not ay:
        raise NotFoundError("Academic year not found")
    if body.start_date and body.end_date and body.end_date < body.start_date:
        raise ValidationAppError("end_date must be on or after start_date")
    inst_id = _default_institution_id(db, body.institution_id or ay.institution_id, actor)
    sem = Semester(
        institution_id=inst_id,
        academic_year_id=body.academic_year_id,
        program_id=body.program_id,
        semester_number=body.semester_number,
        name=body.name.strip(),
        start_date=body.start_date,
        end_date=body.end_date,
        status=body.status,
    )
    db.add(sem)
    db.flush()
    _audit(db, actor, request, "SEMESTER_CREATED", "semester", sem.id)
    return ok(SemesterOut.model_validate(sem).model_dump(mode="json"))


@router.patch("/semesters/{semester_id}")
def update_semester(
    semester_id: UUID,
    body: SemesterUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    sem = db.get(Semester, semester_id)
    if not sem:
        raise NotFoundError("Semester not found")
    updates = body.model_dump(exclude_unset=True)
    new_start = updates.get("start_date", sem.start_date)
    new_end = updates.get("end_date", sem.end_date)
    if new_start and new_end and new_end < new_start:
        raise ValidationAppError("end_date must be on or after start_date")
    for k, v in updates.items():
        setattr(sem, k, v)
    db.flush()
    _audit(db, actor, request, "SEMESTER_UPDATED", "semester", sem.id)
    return ok(SemesterOut.model_validate(sem).model_dump(mode="json"))


# --- Batches ---
@router.get("/batches")
def list_batches(
    program_id: UUID | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if program_id:
        conditions.append(Batch.program_id == program_id)
    if is_active is not None:
        conditions.append(Batch.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Batch).where(where_clause)) or 0
    rows = db.scalars(
        select(Batch)
        .where(where_clause)
        .order_by(Batch.admission_year.desc(), Batch.name.asc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [BatchOut.model_validate(r).model_dump(mode="json") for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/batches", status_code=201)
def create_batch(
    body: BatchCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    prog = db.get(Program, body.program_id)
    if not prog:
        raise NotFoundError("Program not found")
    inst_id = _default_institution_id(db, body.institution_id or prog.institution_id, actor)
    batch = Batch(
        institution_id=inst_id,
        program_id=body.program_id,
        name=body.name.strip(),
        admission_year=body.admission_year,
        is_active=body.is_active,
    )
    db.add(batch)
    db.flush()
    _audit(db, actor, request, "BATCH_CREATED", "batch", batch.id, prog.department_id)
    return ok(BatchOut.model_validate(batch).model_dump(mode="json"))


@router.patch("/batches/{batch_id}")
def update_batch(
    batch_id: UUID,
    body: BatchUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    batch = db.get(Batch, batch_id)
    if not batch:
        raise NotFoundError("Batch not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(batch, k, v)
    db.flush()
    _audit(db, actor, request, "BATCH_UPDATED", "batch", batch.id)
    return ok(BatchOut.model_validate(batch).model_dump(mode="json"))


# --- Sections ---
@router.get("/sections")
def list_sections(
    batch_id: UUID | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if batch_id:
        conditions.append(Section.batch_id == batch_id)
    if is_active is not None:
        conditions.append(Section.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Section).where(where_clause)) or 0
    rows = db.scalars(
        select(Section)
        .where(where_clause)
        .order_by(Section.name.asc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [SectionOut.model_validate(r).model_dump(mode="json") for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/sections", status_code=201)
def create_section(
    body: SectionCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    batch = db.get(Batch, body.batch_id)
    if not batch:
        raise NotFoundError("Batch not found")
    sec = Section(
        batch_id=body.batch_id,
        name=body.name.strip().upper(),
        capacity=body.capacity,
        is_active=body.is_active,
    )
    db.add(sec)
    db.flush()
    _audit(db, actor, request, "SECTION_CREATED", "section", sec.id)
    return ok(SectionOut.model_validate(sec).model_dump(mode="json"))


@router.patch("/sections/{section_id}")
def update_section(
    section_id: UUID,
    body: SectionUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    sec = db.get(Section, section_id)
    if not sec:
        raise NotFoundError("Section not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "name" and isinstance(v, str):
            v = v.strip().upper()
        setattr(sec, k, v)
    db.flush()
    _audit(db, actor, request, "SECTION_UPDATED", "section", sec.id)
    return ok(SectionOut.model_validate(sec).model_dump(mode="json"))


# --- Courses ---
@router.get("/courses")
def list_courses(
    department_id: UUID | None = Query(None),
    course_type: str | None = Query(None),
    search: str | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if department_id:
        conditions.append(Course.department_id == department_id)
    if course_type:
        conditions.append(Course.course_type == course_type.strip().upper())
    if search:
        term = f"%{search.strip()}%"
        conditions.append((Course.code.ilike(term)) | (Course.title.ilike(term)))
    if is_active is not None:
        conditions.append(Course.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Course).where(where_clause)) or 0
    rows = db.scalars(
        select(Course)
        .where(where_clause)
        .order_by(Course.code.asc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [CourseOut.model_validate(r).model_dump(mode="json") for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/courses", status_code=201)
def create_course(
    body: CourseCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    dept = db.get(Department, body.department_id)
    if not dept:
        raise NotFoundError("Department not found")
    inst_id = _default_institution_id(db, body.institution_id or dept.institution_id, actor)
    course = Course(
        institution_id=inst_id,
        department_id=body.department_id,
        code=body.code.strip().upper(),
        title=body.title.strip(),
        credits=body.credits,
        course_type=body.course_type,
        max_marks=body.max_marks,
        passing_percentage=body.passing_percentage,
        is_active=body.is_active,
    )
    db.add(course)
    db.flush()
    _audit(db, actor, request, "COURSE_CREATED", "course", course.id, course.department_id)
    return ok(CourseOut.model_validate(course).model_dump(mode="json"))


@router.get("/courses/{course_id}")
def get_course(
    course_id: UUID,
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    course = db.get(Course, course_id)
    if not course:
        raise NotFoundError("Course not found")
    return ok(CourseOut.model_validate(course).model_dump(mode="json"))


@router.patch("/courses/{course_id}")
def update_course(
    course_id: UUID,
    body: CourseUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.manage")),
    db: Session = Depends(get_db),
):
    course = db.get(Course, course_id)
    if not course:
        raise NotFoundError("Course not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "code" and isinstance(v, str):
            v = v.strip().upper()
        setattr(course, k, v)
    db.flush()
    _audit(db, actor, request, "COURSE_UPDATED", "course", course.id, course.department_id)
    return ok(CourseOut.model_validate(course).model_dump(mode="json"))


# --- Course Offerings ---
def _serialize_offering(db: Session, off: CourseOffering) -> dict:
    base = CourseOfferingOut.model_validate(off).model_dump(mode="json")
    course = db.get(Course, off.course_id)
    dept = db.get(Department, off.department_id)
    prog = db.get(Program, off.program_id)
    ay = db.get(AcademicYear, off.academic_year_id)
    sem = db.get(Semester, off.semester_id)
    batch = db.get(Batch, off.batch_id)
    sec = db.get(Section, off.section_id) if off.section_id else None
    fac = db.get(Faculty, off.faculty_id) if off.faculty_id else None
    base.update(
        {
            "course_code": course.code if course else None,
            "course_title": course.title if course else None,
            "credits": float(course.credits) if course else None,
            "department_code": dept.code if dept else None,
            "department_name": dept.name if dept else None,
            "program_code": prog.code if prog else None,
            "program_name": prog.name if prog else None,
            "academic_year_name": ay.name if ay else None,
            "semester_name": sem.name if sem else None,
            "batch_name": batch.name if batch else None,
            "section_name": sec.name if sec else None,
            "faculty_name": fac.full_name if fac else None,
        }
    )
    return base


def _assert_offering_manage_scope(actor: CurrentUser, department_id: UUID) -> None:
    if actor.is_super_admin() or actor.is_college_admin():
        return
    if actor.is_hod() and department_id in actor.hod_department_ids:
        return
    raise ForbiddenError("Not authorized to manage course offerings in this department")


@router.get("/course-offerings")
def list_course_offerings(
    department_id: UUID | None = Query(None),
    program_id: UUID | None = Query(None),
    academic_year_id: UUID | None = Query(None),
    semester_id: UUID | None = Query(None),
    faculty_id: UUID | None = Query(None),
    is_active: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if department_id:
        conditions.append(CourseOffering.department_id == department_id)
    if program_id:
        conditions.append(CourseOffering.program_id == program_id)
    if academic_year_id:
        conditions.append(CourseOffering.academic_year_id == academic_year_id)
    if semester_id:
        conditions.append(CourseOffering.semester_id == semester_id)
    if faculty_id:
        conditions.append(CourseOffering.faculty_id == faculty_id)
    if is_active is not None:
        conditions.append(CourseOffering.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(CourseOffering).where(where_clause)) or 0
    rows = db.scalars(
        select(CourseOffering)
        .where(where_clause)
        .order_by(CourseOffering.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [_serialize_offering(db, r) for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/course-offerings", status_code=201)
def create_course_offering(
    body: CourseOfferingCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    _assert_offering_manage_scope(actor, body.department_id)
    course = db.get(Course, body.course_id)
    if not course:
        raise NotFoundError("Course not found")
    inst_id = _default_institution_id(db, body.institution_id or course.institution_id, actor)
    off = CourseOffering(
        institution_id=inst_id,
        course_id=body.course_id,
        department_id=body.department_id,
        program_id=body.program_id,
        academic_year_id=body.academic_year_id,
        semester_id=body.semester_id,
        batch_id=body.batch_id,
        section_id=body.section_id,
        faculty_id=body.faculty_id,
        grade_scheme_id=body.grade_scheme_id,
        is_active=body.is_active,
    )
    db.add(off)
    db.flush()
    _audit(db, actor, request, "COURSE_OFFERING_CREATED", "course_offering", off.id, off.department_id)
    return ok(_serialize_offering(db, off))


@router.get("/course-offerings/{offering_id}")
def get_course_offering(
    offering_id: UUID,
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    off = db.get(CourseOffering, offering_id)
    if not off:
        raise NotFoundError("Course offering not found")
    return ok(_serialize_offering(db, off))


@router.patch("/course-offerings/{offering_id}")
def update_course_offering(
    offering_id: UUID,
    body: CourseOfferingUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    off = db.get(CourseOffering, offering_id)
    if not off:
        raise NotFoundError("Course offering not found")
    _assert_offering_manage_scope(actor, off.department_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(off, k, v)
    db.flush()
    _audit(db, actor, request, "COURSE_OFFERING_UPDATED", "course_offering", off.id, off.department_id)
    return ok(_serialize_offering(db, off))
