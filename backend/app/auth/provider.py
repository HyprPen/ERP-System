from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppError, ConflictError, UnauthorizedError
from app.core.models import AuthUser, Profile
from app.core.security import hash_password, verify_password


class AuthProvider(ABC):
    @abstractmethod
    def authenticate(self, db: Session, email: str, password: str) -> AuthUser:
        raise NotImplementedError

    @abstractmethod
    def create_identity(
        self,
        db: Session,
        email: str,
        password: str,
        full_name: str,
        email_verified: bool = False,
    ) -> AuthUser:
        raise NotImplementedError

    @abstractmethod
    def update_password(self, db: Session, user_id: UUID, new_password: str) -> None:
        raise NotImplementedError


class LocalAuthProvider(AuthProvider):
    def authenticate(self, db: Session, email: str, password: str) -> AuthUser:
        normalized_email = email.strip().lower()
        auth_user = db.scalar(select(AuthUser).where(AuthUser.email == normalized_email))
        if not auth_user or not verify_password(password, auth_user.encrypted_password):
            raise UnauthorizedError("Invalid email or password", code="INVALID_CREDENTIALS")
        return auth_user

    def create_identity(
        self,
        db: Session,
        email: str,
        password: str,
        full_name: str,
        email_verified: bool = False,
    ) -> AuthUser:
        normalized_email = email.strip().lower()
        existing = db.scalar(select(AuthUser).where(AuthUser.email == normalized_email))
        if existing:
            raise ConflictError("An account with this email already exists", code="EMAIL_EXISTS")
        existing_profile = db.scalar(select(Profile).where(Profile.email == normalized_email))
        if existing_profile:
            raise ConflictError("An account with this email already exists", code="EMAIL_EXISTS")

        now = datetime.now(timezone.utc)
        auth_user = AuthUser(
            email=normalized_email,
            encrypted_password=hash_password(password),
            email_confirmed_at=now if email_verified else None,
            raw_app_meta_data={"provider": "email"},
            raw_user_meta_data={"full_name": full_name.strip()},
        )
        db.add(auth_user)
        db.flush()
        return auth_user

    def update_password(self, db: Session, user_id: UUID, new_password: str) -> None:
        auth_user = db.get(AuthUser, user_id)
        if not auth_user:
            raise UnauthorizedError("Account identity not found", code="IDENTITY_NOT_FOUND")
        auth_user.encrypted_password = hash_password(new_password)
        db.flush()


class SupabaseAuthProvider(AuthProvider):
    """Supabase GoTrue Auth REST adapter (active when AUTH_PROVIDER=supabase)."""

    def _service_headers(self) -> dict[str, str]:
        if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
            raise AppError(
                "AUTH_CONFIG_ERROR",
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required when AUTH_PROVIDER=supabase",
                status_code=500,
            )
        return {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": "application/json",
        }

    def authenticate(self, db: Session, email: str, password: str) -> AuthUser:
        url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/token?grant_type=password"
        resp = httpx.post(
            url,
            json={"email": email.strip().lower(), "password": password},
            headers={"apikey": settings.SUPABASE_ANON_KEY, "Content-Type": "application/json"},
            timeout=15.0,
        )
        if resp.status_code >= 400:
            raise UnauthorizedError("Invalid email or password", code="INVALID_CREDENTIALS")
        user_id = UUID(resp.json()["user"]["id"])
        auth_user = db.get(AuthUser, user_id)
        if not auth_user:
            raise UnauthorizedError("Auth identity missing locally", code="IDENTITY_NOT_FOUND")
        return auth_user

    def create_identity(
        self,
        db: Session,
        email: str,
        password: str,
        full_name: str,
        email_verified: bool = False,
    ) -> AuthUser:
        url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/admin/users"
        resp = httpx.post(
            url,
            json={
                "email": email.strip().lower(),
                "password": password,
                "email_confirm": email_verified,
                "user_metadata": {"full_name": full_name.strip()},
            },
            headers=self._service_headers(),
            timeout=15.0,
        )
        if resp.status_code == 422 or "already" in resp.text.lower():
            raise ConflictError("An account with this email already exists", code="EMAIL_EXISTS")
        if resp.status_code >= 400:
            raise AppError("AUTH_PROVIDER_ERROR", f"Supabase user creation failed: {resp.text}", status_code=502)
        user_id = UUID(resp.json()["id"])
        auth_user = db.get(AuthUser, user_id)
        if not auth_user:
            raise AppError("AUTH_SYNC_ERROR", "Supabase user was not synced to auth.users", status_code=500)
        return auth_user

    def update_password(self, db: Session, user_id: UUID, new_password: str) -> None:
        url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/admin/users/{user_id}"
        resp = httpx.put(
            url,
            json={"password": new_password},
            headers=self._service_headers(),
            timeout=15.0,
        )
        if resp.status_code >= 400:
            raise AppError("AUTH_PROVIDER_ERROR", f"Supabase password update failed: {resp.text}", status_code=502)


def get_auth_provider() -> AuthProvider:
    if settings.AUTH_PROVIDER.lower() == "supabase":
        return SupabaseAuthProvider()
    return LocalAuthProvider()
