from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.core.database import get_db
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.models import (
    Course,
    CourseOffering,
    Exam,
    ExamComponent,
    ExamRegistration,
    FileAsset,
    Mark,
    MarksChangeHistory,
    MarksImportBatch,
    MarksStagingRecord,
    Result,
    Student,
)
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.rate_limit import rate_limit_heavy
from app.core.security import CurrentUser, require_permissions
from app.marks.schemas import (
    MarkOut,
    MarksCorrectRequest,
    MarksGridSaveRequest,
    MarksImportStageRequest,
    MarksStagingRecordOut,
    MarksWorkflowRequest,
)
from app.marks.service import (
    append_marks_history,
    assert_can_access_marks_module,
    assert_offering_scope,
    get_faculty_offering_ids,
    parse_absent_flag,
    parse_decimal_marks,
    parse_marks_file_to_records,
    resolve_student_lookup,
)
from app.storage.service import read_asset_bytes, save_file_asset

router = APIRouter(prefix="/marks", tags=["Marks Management"])

ALLOWED_IMPORT_EXTS = {".csv", ".xlsx", ".xls"}
MAX_IMPORT_BYTES = 10 * 1024 * 1024


def _audit(
    db: Session,
    actor: CurrentUser,
    request: Request,
    action: str,
    rtype: str,
    rid: UUID | str | None,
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


@router.get("/grid")
def get_marks_grid(
    exam_id: UUID = Query(...),
    course_offering_id: UUID | None = Query(None),
    exam_component_id: UUID | None = Query(None),
    section_id: UUID | None = Query(None),
    user: CurrentUser = Depends(require_permissions("marks.read")),
    db: Session = Depends(get_db),
):
    assert_can_access_marks_module(user)
    exam = db.get(Exam, exam_id)
    if not exam:
        raise NotFoundError("Examination not found")

    target_offering_id = course_offering_id or exam.course_offering_id
    if not target_offering_id:
        raise ValidationAppError("course_offering_id is required")

    offering = db.get(CourseOffering, target_offering_id)
    if not offering:
        raise NotFoundError("Course offering not found")

    comp_filter = None
    if exam_component_id:
        comp_filter = db.get(ExamComponent, exam_component_id)
        if (
            not comp_filter
            or comp_filter.exam_id != exam_id
            or comp_filter.course_offering_id != target_offering_id
        ):
            raise NotFoundError("Exam component not found for this offering")

    assert_offering_scope(db, user, offering, comp_filter)

    comp_stmt = (
        select(ExamComponent)
        .where(
            ExamComponent.exam_id == exam_id,
            ExamComponent.course_offering_id == target_offering_id,
        )
        .order_by(ExamComponent.display_order.asc())
    )
    if exam_component_id:
        comp_stmt = comp_stmt.where(ExamComponent.id == exam_component_id)
    components = list(db.scalars(comp_stmt).all())

    if user.is_faculty() and user.faculty_id and offering.faculty_id != user.faculty_id:
        components = [c for c in components if c.assigned_faculty_id == user.faculty_id]

    reg_stmt = (
        select(ExamRegistration, Student)
        .join(Student, Student.id == ExamRegistration.student_id)
        .where(
            ExamRegistration.exam_id == exam_id,
            ExamRegistration.course_offering_id == target_offering_id,
        )
        .order_by(Student.roll_number.asc())
    )
    if section_id:
        reg_stmt = reg_stmt.where(Student.section_id == section_id)
    reg_rows = db.execute(reg_stmt).all()

    reg_ids = [r.id for r, _ in reg_rows]
    comp_ids = [c.id for c in components]
    marks_map: dict[tuple[UUID, UUID], Mark] = {}
    if reg_ids and comp_ids:
        existing_marks = db.scalars(
            select(Mark).where(
                Mark.exam_registration_id.in_(reg_ids),
                Mark.exam_component_id.in_(comp_ids),
            )
        ).all()
        for m in existing_marks:
            marks_map[(m.exam_registration_id, m.exam_component_id)] = m

    course = db.get(Course, offering.course_id)
    rows = []
    for reg, student in reg_rows:
        comp_cells = {}
        for comp in components:
            m = marks_map.get((reg.id, comp.id))
            comp_cells[str(comp.id)] = {
                "mark_id": str(m.id) if m else None,
                "marks_obtained": str(m.marks_obtained) if m and m.marks_obtained is not None else None,
                "is_absent": m.is_absent if m else False,
                "remarks": m.remarks if m else None,
                "workflow_status": m.workflow_status if m else "DRAFT",
            }
        rows.append(
            {
                "exam_registration_id": str(reg.id),
                "student_id": str(student.id),
                "student_uid": student.student_uid,
                "roll_number": student.roll_number,
                "student_name": student.full_name,
                "hall_ticket_number": reg.hall_ticket_number,
                "is_eligible": reg.is_eligible,
                "registration_status": reg.registration_status,
                "components": comp_cells,
            }
        )

    return ok(
        {
            "exam_id": str(exam.id),
            "exam_code": exam.exam_code,
            "exam_name": exam.name,
            "course_offering_id": str(offering.id),
            "course_code": course.code if course else None,
            "course_title": course.title if course else None,
            "components": [
                {
                    "id": str(c.id),
                    "component_type": c.component_type,
                    "name": c.name,
                    "max_marks": str(c.max_marks),
                    "passing_marks": str(c.passing_marks),
                    "weight_percentage": str(c.weight_percentage),
                    "is_mandatory_to_pass": c.is_mandatory_to_pass,
                }
                for c in components
            ],
            "rows": rows,
        }
    )


@router.put("/grid")
def save_marks_grid(
    body: MarksGridSaveRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("marks.enter")),
    db: Session = Depends(get_db),
):
    assert_can_access_marks_module(user)
    exam = db.get(Exam, body.exam_id)
    if not exam:
        raise NotFoundError("Examination not found")
    offering = db.get(CourseOffering, body.course_offering_id)
    if not offering:
        raise NotFoundError("Course offering not found")

    assert_offering_scope(db, user, offering)

    reg_map = {
        r.id: r
        for r in db.scalars(
            select(ExamRegistration).where(
                ExamRegistration.exam_id == body.exam_id,
                ExamRegistration.course_offering_id == body.course_offering_id,
            )
        ).all()
    }
    comp_map = {
        c.id: c
        for c in db.scalars(
            select(ExamComponent).where(
                ExamComponent.exam_id == body.exam_id,
                ExamComponent.course_offering_id == body.course_offering_id,
            )
        ).all()
    }

    saved: list[Mark] = []
    for entry in body.entries:
        reg = reg_map.get(entry.exam_registration_id)
        if not reg:
            raise NotFoundError(
                f"Exam registration {entry.exam_registration_id} not found for this exam and offering"
            )
        comp = comp_map.get(entry.exam_component_id)
        if not comp:
            raise NotFoundError(
                f"Exam component {entry.exam_component_id} not found for this exam and offering"
            )

        assert_offering_scope(db, user, offering, comp)

        if entry.is_absent and entry.marks_obtained is not None:
            raise ValidationAppError("marks_obtained must be null when is_absent is true")
        if not entry.is_absent and entry.marks_obtained is not None:
            if entry.marks_obtained < Decimal("0") or entry.marks_obtained > comp.max_marks:
                raise ValidationAppError(
                    f"marks_obtained ({entry.marks_obtained}) must be between 0 and {comp.max_marks} for component {comp.name}"
                )

        existing = db.scalar(
            select(Mark).where(
                Mark.exam_registration_id == reg.id,
                Mark.exam_component_id == comp.id,
            )
        )
        if existing:
            if existing.workflow_status != "DRAFT":
                raise ValidationAppError(
                    f"Cannot edit mark in '{existing.workflow_status}' status; only DRAFT marks are editable",
                    code="MARK_NOT_DRAFT",
                )
            old_marks = existing.marks_obtained
            old_abs = existing.is_absent
            old_status = existing.workflow_status
            existing.marks_obtained = None if entry.is_absent else entry.marks_obtained
            existing.is_absent = entry.is_absent
            existing.remarks = entry.remarks
            existing.entered_by = user.profile_id
            db.flush()
            append_marks_history(
                db,
                mark=existing,
                action="UPDATE",
                old_marks=old_marks,
                new_marks=existing.marks_obtained,
                old_is_absent=old_abs,
                new_is_absent=existing.is_absent,
                old_status=old_status,
                new_status=existing.workflow_status,
                reason="Manual marks grid update",
                changed_by=user.profile_id,
            )
            saved.append(existing)
        else:
            mark = Mark(
                exam_registration_id=reg.id,
                exam_component_id=comp.id,
                marks_obtained=None if entry.is_absent else entry.marks_obtained,
                is_absent=entry.is_absent,
                remarks=entry.remarks,
                workflow_status="DRAFT",
                entered_by=user.profile_id,
            )
            db.add(mark)
            db.flush()
            append_marks_history(
                db,
                mark=mark,
                action="CREATE",
                old_marks=None,
                new_marks=mark.marks_obtained,
                old_is_absent=None,
                new_is_absent=mark.is_absent,
                old_status=None,
                new_status=mark.workflow_status,
                reason="Manual marks grid entry",
                changed_by=user.profile_id,
            )
            saved.append(mark)

    db.flush()
    _audit(
        db,
        user,
        request,
        "MARKS_GRID_SAVED",
        "course_offering",
        offering.id,
        offering.department_id,
        metadata={"exam_id": str(exam.id), "saved_count": len(saved)},
    )
    return ok(
        {
            "saved_count": len(saved),
            "marks": [MarkOut.model_validate(m).model_dump(mode="json") for m in saved],
        }
    )


# --- 2-Step Bulk CSV/Excel Import ---
@router.post("/import/upload", status_code=201, dependencies=[Depends(rate_limit_heavy())])
async def upload_marks_import(
    request: Request,
    file: UploadFile = File(...),
    exam_id: UUID = Form(...),
    course_offering_id: UUID = Form(...),
    exam_component_id: UUID | None = Form(None),
    user: CurrentUser = Depends(require_permissions("marks.import")),
    db: Session = Depends(get_db),
):
    assert_can_access_marks_module(user)
    exam = db.get(Exam, exam_id)
    if not exam:
        raise NotFoundError("Examination not found")
    offering = db.get(CourseOffering, course_offering_id)
    if not offering:
        raise NotFoundError("Course offering not found")

    comp = None
    if exam_component_id:
        comp = db.get(ExamComponent, exam_component_id)
        if not comp or comp.exam_id != exam_id or comp.course_offering_id != course_offering_id:
            raise NotFoundError("Exam component not found for this exam and offering")

    assert_offering_scope(db, user, offering, comp)

    filename = file.filename or "marks.csv"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMPORT_EXTS:
        raise ValidationAppError("Only .csv, .xlsx, and .xls files are allowed")
    raw_bytes = await file.read()
    if not raw_bytes:
        raise ValidationAppError("Uploaded file is empty")
    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise ValidationAppError("Uploaded file exceeds 10 MB size limit")

    headers, records = parse_marks_file_to_records(raw_bytes, filename)
    inst_id = exam.institution_id

    asset = save_file_asset(
        db,
        institution_id=inst_id,
        bucket="imports",
        original_filename=filename,
        mime_type=file.content_type or "application/octet-stream",
        data=raw_bytes,
        owner_profile_id=user.profile_id,
        visibility="PRIVATE",
        entity_type="MARKS_IMPORT",
        entity_id=exam.id,
        subfolder=f"marks/{exam.id}",
    )

    batch = MarksImportBatch(
        exam_id=exam_id,
        course_offering_id=course_offering_id,
        exam_component_id=exam_component_id,
        file_asset_id=asset.id,
        uploaded_by=user.profile_id,
        column_mapping={},
        status="UPLOADED",
        total_rows=len(records),
        valid_rows=0,
        error_rows=0,
        validation_summary={"headers": headers},
    )
    db.add(batch)
    db.flush()

    _audit(
        db,
        user,
        request,
        "MARKS_IMPORT_UPLOADED",
        "marks_import_batch",
        batch.id,
        offering.department_id,
        metadata={"filename": filename, "total_rows": len(records)},
    )
    return ok(
        {
            "batch_id": str(batch.id),
            "file_asset_id": str(asset.id),
            "exam_id": str(exam_id),
            "course_offering_id": str(course_offering_id),
            "exam_component_id": str(exam_component_id) if exam_component_id else None,
            "status": batch.status,
            "total_rows": len(records),
            "headers": headers,
            "sample_rows": records[:5],
        }
    )


