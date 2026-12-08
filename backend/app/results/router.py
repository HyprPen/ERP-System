from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.core.database import get_db, session_as_service_role
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.models import (
    CourseOffering,
    Exam,
    ExamRegistration,
    Mark,
    Result,
    ResultPublication,
    ResultRevision,
    ResultSubject,
    Student,
)
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.rate_limit import rate_limit_heavy
from app.core.security import CurrentUser, get_current_user, require_permissions
from app.exams.service import resolve_institution_id
from app.marks.service import append_marks_history, get_faculty_offering_ids
from app.results.schemas import (
    ResultComputeRequest,
    ResultLifecycleRequest,
    ResultPublicationCreate,
    ResultPublicationUpdate,
    ResultReviseRequest,
)
from app.results.service import (
    calculate_results,
    preview_results,
    process_due_scheduled_publications,
    publish_publication,
    revise_published_result,
    serialize_result,
)

router = APIRouter(prefix="/results", tags=["Results & Lifecycle"])


def _serialize_publication(pub: ResultPublication) -> dict:
    return {
        "id": str(pub.id),
        "institution_id": str(pub.institution_id),
        "exam_id": str(pub.exam_id),
        "academic_year_id": str(pub.academic_year_id),
        "semester_id": str(pub.semester_id),
        "department_id": str(pub.department_id) if pub.department_id else None,
        "program_id": str(pub.program_id) if pub.program_id else None,
        "title": pub.title,
        "lifecycle_status": pub.lifecycle_status,
        "scheduled_publish_at": (
            pub.scheduled_publish_at.isoformat() if pub.scheduled_publish_at else None
        ),
        "published_at": pub.published_at.isoformat() if pub.published_at else None,
        "approved_by": str(pub.approved_by) if pub.approved_by else None,
        "published_by": str(pub.published_by) if pub.published_by else None,
        "notes": pub.notes,
        "created_at": pub.created_at.isoformat(),
        "updated_at": pub.updated_at.isoformat(),
    }


def _assert_dept_scope_for_hod(user: CurrentUser, department_id: UUID | None) -> None:
    if user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller()
    ):
        if not department_id or department_id not in user.hod_department_ids:
            raise ForbiddenError(
                "HOD operations require a department_id within your assigned departments",
                code="DEPARTMENT_SCOPE_DENIED",
            )


@router.post("/preview")
def preview_exam_results(
    body: ResultComputeRequest,
    user: CurrentUser = Depends(require_permissions("results.preview")),
    db: Session = Depends(get_db),
):
    exam = db.get(Exam, body.exam_id)
    if not exam:
        raise NotFoundError("Examination not found")
    dept_id = body.department_id or exam.department_id
    _assert_dept_scope_for_hod(user, dept_id)
    data = preview_results(
        db,
        exam=exam,
        department_id=body.department_id,
        program_id=body.program_id,
        student_ids=body.student_ids,
        grade_scheme_id=body.grade_scheme_id,
    )
    return ok(data)


@router.post("/calculate", dependencies=[Depends(rate_limit_heavy())])
def calculate_exam_results(
    body: ResultComputeRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("results.calculate")),
    db: Session = Depends(get_db),
):
    exam = db.get(Exam, body.exam_id)
    if not exam:
        raise NotFoundError("Examination not found")

    pub, results = calculate_results(
        db,
        exam=exam,
        actor=user,
        department_id=body.department_id,
        program_id=body.program_id,
        student_ids=body.student_ids,
        grade_scheme_id=body.grade_scheme_id,
        publication_id=body.publication_id,
        publication_title=body.publication_title,
    )
    log_audit_event(
        action="RESULTS_CALCULATED",
        resource_type="result_publication",
        resource_id=pub.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=pub.department_id,
        status="SUCCESS",
        metadata={"exam_id": str(exam.id), "student_count": len(results)},
        request=request,
    )
    return ok(
        {
            "publication": _serialize_publication(pub),
            "calculated_count": len(results),
            "results": [serialize_result(db, r, include_subjects=False) for r in results],
        }
    )


