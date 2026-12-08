from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.core.models import (
    AsyncJob,
    CourseOffering,
    Exam,
    ExamComponent,
    FileAsset,
    RankingRun,
    Result,
    Student,
)
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.rate_limit import rate_limit_heavy
from app.core.security import CurrentUser, get_current_user, require_permissions
from app.exams.service import resolve_institution_id
from app.marks.service import get_faculty_offering_ids
from app.reports.jobs import run_report_job
from app.reports.schemas import ReportExportRequest, ReportGenerateRequest
from app.storage.service import create_signed_url_for_asset, user_can_access_asset

router = APIRouter(prefix="/reports", tags=["Reports & Exports"])


def _serialize_job(db: Session, job: AsyncJob, user: CurrentUser) -> dict:
    signed_url: str | None = None
    filename: str | None = None
    if job.result_file_asset_id:
        asset, url = create_signed_url_for_asset(db, job.result_file_asset_id, user=None)
        signed_url = url
        filename = asset.original_filename
    return {
        "id": str(job.id),
        "job_id": str(job.id),
        "institution_id": str(job.institution_id),
        "job_type": job.job_type,
        "status": job.status,
        "requested_by": str(job.requested_by),
        "payload": job.payload,
        "file_asset_id": str(job.result_file_asset_id) if job.result_file_asset_id else None,
        "signed_url": signed_url,
        "filename": filename,
        "result_metadata": job.result_metadata,
        "error_message": job.error_message,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "created_at": job.created_at.isoformat(),
    }


def _is_privileged_report_admin(user: CurrentUser) -> bool:
    return (
        user.is_super_admin()
        or user.is_college_admin()
        or user.is_exam_controller()
    )


def _assert_hod_ranking_run_scope(
    db: Session, ranking_run_id: UUID, hod_depts: set[UUID]
) -> None:
    run = db.get(RankingRun, ranking_run_id)
    if not run:
        raise ForbiddenError("HOD report scope is restricted to assigned department(s)")
    if run.scope_type == "DEPARTMENT" and run.scope_id in hod_depts:
        return
    if run.exam_id:
        ex = db.get(Exam, run.exam_id)
        if ex and ex.department_id in hod_depts:
            return
    raise ForbiddenError("HOD report scope is restricted to assigned department(s)")


def _assert_faculty_offering_exam_scope(
    db: Session,
    user: CurrentUser,
    course_offering_id: UUID | None,
    exam_id: UUID | None,
) -> set[UUID]:
    if not user.faculty_id:
        raise ForbiddenError("Faculty profile is not linked")
    assigned_offerings = get_faculty_offering_ids(db, user.faculty_id)
    if not course_offering_id or course_offering_id not in assigned_offerings:
        raise ForbiddenError(
            "Faculty reports and exports require an assigned course_offering_id"
        )
    offering = db.get(CourseOffering, course_offering_id)
    if not offering:
        raise ForbiddenError("Course offering not found")
    if exam_id and offering.faculty_id != user.faculty_id:
        has_comp = db.scalar(
            select(ExamComponent.id)
            .where(
                ExamComponent.exam_id == exam_id,
                ExamComponent.course_offering_id == course_offering_id,
                ExamComponent.assigned_faculty_id == user.faculty_id,
            )
            .limit(1)
        )
        if not has_comp:
            raise ForbiddenError(
                "Faculty is not assigned to this course offering for the selected exam"
            )
    return assigned_offerings


def _authorize_report_generate(
    db: Session,
    user: CurrentUser,
    body: ReportGenerateRequest,
    *,
    course_offering_id: UUID | None = None,
) -> dict:
    is_student_or_guardian = user.is_student() or user.is_guardian()
    if (
        is_student_or_guardian
        and not _is_privileged_report_admin(user)
        and not user.is_hod()
        and not user.is_faculty()
    ):
        if not user.has_permission("reports.download"):
            raise ForbiddenError("Missing permission to download reports")
        if body.template_type not in {"INDIVIDUAL_MARKSHEET", "SEMESTER_TRANSCRIPT"}:
            raise ForbiddenError(
                "Students and guardians may only generate their own marksheets or transcripts"
            )
        target_student_id = body.student_id
        if body.result_id:
            res = db.get(Result, body.result_id)
            if not res or not res.is_published:
                raise ForbiddenError("Result not found or not published")
            if body.student_id and body.student_id != res.student_id:
                raise ForbiddenError("Result does not belong to requested student")
            if body.exam_id and body.exam_id != res.exam_id:
                raise ForbiddenError("Result does not match requested exam")
            target_student_id = res.student_id

        if user.is_student():
            if not user.student_id:
                raise ForbiddenError("Student profile not linked")
            if target_student_id and target_student_id != user.student_id:
                raise ForbiddenError("Cannot generate marksheet or transcript for another student")
            target_student_id = user.student_id
        elif user.is_guardian():
            if not target_student_id or target_student_id not in user.guardian_student_ids:
                raise ForbiddenError("Guardian can only access linked verified students")

        # Verify published result exists (strictly matching exam_id when provided)
        pub_conditions = [
            Result.student_id == target_student_id,
            Result.is_published.is_(True),
        ]
        if body.exam_id:
            pub_conditions.append(Result.exam_id == body.exam_id)
        has_pub = db.scalar(select(Result.id).where(and_(*pub_conditions)).limit(1))
        if not has_pub:
            raise ForbiddenError("No published results available for this student/exam")

        payload = body.model_dump(mode="json")
        payload["student_id"] = str(target_student_id)
        payload["published_only"] = True
        return payload

    if not user.has_permission("reports.generate"):
        raise ForbiddenError("Missing required permission: reports.generate")

    if user.is_hod() and not _is_privileged_report_admin(user):
        hod_depts = set(user.hod_department_ids)
        if not hod_depts:
            raise ForbiddenError("HOD report scope is restricted to assigned department(s)")
        if body.department_id and body.department_id not in hod_depts:
            raise ForbiddenError("HOD report scope is restricted to assigned department(s)")
        if body.student_id:
            stu = db.get(Student, body.student_id)
            if not stu or stu.department_id not in hod_depts:
                raise ForbiddenError("HOD report scope is restricted to assigned department(s)")
        if body.result_id:
            res = db.get(Result, body.result_id)
            if not res or res.department_id not in hod_depts:
                raise ForbiddenError("HOD report scope is restricted to assigned department(s)")
        if course_offering_id:
            off = db.get(CourseOffering, course_offering_id)
            if not off or off.department_id not in hod_depts:
                raise ForbiddenError("HOD report scope is restricted to assigned department(s)")
        if body.ranking_run_id:
            _assert_hod_ranking_run_scope(db, body.ranking_run_id, hod_depts)
        if body.exam_id:
            ex = db.get(Exam, body.exam_id)
            if ex and ex.department_id is not None and ex.department_id not in hod_depts:
                raise ForbiddenError("HOD report scope is restricted to assigned department(s)")

        payload = body.model_dump(mode="json")
        if course_offering_id:
            payload["course_offering_id"] = str(course_offering_id)
        payload["allowed_department_ids"] = [str(d) for d in user.hod_department_ids]
        if (
            not body.department_id
            and len(user.hod_department_ids) == 1
            and body.template_type
            in {
                "DEPARTMENT_SUMMARY",
                "ACADEMIC_PERFORMANCE_REPORT",
                "EXAM_STATISTICS",
                "MERIT_LIST",
            }
        ):
            payload["department_id"] = str(user.hod_department_ids[0])
        return payload

    if user.is_faculty() and not _is_privileged_report_admin(user):
        if body.template_type not in {"ACADEMIC_PERFORMANCE_REPORT", "EXAM_STATISTICS"}:
            raise ForbiddenError(
                "Faculty can only generate course-level ACADEMIC_PERFORMANCE_REPORT or EXAM_STATISTICS reports"
            )
        if body.department_id or body.student_id or body.result_id or body.ranking_run_id:
            raise ForbiddenError(
                "Faculty reports are strictly scoped to assigned course offerings"
            )
        assigned_offerings = _assert_faculty_offering_exam_scope(
            db, user, course_offering_id, body.exam_id
        )
        payload = body.model_dump(mode="json")
        payload["course_offering_id"] = str(course_offering_id)
        payload["allowed_offering_ids"] = [str(o) for o in assigned_offerings]
        return payload

    payload = body.model_dump(mode="json")
    if course_offering_id:
        payload["course_offering_id"] = str(course_offering_id)
    return payload


