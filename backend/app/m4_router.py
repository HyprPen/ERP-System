from __future__ import annotations

from fastapi import APIRouter

from app.dashboard.router import router as dashboard_router
from app.exams.router import router as exams_router
from app.marks.router import router as marks_router
from app.ranking.router import router as ranking_router
from app.reports.router import router as reports_router
from app.results.grade_schemes_router import router as grade_schemes_router
from app.results.revaluations_router import router as revaluations_router
from app.results.router import router as results_router

router = APIRouter()

router.include_router(exams_router)
router.include_router(marks_router)
router.include_router(grade_schemes_router)
router.include_router(results_router)
router.include_router(revaluations_router)
router.include_router(ranking_router)
router.include_router(reports_router)
router.include_router(dashboard_router)
