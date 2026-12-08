from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.pagination import ok
from app.core.security import CurrentUser, get_current_user
from app.dashboard.service import build_dashboard_summary, global_search

router = APIRouter(tags=["Dashboard & Search"])


@router.get("/dashboard/summary")
def get_dashboard_summary(
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ok(build_dashboard_summary(db, user))


@router.get("/search")
def search_all(
    q: str = Query(..., min_length=1, max_length=120),
    limit: int = Query(10, ge=1, le=50),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ok(global_search(db, user, q=q, limit=limit))