def _get_batch_with_scope(
    db: Session,
    user: CurrentUser,
    batch_id: UUID,
    *,
    for_update: bool = False,
) -> tuple[MarksImportBatch, CourseOffering]:
    assert_can_access_marks_module(user)
    if for_update:
        batch = db.scalar(
            select(MarksImportBatch)
            .where(MarksImportBatch.id == batch_id)
            .with_for_update()
        )
    else:
        batch = db.get(MarksImportBatch, batch_id)
    if not batch:
        raise NotFoundError("Marks import batch not found")
    offering = db.get(CourseOffering, batch.course_offering_id)
    if not offering:
        raise NotFoundError("Course offering not found")
    comp = db.get(ExamComponent, batch.exam_component_id) if batch.exam_component_id else None
    assert_offering_scope(db, user, offering, comp)
    return batch, offering


@router.post("/import/{batch_id}/stage", dependencies=[Depends(rate_limit_heavy())])
def stage_marks_import(
    batch_id: UUID,
    body: MarksImportStageRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("marks.import")),
    db: Session = Depends(get_db),
):
    batch, offering = _get_batch_with_scope(db, user, batch_id, for_update=True)
    if batch.status == "COMMITTED":
        raise ConflictError("Import batch has already been committed")
    if not batch.file_asset_id:
        raise ValidationAppError("Batch has no associated uploaded file")
    asset = db.get(FileAsset, batch.file_asset_id)
    if not asset:
        raise NotFoundError("Uploaded import file asset not found")

    raw_bytes = read_asset_bytes(asset)
    headers, records = parse_marks_file_to_records(raw_bytes, asset.original_filename)

    mapping = body.column_mapping
    id_keys = [
        k
        for k in ("roll_number", "student_uid", "registration_number", "email", "student_identifier")
        if mapping.get(k)
    ]
    if not id_keys:
        raise ValidationAppError(
            "column_mapping must include a student identifier column (e.g., roll_number, student_uid, registration_number)"
        )
    id_key = id_keys[0]
    id_col = mapping[id_key]
    marks_col = mapping.get("marks_obtained") or mapping.get("marks")
    absent_col = mapping.get("is_absent") or mapping.get("absent")
    comp_col = mapping.get("component") or mapping.get("exam_component") or mapping.get("component_name")

    if not marks_col:
        raise ValidationAppError("column_mapping must include marks_obtained")

    for col in [c for c in (id_col, marks_col, absent_col, comp_col) if c]:
        if col not in headers:
            raise ValidationAppError(f"Mapped column '{col}' does not exist in uploaded file")

    # Clear prior staging rows if re-staging
    db.execute(delete(MarksStagingRecord).where(MarksStagingRecord.batch_id == batch.id))

    all_students = list(db.scalars(select(Student)).all())
    regs_by_student = {
        r.student_id: r
        for r in db.scalars(
            select(ExamRegistration).where(
                ExamRegistration.exam_id == batch.exam_id,
                ExamRegistration.course_offering_id == batch.course_offering_id,
            )
        ).all()
    }
    components = list(
        db.scalars(
            select(ExamComponent).where(
                ExamComponent.exam_id == batch.exam_id,
                ExamComponent.course_offering_id == batch.course_offering_id,
            )
        ).all()
    )
    comp_by_id = {c.id: c for c in components}

    existing_marks_map = {}
    if regs_by_student and comp_by_id:
        for m in db.scalars(
            select(Mark).where(
                Mark.exam_registration_id.in_([r.id for r in regs_by_student.values()]),
                Mark.exam_component_id.in_(list(comp_by_id.keys())),
            )
        ).all():
            existing_marks_map[(m.exam_registration_id, m.exam_component_id)] = m

    seen_pairs: dict[tuple[UUID, UUID], int] = {}
    valid_count = 0
    error_count = 0
    staged_rows: list[MarksStagingRecord] = []

    for idx, raw_row in enumerate(records, start=1):
        errors: list[str] = []
        ident_val = raw_row.get(id_col)
        student = resolve_student_lookup(all_students, ident_val, id_key)
        reg = regs_by_student.get(student.id) if student else None
        if not student:
            errors.append(f"Unknown student for {id_key}='{ident_val or ''}'")
        elif not reg:
            errors.append(f"Student '{student.roll_number}' is not registered in this exam offering")

        comp: ExamComponent | None = None
        if batch.exam_component_id:
            comp = comp_by_id.get(batch.exam_component_id)
        elif comp_col:
            cval = (raw_row.get(comp_col) or "").strip().lower()
            for candidate in components:
                if (
                    candidate.name.lower() == cval
                    or candidate.component_type.lower() == cval
                ):
                    comp = candidate
                    break
        elif len(components) == 1:
            comp = components[0]

        if not comp:
            errors.append("Unable to resolve target exam component")
        elif user.is_faculty() and user.faculty_id:
            if offering.faculty_id != user.faculty_id and comp.assigned_faculty_id != user.faculty_id:
                errors.append("Faculty is not assigned to this exam component")

        if reg and comp:
            pair = (reg.id, comp.id)
            if pair in seen_pairs:
                errors.append(
                    f"Duplicate row for student '{student.roll_number}' and component '{comp.name}' (first seen at row {seen_pairs[pair]})"
                )
            else:
                seen_pairs[pair] = idx

            existing_mark = existing_marks_map.get(pair)
            if existing_mark and existing_mark.workflow_status != "DRAFT":
                errors.append(
                    f"Target mark is already '{existing_mark.workflow_status}' and cannot be overwritten via import"
                )

        is_absent_val, abs_valid = parse_absent_flag(raw_row.get(absent_col) if absent_col else None)
        if not abs_valid:
            errors.append(f"Invalid is_absent flag: '{raw_row.get(absent_col)}'")

        parsed_marks: Decimal | None = None
        marks_raw = raw_row.get(marks_col)
        if is_absent_val:
            if marks_raw is not None and str(marks_raw).strip() != "":
                errors.append("Marks must be blank when student is marked absent")
        else:
            parsed_marks, parse_err = parse_decimal_marks(marks_raw)
            if parse_err:
                errors.append(parse_err)
            elif parsed_marks is not None:
                if parsed_marks < Decimal("0"):
                    errors.append("Marks cannot be negative")
                elif comp and parsed_marks > comp.max_marks:
                    errors.append(
                        f"Marks {parsed_marks} exceed component max_marks ({comp.max_marks})"
                    )

        status_str = "ERROR" if errors else "VALID"
        if errors:
            error_count += 1
        else:
            valid_count += 1

        rec = MarksStagingRecord(
            batch_id=batch.id,
            row_number=idx,
            raw_payload=raw_row,
            resolved_student_id=student.id if student else None,
            resolved_registration_id=reg.id if reg else None,
            resolved_component_id=comp.id if comp else None,
            parsed_marks=parsed_marks,
            is_absent=is_absent_val,
            validation_status=status_str,
            validation_errors=errors,
        )
        db.add(rec)
        staged_rows.append(rec)

    batch.column_mapping = mapping
    batch.status = "VALIDATED"
    batch.total_rows = len(records)
    batch.valid_rows = valid_count
    batch.error_rows = error_count
    batch.validation_summary = {
        "headers": headers,
        "total_rows": len(records),
        "valid_rows": valid_count,
        "error_rows": error_count,
    }
    db.flush()

    _audit(
        db,
        user,
        request,
        "MARKS_IMPORT_STAGED",
        "marks_import_batch",
        batch.id,
        offering.department_id,
        metadata={"total_rows": len(records), "valid_rows": valid_count, "error_rows": error_count},
    )
    return ok(
        {
            "batch_id": str(batch.id),
            "status": batch.status,
            "total_rows": batch.total_rows,
            "valid_rows": batch.valid_rows,
            "error_rows": batch.error_rows,
            "rows": [
                MarksStagingRecordOut.model_validate(r).model_dump(mode="json")
                for r in staged_rows
            ],
        }
    )


@router.get("/import/{batch_id}/preview")
def preview_marks_import(
    batch_id: UUID,
    user: CurrentUser = Depends(require_permissions("marks.read")),
    db: Session = Depends(get_db),
):
    batch, _ = _get_batch_with_scope(db, user, batch_id)
    rows = db.scalars(
        select(MarksStagingRecord)
        .where(MarksStagingRecord.batch_id == batch.id)
        .order_by(MarksStagingRecord.row_number.asc())
    ).all()
    return ok(
        {
            "batch_id": str(batch.id),
            "exam_id": str(batch.exam_id),
            "course_offering_id": str(batch.course_offering_id),
            "exam_component_id": str(batch.exam_component_id) if batch.exam_component_id else None,
            "status": batch.status,
            "column_mapping": batch.column_mapping,
            "total_rows": batch.total_rows,
            "valid_rows": batch.valid_rows,
            "error_rows": batch.error_rows,
            "rows": [
                MarksStagingRecordOut.model_validate(r).model_dump(mode="json")
                for r in rows
            ],
        }
    )


@router.post("/import/{batch_id}/commit", dependencies=[Depends(rate_limit_heavy())])
def commit_marks_import(
    batch_id: UUID,
    request: Request,
    user: CurrentUser = Depends(require_permissions("marks.import")),
    db: Session = Depends(get_db),
):
    batch, offering = _get_batch_with_scope(db, user, batch_id, for_update=True)
    if batch.status == "COMMITTED":
        raise ConflictError("Import batch has already been committed")
    if batch.status not in {"STAGED", "VALIDATED"}:
        raise ValidationAppError("Batch must be staged and validated before committing")

    staged = db.scalars(
        select(MarksStagingRecord)
        .where(MarksStagingRecord.batch_id == batch.id)
        .order_by(MarksStagingRecord.row_number.asc())
    ).all()
    if not staged:
        raise ValidationAppError("No staged records found for this batch")

    error_rows = [r for r in staged if r.validation_status == "ERROR"]
    if batch.error_rows > 0 or error_rows:
        raise ValidationAppError(
            f"Import commit rejected: {len(error_rows)} row(s) contain validation errors. Fix all errors before committing.",
            code="IMPORT_VALIDATION_FAILED",
            details=[
                {"row_number": r.row_number, "errors": r.validation_errors}
                for r in error_rows[:50]
            ],
        )

    committed_marks: list[Mark] = []
    for rec in staged:
        if not rec.resolved_registration_id or not rec.resolved_component_id:
            raise ValidationAppError(f"Staging row {rec.row_number} is missing resolved targets")
        existing = db.scalar(
            select(Mark).where(
                Mark.exam_registration_id == rec.resolved_registration_id,
                Mark.exam_component_id == rec.resolved_component_id,
            )
        )
        if existing:
            if existing.workflow_status != "DRAFT":
                raise ValidationAppError(
                    f"Row {rec.row_number}: target mark is already {existing.workflow_status}",
                    code="IMPORT_VALIDATION_FAILED",
                )
            old_m = existing.marks_obtained
            old_a = existing.is_absent
            old_s = existing.workflow_status
            existing.marks_obtained = None if rec.is_absent else rec.parsed_marks
            existing.is_absent = rec.is_absent
            existing.entered_by = user.profile_id
            db.flush()
            append_marks_history(
                db,
                mark=existing,
                action="UPDATE",
                old_marks=old_m,
                new_marks=existing.marks_obtained,
                old_is_absent=old_a,
                new_is_absent=existing.is_absent,
                old_status=old_s,
                new_status="DRAFT",
                reason=f"Bulk import batch {batch.id}",
                changed_by=user.profile_id,
            )
            committed_marks.append(existing)
        else:
            mark = Mark(
                exam_registration_id=rec.resolved_registration_id,
                exam_component_id=rec.resolved_component_id,
                marks_obtained=None if rec.is_absent else rec.parsed_marks,
                is_absent=rec.is_absent,
                workflow_status="DRAFT",
                entered_by=user.profile_id,
            )
            db.add(mark)
            db.flush()
            append_marks_history(
                db,
                mark=mark,
                action="CREATE",
                old_marks=None,
                new_marks=mark.marks_obtained,
                old_is_absent=None,
                new_is_absent=mark.is_absent,
                old_status=None,
                new_status="DRAFT",
                reason=f"Bulk import batch {batch.id}",
                changed_by=user.profile_id,
            )
            committed_marks.append(mark)

    batch.status = "COMMITTED"
    batch.committed_at = datetime.now(timezone.utc)
    db.flush()

    _audit(
        db,
        user,
        request,
        "MARKS_IMPORT_COMMITTED",
        "marks_import_batch",
        batch.id,
        offering.department_id,
        metadata={"committed_count": len(committed_marks)},
    )
    return ok(
        {
            "batch_id": str(batch.id),
            "status": batch.status,
            "committed_count": len(committed_marks),
            "committed_at": batch.committed_at.isoformat(),
        }
    )


