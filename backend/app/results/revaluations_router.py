from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, func, select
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
    Exam,
    Result,
    ResultSubject,
    RevaluationRequest,
    Student,
)
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, require_permissions
from app.notifications.service import create_notification
from app.results.schemas import (
    RevaluationActionRequest,
    RevaluationApplyRequest,
    RevaluationCreateRequest,
    SubjectMarkRevisionInput,
)
from app.results.service import revise_published_result, serialize_result

router = APIRouter(prefix="/revaluations", tags=["Revaluations"])


def _serialize_revaluation(db: Session, req: RevaluationRequest) -> dict:
    student = db.get(Student, req.student_id)
    result = db.get(Result, req.result_id)
    exam = db.get(Exam, result.exam_id) if result else None
    rs = db.get(ResultSubject, req.result_subject_id) if req.result_subject_id else None
    course = db.get(Course, rs.course_id) if rs else None
    return {
        "id": str(req.id),
        "result_id": str(req.result_id),
        "result_subject_id": str(req.result_subject_id) if req.result_subject_id else None,
        "student_id": str(req.student_id),
        "student_name": student.full_name if student else None,
        "roll_number": student.roll_number if student else None,
        "exam_id": str(result.exam_id) if result else None,
        "exam_code": exam.exam_code if exam else None,
        "course_code": course.code if course else None,
        "course_title": course.title if course else None,
        "requested_by": str(req.requested_by),
        "request_type": req.request_type,
        "reason": req.reason,
        "status": req.status,
        "reviewed_by": str(req.reviewed_by) if req.reviewed_by else None,
        "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
        "reviewer_remarks": req.reviewer_remarks,
        "revised_marks_payload": req.revised_marks_payload,
        "created_at": req.created_at.isoformat(),
        "updated_at": req.updated_at.isoformat(),
    }


def _assert_reviewer_scope(db: Session, user: CurrentUser, req: RevaluationRequest) -> Result:
    result = db.get(Result, req.result_id)
    if not result:
        raise NotFoundError("Associated result not found")
    if user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller()
    ):
        if result.department_id not in user.hod_department_ids:
            raise ForbiddenError("HOD access is restricted to assigned department(s)")
    return result


