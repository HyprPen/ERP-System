from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.models import RankingEntry, RankingRun
from app.core.pagination import PaginationParams, build_meta, ok
from app.core.security import CurrentUser, get_current_user, require_permissions
from app.ranking.schemas import RankingComputeRequest
from app.ranking.service import compute_and_persist_ranking, serialize_ranking_run

router = APIRouter(prefix="/rankings", tags=["Rankings & Merit Lists"])


@router.post("/compute", status_code=201)
def compute_rankings(
    body: RankingComputeRequest,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    payload = compute_and_persist_ranking(db, req=body, user=user)
    return ok(payload)


@router.get("/runs")
def list_ranking_runs(
    exam_id: UUID | None = Query(None),
    academic_year_id: UUID | None = Query(None),
    semester_id: UUID | None = Query(None),
    scope_type: str | None = Query(None),
    is_official: bool | None = Query(None),
    pagination: PaginationParams = Depends(),
    user: CurrentUser = Depends(require_permissions("rankings.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if exam_id:
        conditions.append(RankingRun.exam_id == exam_id)
    if academic_year_id:
        conditions.append(RankingRun.academic_year_id == academic_year_id)
    if semester_id:
        conditions.append(RankingRun.semester_id == semester_id)
    if scope_type:
        conditions.append(RankingRun.scope_type == scope_type.strip().upper())
    if is_official is not None:
        conditions.append(RankingRun.is_official.is_(is_official))

    if user.is_student() or user.is_guardian() or user.is_faculty():
        conditions.append(RankingRun.is_official.is_(True))
        conditions.append(RankingRun.is_preview.is_(False))
    elif user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if user.hod_department_ids:
            conditions.append(
                (RankingRun.is_official.is_(True))
                | (
                    (RankingRun.scope_type == "DEPARTMENT")
                    & (RankingRun.scope_id.in_(user.hod_department_ids))
                )
            )
        else:
            conditions.append(RankingRun.is_official.is_(True))

    where_clause = and_(*conditions) if conditions else True
    total = db.scalar(select(func.count()).select_from(RankingRun).where(where_clause)) or 0
    rows = db.scalars(
        select(RankingRun)
        .where(where_clause)
        .order_by(RankingRun.computed_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    return ok(
        [serialize_ranking_run(db, r, include_entries=False) for r in rows],
        build_meta(pagination.page, pagination.page_size, total),
    )


@router.get("/toppers")
def get_toppers(
    exam_id: UUID | None = Query(None),
    academic_year_id: UUID | None = Query(None),
    semester_id: UUID | None = Query(None),
    scope_type: str | None = Query(None),
    scope_id: UUID | None = Query(None),
    limit: int = Query(10, ge=1, le=100),
    _user: CurrentUser = Depends(require_permissions("rankings.read")),
    db: Session = Depends(get_db),
):
    conditions = [
        RankingRun.is_official.is_(True),
        RankingRun.is_preview.is_(False),
    ]
    if exam_id:
        conditions.append(RankingRun.exam_id == exam_id)
    if academic_year_id:
        conditions.append(RankingRun.academic_year_id == academic_year_id)
    if semester_id:
        conditions.append(RankingRun.semester_id == semester_id)
    if scope_type:
        conditions.append(RankingRun.scope_type == scope_type.strip().upper())
    if scope_id:
        conditions.append(RankingRun.scope_id == scope_id)

    run = None
    if exam_id is None and scope_id is None and scope_type is None:
        run = db.scalars(
            select(RankingRun)
            .where(
                and_(
                    *conditions,
                    exists().where(RankingEntry.ranking_run_id == RankingRun.id),
                )
            )
            .order_by(RankingRun.computed_at.desc())
            .limit(1)
        ).first()

    if not run:
        run = db.scalars(
            select(RankingRun)
            .where(and_(*conditions))
            .order_by(RankingRun.computed_at.desc())
            .limit(1)
        ).first()
    if not run:
        return ok({"run": None, "toppers": []})
    payload = serialize_ranking_run(
        db,
        run,
        include_entries=True,
        project_merit_via_service_role=True,
    )
    toppers = payload.pop("entries", [])[:limit]
    return ok({"run": payload, "toppers": toppers})


@router.get("/runs/{run_id}")
def get_ranking_run(
    run_id: UUID,
    user: CurrentUser = Depends(require_permissions("rankings.read")),
    db: Session = Depends(get_db),
):
    run = db.get(RankingRun, run_id)
    if not run:
        raise NotFoundError("Ranking run not found")
    if (user.is_student() or user.is_guardian() or user.is_faculty()) and not run.is_official:
        raise ForbiddenError("Only official published rankings are accessible")
    if user.is_hod() and not (
        user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor()
    ):
        if not run.is_official and not (
            run.scope_type == "DEPARTMENT" and run.scope_id in user.hod_department_ids
        ):
            raise ForbiddenError("Access denied to this preview ranking run")
    return ok(
        serialize_ranking_run(
            db,
            run,
            include_entries=True,
            project_merit_via_service_role=(run.is_official and not run.is_preview),
        )
    )