def _select_target_marks(
    db: Session,
    user: CurrentUser,
    body: MarksWorkflowRequest,
    expected_status: str,
) -> list[tuple[Mark, ExamRegistration, CourseOffering, ExamComponent]]:
    stmt = (
        select(Mark, ExamRegistration, CourseOffering, ExamComponent)
        .join(ExamRegistration, ExamRegistration.id == Mark.exam_registration_id)
        .join(CourseOffering, CourseOffering.id == ExamRegistration.course_offering_id)
        .join(ExamComponent, ExamComponent.id == Mark.exam_component_id)
    )
    conditions = []
    if body.mark_ids:
        conditions.append(Mark.id.in_(body.mark_ids))
    if body.exam_id:
        conditions.append(ExamRegistration.exam_id == body.exam_id)
    if body.course_offering_id:
        conditions.append(ExamRegistration.course_offering_id == body.course_offering_id)
    if body.exam_component_id:
        conditions.append(Mark.exam_component_id == body.exam_component_id)
    if not conditions:
        raise ValidationAppError(
            "Provide mark_ids or exam_id / course_offering_id filter"
        )

    rows = db.execute(stmt.where(and_(*conditions))).all()
    if not rows:
        raise NotFoundError("No marks records found matching the criteria")

    for _mark, _reg, offering, comp in rows:
        assert_offering_scope(db, user, offering, comp)

    matching = [r for r in rows if r[0].workflow_status == expected_status]
    if not matching:
        raise ValidationAppError(
            f"No marks in '{expected_status}' status found for transition",
            code="INVALID_WORKFLOW_STATE",
        )
    return matching


