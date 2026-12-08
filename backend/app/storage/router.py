from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db, session_as_service_role
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.models import FileAsset
from app.core.pagination import ok
from app.core.security import CurrentUser, get_current_user, get_optional_user
from app.storage.provider import verify_storage_token
from app.storage.service import (
    create_signed_url_for_asset,
    read_asset_bytes,
    user_can_access_asset,
)

router = APIRouter(prefix="/storage", tags=["Storage"])


class SignedUrlRequest(BaseModel):
    ttl_seconds: int | None = None


@router.post("/assets/{asset_id}/signed-url")
def mint_signed_url(
    asset_id: UUID,
    body: SignedUrlRequest | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ttl = body.ttl_seconds if body else None
    if ttl is not None and (ttl < 10 or ttl > 3600):
        ttl = 300
    asset, signed_url = create_signed_url_for_asset(db, asset_id, user=user, ttl_seconds=ttl)
    return ok(
        {
            "asset_id": str(asset.id),
            "signed_url": signed_url,
            "original_filename": asset.original_filename,
            "mime_type": asset.mime_type,
            "size_bytes": asset.size_bytes,
        }
    )


@router.get("/signed")
def download_signed_asset(
    token: str = Query(..., min_length=10),
    user: CurrentUser | None = Depends(get_optional_user),
):
    payload = verify_storage_token(token)
    try:
        asset_id = UUID(str(payload["asset_id"]))
    except (KeyError, ValueError) as exc:
        raise ForbiddenError("Invalid signed asset token", code="INVALID_SIGNED_URL") from exc

    if user is None:
        raise UnauthorizedError("Authentication required to access signed asset", code="UNAUTHORIZED")

    with session_as_service_role() as db:
        asset = db.get(FileAsset, asset_id)
        if not asset:
            raise NotFoundError("File asset not found", code="ASSET_NOT_FOUND")
        if not user_can_access_asset(db, user, asset):
            raise ForbiddenError("Access denied to this file asset")
        content = read_asset_bytes(asset)
        safe_name = asset.original_filename.replace('"', "")
        return Response(
            content=content,
            media_type=asset.mime_type,
            headers={
                "Content-Disposition": f'inline; filename="{safe_name}"',
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )
