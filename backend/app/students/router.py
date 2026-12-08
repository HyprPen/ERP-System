from __future__ import annotations

import io
from uuid import UUID

import pandas as pd
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.core.database import get_db
from app.core.exceptions import AppError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.models import (
    AcademicYear,
    Batch,
    Department,
    FileAsset,
    Institution,
    Profile,
    Program,
    Section,
    Semester,
    Student,
    StudentAcademicHistory,
    StudentGuardian,
)
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, require_permissions
from app.storage.service import (
    create_signed_url_for_asset,
    read_asset_bytes,
    save_file_asset,
    validate_image_magic_bytes,
)
from app.students.schemas import (
    StudentCreate,
    StudentGuardianCreate,
    StudentGuardianUpdate,
    StudentProgressionCreate,
    StudentUpdate,
)
from app.students.service import (
    assert_can_manage_student,
    assert_can_read_student,
    get_faculty_accessible_student_ids,
    import_students_from_bytes,
    serialize_student,
)

router = APIRouter(prefix="/students", tags=["Students"])

ALLOWED_PHOTO_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_PHOTO_MIMES = {"image/png", "image/jpeg", "image/webp"}
MAX_PHOTO_BYTES = 2 * 1024 * 1024
MAX_IMPORT_BYTES = 10 * 1024 * 1024


def _apply_student_scope(db: Session, user: CurrentUser, conditions: list) -> None:
    if user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor():
        return
    if user.is_hod():
        if user.hod_department_ids:
            conditions.append(Student.department_id.in_(user.hod_department_ids))
        else:
            conditions.append(Student.id.is_(None))
        return
    if user.is_faculty():
        if user.faculty_id:
            allowed_ids = get_faculty_accessible_student_ids(db, user.faculty_id)
            conditions.append(Student.id.in_(allowed_ids) if allowed_ids else Student.id.is_(None))
        else:
            conditions.append(Student.id.is_(None))
        return
    if user.is_student():
        conditions.append(Student.profile_id == user.profile_id)
        return
    if user.is_guardian():
        if user.guardian_student_ids:
            conditions.append(Student.id.in_(user.guardian_student_ids))
        else:
            conditions.append(Student.id.is_(None))
        return
    conditions.append(Student.id.is_(None))


def _build_student_conditions(
    db: Session,
    user: CurrentUser,
    search: str | None,
    department_id: UUID | None,
    program_id: UUID | None,
    academic_year_id: UUID | None,
    semester_id: UUID | None,
    batch_id: UUID | None,
    section_id: UUID | None,
    enrollment_status: str | None,
    is_archived: bool | None,
):
    conditions = []
    _apply_student_scope(db, user, conditions)
    if search:
        term = f"%{search.strip()}%"
        conditions.append(
            (Student.full_name.ilike(term))
            | (Student.student_uid.ilike(term))
            | (Student.registration_number.ilike(term))
            | (Student.roll_number.ilike(term))
            | (Student.email.ilike(term))
        )
    if department_id:
        conditions.append(Student.department_id == department_id)
    if program_id:
        conditions.append(Student.program_id == program_id)
    if academic_year_id:
        conditions.append(Student.academic_year_id == academic_year_id)
    if semester_id:
        conditions.append(Student.current_semester_id == semester_id)
    if batch_id:
        conditions.append(Student.batch_id == batch_id)
    if section_id:
        conditions.append(Student.section_id == section_id)
    if enrollment_status:
        conditions.append(Student.enrollment_status == enrollment_status.strip().upper())
    if is_archived is not None:
        conditions.append(Student.is_archived.is_(is_archived))
    return and_(*conditions) if conditions else True


@router.get("")
def list_students(
    search: str | None = Query(None),
    department_id: UUID | None = Query(None),
    program_id: UUID | None = Query(None),
    academic_year_id: UUID | None = Query(None),
    semester_id: UUID | None = Query(None),
    batch_id: UUID | None = Query(None),
    section_id: UUID | None = Query(None),
    enrollment_status: str | None = Query(None),
    is_archived: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("students.read")),
    db: Session = Depends(get_db),
):
    where_clause = _build_student_conditions(
        db,
        user,
        search,
        department_id,
        program_id,
        academic_year_id,
        semester_id,
        batch_id,
        section_id,
        enrollment_status,
        is_archived,
    )
    total = db.scalar(select(func.count()).select_from(Student).where(where_clause)) or 0

    sort_map = {
        "full_name": Student.full_name,
        "roll_number": Student.roll_number,
        "student_uid": Student.student_uid,
        "created_at": Student.created_at,
    }
    sort_col = sort_map.get(pagination.sort_by or "roll_number", Student.roll_number)
    order_expr = sort_col.asc() if pagination.sort_order == "asc" else sort_col.desc()
    if pagination.sort_by is None:
        order_expr = Student.roll_number.asc()

    rows = db.scalars(
        select(Student)
        .where(where_clause)
        .order_by(order_expr)
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [serialize_student(db, s) for s in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("", status_code=201)
def create_student(
    body: StudentCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("students.create")),
    db: Session = Depends(get_db),
):
    assert_can_manage_student(actor, body.department_id)
    dept = db.get(Department, body.department_id)
    if not dept:
        raise NotFoundError("Department not found")
    inst_id = body.institution_id or actor.institution_id or dept.institution_id

    student = Student(
        institution_id=inst_id,
        profile_id=body.profile_id,
        student_uid=body.student_uid.strip(),
        registration_number=body.registration_number.strip(),
        roll_number=body.roll_number.strip(),
        full_name=body.full_name.strip(),
        email=body.email.lower(),
        phone=body.phone.strip() if body.phone else None,
        date_of_birth=body.date_of_birth,
        gender=body.gender,
        department_id=body.department_id,
        program_id=body.program_id,
        academic_year_id=body.academic_year_id,
        current_semester_id=body.current_semester_id,
        batch_id=body.batch_id,
        section_id=body.section_id,
        enrollment_status=body.enrollment_status,
        admission_date=body.admission_date,
    )
    db.add(student)
    db.flush()

    history = StudentAcademicHistory(
        student_id=student.id,
        academic_year_id=student.academic_year_id,
        semester_id=student.current_semester_id,
        program_id=student.program_id,
        batch_id=student.batch_id,
        section_id=student.section_id,
        progression_status="ENROLLED",
        remarks="Initial student enrollment",
        recorded_by=actor.profile_id,
    )
    db.add(history)
    db.flush()
    db.commit()

    log_audit_event(
        action="STUDENT_CREATED",
        resource_type="student",
        resource_id=student.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=student.department_id,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(serialize_student(db, student))


@router.post("/import", status_code=201)
async def import_students(
    request: Request,
    file: UploadFile = File(...),
    actor: CurrentUser = Depends(require_permissions("students.import")),
    db: Session = Depends(get_db),
):
    data = await file.read()
    if not data:
        raise ValidationAppError("Uploaded file is empty")
    if len(data) > MAX_IMPORT_BYTES:
        raise AppError("FILE_TOO_LARGE", "Import file exceeds 10 MB limit", status_code=413)

    result = import_students_from_bytes(
        db,
        raw_bytes=data,
        filename=file.filename or "students.csv",
        actor=actor,
    )
    db.commit()
    log_audit_event(
        action="STUDENTS_IMPORTED",
        resource_type="student",
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        status="SUCCESS",
        metadata={"imported_count": result["imported_count"], "filename": file.filename},
        request=request,
        db=db,
    )
    return ok(result)


@router.get("/export")
def export_students(
    format_type: str = Query("csv", alias="format", pattern="^(csv|xlsx)$"),
    search: str | None = Query(None),
    department_id: UUID | None = Query(None),
    program_id: UUID | None = Query(None),
    academic_year_id: UUID | None = Query(None),
    semester_id: UUID | None = Query(None),
    batch_id: UUID | None = Query(None),
    section_id: UUID | None = Query(None),
    enrollment_status: str | None = Query(None),
    is_archived: bool | None = Query(None),
    user: CurrentUser = Depends(require_permissions("students.export")),
    db: Session = Depends(get_db),
):
    where_clause = _build_student_conditions(
        db,
        user,
        search,
        department_id,
        program_id,
        academic_year_id,
        semester_id,
        batch_id,
        section_id,
        enrollment_status,
        is_archived,
    )
    rows = db.scalars(select(Student).where(where_clause).order_by(Student.roll_number.asc())).all()
    serialized = [serialize_student(db, s) for s in rows]

    export_rows = [
        {
            "student_uid": r["student_uid"],
            "registration_number": r["registration_number"],
            "roll_number": r["roll_number"],
            "full_name": r["full_name"],
            "email": r["email"],
            "phone": r["phone"] or "",
            "department": r["department_code"] or "",
            "program": r["program_code"] or "",
            "academic_year": r["academic_year_name"] or "",
            "semester": r["semester_name"] or "",
            "batch": r["batch_name"] or "",
            "section": r["section_name"] or "",
            "enrollment_status": r["enrollment_status"],
        }
        for r in serialized
    ]
    df = pd.DataFrame(export_rows)
    if format_type == "xlsx":
        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="students_export.xlsx"'},
        )
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="students_export.csv"'},
    )


