from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.core.models import FileAsset, Result, Student
from app.core.security import CurrentUser
from app.storage.provider import ALLOWED_BUCKETS, get_storage_provider, sanitize_extension


def save_file_asset(
    db: Session,
    *,
    institution_id: UUID,
    bucket: str,
    original_filename: str,
    mime_type: str,
    data: bytes,
    owner_profile_id: UUID | None,
    visibility: str = "PRIVATE",
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    subfolder: str | None = None,
) -> FileAsset:
    if bucket not in ALLOWED_BUCKETS:
        raise ValueError(f"Invalid bucket: {bucket}")
    ext = sanitize_extension(original_filename)
    key_prefix = f"{subfolder.strip('/')}/" if subfolder else ""
    storage_path = f"{key_prefix}{uuid4()}{ext}"
    checksum = hashlib.sha256(data).hexdigest()

    provider = get_storage_provider()
    provider.put_bytes(bucket, storage_path, data, mime_type)

    asset = FileAsset(
        institution_id=institution_id,
        bucket=bucket,
        storage_path=f"{bucket}/{storage_path}",
        original_filename=Path(original_filename).name or f"file{ext}",
        mime_type=mime_type,
        size_bytes=len(data),
        checksum_sha256=checksum,
        visibility=visibility,
        owner_profile_id=owner_profile_id,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    db.add(asset)
    db.flush()
    return asset


def _extract_bucket_and_key(asset: FileAsset) -> tuple[str, str]:
    prefix = f"{asset.bucket}/"
    key = asset.storage_path[len(prefix):] if asset.storage_path.startswith(prefix) else asset.storage_path
    return asset.bucket, key


def user_can_access_asset(db: Session, user: CurrentUser, asset: FileAsset) -> bool:
    if user.is_super_admin() or user.is_college_admin() or user.is_exam_controller() or user.is_auditor():
        return True
    if asset.owner_profile_id == user.profile_id:
        return True
    if user.is_hod() and asset.visibility == "INSTITUTION":
        return True
    if asset.visibility == "INSTITUTION" and asset.bucket == "reports" and asset.entity_type in {"MERIT_LIST", "EXAM_STATISTICS"}:
        return True
    if asset.entity_type == "STUDENT" and asset.entity_id is not None:
        if user.student_id == asset.entity_id or asset.entity_id in user.guardian_student_ids:
            return True
        if user.is_hod() and user.hod_department_ids:
            student_dept_id = db.scalar(
                select(Student.department_id).where(Student.id == asset.entity_id)
            )
            if student_dept_id and student_dept_id in user.hod_department_ids:
                return True
    if asset.entity_type == "RESULT" and asset.entity_id is not None:
        res = db.scalar(select(Result).where(Result.id == asset.entity_id))
        if res and res.is_published:
            if user.student_id == res.student_id or res.student_id in user.guardian_student_ids:
                return True
    return False


def create_signed_url_for_asset(
    db: Session,
    asset_id: UUID,
    user: CurrentUser | None = None,
    ttl_seconds: int | None = None,
) -> tuple[FileAsset, str]:
    asset = db.get(FileAsset, asset_id)
    if not asset:
        raise NotFoundError("File asset not found", code="ASSET_NOT_FOUND")
    if user is not None and not user_can_access_asset(db, user, asset):
        raise ForbiddenError("You do not have permission to access this file asset")
    bucket, key = _extract_bucket_and_key(asset)
    provider = get_storage_provider()
    url = provider.create_signed_url(asset.id, bucket, key, ttl_seconds=ttl_seconds)
    return asset, url


def validate_image_magic_bytes(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise ValidationAppError(
        "Uploaded file content does not match a valid PNG, JPEG, or WEBP image",
        code="INVALID_IMAGE_FILE",
    )


def read_asset_bytes(asset: FileAsset) -> bytes:
    bucket, key = _extract_bucket_and_key(asset)
    provider = get_storage_provider()
    return provider.get_bytes(bucket, key)