@router.post("/submit")
def submit_marks(
    body: MarksWorkflowRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("marks.submit")),
    db: Session = Depends(get_db),
):
    assert_can_access_marks_module(user)
    rows = _select_target_marks(db, user, body, expected_status="DRAFT")
    now = datetime.now(timezone.utc)
    updated_ids: list[str] = []
    dept_id = None
    for mark, _reg, offering, _comp in rows:
        dept_id = offering.department_id
        old_s = mark.workflow_status
        mark.workflow_status = "SUBMITTED"
        mark.submitted_by = user.profile_id
        mark.submitted_at = now
        db.flush()
        append_marks_history(
            db,
            mark=mark,
            action="SUBMIT",
            old_marks=mark.marks_obtained,
            new_marks=mark.marks_obtained,
            old_is_absent=mark.is_absent,
            new_is_absent=mark.is_absent,
            old_status=old_s,
            new_status="SUBMITTED",
            reason=body.reason or "Marks submitted by faculty",
            changed_by=user.profile_id,
        )
        updated_ids.append(str(mark.id))

    _audit(
        db,
        user,
        request,
        "MARKS_SUBMITTED",
        "marks",
        body.exam_id or body.course_offering_id,
        dept_id,
        metadata={"count": len(updated_ids)},
    )
    return ok({"transitioned_count": len(updated_ids), "workflow_status": "SUBMITTED", "mark_ids": updated_ids})


