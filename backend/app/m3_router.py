from __future__ import annotations

from fastapi import APIRouter

from app.academic.router import router as academic_router
from app.audit.router import router as audit_router
from app.auth.admin_router import router as admin_router
from app.auth.router import router as auth_router
from app.core.database import check_db_connectivity
from app.core.exceptions import AppError
from app.core.pagination import ok
from app.erp_stubs.router import router as erp_router
from app.faculty.router import router as faculty_router
from app.notifications.router import router as notifications_router
from app.storage.router import router as storage_router
from app.students.router import router as students_router

router = APIRouter()


@router.get("/health", tags=["Health"])
def health_check():
    try:
        db_ok = check_db_connectivity()
    except Exception as exc:
        raise AppError(
            code="DATABASE_UNAVAILABLE",
            message="Database connectivity check failed",
            status_code=503,
        ) from exc
    if not db_ok:
        raise AppError(
            code="DATABASE_UNAVAILABLE",
            message="Database health probe failed",
            status_code=503,
        )
    return ok({"status": "healthy", "database": "connected", "version": "1.0.0"})


router.include_router(auth_router)
router.include_router(admin_router)
router.include_router(audit_router)
router.include_router(storage_router)
router.include_router(notifications_router)
router.include_router(academic_router)
router.include_router(students_router)
router.include_router(faculty_router)
router.include_router(erp_router)