def _authorize_report_export(
    db: Session, user: CurrentUser, body: ReportExportRequest
) -> dict:
    if user.is_hod() and not _is_privileged_report_admin(user):
        hod_depts = set(user.hod_department_ids)
        if not hod_depts:
            raise ForbiddenError("HOD export scope is restricted to assigned department(s)")
        if body.department_id and body.department_id not in hod_depts:
            raise ForbiddenError("HOD export scope is restricted to assigned department(s)")
        if body.course_offering_id:
            off = db.get(CourseOffering, body.course_offering_id)
            if not off or off.department_id not in hod_depts:
                raise ForbiddenError("HOD export scope is restricted to assigned department(s)")
        if body.ranking_run_id:
            _assert_hod_ranking_run_scope(db, body.ranking_run_id, hod_depts)
        if body.exam_id:
            ex = db.get(Exam, body.exam_id)
            if ex and ex.department_id is not None and ex.department_id not in hod_depts:
                raise ForbiddenError("HOD export scope is restricted to assigned department(s)")

        payload = body.model_dump(mode="json")
        payload["allowed_department_ids"] = [str(d) for d in user.hod_department_ids]
        if not body.department_id and len(user.hod_department_ids) == 1:
            payload["department_id"] = str(user.hod_department_ids[0])
        return payload

    if user.is_faculty() and not _is_privileged_report_admin(user):
        if body.export_scope != "MARKS":
            raise ForbiddenError(
                "Faculty exports are restricted to MARKS scope for assigned course offerings"
            )
        if body.department_id or body.ranking_run_id:
            raise ForbiddenError(
                "Faculty exports cannot specify department_id or ranking_run_id"
            )
        assigned_offerings = _assert_faculty_offering_exam_scope(
            db, user, body.course_offering_id, body.exam_id
        )
        payload = body.model_dump(mode="json")
        payload["allowed_offering_ids"] = [str(o) for o in assigned_offerings]
        payload["allowed_faculty_id"] = str(user.faculty_id)
        return payload

    return body.model_dump(mode="json")


