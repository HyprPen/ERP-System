from __future__ import annotations

import json
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import settings
from app.core.database import (
    SessionLocal,
    check_db_connectivity,
    session_as_anon,
    session_as_authenticated,
    session_as_service_role,
)
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token
from app.main import app

DEV_PASSWORD = "CampusCore#2026"

SEED_INSTITUTION_ID = UUID("10000000-0000-4000-8000-000000000001")

SEED_ROLES = {
    "Super Administrator": UUID("20000000-0000-4000-8000-000000000001"),
    "College Administrator": UUID("20000000-0000-4000-8000-000000000002"),
    "Examination Controller": UUID("20000000-0000-4000-8000-000000000003"),
    "Department HOD": UUID("20000000-0000-4000-8000-000000000004"),
    "Faculty": UUID("20000000-0000-4000-8000-000000000005"),
    "Student": UUID("20000000-0000-4000-8000-000000000006"),
    "Guardian": UUID("20000000-0000-4000-8000-000000000007"),
    "Auditor": UUID("20000000-0000-4000-8000-000000000008"),
}

SEED_USERS: dict[str, dict[str, Any]] = {
    "superadmin": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000001"),
        "email": "superadmin@campuscore.edu",
        "role": "Super Administrator",
    },
    "admin": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000002"),
        "email": "admin@campuscore.edu",
        "role": "College Administrator",
    },
    "controller": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000003"),
        "email": "controller@campuscore.edu",
        "role": "Examination Controller",
    },
    "hod.cse": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000004"),
        "email": "hod.cse@campuscore.edu",
        "role": "Department HOD",
    },
    "faculty.cse": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000005"),
        "email": "faculty.cse@campuscore.edu",
        "role": "Faculty",
    },
    "student1": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000006"),
        "email": "student1@campuscore.edu",
        "role": "Student",
        "student_id": UUID("71000000-0000-4000-8000-000000000001"),
    },
    "student2": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000007"),
        "email": "student2@campuscore.edu",
        "role": "Student",
        "student_id": UUID("71000000-0000-4000-8000-000000000002"),
    },
    "student3": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000008"),
        "email": "student3@campuscore.edu",
        "role": "Student",
        "student_id": UUID("71000000-0000-4000-8000-000000000003"),
    },
    "student4.ece": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000009"),
        "email": "student4.ece@campuscore.edu",
        "role": "Student",
        "student_id": UUID("71000000-0000-4000-8000-000000000004"),
    },
    "guardian1": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000010"),
        "email": "guardian1@campuscore.edu",
        "role": "Guardian",
    },
    "auditor": {
        "profile_id": UUID("30000000-0000-4000-8000-000000000011"),
        "email": "auditor@campuscore.edu",
        "role": "Auditor",
    },
}

SEED_DEPT_CSE_ID = UUID("40000000-0000-4000-8000-000000000001")
SEED_DEPT_ECE_ID = UUID("40000000-0000-4000-8000-000000000002")

SEED_PROG_BTECH_CSE_ID = UUID("41000000-0000-4000-8000-000000000001")
SEED_PROG_MTECH_CSE_ID = UUID("41000000-0000-4000-8000-000000000002")
SEED_PROG_BTECH_ECE_ID = UUID("41000000-0000-4000-8000-000000000003")

SEED_AY_2024_ID = UUID("42000000-0000-4000-8000-000000000001")
SEED_AY_2025_ID = UUID("42000000-0000-4000-8000-000000000002")

SEED_SEM_1_ID = UUID("43000000-0000-4000-8000-000000000001")
SEED_SEM_2_ID = UUID("43000000-0000-4000-8000-000000000002")
SEED_SEM_3_ID = UUID("43000000-0000-4000-8000-000000000003")
SEED_SEM_4_ID = UUID("43000000-0000-4000-8000-000000000004")

SEED_BATCH_CSE_2024_ID = UUID("44000000-0000-4000-8000-000000000001")
SEED_BATCH_ECE_2024_ID = UUID("44000000-0000-4000-8000-000000000002")
SEED_SECTION_CSE_A_ID = UUID("45000000-0000-4000-8000-000000000001")
SEED_SECTION_ECE_A_ID = UUID("45000000-0000-4000-8000-000000000003")

SEED_FACULTY_CSE_ID = UUID("70000000-0000-4000-8000-000000000001")
SEED_STUDENT1_ID = UUID("71000000-0000-4000-8000-000000000001")
SEED_STUDENT2_ID = UUID("71000000-0000-4000-8000-000000000002")
SEED_STUDENT3_ID = UUID("71000000-0000-4000-8000-000000000003")
SEED_STUDENT4_ECE_ID = UUID("71000000-0000-4000-8000-000000000004")

SEED_SCHEME_UG_ID = UUID("60000000-0000-4000-8000-000000000001")
SEED_SCHEME_PG_ID = UUID("60000000-0000-4000-8000-000000000002")

