from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "CampusCore API"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = (
        "postgresql+psycopg://campuscore_app:campuscore_app_dev@127.0.0.1:54322/campuscore"
    )

    AUTH_PROVIDER: str = "local"
    STORAGE_PROVIDER: str = "local"
    EMAIL_PROVIDER: str = "local_outbox"

    JWT_SECRET: str = "dev-campuscore-jwt-secret-change-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    STORAGE_SIGNING_SECRET: str = "dev-campuscore-storage-signing-secret-change-me"
    SIGNED_URL_TTL_SECONDS: int = 300

    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    LOCAL_STORAGE_DIR: str = ".local_storage"
    LOCAL_OUTBOX_DIR: str = ".local_outbox"

    CORS_ORIGINS: list[str] = [
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ]

    RATE_LIMIT_AUTH_PER_MIN: int = 15
    RATE_LIMIT_HEAVY_PER_MIN: int = 30
    RATE_LIMIT_ENABLED: bool = True
    TRUST_PROXY_HEADERS: bool = False

    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                return [str(v).strip() for v in parsed if str(v).strip()]
            return [v.strip() for v in raw.split(",") if v.strip()]
        return ["http://127.0.0.1:3000", "http://localhost:3000"]

    @property
    def allowed_origins(self) -> list[str]:
        return self.CORS_ORIGINS

    @property
    def storage_root(self) -> Path:
        p = Path(self.LOCAL_STORAGE_DIR)
        return p if p.is_absolute() else (BACKEND_ROOT / p)

    @property
    def outbox_root(self) -> Path:
        p = Path(self.LOCAL_OUTBOX_DIR)
        return p if p.is_absolute() else (BACKEND_ROOT / p)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
