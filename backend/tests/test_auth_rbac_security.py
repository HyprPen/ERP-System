from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.main import app
from tests.conftest import (
    DEV_PASSWORD,
    SEED_DEPT_CSE_ID,
    SEED_EXAM_MAY25_ID,
    SEED_ROLES,
    SEED_STUDENT1_ID,
    SEED_USERS,
    find_outbox_entries_for,
    login_via_api,
)


def test_health_and_security_headers(client: TestClient, role_headers: dict[str, dict[str, str]]) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "healthy"
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    me_resp = client.get("/api/v1/auth/me", headers=role_headers["student1"])
    assert me_resp.status_code == 200
    assert me_resp.headers.get("Cache-Control") == "no-store"

    res_resp = client.get("/api/v1/results", headers=role_headers["student1"])
    assert res_resp.status_code == 200
    assert res_resp.headers.get("Cache-Control") == "no-store"


def test_login_me_refresh_logout_and_invalid_credentials() -> None:
    with TestClient(app) as c:
        bad_resp = c.post(
            "/api/v1/auth/login",
            json={"email": "student1@campuscore.edu", "password": "WrongPassword!1"},
        )
        assert bad_resp.status_code == 401

        data, headers = login_via_api(c, "student1@campuscore.edu", DEV_PASSWORD)
        assert data["token_type"] == "bearer"
        assert "Student" in data["user"]["roles"]

        me = c.get("/api/v1/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["data"]["email"] == "student1@campuscore.edu"

        # Clear cookies to test pure JSON refresh_token flow (cookie refresh with Origin is tested separately)
        c.cookies.clear()

        # Refresh rotation
        ref_resp = c.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": data["refresh_token"]},
        )
        assert ref_resp.status_code == 200, ref_resp.text
        ref_data = ref_resp.json()["data"]
        assert ref_data["access_token"]
        assert ref_data["refresh_token"] != data["refresh_token"]

        c.cookies.clear()

        # Reusing rotated refresh token must fail
        reuse_resp = c.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": data["refresh_token"]},
        )
        assert reuse_resp.status_code == 401

        # Logout revokes current refresh token
        out_resp = c.post(
            "/api/v1/auth/logout",
            json={"refresh_token": ref_data["refresh_token"]},
            headers={"Authorization": f"Bearer {ref_data['access_token']}"},
        )
        assert out_resp.status_code == 200

        c.cookies.clear()

        post_logout_ref = c.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": ref_data["refresh_token"]},
        )
        assert post_logout_ref.status_code == 401


def test_self_registration_rejects_privilege_escalation_and_verifies_via_outbox(
    client: TestClient,
) -> None:
    unique = uuid4().hex[:8]
    # Attempt to inject role / roles / student_id / institution_id / non-student account_type
    for payload in [
        {
            "email": f"esc1_{unique}@campuscore.edu",
            "password": "StrongPass#2026",
            "full_name": "Escalation Tester",
            "role": "Super Administrator",
        },
        {
            "email": f"esc2_{unique}@campuscore.edu",
            "password": "StrongPass#2026",
            "full_name": "Escalation Tester 2",
            "roles": ["Super Administrator"],
        },
        {
            "email": f"esc3_{unique}@campuscore.edu",
            "password": "StrongPass#2026",
            "full_name": "Escalation Tester 3",
            "role_id": str(SEED_ROLES["Super Administrator"]),
        },
        {
            "email": f"esc4_{unique}@campuscore.edu",
            "password": "StrongPass#2026",
            "full_name": "Escalation Tester 4",
            "student_id": str(SEED_STUDENT1_ID),
        },
        {
            "email": f"esc5_{unique}@campuscore.edu",
            "password": "StrongPass#2026",
            "full_name": "Escalation Tester 5",
            "account_type": "Super Administrator",
        },
    ]:
        r = client.post("/api/v1/auth/register", json=payload)
        assert r.status_code in (403, 422), f"Expected 403/422 for {payload}, got {r.status_code}: {r.text}"

    # Valid Student self-registration
    reg_email = f"newstudent_{unique}@campuscore.edu"
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": reg_email,
            "password": "NewUser#2026",
            "full_name": "New Synthetic Student",
            "phone": "+91-9876500001",
            "account_type": "Student",
        },
    )
    assert reg_resp.status_code == 201, reg_resp.text
    reg_data = reg_resp.json()["data"]
    assert reg_data["user"]["roles"] == ["Student"]
    assert reg_data["user"]["email_verified"] is False
    assert "token" not in reg_data

    # Inspect local_outbox for verification token
    verify_emails = find_outbox_entries_for(reg_email, template="verify_email")
    assert verify_emails, "Expected verification email in local_outbox"
    verify_token = verify_emails[0]["payload"]["token"]

    ver_resp = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver_resp.status_code == 200, ver_resp.text

    # Reusing verification token fails
    ver_again = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver_again.status_code == 422

    # Login, profile update, password change, forgot-password, reset-password
    login_data, user_headers = login_via_api(client, reg_email, "NewUser#2026")
    assert login_data["user"]["email_verified"] is True

    prof_patch = client.patch(
        "/api/v1/auth/profile",
        headers=user_headers,
        json={"full_name": "Updated Synthetic Student", "preferred_theme": "dark"},
    )
    assert prof_patch.status_code == 200
    assert prof_patch.json()["data"]["full_name"] == "Updated Synthetic Student"
    assert prof_patch.json()["data"]["preferred_theme"] == "dark"

    pw_change = client.post(
        "/api/v1/auth/password",
        headers=user_headers,
        json={"current_password": "NewUser#2026", "new_password": "ChangedPass#2026"},
    )
    assert pw_change.status_code == 200

    # Forgot password: enumeration-safe 200 for nonexistent & existing email
    unknown_fp = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": f"does_not_exist_{unique}@campuscore.edu"},
    )
    known_fp = client.post("/api/v1/auth/forgot-password", json={"email": reg_email})
    assert unknown_fp.status_code == 200
    assert known_fp.status_code == 200
    assert unknown_fp.json()["data"]["message"] == known_fp.json()["data"]["message"]
    assert "token" not in known_fp.json()["data"]

    reset_emails = find_outbox_entries_for(reg_email, template="password_reset")
    assert reset_emails, "Expected password reset email in local_outbox"
    reset_token = reset_emails[0]["payload"]["token"]

    reset_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "ResetPass#2026"},
    )
    assert reset_resp.status_code == 200

    # Login with new password works; old password fails
    bad_old = client.post(
        "/api/v1/auth/login",
        json={"email": reg_email, "password": "ChangedPass#2026"},
    )
    assert bad_old.status_code == 401
    new_login, _ = login_via_api(client, reg_email, "ResetPass#2026")
    assert new_login["user"]["email"] == reg_email


def test_college_admin_cannot_assign_superadmin_or_self_assign_roles(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    admin_h = role_headers["admin"]
    super_h = role_headers["superadmin"]
    student1_pid = str(SEED_USERS["student1"]["profile_id"])
    admin_pid = str(SEED_USERS["admin"]["profile_id"])
    super_pid = str(SEED_USERS["superadmin"]["profile_id"])

    # College Administrator cannot create a Super Administrator user
    unique = uuid4().hex[:8]
    create_sa = client.post(
        "/api/v1/admin/users",
        headers=admin_h,
        json={
            "email": f"blocked_sa_{unique}@campuscore.edu",
            "password": "Password#2026",
            "full_name": "Blocked SA",
            "role_name": "Super Administrator",
        },
    )
    assert create_sa.status_code == 403

    # College Administrator cannot assign Super Administrator role to another user
    assign_sa = client.post(
        f"/api/v1/admin/users/{student1_pid}/roles",
        headers=admin_h,
        json={"role_name": "Super Administrator"},
    )
    assert assign_sa.status_code == 403

    # College Administrator cannot modify or deactivate Super Administrator account
    patch_sa = client.patch(
        f"/api/v1/admin/users/{super_pid}",
        headers=admin_h,
        json={"full_name": "Tampered"},
    )
    assert patch_sa.status_code == 403

    del_sa = client.delete(f"/api/v1/admin/users/{super_pid}", headers=admin_h)
    assert del_sa.status_code == 403

    # Self-role-assignment blocked for non-Super Administrator
    self_assign = client.post(
        f"/api/v1/admin/users/{admin_pid}/roles",
        headers=admin_h,
        json={"role_name": "Examination Controller"},
    )
    assert self_assign.status_code == 403

    # College Administrator cannot revoke Super Administrator role
    sa_detail = client.get(f"/api/v1/admin/users/{super_pid}", headers=super_h).json()["data"]
    sa_user_role_id = sa_detail["roles"][0]["user_role_id"]
    revoke_sa = client.delete(
        f"/api/v1/admin/users/{super_pid}/roles/{sa_user_role_id}",
        headers=admin_h,
    )
    assert revoke_sa.status_code == 403


def test_auditor_read_only_and_all_eight_roles_rbac_boundaries(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    # Verify all 8 roles resolve cleanly via /auth/me
    expected_roles = {
        "superadmin": "Super Administrator",
        "admin": "College Administrator",
        "controller": "Examination Controller",
        "hod.cse": "Department HOD",
        "faculty.cse": "Faculty",
        "student1": "Student",
        "guardian1": "Guardian",
        "auditor": "Auditor",
    }
    for key, role_name in expected_roles.items():
        r = client.get("/api/v1/auth/me", headers=role_headers[key])
        assert r.status_code == 200
        assert role_name in r.json()["data"]["roles"]

    # Auditor can read audit logs and records, but is blocked from ALL mutations
    auditor_h = role_headers["auditor"]
    assert client.get("/api/v1/admin/audit-logs", headers=auditor_h).status_code == 200
    assert client.get("/api/v1/students", headers=auditor_h).status_code == 200
    assert client.get("/api/v1/results", headers=auditor_h).status_code == 200

    mutation_probes = [
        ("POST", "/api/v1/academic/departments", {"code": "AUD", "name": "Auditor Dept"}),
        ("POST", "/api/v1/admin/users", {"email": "x@y.com", "password": "Password#2026", "full_name": "X"}),
        ("POST", "/api/v1/students", {
            "student_uid": "U", "registration_number": "R", "roll_number": "RN",
            "full_name": "N", "email": "n@y.com", "department_id": str(SEED_DEPT_CSE_ID),
            "program_id": str(SEED_ROLES["Student"]), "academic_year_id": str(SEED_DEPT_CSE_ID),
            "current_semester_id": str(SEED_DEPT_CSE_ID), "batch_id": str(SEED_DEPT_CSE_ID),
        }),
        ("POST", "/api/v1/results/calculate", {"exam_id": str(SEED_EXAM_MAY25_ID)}),
        ("POST", "/api/v1/results/lifecycle/publish", {"exam_id": str(SEED_EXAM_MAY25_ID)}),
        ("POST", "/api/v1/reports/generate", {"template_type": "EXAM_STATISTICS", "exam_id": str(SEED_EXAM_MAY25_ID)}),
        ("POST", "/api/v1/rankings/compute", {"academic_year_id": str(SEED_DEPT_CSE_ID)}),
    ]
    for method, path, body in mutation_probes:
        resp = client.request(method, path, headers=auditor_h, json=body)
        assert resp.status_code == 403, f"Auditor mutation {method} {path} returned {resp.status_code}"

    # Non-admin/non-auditor blocked from audit logs
    for denied_key in ("controller", "hod.cse", "faculty.cse", "student1", "guardian1"):
        r = client.get("/api/v1/admin/audit-logs", headers=role_headers[denied_key])
        assert r.status_code == 403

    # Faculty & HOD blocked from publishing results
    for denied_key in ("faculty.cse", "hod.cse", "student1", "guardian1"):
        r = client.post(
            "/api/v1/results/lifecycle/publish",
            headers=role_headers[denied_key],
            json={"exam_id": str(SEED_EXAM_MAY25_ID)},
        )
        assert r.status_code == 403


def test_cookie_csrf_origin_validation() -> None:
    with TestClient(app) as c:
        login_resp = c.post(
            "/api/v1/auth/login",
            json={"email": "student1@campuscore.edu", "password": DEV_PASSWORD},
        )
        assert login_resp.status_code == 200
        assert "cc_access_token" in c.cookies

        # Cookie-authenticated state-changing request WITHOUT Origin/Referer -> 403
        no_origin = c.patch(
            "/api/v1/auth/profile",
            json={"preferred_theme": "dark"},
        )
        assert no_origin.status_code == 403
        assert no_origin.json()["error"]["code"] == "CSRF_ORIGIN_MISMATCH"

        # Untrusted Origin -> 403
        bad_origin = c.patch(
            "/api/v1/auth/profile",
            headers={"Origin": "https://evil.example.com"},
            json={"preferred_theme": "dark"},
        )
        assert bad_origin.status_code == 403

        # Trusted Origin -> 200
        good_origin = c.patch(
            "/api/v1/auth/profile",
            headers={"Origin": "http://127.0.0.1:3000"},
            json={"preferred_theme": "system"},
        )
        assert good_origin.status_code == 200


def test_auth_rate_limiting_returns_429_with_retry_after(client: TestClient) -> None:
    rate_limiter.reset()
    limit = settings.RATE_LIMIT_AUTH_PER_MIN
    assert limit >= 1

    try:
        for i in range(limit):
            r = client.post(
                "/api/v1/auth/forgot-password",
                json={"email": f"ratelimit_{i}@campuscore.edu"},
            )
            assert r.status_code == 200, f"Unexpected status at attempt {i + 1}: {r.status_code}"

        blocked = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "ratelimit_over@campuscore.edu"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "RATE_LIMITED"
        retry_after = blocked.headers.get("Retry-After")
        assert retry_after is not None and int(retry_after) >= 1
    finally:
        rate_limiter.reset()