def _precheck_student_id_scope(user: CurrentUser, student_id: UUID) -> None:
    if user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor():
        return
    if user.is_student() and not user.is_hod() and not user.is_faculty():
        if user.student_id != student_id:
            raise ForbiddenError("Students can only access their own record")
    if user.is_guardian() and not user.is_hod() and not user.is_faculty() and not user.is_student():
        if student_id not in user.guardian_student_ids:
            raise ForbiddenError("Guardians can only access verified linked students")


@router.get("/{student_id}")
def get_student(
    student_id: UUID,
    user: CurrentUser = Depends(require_permissions("students.read")),
    db: Session = Depends(get_db),
):
    _precheck_student_id_scope(user, student_id)
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_read_student(db, user, student)
    return ok(serialize_student(db, student))


@router.patch("/{student_id}")
def update_student(
    student_id: UUID,
    body: StudentUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("students.update")),
    db: Session = Depends(get_db),
):
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_manage_student(actor, student.department_id)
    if body.department_id is not None and body.department_id != student.department_id:
        assert_can_manage_student(actor, body.department_id)

    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "email" and isinstance(v, str):
            v = v.lower()
        setattr(student, k, v)
    db.flush()
    db.commit()

    log_audit_event(
        action="STUDENT_UPDATED",
        resource_type="student",
        resource_id=student.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=student.department_id,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(serialize_student(db, student))


@router.post("/{student_id}/archive")
def archive_student(
    student_id: UUID,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("students.archive")),
    db: Session = Depends(get_db),
):
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_manage_student(actor, student.department_id)
    student.is_archived = True
    student.enrollment_status = "ARCHIVED"
    db.flush()
    db.commit()

    log_audit_event(
        action="STUDENT_ARCHIVED",
        resource_type="student",
        resource_id=student.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=student.department_id,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(serialize_student(db, student))


def _list_student_history_items(db: Session, student_id: UUID) -> list[dict]:
    rows = db.scalars(
        select(StudentAcademicHistory)
        .where(StudentAcademicHistory.student_id == student_id)
        .order_by(StudentAcademicHistory.created_at.desc())
    ).all()
    items = []
    for h in rows:
        ay = db.get(AcademicYear, h.academic_year_id)
        sem = db.get(Semester, h.semester_id)
        prog = db.get(Program, h.program_id)
        batch = db.get(Batch, h.batch_id)
        sec = db.get(Section, h.section_id) if h.section_id else None
        items.append(
            {
                "id": str(h.id),
                "student_id": str(h.student_id),
                "academic_year_id": str(h.academic_year_id),
                "academic_year_name": ay.name if ay else None,
                "semester_id": str(h.semester_id),
                "semester_name": sem.name if sem else None,
                "semester_number": sem.semester_number if sem else None,
                "program_id": str(h.program_id),
                "program_name": prog.name if prog else None,
                "batch_id": str(h.batch_id),
                "batch_name": batch.name if batch else None,
                "section_id": str(h.section_id) if h.section_id else None,
                "section_name": sec.name if sec else None,
                "progression_status": h.progression_status,
                "remarks": h.remarks,
                "recorded_by": str(h.recorded_by) if h.recorded_by else None,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
        )
    return items


@router.get("/{student_id}/history")
def get_student_history(
    student_id: UUID,
    user: CurrentUser = Depends(require_permissions("students.read")),
    db: Session = Depends(get_db),
):
    _precheck_student_id_scope(user, student_id)
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_read_student(db, user, student)
    return ok(_list_student_history_items(db, student_id))


@router.get("/{student_id}/progression")
def get_student_progression(
    student_id: UUID,
    user: CurrentUser = Depends(require_permissions("students.read")),
    db: Session = Depends(get_db),
):
    _precheck_student_id_scope(user, student_id)
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_read_student(db, user, student)
    return ok(_list_student_history_items(db, student_id))


@router.post("/{student_id}/progression", status_code=201)
def record_student_progression(
    student_id: UUID,
    body: StudentProgressionCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("students.update")),
    db: Session = Depends(get_db),
):
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_manage_student(actor, student.department_id)

    prog_id = body.program_id or student.program_id
    batch_id = body.batch_id or student.batch_id
    sec_id = body.section_id if body.section_id is not None else student.section_id

    history = StudentAcademicHistory(
        student_id=student.id,
        academic_year_id=body.academic_year_id,
        semester_id=body.semester_id,
        program_id=prog_id,
        batch_id=batch_id,
        section_id=sec_id,
        progression_status=body.progression_status,
        remarks=body.remarks,
        recorded_by=actor.profile_id,
    )
    db.add(history)

    student.academic_year_id = body.academic_year_id
    student.current_semester_id = body.semester_id
    student.program_id = prog_id
    student.batch_id = batch_id
    student.section_id = sec_id
    if body.progression_status == "GRADUATED":
        student.enrollment_status = "GRADUATED"
    elif body.progression_status == "DETAINED":
        student.enrollment_status = "PROBATION"
    elif body.progression_status in {"ENROLLED", "PROMOTED"}:
        student.enrollment_status = "ACTIVE"
    db.flush()
    db.commit()

    log_audit_event(
        action="STUDENT_PROGRESSION_RECORDED",
        resource_type="student_academic_history",
        resource_id=history.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=student.department_id,
        status="SUCCESS",
        metadata={"student_id": str(student.id), "progression_status": body.progression_status},
        request=request,
        db=db,
    )
    return ok(_list_student_history_items(db, student_id))


# --- Guardians ---
def _serialize_guardian_link(db: Session, link: StudentGuardian) -> dict:
    prof = db.get(Profile, link.guardian_profile_id)
    return {
        "id": str(link.id),
        "student_id": str(link.student_id),
        "guardian_profile_id": str(link.guardian_profile_id),
        "guardian_name": prof.full_name if prof else None,
        "guardian_email": prof.email if prof else None,
        "guardian_phone": prof.phone if prof else None,
        "relationship": link.relationship,
        "is_verified": link.is_verified,
        "created_at": link.created_at.isoformat() if link.created_at else None,
    }


@router.get("/{student_id}/guardians")
def list_student_guardians(
    student_id: UUID,
    user: CurrentUser = Depends(require_permissions("students.read")),
    db: Session = Depends(get_db),
):
    _precheck_student_id_scope(user, student_id)
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_read_student(db, user, student)
    links = db.scalars(
        select(StudentGuardian).where(StudentGuardian.student_id == student_id)
    ).all()
    return ok([_serialize_guardian_link(db, l) for l in links])


@router.post("/{student_id}/guardians", status_code=201)
def add_student_guardian(
    student_id: UUID,
    body: StudentGuardianCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("students.update")),
    db: Session = Depends(get_db),
):
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    if not (actor.is_super_admin() or actor.is_college_admin()):
        raise ForbiddenError("Only administrators can link guardians to students")

    guardian_prof = db.get(Profile, body.guardian_profile_id)
    if not guardian_prof:
        raise NotFoundError("Guardian profile not found")

    link = StudentGuardian(
        student_id=student_id,
        guardian_profile_id=body.guardian_profile_id,
        relationship=body.relationship,
        is_verified=body.is_verified,
    )
    db.add(link)
    db.flush()
    db.commit()
    log_audit_event(
        action="STUDENT_GUARDIAN_LINKED",
        resource_type="student_guardian",
        resource_id=link.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=student.department_id,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(_serialize_guardian_link(db, link))


@router.patch("/{student_id}/guardians/{guardian_link_id}")
def update_student_guardian(
    student_id: UUID,
    guardian_link_id: UUID,
    body: StudentGuardianUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("students.update")),
    db: Session = Depends(get_db),
):
    if not (actor.is_super_admin() or actor.is_college_admin()):
        raise ForbiddenError("Only administrators can modify guardian links")
    link = db.scalar(
        select(StudentGuardian).where(
            StudentGuardian.id == guardian_link_id,
            StudentGuardian.student_id == student_id,
        )
    )
    if not link:
        raise NotFoundError("Guardian link not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(link, k, v)
    db.flush()
    db.commit()
    log_audit_event(
        action="STUDENT_GUARDIAN_UPDATED",
        resource_type="student_guardian",
        resource_id=link.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(_serialize_guardian_link(db, link))


@router.delete("/{student_id}/guardians/{guardian_link_id}")
def delete_student_guardian(
    student_id: UUID,
    guardian_link_id: UUID,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("students.update")),
    db: Session = Depends(get_db),
):
    if not (actor.is_super_admin() or actor.is_college_admin()):
        raise ForbiddenError("Only administrators can remove guardian links")
    link = db.scalar(
        select(StudentGuardian).where(
            StudentGuardian.id == guardian_link_id,
            StudentGuardian.student_id == student_id,
        )
    )
    if not link:
        raise NotFoundError("Guardian link not found")
    db.delete(link)
    db.flush()
    db.commit()
    log_audit_event(
        action="STUDENT_GUARDIAN_REMOVED",
        resource_type="student_guardian",
        resource_id=guardian_link_id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok({"deleted": True})


# --- Student Photo ---
@router.post("/{student_id}/photo")
async def upload_student_photo(
    student_id: UUID,
    request: Request,
    file: UploadFile = File(...),
    actor: CurrentUser = Depends(require_permissions("students.update")),
    db: Session = Depends(get_db),
):
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_manage_student(actor, student.department_id)

    filename = file.filename or "photo.png"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_PHOTO_EXTS:
        raise ValidationAppError("Photo must be .png, .jpg, .jpeg, or .webp")
    content_type = (file.content_type or "").lower()
    if content_type and content_type not in ALLOWED_PHOTO_MIMES:
        raise ValidationAppError("Unsupported image MIME type")

    data = await file.read()
    if not data:
        raise ValidationAppError("Uploaded file is empty")
    if len(data) > MAX_PHOTO_BYTES:
        raise AppError("FILE_TOO_LARGE", "Student photo exceeds 2 MB limit", status_code=413)
    detected_mime = validate_image_magic_bytes(data)

    asset = save_file_asset(
        db,
        institution_id=student.institution_id,
        bucket="avatars",
        original_filename=filename,
        mime_type=detected_mime,
        data=data,
        owner_profile_id=student.profile_id or actor.profile_id,
        visibility="PRIVATE",
        entity_type="STUDENT",
        entity_id=student.id,
        subfolder=f"students/{student.id}",
    )
    student.photo_file_id = asset.id
    db.flush()

    _, signed_url = create_signed_url_for_asset(db, asset.id, user=actor)
    db.commit()
    log_audit_event(
        action="STUDENT_PHOTO_UPLOADED",
        resource_type="file_asset",
        resource_id=asset.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=student.department_id,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok({"photo_file_id": str(asset.id), "signed_url": signed_url})


@router.get("/{student_id}/photo")
def get_student_photo(
    student_id: UUID,
    user: CurrentUser = Depends(require_permissions("students.read")),
    db: Session = Depends(get_db),
):
    _precheck_student_id_scope(user, student_id)
    student = db.get(Student, student_id)
    if not student:
        raise NotFoundError("Student not found")
    assert_can_read_student(db, user, student)
    if not student.photo_file_id:
        raise NotFoundError("Student photo not found", code="PHOTO_NOT_FOUND")
    asset = db.get(FileAsset, student.photo_file_id)
    if not asset:
        raise NotFoundError("Student photo asset not found", code="PHOTO_NOT_FOUND")
    content = read_asset_bytes(asset)
    return Response(
        content=content,
        media_type=asset.mime_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
