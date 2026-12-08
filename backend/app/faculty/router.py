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
from app.core.exceptions import AppError, NotFoundError, ValidationAppError
from app.core.models import CourseOffering, Department, Faculty
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, require_permissions
from app.faculty.schemas import FacultyAssignmentCreate, FacultyCreate, FacultyUpdate
from app.faculty.service import (
    assert_can_manage_faculty,
    assert_can_read_faculty,
    import_faculty_from_bytes,
    serialize_faculty,
    serialize_faculty_assignment,
)

router = APIRouter(prefix="/faculty", tags=["Faculty"])

MAX_IMPORT_BYTES = 10 * 1024 * 1024


def _apply_faculty_scope(user: CurrentUser, conditions: list) -> None:
    if user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor():
        return
    if user.is_hod():
        if user.hod_department_ids:
            conditions.append(Faculty.department_id.in_(user.hod_department_ids))
        else:
            conditions.append(Faculty.id.is_(None))
        return
    if user.is_faculty():
        conditions.append(Faculty.profile_id == user.profile_id)
        return
    conditions.append(Faculty.id.is_(None))


def _build_faculty_conditions(
    user: CurrentUser,
    search: str | None,
    department_id: UUID | None,
    account_status: str | None,
    is_archived: bool | None,
):
    conditions = []
    _apply_faculty_scope(user, conditions)
    if search:
        term = f"%{search.strip()}%"
        conditions.append(
            (Faculty.full_name.ilike(term))
            | (Faculty.faculty_code.ilike(term))
            | (Faculty.email.ilike(term))
            | (Faculty.designation.ilike(term))
        )
    if department_id:
        conditions.append(Faculty.department_id == department_id)
    if account_status:
        conditions.append(Faculty.account_status == account_status.strip().upper())
    if is_archived is not None:
        conditions.append(Faculty.is_archived.is_(is_archived))
    return and_(*conditions) if conditions else True