@router.get("")
def list_revaluations(
    status: str | None = Query(None),
    result_id: UUID | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("revaluation.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if status:
        conditions.append(RevaluationRequest.status == status.strip().upper())
    if result_id:
        conditions.append(RevaluationRequest.result_id == result_id)

    if user.is_student():
        if not user.student_id:
            conditions.append(RevaluationRequest.id.is_(None))
        else:
            conditions.append(RevaluationRequest.student_id == user.student_id)
    elif user.is_guardian():
        if not user.guardian_student_ids:
            conditions.append(RevaluationRequest.id.is_(None))
        else:
            conditions.append(RevaluationRequest.student_id.in_(user.guardian_student_ids))
    elif user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if user.hod_department_ids:
            dept_res_ids = list(
                db.scalars(
                    select(Result.id).where(Result.department_id.in_(user.hod_department_ids))
                ).all()
            )
            conditions.append(
                RevaluationRequest.result_id.in_(dept_res_ids)
                if dept_res_ids
                else RevaluationRequest.id.is_(None)
            )
        else:
            conditions.append(RevaluationRequest.id.is_(None))

    where_clause = and_(*conditions) if conditions else True
    total = (
        db.scalar(
            select(func.count()).select_from(RevaluationRequest).where(where_clause)
        )
        or 0
    )
    rows = db.scalars(
        select(RevaluationRequest)
        .where(where_clause)
        .order_by(RevaluationRequest.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [_serialize_revaluation(db, r) for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.post("", status_code=201)
def create_revaluation_request(
    body: RevaluationCreateRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("revaluation.create")),
    db: Session = Depends(get_db),
):
    result = db.get(Result, body.result_id)
    if not result:
        raise NotFoundError("Result not found")

    if user.is_student():
        if result.student_id != user.student_id:
            raise ForbiddenError("Students can only submit revaluation requests for their own results")
        if not result.is_published:
            raise ValidationAppError("Revaluation requests can only be submitted on published results")
    elif not result.is_published:
        raise ValidationAppError("Revaluation requests can only be submitted on published results")

    if body.result_subject_id:
        rs = db.get(ResultSubject, body.result_subject_id)
        if not rs or rs.result_id != result.id:
            raise NotFoundError("Result subject not found for this result")

    req = RevaluationRequest(
        result_id=result.id,
        result_subject_id=body.result_subject_id,
        student_id=result.student_id,
        requested_by=user.profile_id,
        request_type=body.request_type,
        reason=body.reason.strip(),
        status="PENDING",
    )
    db.add(req)
    db.flush()

    log_audit_event(
        action="REVALUATION_REQUESTED",
        resource_type="revaluation_request",
        resource_id=req.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=result.department_id,
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_revaluation(db, req))


@router.post("/{rev_id}/review")
def review_revaluation(
    rev_id: UUID,
    body: RevaluationActionRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("revaluation.review")),
    db: Session = Depends(get_db),
):
    req = db.get(RevaluationRequest, rev_id)
    if not req:
        raise NotFoundError("Revaluation request not found")
    result = _assert_reviewer_scope(db, user, req)
    if req.status not in {"PENDING", "UNDER_REVIEW"}:
        raise ConflictError(f"Cannot review request in '{req.status}' status")

    req.status = "UNDER_REVIEW"
    req.reviewed_by = user.profile_id
    req.reviewed_at = datetime.now(timezone.utc)
    if body.reviewer_remarks:
        req.reviewer_remarks = body.reviewer_remarks
    if body.revised_marks_payload is not None:
        req.revised_marks_payload = body.revised_marks_payload
    db.flush()

    log_audit_event(
        action="REVALUATION_REVIEWED",
        resource_type="revaluation_request",
        resource_id=req.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=result.department_id,
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_revaluation(db, req))


@router.post("/{rev_id}/approve")
def approve_revaluation(
    rev_id: UUID,
    body: RevaluationActionRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("revaluation.approve")),
    db: Session = Depends(get_db),
):
    req = db.get(RevaluationRequest, rev_id)
    if not req:
        raise NotFoundError("Revaluation request not found")
    result = _assert_reviewer_scope(db, user, req)
    if req.status not in {"PENDING", "UNDER_REVIEW"}:
        raise ConflictError(f"Cannot approve request in '{req.status}' status")

    req.status = "APPROVED"
    req.reviewed_by = user.profile_id
    req.reviewed_at = datetime.now(timezone.utc)
    if body.reviewer_remarks:
        req.reviewer_remarks = body.reviewer_remarks
    if body.revised_marks_payload is not None:
        req.revised_marks_payload = body.revised_marks_payload
    db.flush()

    student = db.get(Student, req.student_id)
    if student and student.profile_id:
        create_notification(
            recipient_profile_id=student.profile_id,
            title="Revaluation Request Approved",
            message=f"Your {req.request_type.lower()} request has been approved and is pending application.",
            category="REVALUATION",
            link_url="/results",
        )

    log_audit_event(
        action="REVALUATION_APPROVED",
        resource_type="revaluation_request",
        resource_id=req.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=result.department_id,
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_revaluation(db, req))


@router.post("/{rev_id}/reject")
def reject_revaluation(
    rev_id: UUID,
    body: RevaluationActionRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("revaluation.approve")),
    db: Session = Depends(get_db),
):
    req = db.get(RevaluationRequest, rev_id)
    if not req:
        raise NotFoundError("Revaluation request not found")
    result = _assert_reviewer_scope(db, user, req)
    if req.status not in {"PENDING", "UNDER_REVIEW"}:
        raise ConflictError(f"Cannot reject request in '{req.status}' status")

    req.status = "REJECTED"
    req.reviewed_by = user.profile_id
    req.reviewed_at = datetime.now(timezone.utc)
    req.reviewer_remarks = body.reviewer_remarks or "Rejected after review"
    db.flush()

    student = db.get(Student, req.student_id)
    if student and student.profile_id:
        create_notification(
            recipient_profile_id=student.profile_id,
            title="Revaluation Request Rejected",
            message=f"Your {req.request_type.lower()} request was rejected: {req.reviewer_remarks}",
            category="REVALUATION",
            link_url="/results",
        )

    log_audit_event(
        action="REVALUATION_REJECTED",
        resource_type="revaluation_request",
        resource_id=req.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=result.department_id,
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_revaluation(db, req))


@router.post("/{rev_id}/apply")
def apply_revaluation(
    rev_id: UUID,
    body: RevaluationApplyRequest,
    user: CurrentUser = Depends(require_permissions("revaluation.apply")),
    db: Session = Depends(get_db),
):
    req = db.get(RevaluationRequest, rev_id)
    if not req:
        raise NotFoundError("Revaluation request not found")
    if req.status != "APPROVED":
        raise ValidationAppError(
            f"Revaluation request must be APPROVED before applying (current: '{req.status}')"
        )
    result = db.get(Result, req.result_id)
    if not result:
        raise NotFoundError("Associated result not found")

    updates = body.mark_updates
    if not updates and req.revised_marks_payload:
        payload = req.revised_marks_payload
        if isinstance(payload.get("mark_updates"), list):
            updates = [SubjectMarkRevisionInput(**u) for u in payload["mark_updates"]]
        elif ("marks_obtained" in payload or "is_absent" in payload) and req.result_subject_id:
            raw_marks = payload.get("marks_obtained")
            updates = [
                SubjectMarkRevisionInput(
                    result_subject_id=req.result_subject_id,
                    exam_component_id=(
                        UUID(payload["exam_component_id"])
                        if payload.get("exam_component_id")
                        else None
                    ),
                    marks_obtained=(
                        Decimal(str(raw_marks)) if raw_marks is not None else None
                    ),
                    is_absent=bool(payload.get("is_absent", False)),
                    remarks=payload.get("remarks"),
                )
            ]

    if not updates:
        raise ValidationAppError(
            "mark_updates or revised_marks_payload is required to apply revaluation"
        )

    reason = body.reason or f"Applied revaluation request {req.id}: {req.reason}"
    updated_res, revision = revise_published_result(
        db,
        result=result,
        reason=reason,
        mark_updates=updates,
        actor=user,
        revaluation_request_id=req.id,
    )
    req.status = "APPLIED"
    db.flush()

    return ok(
        {
            "revaluation": _serialize_revaluation(db, req),
            "result": serialize_result(db, updated_res, include_subjects=True),
            "revision_no": revision.revision_no,
        }
    )