@router.post("/generate", status_code=202, dependencies=[Depends(rate_limit_heavy())])
async def generate_report(
    body: ReportGenerateRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course_offering_id: UUID | None = None
    try:
        raw_json = await request.json()
    except Exception:
        raw_json = None
    if isinstance(raw_json, dict) and raw_json.get("course_offering_id") is not None:
        raw_val = raw_json.get("course_offering_id")
        if raw_val != "":
            try:
                course_offering_id = UUID(str(raw_val))
            except ValueError as exc:
                raise ValidationAppError("Invalid course_offering_id UUID") from exc

    payload = _authorize_report_generate(
        db, user, body, course_offering_id=course_offering_id
    )
    inst_id = resolve_institution_id(db, None, user)

    job = AsyncJob(
        institution_id=inst_id,
        job_type="REPORT_PDF",
        status="PENDING",
        requested_by=user.profile_id,
        payload=payload,
    )
    db.add(job)
    db.commit()

    background_tasks.add_task(run_report_job, job.id)
    log_audit_event(
        action="REPORT_JOB_QUEUED",
        resource_type="async_job",
        resource_id=job.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        department_id=UUID(payload["department_id"]) if payload.get("department_id") else None,
        status="SUCCESS",
        metadata={"template_type": body.template_type},
        request=request,
    )
    return ok(_serialize_job(db, job, user))


@router.post("/export-csv", status_code=202, dependencies=[Depends(rate_limit_heavy())])
def export_csv(
    body: ReportExportRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    user: CurrentUser = Depends(require_permissions("reports.generate")),
    db: Session = Depends(get_db),
):
    payload = _authorize_report_export(db, user, body)

    inst_id = resolve_institution_id(db, None, user)
    job = AsyncJob(
        institution_id=inst_id,
        job_type="EXPORT_CSV",
        status="PENDING",
        requested_by=user.profile_id,
        payload=payload,
    )
    db.add(job)
    db.commit()
    background_tasks.add_task(run_report_job, job.id)
    log_audit_event(
        action="EXPORT_CSV_QUEUED",
        resource_type="async_job",
        resource_id=job.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        status="SUCCESS",
        metadata={"export_scope": body.export_scope},
        request=request,
    )
    return ok(_serialize_job(db, job, user))


@router.post("/export-xlsx", status_code=202, dependencies=[Depends(rate_limit_heavy())])
def export_xlsx(
    body: ReportExportRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    user: CurrentUser = Depends(require_permissions("reports.generate")),
    db: Session = Depends(get_db),
):
    payload = _authorize_report_export(db, user, body)

    inst_id = resolve_institution_id(db, None, user)
    job = AsyncJob(
        institution_id=inst_id,
        job_type="EXPORT_XLSX",
        status="PENDING",
        requested_by=user.profile_id,
        payload=payload,
    )
    db.add(job)
    db.commit()
    background_tasks.add_task(run_report_job, job.id)
    log_audit_event(
        action="EXPORT_XLSX_QUEUED",
        resource_type="async_job",
        resource_id=job.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        status="SUCCESS",
        metadata={"export_scope": body.export_scope},
        request=request,
    )
    return ok(_serialize_job(db, job, user))


@router.get("/jobs")
def list_report_jobs(
    status: str | None = Query(None),
    job_type: str | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("reports.download")),
    db: Session = Depends(get_db),
):
    conditions = []
    if status:
        conditions.append(AsyncJob.status == status.strip().upper())
    if job_type:
        conditions.append(AsyncJob.job_type == job_type.strip().upper())
    if not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller()
    ):
        conditions.append(AsyncJob.requested_by == user.profile_id)

    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(AsyncJob).where(where_clause)) or 0
    rows = db.scalars(
        select(AsyncJob)
        .where(where_clause)
        .order_by(AsyncJob.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [_serialize_job(db, j, user) for j in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.get("/jobs/{job_id}")
def get_report_job(
    job_id: UUID,
    user: CurrentUser = Depends(require_permissions("reports.download")),
    db: Session = Depends(get_db),
):
    job = db.get(AsyncJob, job_id)
    if not job:
        raise NotFoundError("Async job not found")
    is_admin = user.is_super_admin() or user.is_college_admin() or user.is_exam_controller()
    is_hod_in_dept = (
        user.is_hod()
        and isinstance(job.payload, dict)
        and (
            job.payload.get("department_id") in {str(d) for d in user.hod_department_ids}
            or bool(
                set(job.payload.get("allowed_department_ids") or [])
                & {str(d) for d in user.hod_department_ids}
            )
        )
    )
    if not (is_admin or is_hod_in_dept or job.requested_by == user.profile_id):
        raise ForbiddenError("Access denied to this report job")
    return ok(_serialize_job(db, job, user))


@router.get("/history")
def list_report_history(
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("reports.download")),
    db: Session = Depends(get_db),
):
    all_assets = list(
        db.scalars(
            select(FileAsset)
            .where(FileAsset.bucket == "reports")
            .order_by(FileAsset.created_at.desc())
        ).all()
    )
    accessible = [a for a in all_assets if user_can_access_asset(db, user, a)]
    total = len(accessible)
    sliced = accessible[pagination.offset : pagination.offset + pagination.page_size]
    items = []
    for a in sliced:
        _, signed_url = create_signed_url_for_asset(db, a.id, user=None)
        items.append(
            {
                "id": str(a.id),
                "original_filename": a.original_filename,
                "mime_type": a.mime_type,
                "size_bytes": a.size_bytes,
                "entity_type": a.entity_type,
                "entity_id": str(a.entity_id) if a.entity_id else None,
                "visibility": a.visibility,
                "signed_url": signed_url,
                "created_at": a.created_at.isoformat(),
            }
        )
    return ok(items, build_meta(pagination.page, pagination.page_size, total))