@router.get("")
def list_faculty(
    search: str | None = Query(None),
    department_id: UUID | None = Query(None),
    account_status: str | None = Query(None),
    is_archived: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("faculty.read")),
    db: Session = Depends(get_db),
):
    where_clause = _build_faculty_conditions(user, search, department_id, account_status, is_archived)
    total = db.scalar(select(func.count()).select_from(Faculty).where(where_clause)) or 0
    sort_map = {
        "full_name": Faculty.full_name,
        "faculty_code": Faculty.faculty_code,
        "created_at": Faculty.created_at,
    }
    sort_col = sort_map.get(pagination.sort_by or "faculty_code", Faculty.faculty_code)
    order_expr = sort_col.asc() if pagination.sort_order == "asc" else sort_col.desc()
    if pagination.sort_by is None:
        order_expr = Faculty.faculty_code.asc()

    rows = db.scalars(
        select(Faculty)
        .where(where_clause)
        .order_by(order_expr)
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [serialize_faculty(db, f) for f in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("", status_code=201)
def create_faculty(
    body: FacultyCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("faculty.create")),
    db: Session = Depends(get_db),
):
    assert_can_manage_faculty(actor, body.department_id)
    dept = db.get(Department, body.department_id)
    if not dept:
        raise NotFoundError("Department not found")
    inst_id = body.institution_id or actor.institution_id or dept.institution_id

    fac = Faculty(
        institution_id=inst_id,
        profile_id=body.profile_id,
        faculty_code=body.faculty_code.strip(),
        full_name=body.full_name.strip(),
        email=body.email.lower(),
        phone=body.phone.strip() if body.phone else None,
        department_id=body.department_id,
        designation=body.designation.strip(),
        qualification=body.qualification.strip() if body.qualification else None,
        account_status=body.account_status,
    )
    db.add(fac)
    db.flush()
    db.commit()

    log_audit_event(
        action="FACULTY_CREATED",
        resource_type="faculty",
        resource_id=fac.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=fac.department_id,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(serialize_faculty(db, fac))


@router.post("/import", status_code=201)
async def import_faculty(
    request: Request,
    file: UploadFile = File(...),
    actor: CurrentUser = Depends(require_permissions("faculty.import")),
    db: Session = Depends(get_db),
):
    data = await file.read()
    if not data:
        raise ValidationAppError("Uploaded file is empty")
    if len(data) > MAX_IMPORT_BYTES:
        raise AppError("FILE_TOO_LARGE", "Import file exceeds 10 MB limit", status_code=413)

    result = import_faculty_from_bytes(
        db,
        raw_bytes=data,
        filename=file.filename or "faculty.csv",
        actor=actor,
    )
    db.commit()
    log_audit_event(
        action="FACULTY_IMPORTED",
        resource_type="faculty",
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
def export_faculty(
    format_type: str = Query("csv", alias="format", pattern="^(csv|xlsx)$"),
    search: str | None = Query(None),
    department_id: UUID | None = Query(None),
    account_status: str | None = Query(None),
    is_archived: bool | None = Query(None),
    user: CurrentUser = Depends(require_permissions("faculty.export")),
    db: Session = Depends(get_db),
):
    where_clause = _build_faculty_conditions(user, search, department_id, account_status, is_archived)
    rows = db.scalars(select(Faculty).where(where_clause).order_by(Faculty.faculty_code.asc())).all()
    serialized = [serialize_faculty(db, f) for f in rows]
    export_rows = [
        {
            "faculty_code": r["faculty_code"],
            "full_name": r["full_name"],
            "email": r["email"],
            "phone": r["phone"] or "",
            "department": r["department_code"] or "",
            "designation": r["designation"],
            "qualification": r["qualification"] or "",
            "account_status": r["account_status"],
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
            headers={"Content-Disposition": 'attachment; filename="faculty_export.xlsx"'},
        )
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="faculty_export.csv"'},
    )


@router.get("/{faculty_id}")
def get_faculty(
    faculty_id: UUID,
    user: CurrentUser = Depends(require_permissions("faculty.read")),
    db: Session = Depends(get_db),
):
    fac = db.get(Faculty, faculty_id)
    if not fac:
        raise NotFoundError("Faculty record not found")
    assert_can_read_faculty(user, fac)
    return ok(serialize_faculty(db, fac))


@router.patch("/{faculty_id}")
def update_faculty(
    faculty_id: UUID,
    body: FacultyUpdate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("faculty.update")),
    db: Session = Depends(get_db),
):
    fac = db.get(Faculty, faculty_id)
    if not fac:
        raise NotFoundError("Faculty record not found")
    assert_can_manage_faculty(actor, fac.department_id)
    if body.department_id is not None and body.department_id != fac.department_id:
        assert_can_manage_faculty(actor, body.department_id)

    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "email" and isinstance(v, str):
            v = v.lower()
        setattr(fac, k, v)
    db.flush()
    db.commit()

    log_audit_event(
        action="FACULTY_UPDATED",
        resource_type="faculty",
        resource_id=fac.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=fac.department_id,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(serialize_faculty(db, fac))


@router.post("/{faculty_id}/archive")
def archive_faculty(
    faculty_id: UUID,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("faculty.archive")),
    db: Session = Depends(get_db),
):
    fac = db.get(Faculty, faculty_id)
    if not fac:
        raise NotFoundError("Faculty record not found")
    assert_can_manage_faculty(actor, fac.department_id)
    fac.is_archived = True
    fac.account_status = "ARCHIVED"
    db.flush()
    db.commit()

    log_audit_event(
        action="FACULTY_ARCHIVED",
        resource_type="faculty",
        resource_id=fac.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=fac.department_id,
        status="SUCCESS",
        request=request,
        db=db,
    )
    return ok(serialize_faculty(db, fac))


@router.get("/{faculty_id}/assignments")
def list_faculty_assignments(
    faculty_id: UUID,
    user: CurrentUser = Depends(require_permissions("faculty.read")),
    db: Session = Depends(get_db),
):
    fac = db.get(Faculty, faculty_id)
    if not fac:
        raise NotFoundError("Faculty record not found")
    assert_can_read_faculty(user, fac)
    offerings = db.scalars(
        select(CourseOffering)
        .where(CourseOffering.faculty_id == fac.id)
        .order_by(CourseOffering.created_at.desc())
    ).all()
    return ok([serialize_faculty_assignment(db, o) for o in offerings])


@router.post("/{faculty_id}/assignments", status_code=201)
def assign_faculty_course_offering(
    faculty_id: UUID,
    body: FacultyAssignmentCreate,
    request: Request,
    actor: CurrentUser = Depends(require_permissions("faculty.update")),
    db: Session = Depends(get_db),
):
    fac = db.get(Faculty, faculty_id)
    if not fac:
        raise NotFoundError("Faculty record not found")
    assert_can_manage_faculty(actor, fac.department_id)

    off = db.get(CourseOffering, body.course_offering_id)
    if not off:
        raise NotFoundError("Course offering not found")
    assert_can_manage_faculty(actor, off.department_id)

    off.faculty_id = fac.id
    db.flush()
    db.commit()

    log_audit_event(
        action="FACULTY_ASSIGNED_OFFERING",
        resource_type="course_offering",
        resource_id=off.id,
        actor_profile_id=actor.profile_id,
        actor_email=actor.email,
        actor_role=", ".join(actor.roles),
        department_id=off.department_id,
        status="SUCCESS",
        metadata={"faculty_id": str(fac.id)},
        request=request,
        db=db,
    )
    return ok(serialize_faculty_assignment(db, off))
