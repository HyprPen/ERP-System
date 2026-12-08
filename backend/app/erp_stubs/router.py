from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.module_registry import PLANNED_ERP_MODULES
from app.core.pagination import ok
from app.core.security import CurrentUser, get_current_user

router = APIRouter(prefix="/erp", tags=["ERP Extension Registry"])


@router.get("/registry")
def list_erp_extensions(_user: CurrentUser = Depends(get_current_user)):
    return ok(
        [
            {
                "code": m.code,
                "name": m.name,
                "category": m.category,
                "status": m.status,
                "description": m.description,
                "version": m.version,
                "base_path": m.base_path,
            }
            for m in PLANNED_ERP_MODULES
        ]
    )