@router.get("/publications")
def list_publications(
    exam_id: UUID | None = Query(None),
    lifecycle_status: str | None = Query(None),
    department_id: UUID | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("results.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if exam_id:
        conditions.append(ResultPublication.exam_id == exam_id)
    if lifecycle_status:
        conditions.append(
            ResultPublication.lifecycle_status == lifecycle_status.strip().upper()
        )
    if department_id:
        conditions.append(ResultPublication.department_id == department_id)
    if user.is_student() or user.is_guardian():
        conditions.append(ResultPublication.lifecycle_status.in_(["PUBLISHED", "ARCHIVED"]))

    where_clause = and_(*conditions) if conditions else True
    total = (
        db.scalar(
            select(func.count()).select_from(ResultPublication).where(where_clause)
        )
        or 0
    )
    rows = db.scalars(
        select(ResultPublication)
        .where(where_clause)
        .order_by(ResultPublication.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [_serialize_publication(p) for p in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("/publications", status_code=201)
def create_publication(
    body: ResultPublicationCreate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("results.calculate")),
    db: Session = Depends(get_db),
):
    exam = db.get(Exam, body.exam_id)
    if not exam:
        raise NotFoundError("Examination not found")
    inst_id = resolve_institution_id(db, body.institution_id or exam.institution_id, user)
    pub = ResultPublication(
        institution_id=inst_id,
        exam_id=exam.id,
        academic_year_id=exam.academic_year_id,
        semester_id=exam.semester_id,
        department_id=body.department_id,
        program_id=body.program_id,
        title=body.title.strip(),
        lifecycle_status="DRAFT",
        scheduled_publish_at=body.scheduled_publish_at,
        notes=body.notes,
    )
    db.add(pub)
    db.flush()
    log_audit_event(
        action="PUBLICATION_CREATED",
        resource_type="result_publication",
        resource_id=pub.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=pub.department_id,
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_publication(pub))


@router.patch("/publications/{pub_id}")
def update_publication(
    pub_id: UUID,
    body: ResultPublicationUpdate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("results.publish")),
    db: Session = Depends(get_db),
):
    pub = db.get(ResultPublication, pub_id)
    if not pub:
        raise NotFoundError("Result publication not found")
    if pub.lifecycle_status in {"PUBLISHED", "ARCHIVED"}:
        raise ConflictError("Cannot edit an already published or archived publication")
    for field, val in body.model_dump(exclude_unset=True).items():
        setattr(pub, field, val.strip() if isinstance(val, str) else val)
    db.flush()
    log_audit_event(
        action="PUBLICATION_UPDATED",
        resource_type="result_publication",
        resource_id=pub.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=pub.department_id,
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_publication(pub))


@router.post("/publications/process-scheduled")
def trigger_scheduled_publications(
    request: Request,
    user: CurrentUser = Depends(require_permissions("results.publish")),
    db: Session = Depends(get_db),
):
    processed = process_due_scheduled_publications(
        db,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
    )
    return ok({"processed_count": len(processed), "publications": processed})


@router.post("/lifecycle/{transition}")
def transition_result_lifecycle(
    transition: str,
    body: ResultLifecycleRequest,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    t = transition.strip().lower()
    if t not in {"submit", "verify", "approve", "publish", "archive"}:
        raise ValidationAppError(f"Unsupported lifecycle transition '{transition}'")

    if t == "submit":
        if not (
            user.has_permission("results.calculate")
            or user.has_permission("results.verify")
        ):
            raise ForbiddenError("Missing permission to submit result batch")
    elif t == "verify":
        if not user.has_permission("results.verify"):
            raise ForbiddenError("Missing required permission: results.verify")
    elif t == "approve":
        if not user.has_permission("results.approve"):
            raise ForbiddenError("Missing required permission: results.approve")
    elif t == "publish":
        if not user.has_permission("results.publish"):
            raise ForbiddenError("Missing required permission: results.publish")
    elif t == "archive":
        if not (
            user.has_permission("results.archive") or user.has_permission("results.publish")
        ):
            raise ForbiddenError("Missing required permission: results.archive")

    pub: ResultPublication | None = None
    if body.publication_id:
        pub = db.get(ResultPublication, body.publication_id)
        if not pub:
            raise NotFoundError("Result publication not found")
    elif body.exam_id:
        exam = db.get(Exam, body.exam_id)
        if not exam:
            raise NotFoundError("Examination not found")
        conds = [
            ResultPublication.exam_id == exam.id,
            ResultPublication.lifecycle_status.notin_(["ARCHIVED"]),
        ]
        if body.department_id:
            conds.append(ResultPublication.department_id == body.department_id)
        if body.program_id:
            conds.append(ResultPublication.program_id == body.program_id)
        pub = db.scalars(
            select(ResultPublication)
            .where(and_(*conds))
            .order_by(ResultPublication.created_at.desc())
            .limit(1)
        ).first()
    else:
        raise ValidationAppError("Either publication_id or exam_id is required")

    target_exam_id = pub.exam_id if pub else body.exam_id
    target_dept_id = (pub.department_id if pub else body.department_id) or body.department_id
    target_prog_id = (pub.program_id if pub else body.program_id) or body.program_id
    assert target_exam_id is not None
    exam = db.get(Exam, target_exam_id)
    if not exam:
        raise NotFoundError("Examination not found")

    if t in {"submit", "verify"}:
        _assert_dept_scope_for_hod(user, target_dept_id or exam.department_id)

    # Check marks state in scope for submit/verify
    if t in {"submit", "verify"}:
        m_stmt = (
            select(Mark)
            .join(ExamRegistration, ExamRegistration.id == Mark.exam_registration_id)
            .join(CourseOffering, CourseOffering.id == ExamRegistration.course_offering_id)
            .where(ExamRegistration.exam_id == exam.id)
        )
        if target_dept_id:
            m_stmt = m_stmt.where(CourseOffering.department_id == target_dept_id)
        if target_prog_id:
            m_stmt = m_stmt.where(CourseOffering.program_id == target_prog_id)
        with session_as_service_role() as sdb:
            marks_in_scope = list(sdb.scalars(m_stmt).all())
        if not marks_in_scope:
            raise ValidationAppError("No marks found in scope for this transition")

        if t == "submit":
            drafts = [m for m in marks_in_scope if m.workflow_status == "DRAFT"]
            if drafts:
                raise ValidationAppError(
                    f"{len(drafts)} mark(s) are still in DRAFT; submit all marks first"
                )
        elif t == "verify":
            unverified = [
                m for m in marks_in_scope if m.workflow_status not in {"VERIFIED", "LOCKED"}
            ]
            if unverified:
                raise ValidationAppError(
                    f"{len(unverified)} mark(s) are not yet VERIFIED or LOCKED"
                )

        # Persist via service role if HOD/Faculty so result_publications RLS is respected after Python dept check
        def _apply_pre_calc(session: Session) -> ResultPublication:
            p = session.get(ResultPublication, pub.id) if pub else None
            if p is None:
                p = ResultPublication(
                    institution_id=exam.institution_id,
                    exam_id=exam.id,
                    academic_year_id=exam.academic_year_id,
                    semester_id=exam.semester_id,
                    department_id=target_dept_id,
                    program_id=target_prog_id,
                    title=f"{exam.name} Results",
                    lifecycle_status="SUBMITTED" if t == "submit" else "VERIFIED",
                    notes=body.notes,
                )
                session.add(p)
                session.flush()
            else:
                if t == "submit":
                    if p.lifecycle_status not in {"DRAFT", "SUBMITTED"}:
                        raise ValidationAppError(
                            f"Cannot submit publication in '{p.lifecycle_status}' state"
                        )
                    p.lifecycle_status = "SUBMITTED"
                else:
                    if p.lifecycle_status not in {"DRAFT", "SUBMITTED", "VERIFIED"}:
                        raise ValidationAppError(
                            f"Cannot verify publication in '{p.lifecycle_status}' state"
                        )
                    p.lifecycle_status = "VERIFIED"
                if body.notes:
                    p.notes = body.notes
                session.flush()
            return p

        if user.is_super_admin() or user.is_college_admin() or user.is_exam_controller():
            updated_pub = _apply_pre_calc(db)
        else:
            with session_as_service_role() as sdb:
                updated_pub = _apply_pre_calc(sdb)

        log_audit_event(
            action=f"RESULT_LIFECYCLE_{t.upper()}",
            resource_type="result_publication",
            resource_id=updated_pub.id,
            actor_profile_id=user.profile_id,
            actor_email=user.email,
            actor_role=", ".join(user.roles),
            department_id=updated_pub.department_id,
            status="SUCCESS",
            request=request,
        )
        return ok(_serialize_publication(updated_pub))

    if pub is None:
        raise NotFoundError("Result publication not found; run calculate first")

    if t == "approve":
        if pub.lifecycle_status != "CALCULATED":
            raise ValidationAppError(
                f"Publication must be CALCULATED before approval (current: '{pub.lifecycle_status}')"
            )
        results = list(
            db.scalars(select(Result).where(Result.publication_id == pub.id)).all()
        )
        if not results:
            raise ValidationAppError("No calculated results linked to this publication")

        # Atomically lock all marks for these results
        reg_ids = list(
            db.scalars(
                select(ResultSubject.exam_registration_id).where(
                    ResultSubject.result_id.in_([r.id for r in results])
                )
            ).all()
        )
        now = datetime.now(timezone.utc)
        if reg_ids:
            marks_to_lock = list(
                db.scalars(select(Mark).where(Mark.exam_registration_id.in_(reg_ids))).all()
            )
            for m in marks_to_lock:
                if m.workflow_status != "LOCKED":
                    old_s = m.workflow_status
                    m.workflow_status = "LOCKED"
                    m.locked_by = user.profile_id
                    m.locked_at = now
                    db.flush()
                    append_marks_history(
                        db,
                        mark=m,
                        action="LOCK",
                        old_marks=m.marks_obtained,
                        new_marks=m.marks_obtained,
                        old_is_absent=m.is_absent,
                        new_is_absent=m.is_absent,
                        old_status=old_s,
                        new_status="LOCKED",
                        reason="Locked automatically on result approval",
                        changed_by=user.profile_id,
                    )

        for res in results:
            res.lifecycle_status = "APPROVED"
        pub.lifecycle_status = "APPROVED"
        pub.approved_by = user.profile_id
        if body.scheduled_publish_at is not None:
            pub.scheduled_publish_at = body.scheduled_publish_at
        if body.notes:
            pub.notes = body.notes
        db.flush()

        log_audit_event(
            action="RESULT_APPROVED",
            resource_type="result_publication",
            resource_id=pub.id,
            actor_profile_id=user.profile_id,
            actor_email=user.email,
            actor_role=", ".join(user.roles),
            department_id=pub.department_id,
            status="SUCCESS",
            metadata={"approved_results": len(results)},
            request=request,
        )
        return ok(_serialize_publication(pub))

    if t == "publish":
        published_results = publish_publication(
            db,
            pub,
            actor_profile_id=user.profile_id,
            actor_email=user.email,
            actor_role=", ".join(user.roles),
            notes=body.notes,
        )
        return ok(
            {
                "publication": _serialize_publication(pub),
                "published_count": len(published_results),
            }
        )

    # archive
    if pub.lifecycle_status != "PUBLISHED":
        raise ValidationAppError("Only PUBLISHED publications can be archived")
    results = list(db.scalars(select(Result).where(Result.publication_id == pub.id)).all())
    for res in results:
        res.lifecycle_status = "ARCHIVED"
    pub.lifecycle_status = "ARCHIVED"
    if body.notes:
        pub.notes = body.notes
    db.flush()
    log_audit_event(
        action="RESULT_ARCHIVED",
        resource_type="result_publication",
        resource_id=pub.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=pub.department_id,
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_publication(pub))


@router.get("")
def list_results(
    exam_id: UUID | None = Query(None),
    semester_id: UUID | None = Query(None),
    academic_year_id: UUID | None = Query(None),
    department_id: UUID | None = Query(None),
    program_id: UUID | None = Query(None),
    result_status: str | None = Query(None),
    is_published: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("results.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if exam_id:
        conditions.append(Result.exam_id == exam_id)
    if semester_id:
        conditions.append(Result.semester_id == semester_id)
    if academic_year_id:
        conditions.append(Result.academic_year_id == academic_year_id)
    if department_id:
        conditions.append(Result.department_id == department_id)
    if program_id:
        conditions.append(Result.program_id == program_id)
    if result_status:
        conditions.append(Result.result_status == result_status.strip().upper())
    if is_published is not None:
        conditions.append(Result.is_published.is_(is_published))

    faculty_offs: set[UUID] | None = None
    if user.is_student():
        if not user.student_id:
            conditions.append(Result.id.is_(None))
        else:
            conditions.append(Result.student_id == user.student_id)
            conditions.append(Result.is_published.is_(True))
    elif user.is_guardian():
        if not user.guardian_student_ids:
            conditions.append(Result.id.is_(None))
        else:
            conditions.append(Result.student_id.in_(user.guardian_student_ids))
            conditions.append(Result.is_published.is_(True))
    elif user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if user.hod_department_ids:
            conditions.append(Result.department_id.in_(user.hod_department_ids))
        else:
            conditions.append(Result.id.is_(None))
    elif user.is_faculty() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        faculty_offs = get_faculty_offering_ids(db, user.faculty_id) if user.faculty_id else set()
        if faculty_offs:
            vis_result_ids = list(
                db.scalars(
                    select(ResultSubject.result_id)
                    .where(ResultSubject.course_offering_id.in_(faculty_offs))
                    .distinct()
                ).all()
            )
            conditions.append(Result.id.in_(vis_result_ids) if vis_result_ids else Result.id.is_(None))
        else:
            conditions.append(Result.id.is_(None))

    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(Result).where(where_clause)) or 0
    rows = db.scalars(
        select(Result)
        .where(where_clause)
        .order_by(Result.calculated_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [serialize_result(db, r, include_subjects=False, faculty_offering_ids=faculty_offs) for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.get("/student/{student_id}")
def get_student_results(
    student_id: UUID,
    user: CurrentUser = Depends(require_permissions("results.read")),
    db: Session = Depends(get_db),
):
    student = db.get(Student, student_id)
    if user.is_student():
        if user.student_id != student_id:
            raise ForbiddenError("Students can only view their own published results")
    elif user.is_guardian():
        if student_id not in user.guardian_student_ids:
            raise ForbiddenError("Guardians can only view published results of verified linked students")
    elif user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if not student or student.department_id not in user.hod_department_ids:
            raise ForbiddenError("HOD access is restricted to department students")

    if not student:
        raise NotFoundError("Student not found")

    conditions = [Result.student_id == student_id]
    if user.is_student() or user.is_guardian():
        conditions.append(Result.is_published.is_(True))

    rows = db.scalars(
        select(Result).where(and_(*conditions)).order_by(Result.calculated_at.desc())
    ).all()
    return ok([serialize_result(db, r, include_subjects=True) for r in rows])


@router.get("/{result_id}")
def get_result_detail(
    result_id: UUID,
    user: CurrentUser = Depends(require_permissions("results.read")),
    db: Session = Depends(get_db),
):
    result = db.get(Result, result_id)
    if not result:
        raise NotFoundError("Result not found")

    faculty_offs: set[UUID] | None = None
    if user.is_student():
        if result.student_id != user.student_id or not result.is_published:
            raise ForbiddenError("You can only view your own published results")
    elif user.is_guardian():
        if result.student_id not in user.guardian_student_ids or not result.is_published:
            raise ForbiddenError("You can only view published results of verified linked students")
    elif user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if result.department_id not in user.hod_department_ids:
            raise ForbiddenError("HOD access is restricted to assigned departments")
    elif user.is_faculty() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        faculty_offs = get_faculty_offering_ids(db, user.faculty_id) if user.faculty_id else set()
        has_subj = db.scalar(
            select(ResultSubject.id).where(
                ResultSubject.result_id == result.id,
                ResultSubject.course_offering_id.in_(faculty_offs) if faculty_offs else ResultSubject.id.is_(None),
            )
        )
        if not has_subj:
            raise ForbiddenError("Result does not include your assigned offerings")

    return ok(serialize_result(db, result, include_subjects=True, faculty_offering_ids=faculty_offs))


@router.post("/{result_id}/revise")
def revise_result(
    result_id: UUID,
    body: ResultReviseRequest,
    user: CurrentUser = Depends(require_permissions("results.revise")),
    db: Session = Depends(get_db),
):
    result = db.get(Result, result_id)
    if not result:
        raise NotFoundError("Result not found")
    updated_res, revision = revise_published_result(
        db,
        result=result,
        reason=body.reason,
        mark_updates=body.mark_updates,
        actor=user,
        revaluation_request_id=body.revaluation_request_id,
    )
    return ok(
        {
            "result": serialize_result(db, updated_res, include_subjects=True),
            "revision": {
                "id": str(revision.id),
                "revision_no": revision.revision_no,
                "reason": revision.reason,
                "previous_snapshot": revision.previous_snapshot,
                "new_snapshot": revision.new_snapshot,
                "changed_by": str(revision.changed_by) if revision.changed_by else None,
                "changed_at": revision.changed_at.isoformat(),
            },
        }
    )


@router.get("/{result_id}/revisions")
def list_result_revisions(
    result_id: UUID,
    user: CurrentUser = Depends(require_permissions("results.read")),
    db: Session = Depends(get_db),
):
    if user.is_student() or user.is_guardian() or user.is_faculty():
        raise ForbiddenError("Detailed result revision logs are restricted to authorized staff")
    result = db.get(Result, result_id)
    if not result:
        raise NotFoundError("Result not found")
    if user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if result.department_id not in user.hod_department_ids:
            raise ForbiddenError("HOD access is restricted to assigned departments")

    revs = db.scalars(
        select(ResultRevision)
        .where(ResultRevision.result_id == result_id)
        .order_by(ResultRevision.revision_no.desc())
    ).all()
    return ok(
        [
            {
                "id": str(r.id),
                "result_id": str(r.result_id),
                "revision_no": r.revision_no,
                "previous_snapshot": r.previous_snapshot,
                "new_snapshot": r.new_snapshot,
                "reason": r.reason,
                "revaluation_request_id": (
                    str(r.revaluation_request_id) if r.revaluation_request_id else None
                ),
                "changed_by": str(r.changed_by) if r.changed_by else None,
                "changed_at": r.changed_at.isoformat(),
            }
            for r in revs
        ]
    )