@router.post("/verify")
def verify_marks(
    body: MarksWorkflowRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("marks.verify")),
    db: Session = Depends(get_db),
):
    assert_can_access_marks_module(user)
    rows = _select_target_marks(db, user, body, expected_status="SUBMITTED")
    now = datetime.now(timezone.utc)
    updated_ids: list[str] = []
    dept_id = None
    for mark, _reg, offering, _comp in rows:
        dept_id = offering.department_id
        old_s = mark.workflow_status
        mark.workflow_status = "VERIFIED"
        mark.verified_by = user.profile_id
        mark.verified_at = now
        db.flush()
        append_marks_history(
            db,
            mark=mark,
            action="VERIFY",
            old_marks=mark.marks_obtained,
            new_marks=mark.marks_obtained,
            old_is_absent=mark.is_absent,
            new_is_absent=mark.is_absent,
            old_status=old_s,
            new_status="VERIFIED",
            reason=body.reason or "Marks verified",
            changed_by=user.profile_id,
        )
        updated_ids.append(str(mark.id))

    _audit(
        db,
        user,
        request,
        "MARKS_VERIFIED",
        "marks",
        body.exam_id or body.course_offering_id,
        dept_id,
        metadata={"count": len(updated_ids)},
    )
    return ok({"transitioned_count": len(updated_ids), "workflow_status": "VERIFIED", "mark_ids": updated_ids})


@router.post("/lock")
def lock_marks(
    body: MarksWorkflowRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("marks.lock")),
    db: Session = Depends(get_db),
):
    assert_can_access_marks_module(user)
    rows = _select_target_marks(db, user, body, expected_status="VERIFIED")
    now = datetime.now(timezone.utc)
    updated_ids: list[str] = []
    dept_id = None
    for mark, _reg, offering, _comp in rows:
        dept_id = offering.department_id
        old_s = mark.workflow_status
        mark.workflow_status = "LOCKED"
        mark.locked_by = user.profile_id
        mark.locked_at = now
        db.flush()
        append_marks_history(
            db,
            mark=mark,
            action="LOCK",
            old_marks=mark.marks_obtained,
            new_marks=mark.marks_obtained,
            old_is_absent=mark.is_absent,
            new_is_absent=mark.is_absent,
            old_status=old_s,
            new_status="LOCKED",
            reason=body.reason or "Marks locked by Examination Controller",
            changed_by=user.profile_id,
        )
        updated_ids.append(str(mark.id))

    _audit(
        db,
        user,
        request,
        "MARKS_LOCKED",
        "marks",
        body.exam_id or body.course_offering_id,
        dept_id,
        metadata={"count": len(updated_ids)},
    )
    return ok({"transitioned_count": len(updated_ids), "workflow_status": "LOCKED", "mark_ids": updated_ids})


@router.post("/correct")
def correct_marks(
    body: MarksCorrectRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("marks.correct")),
    db: Session = Depends(get_db),
):
    assert_can_access_marks_module(user)
    if body.mark_id:
        mark = db.get(Mark, body.mark_id)
    else:
        mark = db.scalar(
            select(Mark).where(
                Mark.exam_registration_id == body.exam_registration_id,
                Mark.exam_component_id == body.exam_component_id,
            )
        )
    if not mark:
        raise NotFoundError("Mark record not found")

    reg = db.get(ExamRegistration, mark.exam_registration_id)
    comp = db.get(ExamComponent, mark.exam_component_id)
    offering = db.get(CourseOffering, reg.course_offering_id) if reg else None
    if not reg or not comp or not offering:
        raise NotFoundError("Related registration/component not found")

    published_result = db.scalar(
        select(Result).where(
            Result.student_id == reg.student_id,
            Result.exam_id == reg.exam_id,
            or_(Result.is_published.is_(True), Result.lifecycle_status == "PUBLISHED"),
        )
    )
    if published_result:
        raise ConflictError(
            f"Result '{published_result.id}' is already published; use POST /api/v1/results/{published_result.id}/revise instead",
            code="RESULT_ALREADY_PUBLISHED",
        )

    if not body.is_absent and body.marks_obtained is not None:
        if body.marks_obtained < Decimal("0") or body.marks_obtained > comp.max_marks:
            raise ValidationAppError(
                f"marks_obtained must be between 0 and {comp.max_marks}"
            )

    old_marks = mark.marks_obtained
    old_abs = mark.is_absent
    old_status = mark.workflow_status

    mark.marks_obtained = None if body.is_absent else body.marks_obtained
    mark.is_absent = body.is_absent
    if body.remarks is not None:
        mark.remarks = body.remarks
    db.flush()

    append_marks_history(
        db,
        mark=mark,
        action="CORRECT",
        old_marks=old_marks,
        new_marks=mark.marks_obtained,
        old_is_absent=old_abs,
        new_is_absent=mark.is_absent,
        old_status=old_status,
        new_status=mark.workflow_status,
        reason=body.reason,
        changed_by=user.profile_id,
    )
    _audit(
        db,
        user,
        request,
        "MARKS_CORRECTED",
        "mark",
        mark.id,
        offering.department_id,
        metadata={
            "old_marks": str(old_marks) if old_marks is not None else None,
            "new_marks": str(mark.marks_obtained) if mark.marks_obtained is not None else None,
            "reason": body.reason,
        },
    )
    return ok(MarkOut.model_validate(mark).model_dump(mode="json"))