SEED_COURSE_CS201_ID = UUID("46000000-0000-4000-8000-000000000001")
SEED_COURSE_CS301_ID = UUID("46000000-0000-4000-8000-000000000005")
SEED_COURSE_EC301_ID = UUID("46000000-0000-4000-8000-000000000009")

SEED_OFFERING_CSE_CS301_ID = UUID("47000000-0000-4000-8000-000000000005")
SEED_OFFERING_CSE_CS302_ID = UUID("47000000-0000-4000-8000-000000000006")
SEED_OFFERING_ECE_EC301_ID = UUID("47000000-0000-4000-8000-000000000009")

SEED_EXAM_MAY25_ID = UUID("80000000-0000-4000-8000-000000000001")
SEED_PUB_MAY25_ID = UUID("84000000-0000-4000-8000-000000000001")
SEED_RESULT_MAY25_S1_ID = UUID("85000000-0000-4000-8000-000000000001")
SEED_RESULT_MAY25_S2_ID = UUID("85000000-0000-4000-8000-000000000002")
SEED_RESULT_MAY25_S3_ID = UUID("85000000-0000-4000-8000-000000000003")
SEED_RANKING_MAY25_ID = UUID("87000000-0000-4000-8000-000000000001")

SEED_EXAM_DEC25_ID = UUID("90000000-0000-4000-8000-000000000001")
SEED_COMP_DEC25_CS301_IA_ID = UUID("91000000-0000-4000-8000-000000000001")
SEED_COMP_DEC25_CS301_END_ID = UUID("91000000-0000-4000-8000-000000000002")
SEED_COMP_DEC25_EC301_IA_ID = UUID("91000000-0000-4000-8000-000000000009")
SEED_REG_DEC25_S1_CS301_ID = UUID("92000000-0000-4000-8000-000000000001")
SEED_REG_DEC25_S4_EC301_ID = UUID("92000000-0000-4000-8000-000000000013")


def _ensure_local_postgres() -> None:
    try:
        if check_db_connectivity():
            return
    except Exception:
        pass

    repo_root = Path(__file__).resolve().parents[2]
    pg_script = repo_root / "scripts" / "pg-local.ps1"
    if pg_script.is_file():
        subprocess.run(
            ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(pg_script), "ensure"],
            check=False,
            capture_output=True,
            text=True,
        )
    assert check_db_connectivity(), (
        "PostgreSQL is not reachable at DATABASE_URL. "
        "Run scripts/pg-local.ps1 ensure or scripts/db-reset.ps1 first."
    )


@pytest.fixture(scope="session", autouse=True)
def verify_db_session() -> Generator[None, None, None]:
    _ensure_local_postgres()
    yield


@pytest.fixture(autouse=True)
def reset_rate_limiter_state() -> Generator[None, None, None]:
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture(scope="module")
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client


def make_bearer_headers(user_key: str) -> dict[str, str]:
    info = SEED_USERS[user_key]
    token = create_access_token(info["profile_id"], info["email"])
    return {"Authorization": f"Bearer {token}"}


def login_via_api(
    client: TestClient, email: str, password: str = DEV_PASSWORD
) -> tuple[dict[str, Any], dict[str, str]]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
    body = resp.json()["data"]
    return body, {"Authorization": f"Bearer {body['access_token']}"}


@pytest.fixture(scope="session")
def role_headers() -> dict[str, dict[str, str]]:
    return {key: make_bearer_headers(key) for key in SEED_USERS}


@contextmanager
def rls_authenticated_session(user_key: str):
    info = SEED_USERS[user_key]
    claims = {
        "sub": str(info["profile_id"]),
        "email": info["email"],
        "role": "authenticated",
        "aud": "authenticated",
    }
    with session_as_authenticated(claims) as db:
        yield db


@contextmanager
def rls_anon_session():
    with session_as_anon() as db:
        yield db


@contextmanager
def rls_service_session():
    with session_as_service_role() as db:
        yield db


def find_outbox_entries_for(email: str, template: str | None = None) -> list[dict[str, Any]]:
    outbox_dir = settings.outbox_root
    if not outbox_dir.is_dir():
        return []
    matches: list[dict[str, Any]] = []
    for path in sorted(outbox_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("to", "").lower() == email.lower():
            if template is None or data.get("template") == template:
                matches.append(data)
    return matches


def wait_for_async_job(
    client: TestClient, headers: dict[str, str], job_id: str
) -> dict[str, Any]:
    """Fetch async job status (FastAPI TestClient executes BackgroundTasks synchronously)."""
    resp = client.get(f"/api/v1/reports/jobs/{job_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def db_role_info() -> tuple[bool, bool, str]:
    db = SessionLocal()
    try:
        row = db.execute(
            text(
                "SELECT rolsuper, rolbypassrls, rolname FROM pg_roles WHERE rolname = current_user"
            )
        ).first()
        assert row is not None
        return bool(row[0]), bool(row[1]), str(row[2])
    finally:
        db.close()
