from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from abc import ABC, abstractmethod
from pathlib import Path
from uuid import UUID, uuid4

import httpx

from app.core.config import settings
from app.core.exceptions import AppError, ForbiddenError, NotFoundError

ALLOWED_BUCKETS = {"reports", "imports", "avatars"}


def sanitize_extension(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    return ext if ext and len(ext) <= 12 and ext[1:].isalnum() else ""


def sign_storage_payload(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(
        settings.STORAGE_SIGNING_SECRET.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_storage_token(token: str) -> dict:
    if not token or "." not in token:
        raise ForbiddenError("Invalid signed storage token", code="INVALID_SIGNED_URL")
    b64_payload, provided_sig = token.rsplit(".", 1)
    expected_sig = hmac.new(
        settings.STORAGE_SIGNING_SECRET.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise ForbiddenError("Signed storage URL signature mismatch", code="INVALID_SIGNED_URL")
    padded = b64_payload + "=" * (-len(b64_payload) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except Exception as exc:
        raise ForbiddenError("Malformed signed storage token", code="INVALID_SIGNED_URL") from exc
    exp = int(payload.get("exp", 0))
    if exp < int(time.time()):
        raise ForbiddenError("Signed storage URL has expired", code="SIGNED_URL_EXPIRED")
    return payload


class StorageProvider(ABC):
    @abstractmethod
    def put_bytes(
        self,
        bucket: str,
        object_key: str,
        data: bytes,
        content_type: str,
    ) -> str:
        raise NotImplementedError

    @abstractmethod
    def get_bytes(self, bucket: str, object_key: str) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def delete_object(self, bucket: str, object_key: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def create_signed_url(
        self,
        asset_id: UUID,
        bucket: str,
        object_key: str,
        ttl_seconds: int | None = None,
    ) -> str:
        raise NotImplementedError


class LocalStorageProvider(StorageProvider):
    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or settings.storage_root).resolve()

    def _resolve_safe_path(self, bucket: str, object_key: str) -> Path:
        if bucket not in ALLOWED_BUCKETS:
            raise AppError("INVALID_BUCKET", f"Unsupported storage bucket: {bucket}", status_code=400)
        clean_key = object_key.lstrip("/").replace("\\", "/")
        if ".." in clean_key.split("/"):
            raise ForbiddenError("Invalid storage object path", code="PATH_TRAVERSAL_BLOCKED")
        bucket_dir = (self.root / bucket).resolve()
        target = (bucket_dir / clean_key).resolve()
        if target != bucket_dir and bucket_dir not in target.parents:
            raise ForbiddenError("Invalid storage object path", code="PATH_TRAVERSAL_BLOCKED")
        return target

    def put_bytes(
        self,
        bucket: str,
        object_key: str,
        data: bytes,
        content_type: str,
    ) -> str:
        target = self._resolve_safe_path(bucket, object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return object_key

    def get_bytes(self, bucket: str, object_key: str) -> bytes:
        target = self._resolve_safe_path(bucket, object_key)
        if not target.is_file():
            raise NotFoundError("Stored file object not found", code="OBJECT_NOT_FOUND")
        return target.read_bytes()

    def delete_object(self, bucket: str, object_key: str) -> None:
        target = self._resolve_safe_path(bucket, object_key)
        if target.is_file():
            target.unlink()

    def create_signed_url(
        self,
        asset_id: UUID,
        bucket: str,
        object_key: str,
        ttl_seconds: int | None = None,
    ) -> str:
        ttl = ttl_seconds or settings.SIGNED_URL_TTL_SECONDS
        payload = {
            "asset_id": str(asset_id),
            "bucket": bucket,
            "path": object_key,
            "exp": int(time.time()) + ttl,
            "nonce": uuid4().hex[:8],
        }
        token = sign_storage_payload(payload)
        return f"{settings.API_V1_PREFIX}/storage/signed?token={token}"


class SupabaseStorageProvider(StorageProvider):
    """Supabase Storage REST adapter (active when STORAGE_PROVIDER=supabase)."""

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
            raise AppError(
                "STORAGE_CONFIG_ERROR",
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required when STORAGE_PROVIDER=supabase",
                status_code=500,
            )
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def put_bytes(self, bucket: str, object_key: str, data: bytes, content_type: str) -> str:
        url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{object_key}"
        resp = httpx.post(url, content=data, headers={**self._headers(content_type), "x-upsert": "true"}, timeout=30.0)
        if resp.status_code >= 400:
            raise AppError("STORAGE_UPLOAD_FAILED", f"Supabase storage upload failed: {resp.text}", status_code=502)
        return object_key

    def get_bytes(self, bucket: str, object_key: str) -> bytes:
        url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{object_key}"
        resp = httpx.get(url, headers=self._headers(), timeout=30.0)
        if resp.status_code == 404:
            raise NotFoundError("Stored file object not found")
        if resp.status_code >= 400:
            raise AppError("STORAGE_READ_FAILED", f"Supabase storage download failed: {resp.text}", status_code=502)
        return resp.content

    def delete_object(self, bucket: str, object_key: str) -> None:
        url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{object_key}"
        httpx.delete(url, headers=self._headers(), timeout=15.0)

    def create_signed_url(
        self,
        asset_id: UUID,
        bucket: str,
        object_key: str,
        ttl_seconds: int | None = None,
    ) -> str:
        ttl = ttl_seconds or settings.SIGNED_URL_TTL_SECONDS
        url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/sign/{bucket}/{object_key}"
        resp = httpx.post(url, json={"expiresIn": ttl}, headers=self._headers("application/json"), timeout=15.0)
        if resp.status_code >= 400:
            raise AppError("STORAGE_SIGN_FAILED", f"Supabase signed URL generation failed: {resp.text}", status_code=502)
        signed_path = resp.json().get("signedURL", "")
        if signed_path.startswith("http"):
            return signed_path
        return f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1{signed_path}"


def get_storage_provider() -> StorageProvider:
    if settings.STORAGE_PROVIDER.lower() == "supabase":
        return SupabaseStorageProvider()
    return LocalStorageProvider()