@router.get("/history")
def list_marks_history(
    exam_id: UUID | None = Query(None),
    course_offering_id: UUID | None = Query(None),
    exam_component_id: UUID | None = Query(None),
    student_id: UUID | None = Query(None),
    mark_id: UUID | None = Query(None),
    action: str | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("marks.read")),
    db: Session = Depends(get_db),
):
    assert_can_access_marks_module(user)

    stmt = (
        select(MarksChangeHistory, ExamRegistration, Student, ExamComponent, CourseOffering, Course)
        .join(ExamRegistration, ExamRegistration.id == MarksChangeHistory.exam_registration_id)
        .join(Student, Student.id == ExamRegistration.student_id)
        .join(ExamComponent, ExamComponent.id == MarksChangeHistory.exam_component_id)
        .join(CourseOffering, CourseOffering.id == ExamRegistration.course_offering_id)
        .join(Course, Course.id == CourseOffering.course_id)
    )
    conditions = []
    if exam_id:
        conditions.append(ExamRegistration.exam_id == exam_id)
    if course_offering_id:
        conditions.append(ExamRegistration.course_offering_id == course_offering_id)
    if exam_component_id:
        conditions.append(MarksChangeHistory.exam_component_id == exam_component_id)
    if student_id:
        conditions.append(ExamRegistration.student_id == student_id)
    if mark_id:
        conditions.append(MarksChangeHistory.mark_id == mark_id)
    if action:
        conditions.append(MarksChangeHistory.action == action.strip().upper())

    if user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if user.hod_department_ids:
            conditions.append(CourseOffering.department_id.in_(user.hod_department_ids))
        else:
            conditions.append(MarksChangeHistory.id.is_(None))
    elif user.is_faculty() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if user.faculty_id:
            allowed_offs = get_faculty_offering_ids(db, user.faculty_id)
            if allowed_offs:
                conditions.append(ExamRegistration.course_offering_id.in_(allowed_offs))
            else:
                conditions.append(MarksChangeHistory.id.is_(None))
        else:
            conditions.append(MarksChangeHistory.id.is_(None))

    where_clause = and_(*conditions) if conditions else True
    count_stmt = (
        select(func.count())
        .select_from(MarksChangeHistory)
        .join(ExamRegistration, ExamRegistration.id == MarksChangeHistory.exam_registration_id)
        .join(CourseOffering, CourseOffering.id == ExamRegistration.course_offering_id)
        .where(where_clause)
    )
    total = db.scalar(count_stmt) or 0

    rows = db.execute(
        stmt.where(where_clause)
        .order_by(MarksChangeHistory.changed_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()

    data = []
    for hist, reg, student, comp, offering, course in rows:
        data.append(
            {
                "id": str(hist.id),
                "mark_id": str(hist.mark_id),
                "exam_registration_id": str(hist.exam_registration_id),
                "exam_component_id": str(hist.exam_component_id),
                "student_id": str(student.id),
                "roll_number": student.roll_number,
                "student_name": student.full_name,
                "course_code": course.code,
                "course_title": course.title,
                "component_name": comp.name,
                "action": hist.action,
                "old_marks": str(hist.old_marks) if hist.old_marks is not None else None,
                "new_marks": str(hist.new_marks) if hist.new_marks is not None else None,
                "old_is_absent": hist.old_is_absent,
                "new_is_absent": hist.new_is_absent,
                "old_status": hist.old_status,
                "new_status": hist.new_status,
                "reason": hist.reason,
                "changed_by": str(hist.changed_by) if hist.changed_by else None,
                "changed_at": hist.changed_at.isoformat(),
            }
        )

    return ok(data, build_meta(pagination.page, pagination.page_size, total))
