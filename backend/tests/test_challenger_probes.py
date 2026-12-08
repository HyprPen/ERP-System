from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token
from app.main import app
from app.ranking.service import _CandidateRow, assign_ranks
from app.results.engine import (
    ComponentMarkInput,
    GradeBandSpec,
    GradeSchemeSpec,
    HistoricalAttempt,
    SubjectCalculationInput,
    compute_student_exam_result,
    compute_subject_result,
    quantize_decimal,
)
from app.storage.provider import sign_storage_payload
from tests.conftest import (
    DEV_PASSWORD,
    SEED_AY_2024_ID,
    SEED_AY_2025_ID,
    SEED_BATCH_CSE_2024_ID,
    SEED_COMP_DEC25_CS301_IA_ID,
    SEED_COURSE_CS301_ID,
    SEED_DEPT_CSE_ID,
    SEED_DEPT_ECE_ID,
    SEED_EXAM_MAY25_ID,
    SEED_FACULTY_CSE_ID,
    SEED_INSTITUTION_ID,
    SEED_OFFERING_CSE_CS301_ID,
    SEED_OFFERING_ECE_EC301_ID,
    SEED_PROG_BTECH_CSE_ID,
    SEED_PROG_BTECH_ECE_ID,
    SEED_REG_DEC25_S4_EC301_ID,
    SEED_RESULT_MAY25_S1_ID,
    SEED_RESULT_MAY25_S2_ID,
    SEED_SEM_2_ID,
    SEED_SEM_3_ID,
    SEED_STUDENT1_ID,
    SEED_STUDENT2_ID,
    SEED_STUDENT3_ID,
    SEED_STUDENT4_ECE_ID,
    SEED_USERS,
    find_outbox_entries_for,
    rls_authenticated_session,
    rls_service_session,
    wait_for_async_job,
)


def _ug_scheme(rounding_scale: int = 2) -> GradeSchemeSpec:
    return GradeSchemeSpec(
        scheme_id=None,
        version=1,
        rounding_scale=rounding_scale,
        pass_percentage=Decimal("40.00"),
        bands=[
            GradeBandSpec(Decimal("90.00"), Decimal("100.00"), "O", Decimal("10.00"), True, 1),
            GradeBandSpec(Decimal("80.00"), Decimal("89.99"), "A+", Decimal("9.00"), True, 2),
            GradeBandSpec(Decimal("70.00"), Decimal("79.99"), "A", Decimal("8.00"), True, 3),
            GradeBandSpec(Decimal("60.00"), Decimal("69.99"), "B+", Decimal("7.00"), True, 4),
            GradeBandSpec(Decimal("50.00"), Decimal("59.99"), "B", Decimal("6.00"), True, 5),
            GradeBandSpec(Decimal("45.00"), Decimal("49.99"), "C", Decimal("5.00"), True, 6),
            GradeBandSpec(Decimal("40.00"), Decimal("44.99"), "P", Decimal("4.00"), True, 7),
            GradeBandSpec(Decimal("0.00"), Decimal("39.99"), "F", Decimal("0.00"), False, 8),
        ],
    )


def _create_temp_exam_with_single_comp(
    client: TestClient,
    ctrl_h: dict[str, str],
    *,
    max_marks: str = "100.00",
    passing_marks: str = "40.00",
) -> tuple[str, str, dict[str, str]]:
    tag = uuid4().hex[:6].upper()
    ex_resp = client.post(
        "/api/v1/exams",
        headers=ctrl_h,
        json={
            "name": f"Probe Exam {tag}",
            "exam_code": f"PRB-{tag}",
            "exam_type": "SPECIAL",
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_3_ID),
            "department_id": str(SEED_DEPT_CSE_ID),
            "program_id": str(SEED_PROG_BTECH_CSE_ID),
            "status": "MARKS_ENTRY",
        },
    )
    assert ex_resp.status_code == 201, ex_resp.text
    exam_id = ex_resp.json()["data"]["id"]

    comps_resp = client.post(
        f"/api/v1/exams/{exam_id}/components",
        headers=ctrl_h,
        json={
            "components": [
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "component_type": "MID_SEMESTER",
                    "name": "Assessment",
                    "max_marks": max_marks,
                    "passing_marks": passing_marks,
                    "weight_percentage": "100.00",
                    "assigned_faculty_id": str(SEED_FACULTY_CSE_ID),
                    "display_order": 1,
                }
            ]
        },
    )
    assert comps_resp.status_code == 201, comps_resp.text
    comp_id = comps_resp.json()["data"][0]["id"]

    reg_resp = client.post(
        f"/api/v1/exams/{exam_id}/registrations",
        headers=ctrl_h,
        json={"auto_sync": True, "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
    )
    assert reg_resp.status_code == 201, reg_resp.text
    reg_by_stu = {r["student_id"]: r["id"] for r in reg_resp.json()["data"]["registrations"]}
    return exam_id, comp_id, reg_by_stu


# =============================================================================
# 1. Result Engine, Boundary & Ranking Probes
# =============================================================================


def test_engine_rounding_half_up_zero_credit_and_mixed_absent_components() -> None:
    scheme = _ug_scheme(rounding_scale=2)
    now = datetime.now(timezone.utc)

    # 39.995% (79.99/200) -> ROUND_HALF_UP to 40.00 -> PASS ('P')
    # 39.994% (79.988/200) -> ROUND_HALF_UP to 39.99 -> FAIL ('F')
    pass_boundary = compute_subject_result(
        SubjectCalculationInput(
            course_offering_id=uuid4(),
            course_id=uuid4(),
            course_code="B1",
            course_title="Boundary Pass",
            credits=Decimal("4.00"),
            exam_registration_id=uuid4(),
            registration_status="REGISTERED",
            is_eligible=True,
            components=[
                ComponentMarkInput(
                    uuid4(),
                    "END_SEMESTER",
                    "EndSem",
                    Decimal("200.00"),
                    Decimal("0.00"),
                    Decimal("100.00"),
                    True,
                    Decimal("79.99"),
                    False,
                    True,
                )
            ],
        ),
        scheme,
    )
    assert pass_boundary.weighted_percentage == Decimal("40.00")
    assert pass_boundary.subject_status == "PASS"
    assert pass_boundary.grade_letter == "P"

    fail_boundary = compute_subject_result(
        SubjectCalculationInput(
            course_offering_id=uuid4(),
            course_id=uuid4(),
            course_code="B2",
            course_title="Boundary Fail",
            credits=Decimal("4.00"),
            exam_registration_id=uuid4(),
            registration_status="REGISTERED",
            is_eligible=True,
            components=[
                ComponentMarkInput(
                    uuid4(),
                    "END_SEMESTER",
                    "EndSem",
                    Decimal("1000.00"),
                    Decimal("0.00"),
                    Decimal("100.00"),
                    True,
                    Decimal("399.94"),
                    False,
                    True,
                )
            ],
        ),
        scheme,
    )
    assert fail_boundary.weighted_percentage == Decimal("39.99")
    assert fail_boundary.subject_status == "FAIL"
    assert fail_boundary.grade_letter == "F"

    # Zero-credit course avoids ZeroDivisionError and returns SGPA/CGPA 0.00
    zero_credit_subj = SubjectCalculationInput(
        course_offering_id=uuid4(),
        course_id=uuid4(),
        course_code="AUDIT0",
        course_title="Mandatory Audit",
        credits=Decimal("0.00"),
        exam_registration_id=uuid4(),
        registration_status="REGISTERED",
        is_eligible=True,
        components=[
            ComponentMarkInput(
                uuid4(),
                "END_SEMESTER",
                "EndSem",
                Decimal("100"),
                Decimal("40"),
                Decimal("100"),
                True,
                Decimal("85"),
                False,
                True,
            )
        ],
    )
    zero_res = compute_student_exam_result(
        [zero_credit_subj],
        scheme,
        current_ay_start_date=date(2025, 8, 1),
        current_semester_number=3,
        current_calculated_at=now,
    )
    assert zero_res.credits_attempted == Decimal("0.00")
    assert zero_res.credits_earned == Decimal("0.00")
    assert zero_res.sgpa == Decimal("0.00")
    assert zero_res.cgpa == Decimal("0.00")
    assert zero_res.result_status == "PASS"

    # Mixed absent + present components:
    # (a) Absent mandatory component + present component -> FAIL (not ABSENT)
    mixed_mandatory_absent = compute_subject_result(
        SubjectCalculationInput(
            course_offering_id=uuid4(),
            course_id=uuid4(),
            course_code="M1",
            course_title="Mixed Mandatory Absent",
            credits=Decimal("4.00"),
            exam_registration_id=uuid4(),
            registration_status="REGISTERED",
            is_eligible=True,
            components=[
                ComponentMarkInput(uuid4(), "INTERNAL_ASSESSMENT", "IA", Decimal("30"), Decimal("12"), Decimal("30"), True, Decimal("28"), False, True),
                ComponentMarkInput(uuid4(), "END_SEMESTER", "End", Decimal("70"), Decimal("28"), Decimal("70"), True, None, True, True),
            ],
        ),
        scheme,
    )
    assert mixed_mandatory_absent.subject_status == "FAIL"
    assert mixed_mandatory_absent.is_backlog is True

    # (b) Absent non-mandatory component + passing mandatory component -> PASS
    mixed_optional_absent = compute_subject_result(
        SubjectCalculationInput(
            course_offering_id=uuid4(),
            course_id=uuid4(),
            course_code="M2",
            course_title="Mixed Optional Absent",
            credits=Decimal("4.00"),
            exam_registration_id=uuid4(),
            registration_status="REGISTERED",
            is_eligible=True,
            components=[
                ComponentMarkInput(uuid4(), "INTERNAL_ASSESSMENT", "IA", Decimal("30"), Decimal("12"), Decimal("30"), False, None, True, True),
                ComponentMarkInput(uuid4(), "END_SEMESTER", "End", Decimal("70"), Decimal("28"), Decimal("70"), True, Decimal("60"), False, True),
            ],
        ),
        scheme,
    )
    assert mixed_optional_absent.subject_status == "PASS"
    assert mixed_optional_absent.weighted_percentage == Decimal("60.00")
    assert mixed_optional_absent.grade_letter == "B+"

    # (c) Missing mark record: mandatory -> INCOMPLETE; non-mandatory -> evaluated as 0
    missing_mandatory = compute_subject_result(
        SubjectCalculationInput(
            course_offering_id=uuid4(),
            course_id=uuid4(),
            course_code="M3",
            course_title="Missing Mandatory",
            credits=Decimal("4.00"),
            exam_registration_id=uuid4(),
            registration_status="REGISTERED",
            is_eligible=True,
            components=[
                ComponentMarkInput(uuid4(), "INTERNAL_ASSESSMENT", "IA", Decimal("30"), Decimal("12"), Decimal("30"), True, Decimal("25"), False, True),
                ComponentMarkInput(uuid4(), "END_SEMESTER", "End", Decimal("70"), Decimal("28"), Decimal("70"), True, None, False, False),
            ],
        ),
        scheme,
    )
    assert missing_mandatory.subject_status == "INCOMPLETE"

    assert quantize_decimal(Decimal("44.995"), 2) == Decimal("45.00")


def test_ranking_tie_breakers_and_non_pass_status_exclusions(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    # 1. Pure assign_ranks tie-breaker verification when SGPA ties and percentage partially breaks ties
    class _Stu:
        def __init__(self, roll: str) -> None:
            self.roll_number = roll

    class _Res:
        pass

    cands = [
        _CandidateRow(_Stu("R01"), _Res(), Decimal("9.00"), Decimal("85.00"), {}),
        _CandidateRow(_Stu("R02"), _Res(), Decimal("9.00"), Decimal("84.00"), {}),
        _CandidateRow(_Stu("R03"), _Res(), Decimal("9.00"), Decimal("84.00"), {}),
        _CandidateRow(_Stu("R04"), _Res(), Decimal("8.00"), Decimal("75.00"), {}),
    ]
    comp = assign_ranks(cands, "COMPETITION")
    assert [(c.student.roll_number, pos, tie) for c, pos, tie in comp] == [
        ("R01", 1, 3),
        ("R02", 1, 3),
        ("R03", 1, 3),
        ("R04", 4, 1),
    ]
    dense = assign_ranks(cands, "DENSE")
    assert [(c.student.roll_number, pos) for c, pos, _ in dense] == [
        ("R01", 1),
        ("R02", 1),
        ("R03", 1),
        ("R04", 2),
    ]
    sec = assign_ranks(cands, "SECONDARY_PERCENTAGE")
    assert [(c.student.roll_number, pos, tie) for c, pos, tie in sec] == [
        ("R01", 1, 1),
        ("R02", 2, 2),
        ("R03", 2, 2),
        ("R04", 4, 1),
    ]

    # 2. Live API ranking excludes WITHHELD, INCOMPLETE, FAIL, ABSENT, and unpublished results
    ctrl_h = role_headers["controller"]
    hod_h = role_headers["hod.cse"]
    fac_h = role_headers["faculty.cse"]

    exam_id, comp_id, reg_by_stu = _create_temp_exam_with_single_comp(client, ctrl_h)
    # student1=90 (PASS), student2=NULL (missing -> INCOMPLETE), student3=80 (but mark reg WITHHELD)
    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={
                "exam_id": exam_id,
                "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                "entries": [
                    {
                        "exam_registration_id": reg_by_stu[str(SEED_STUDENT1_ID)],
                        "exam_component_id": comp_id,
                        "marks_obtained": "90.00",
                        "is_absent": False,
                    },
                    {
                        "exam_registration_id": reg_by_stu[str(SEED_STUDENT3_ID)],
                        "exam_component_id": comp_id,
                        "marks_obtained": "80.00",
                        "is_absent": False,
                    },
                ],
            },
        ).status_code
        == 200
    )
    with rls_service_session() as sdb:
        sdb.execute(
            text("UPDATE public.exam_registrations SET registration_status = 'WITHHELD' WHERE id = :rid"),
            {"rid": reg_by_stu[str(SEED_STUDENT3_ID)]},
        )
    assert client.post("/api/v1/marks/submit", headers=fac_h, json={"exam_id": exam_id}).status_code == 200
    assert client.post("/api/v1/marks/verify", headers=hod_h, json={"exam_id": exam_id}).status_code == 200
    calc = client.post("/api/v1/results/calculate", headers=ctrl_h, json={"exam_id": exam_id})
    assert calc.status_code == 200, calc.text

    # Preview includes only student1 (PASS), excludes student2 (INCOMPLETE) and student3 (WITHHELD)
    prev_rank = client.post(
        "/api/v1/rankings/compute",
        headers=ctrl_h,
        json={
            "exam_id": exam_id,
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_3_ID),
            "scope_type": "DEPARTMENT",
            "scope_id": str(SEED_DEPT_CSE_ID),
            "preview": True,
        },
    )
    assert prev_rank.status_code == 201, prev_rank.text
    entries = prev_rank.json()["data"]["entries"]
    assert len(entries) == 1
    assert entries[0]["student_id"] == str(SEED_STUDENT1_ID)


# =============================================================================
# 2. Direct PostgreSQL RLS, Immutability, Pool Hygiene & Token/Upload Probes
# =============================================================================


def test_student_and_guardian_direct_pg_rls_isolation() -> None:
    with rls_authenticated_session("student1") as db:
        assert db.execute(text("SELECT count(*) FROM public.marks")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM public.marks_change_history")).scalar_one() == 0
        assert (
            db.execute(
                text("SELECT count(*) FROM public.results WHERE student_id != :sid"),
                {"sid": str(SEED_STUDENT1_ID)},
            ).scalar_one()
            == 0
        )
        assert (
            db.execute(
                text("SELECT count(*) FROM public.results WHERE is_published = false")
            ).scalar_one()
            == 0
        )
        assert (
            db.execute(
                text("SELECT count(*) FROM public.notifications WHERE recipient_profile_id != :pid"),
                {"pid": str(SEED_USERS["student1"]["profile_id"])},
            ).scalar_one()
            == 0
        )

    # Unverified guardian link must NOT expose student2 to guardian1 under RLS
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL ROLE service_role"))
        link_id = uuid4()
        db.execute(
            text(
                """
                INSERT INTO public.student_guardians (id, student_id, guardian_profile_id, relationship, is_verified)
                VALUES (:id, :sid, :gid, 'GUARDIAN', false)
                """
            ),
            {
                "id": str(link_id),
                "sid": str(SEED_STUDENT2_ID),
                "gid": str(SEED_USERS["guardian1"]["profile_id"]),
            },
        )
        db.execute(text("SET LOCAL ROLE authenticated"))
        g_claims = json.dumps(
            {
                "sub": str(SEED_USERS["guardian1"]["profile_id"]),
                "email": SEED_USERS["guardian1"]["email"],
                "role": "authenticated",
                "aud": "authenticated",
            }
        )
        db.execute(text("SELECT set_config('request.jwt.claims', :c, true)"), {"c": g_claims})
        seen_ids = db.execute(text("SELECT id FROM public.students ORDER BY roll_number")).scalars().all()
        assert seen_ids == [SEED_STUDENT1_ID]
    finally:
        db.rollback()
        db.close()


def test_published_result_immutability_and_pool_reset_hygiene() -> None:
    with rls_service_session() as db:
        # 1. Direct UPDATE of published result without app.allow_published_revision fails
        db.execute(text("SAVEPOINT sp_upd_no_flag"))
        with pytest.raises((ProgrammingError, DBAPIError)):
            db.execute(
                text("UPDATE public.results SET percentage = 99.99 WHERE id = :rid"),
                {"rid": str(SEED_RESULT_MAY25_S1_ID)},
            )
        db.execute(text("ROLLBACK TO SAVEPOINT sp_upd_no_flag"))

        # 2. Sneaking SGPA change while setting ARCHIVED fails
        db.execute(text("SAVEPOINT sp_arch_sneak"))
        with pytest.raises((ProgrammingError, DBAPIError)):
            db.execute(
                text("UPDATE public.results SET lifecycle_status = 'ARCHIVED', sgpa = 10.00 WHERE id = :rid"),
                {"rid": str(SEED_RESULT_MAY25_S1_ID)},
            )
        db.execute(text("ROLLBACK TO SAVEPOINT sp_arch_sneak"))

        # 3. Direct DELETE of published result fails
        db.execute(text("SAVEPOINT sp_del_pub"))
        with pytest.raises((ProgrammingError, DBAPIError)):
            db.execute(
                text("DELETE FROM public.results WHERE id = :rid"),
                {"rid": str(SEED_RESULT_MAY25_S1_ID)},
            )
        db.execute(text("ROLLBACK TO SAVEPOINT sp_del_pub"))

        # 4. Simulate setting app.allow_published_revision inside transaction
        db.execute(text("SELECT set_config('app.allow_published_revision', 'true', true)"))

    # Verify next pooled checkout resets role, claims, and allow_published_revision
    db_next = SessionLocal()
    try:
        cur_user = db_next.execute(text("SELECT current_user")).scalar_one()
        claims_val = db_next.execute(text("SELECT COALESCE(current_setting('request.jwt.claims', true), '')")).scalar_one()
        rev_flag = db_next.execute(text("SELECT COALESCE(current_setting('app.allow_published_revision', true), '')")).scalar_one()
        assert cur_user == "campuscore_app"
        assert claims_val == ""
        assert rev_flag == ""
    finally:
        db_next.close()


def test_password_reset_token_replay_signed_url_tamper_and_upload_limits(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    unique = uuid4().hex[:8]
    email = f"tokprobe_{unique}@campuscore.edu"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "TokProbe#2026",
            "full_name": "Token Probe User",
            "account_type": "Student",
        },
    )
    assert reg.status_code == 201, reg.text

    assert client.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    reset_emails = find_outbox_entries_for(email, template="password_reset")
    assert reset_emails
    reset_token = reset_emails[0]["payload"]["token"]

    # First password reset succeeds
    r1 = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "TokProbeNew#2026"},
    )
    assert r1.status_code == 200

    # Replay of same password reset token must be rejected
    r2 = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "TokProbeReplay#2026"},
    )
    assert r2.status_code == 422
    assert r2.json()["error"]["code"] == "INVALID_RESET_TOKEN"

    # Signed URL expired / malformed token rejection
    expired = sign_storage_payload({"asset_id": str(uuid4()), "exp": int(time.time()) - 5})
    assert client.get(f"/api/v1/storage/signed?token={expired}").status_code == 403
    assert client.get("/api/v1/storage/signed?token=not_a_valid_signed_token").status_code == 403

    # Upload limits: marks import (.txt, empty, >10MB)
    fac_h = role_headers["faculty.cse"]
    bad_ext = client.post(
        "/api/v1/marks/import/upload",
        headers=fac_h,
        data={"exam_id": str(SEED_EXAM_MAY25_ID), "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
        files={"file": ("evil.txt", b"a,b\n1,2\n", "text/plain")},
    )
    assert bad_ext.status_code == 422

    empty_csv = client.post(
        "/api/v1/marks/import/upload",
        headers=fac_h,
        data={"exam_id": str(SEED_EXAM_MAY25_ID), "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty_csv.status_code == 422

    oversize_csv = client.post(
        "/api/v1/marks/import/upload",
        headers=fac_h,
        data={"exam_id": str(SEED_EXAM_MAY25_ID), "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
        files={"file": ("big.csv", b"A,B\n" + (b"1,2\n" * (3 * 1024 * 1024)), "text/csv")},
    )
    assert oversize_csv.status_code == 422

    # Upload limits: avatar/photo (.svg, bad MIME, empty, >2MB -> 413)
    s1_h = role_headers["student1"]
    assert (
        client.post(
            "/api/v1/auth/profile/avatar",
            headers=s1_h,
            files={"file": ("pic.svg", b"<svg/>", "image/svg+xml")},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/profile/avatar",
            headers=s1_h,
            files={"file": ("pic.png", b"data", "application/javascript")},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/profile/avatar",
            headers=s1_h,
            files={"file": ("pic.png", b"", "image/png")},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/auth/profile/avatar",
            headers=s1_h,
            files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + (b"0" * (2 * 1024 * 1024 + 10)), "image/png")},
        ).status_code
        == 413
    )


# =============================================================================
# 3. Regression Tests Expecting Pending Fixes from Implementer
# =============================================================================


def test_regression_engine_rounding_scale_gt_2_boundary_lookup(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 2 MAJOR-4): rounding_scale > 2 (e.g. 3) must not raise ValueError/500 at 89.995%."""
    scheme_3 = _ug_scheme(rounding_scale=3)
    subj = SubjectCalculationInput(
        course_offering_id=uuid4(),
        course_id=uuid4(),
        course_code="CS999",
        course_title="Boundary Scale 3",
        credits=Decimal("4.00"),
        exam_registration_id=uuid4(),
        registration_status="REGISTERED",
        is_eligible=True,
        components=[
            ComponentMarkInput(
                uuid4(),
                "END_SEMESTER",
                "Theory",
                Decimal("200.00"),
                Decimal("80.00"),
                Decimal("100.00"),
                True,
                Decimal("179.99"),
                False,
                True,
            )
        ],
    )
    res = compute_subject_result(subj, scheme_3)
    assert res.weighted_percentage == Decimal("89.995")
    assert res.subject_status == "PASS"
    assert res.grade_letter in {"A+", "O"}

    # Also verify via FastAPI /results/preview with rounding_scale=3
    ctrl_h = role_headers["controller"]
    fac_h = role_headers["faculty.cse"]
    tag = uuid4().hex[:6].upper()
    scheme_resp = client.post(
        "/api/v1/grade-schemes",
        headers=ctrl_h,
        json={
            "name": f"Scale3 {tag}",
            "code": f"SC3-{tag}",
            "rounding_scale": 3,
            "pass_percentage": "40.00",
            "bands": [
                {"min_percentage": "90.00", "max_percentage": "100.00", "grade_letter": "O", "grade_point": "10.00", "is_pass": True, "display_order": 1},
                {"min_percentage": "80.00", "max_percentage": "89.99", "grade_letter": "A+", "grade_point": "9.00", "is_pass": True, "display_order": 2},
                {"min_percentage": "40.00", "max_percentage": "79.99", "grade_letter": "P", "grade_point": "6.00", "is_pass": True, "display_order": 3},
                {"min_percentage": "0.00", "max_percentage": "39.99", "grade_letter": "F", "grade_point": "0.00", "is_pass": False, "display_order": 4},
            ],
        },
    )
    assert scheme_resp.status_code == 201, scheme_resp.text
    scheme_id = scheme_resp.json()["data"]["id"]

    exam_id, comp_id, reg_by_stu = _create_temp_exam_with_single_comp(
        client, ctrl_h, max_marks="200.00", passing_marks="80.00"
    )
    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={
                "exam_id": exam_id,
                "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                "entries": [
                    {
                        "exam_registration_id": reg_by_stu[str(SEED_STUDENT1_ID)],
                        "exam_component_id": comp_id,
                        "marks_obtained": "179.99",
                        "is_absent": False,
                    }
                ],
            },
        ).status_code
        == 200
    )
    prev = client.post(
        "/api/v1/results/preview",
        headers=ctrl_h,
        json={"exam_id": exam_id, "grade_scheme_id": scheme_id},
    )
    assert prev.status_code == 200, prev.text


def test_regression_cgpa_dedup_preserves_prior_pass_when_later_attempt_fails() -> None:
    """PENDING FIX: A later failed/absent improvement attempt across semesters must not erase an earlier PASS."""
    scheme = _ug_scheme()
    cid = uuid4()
    now = datetime.now(timezone.utc)
    hist_pass = [
        HistoricalAttempt(
            course_id=cid,
            academic_year_start_date=date(2024, 8, 1),
            semester_number=1,
            calculated_at=now - timedelta(days=180),
            credits=Decimal("4.00"),
            grade_point=Decimal("8.00"),
            subject_status="PASS",
        )
    ]
    curr_fail = SubjectCalculationInput(
        course_offering_id=uuid4(),
        course_id=cid,
        course_code="CS201",
        course_title="Data Structures",
        credits=Decimal("4.00"),
        exam_registration_id=uuid4(),
        registration_status="REGISTERED",
        is_eligible=True,
        components=[
            ComponentMarkInput(
                uuid4(),
                "END_SEMESTER",
                "EndSem",
                Decimal("100"),
                Decimal("40"),
                Decimal("100"),
                True,
                Decimal("20"),
                False,
                True,
            )
        ],
    )
    calc = compute_student_exam_result(
        [curr_fail],
        scheme,
        current_ay_start_date=date(2025, 8, 1),
        current_semester_number=3,
        current_calculated_at=now,
        historical_attempts=hist_pass,
    )
    assert calc.cgpa == Decimal("8.00")


def test_regression_faculty_rls_blocks_cross_offering_component_mismatch() -> None:
    """PENDING FIX (Shard 1 MAJOR-2): is_registration_in_faculty_scope must bind ec to er offering/exam."""
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL ROLE authenticated"))
        fac_claims = json.dumps(
            {
                "sub": str(SEED_USERS["faculty.cse"]["profile_id"]),
                "email": SEED_USERS["faculty.cse"]["email"],
                "role": "authenticated",
                "aud": "authenticated",
            }
        )
        db.execute(text("SELECT set_config('request.jwt.claims', :c, true)"), {"c": fac_claims})

        in_scope = db.execute(
            text("SELECT public.is_registration_in_faculty_scope(:reg_id, :comp_id)"),
            {
                "reg_id": str(SEED_REG_DEC25_S4_EC301_ID),
                "comp_id": str(SEED_COMP_DEC25_CS301_IA_ID),
            },
        ).scalar_one()
        assert in_scope is False

        db.execute(text("SAVEPOINT sp_mismatch_mark"))
        with pytest.raises((ProgrammingError, DBAPIError)):
            db.execute(
                text(
                    """
                    INSERT INTO public.marks (id, exam_registration_id, exam_component_id, marks_obtained, is_absent, workflow_status, entered_by)
                    VALUES (:id, :reg_id, :comp_id, 22.00, false, 'DRAFT', :uid)
                    """
                ),
                {
                    "id": str(uuid4()),
                    "reg_id": str(SEED_REG_DEC25_S4_EC301_ID),
                    "comp_id": str(SEED_COMP_DEC25_CS301_IA_ID),
                    "uid": str(SEED_USERS["faculty.cse"]["profile_id"]),
                },
            )
        db.execute(text("ROLLBACK TO SAVEPOINT sp_mismatch_mark"))
    finally:
        db.rollback()
        db.close()


def test_regression_hod_can_upload_and_view_dept_student_photo(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 1 MAJOR-1): HOD CSE must be able to upload & fetch photos for CSE students with profile_id."""
    hod_h = role_headers["hod.cse"]
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    with rls_service_session() as sdb:
        orig_photo_id = sdb.execute(
            text("SELECT photo_file_id FROM public.students WHERE id = :sid"),
            {"sid": str(SEED_STUDENT1_ID)},
        ).scalar_one()
    try:
        up = client.post(
            f"/api/v1/students/{SEED_STUDENT1_ID}/photo",
            headers=hod_h,
            files={"file": ("hod_upload.png", png_bytes, "image/png")},
        )
        assert up.status_code == 200, up.text
        get_r = client.get(f"/api/v1/students/{SEED_STUDENT1_ID}/photo", headers=hod_h)
        assert get_r.status_code == 200, get_r.text
    finally:
        with rls_service_session() as sdb:
            sdb.execute(
                text("UPDATE public.students SET photo_file_id = :pid WHERE id = :sid"),
                {"pid": orig_photo_id, "sid": str(SEED_STUDENT1_ID)},
            )


def test_regression_profiles_rls_blocks_direct_sensitive_column_update() -> None:
    """PENDING FIX (Shard 1 MINOR-2): profiles_update_self must block direct SQL modification of status/email_verified/institution_id."""
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL ROLE authenticated"))
        s1_claims = json.dumps(
            {
                "sub": str(SEED_USERS["student1"]["profile_id"]),
                "email": SEED_USERS["student1"]["email"],
                "role": "authenticated",
                "aud": "authenticated",
            }
        )
        db.execute(text("SELECT set_config('request.jwt.claims', :c, true)"), {"c": s1_claims})
        with pytest.raises((ProgrammingError, DBAPIError)):
            db.execute(
                text("UPDATE public.profiles SET status = 'SUSPENDED', email_verified = false WHERE id = :id"),
                {"id": str(SEED_USERS["student1"]["profile_id"])},
            )
    finally:
        db.rollback()
        db.close()


def test_regression_hod_ranking_entries_rls_matches_ranking_runs_preview() -> None:
    """PENDING FIX (Shard 2 MINOR-3): HOD should be allowed by ranking_entries_manage RLS for own DEPT preview run."""
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL ROLE authenticated"))
        hod_claims = json.dumps(
            {
                "sub": str(SEED_USERS["hod.cse"]["profile_id"]),
                "email": SEED_USERS["hod.cse"]["email"],
                "role": "authenticated",
                "aud": "authenticated",
            }
        )
        db.execute(text("SELECT set_config('request.jwt.claims', :c, true)"), {"c": hod_claims})
        run_id = uuid4()
        db.execute(
            text(
                """
                INSERT INTO public.ranking_runs (id, institution_id, academic_year_id, scope_type, scope_id, criteria, tie_break_policy, is_preview, is_official, computed_by)
                VALUES (:id, :inst, :ay, 'DEPARTMENT', :dept, 'SGPA', 'COMPETITION', true, false, :uid)
                """
            ),
            {
                "id": str(run_id),
                "inst": str(SEED_INSTITUTION_ID),
                "ay": str(SEED_AY_2025_ID),
                "dept": str(SEED_DEPT_CSE_ID),
                "uid": str(SEED_USERS["hod.cse"]["profile_id"]),
            },
        )
        db.execute(
            text(
                """
                INSERT INTO public.ranking_entries (id, ranking_run_id, student_id, rank_position, score_value, tie_count)
                VALUES (:id, :rid, :sid, 1, 9.50, 1)
                """
            ),
            {"id": str(uuid4()), "rid": str(run_id), "sid": str(SEED_STUDENT1_ID)},
        )
    finally:
        db.rollback()
        db.close()


def test_regression_student_guardian_blocked_from_unpublished_marksheet_by_exam_id(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 2 MAJOR-1): Student/Guardian requesting INDIVIDUAL_MARKSHEET by exam_id for an unpublished exam must be 403."""
    ctrl_h = role_headers["controller"]
    hod_h = role_headers["hod.cse"]
    fac_h = role_headers["faculty.cse"]
    s1_h = role_headers["student1"]
    g1_h = role_headers["guardian1"]

    exam_id, comp_id, reg_by_stu = _create_temp_exam_with_single_comp(client, ctrl_h)
    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={
                "exam_id": exam_id,
                "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                "entries": [
                    {
                        "exam_registration_id": reg_by_stu[str(SEED_STUDENT1_ID)],
                        "exam_component_id": comp_id,
                        "marks_obtained": "81.00",
                        "is_absent": False,
                    }
                ],
            },
        ).status_code
        == 200
    )
    assert client.post("/api/v1/marks/submit", headers=fac_h, json={"exam_id": exam_id}).status_code == 200
    assert client.post("/api/v1/marks/verify", headers=hod_h, json={"exam_id": exam_id}).status_code == 200
    assert client.post("/api/v1/results/calculate", headers=ctrl_h, json={"exam_id": exam_id}).status_code == 200

    s1_req = client.post(
        "/api/v1/reports/generate",
        headers=s1_h,
        json={"template_type": "INDIVIDUAL_MARKSHEET", "exam_id": exam_id},
    )
    assert s1_req.status_code == 403, f"Expected 403 for student unpublished exam marksheet, got {s1_req.status_code}"

    g1_req = client.post(
        "/api/v1/reports/generate",
        headers=g1_h,
        json={
            "template_type": "INDIVIDUAL_MARKSHEET",
            "exam_id": exam_id,
            "student_id": str(SEED_STUDENT1_ID),
        },
    )
    assert g1_req.status_code == 403, f"Expected 403 for guardian unpublished exam marksheet, got {g1_req.status_code}"


def test_regression_faculty_and_hod_report_export_scoping(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 2 MAJOR-2): Faculty and HOD must be scoped in /reports/generate, /export-csv, /export-xlsx."""
    fac_h = role_headers["faculty.cse"]
    hod_h = role_headers["hod.cse"]

    # Faculty blocked from arbitrary student marksheet and unassigned ECE offering CSV/XLSX export
    r_fac_ms = client.post(
        "/api/v1/reports/generate",
        headers=fac_h,
        json={"template_type": "INDIVIDUAL_MARKSHEET", "result_id": str(SEED_RESULT_MAY25_S2_ID)},
    )
    assert r_fac_ms.status_code == 403

    r_fac_csv = client.post(
        "/api/v1/reports/export-csv",
        headers=fac_h,
        json={"export_scope": "MARKS", "course_offering_id": str(SEED_OFFERING_ECE_EC301_ID)},
    )
    assert r_fac_csv.status_code == 403

    r_fac_xlsx = client.post(
        "/api/v1/reports/export-xlsx",
        headers=fac_h,
        json={"export_scope": "RESULTS", "department_id": str(SEED_DEPT_ECE_ID)},
    )
    assert r_fac_xlsx.status_code == 403

    # HOD CSE blocked from ECE student transcript / marksheet when department_id is omitted
    r_hod_ece = client.post(
        "/api/v1/reports/generate",
        headers=hod_h,
        json={"template_type": "SEMESTER_TRANSCRIPT", "student_id": str(SEED_STUDENT4_ECE_ID)},
    )
    assert r_hod_ece.status_code == 403


def test_regression_faculty_blocked_from_result_lifecycle_submit(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 2 MAJOR-3): Faculty must not transition result_publications via /results/lifecycle/submit."""
    ctrl_h = role_headers["controller"]
    fac_h = role_headers["faculty.cse"]
    exam_id, comp_id, reg_by_stu = _create_temp_exam_with_single_comp(client, ctrl_h)
    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={
                "exam_id": exam_id,
                "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                "entries": [
                    {
                        "exam_registration_id": reg_by_stu[str(SEED_STUDENT1_ID)],
                        "exam_component_id": comp_id,
                        "marks_obtained": "75.00",
                        "is_absent": False,
                    }
                ],
            },
        ).status_code
        == 200
    )
    assert client.post("/api/v1/marks/submit", headers=fac_h, json={"exam_id": exam_id}).status_code == 200
    fac_sub = client.post(
        "/api/v1/results/lifecycle/submit",
        headers=fac_h,
        json={"exam_id": exam_id},
    )
    assert fac_sub.status_code == 403


def test_regression_marks_correct_blocked_on_published_result(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 2 MINOR-1): POST /api/v1/marks/correct must reject marks belonging to a PUBLISHED result."""
    ctrl_h = role_headers["controller"]
    hod_h = role_headers["hod.cse"]
    fac_h = role_headers["faculty.cse"]

    exam_id, comp_id, reg_by_stu = _create_temp_exam_with_single_comp(client, ctrl_h)
    reg1_id = reg_by_stu[str(SEED_STUDENT1_ID)]
    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={
                "exam_id": exam_id,
                "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                "entries": [
                    {
                        "exam_registration_id": reg1_id,
                        "exam_component_id": comp_id,
                        "marks_obtained": "75.00",
                        "is_absent": False,
                    }
                ],
            },
        ).status_code
        == 200
    )
    assert client.post("/api/v1/marks/submit", headers=fac_h, json={"exam_id": exam_id}).status_code == 200
    assert client.post("/api/v1/marks/verify", headers=hod_h, json={"exam_id": exam_id}).status_code == 200
    calc = client.post("/api/v1/results/calculate", headers=ctrl_h, json={"exam_id": exam_id})
    pub_id = calc.json()["data"]["publication"]["id"]
    assert client.post("/api/v1/results/lifecycle/approve", headers=ctrl_h, json={"publication_id": pub_id}).status_code == 200
    assert client.post("/api/v1/results/lifecycle/publish", headers=ctrl_h, json={"publication_id": pub_id}).status_code == 200

    corr = client.post(
        "/api/v1/marks/correct",
        headers=ctrl_h,
        json={
            "exam_registration_id": reg1_id,
            "exam_component_id": comp_id,
            "marks_obtained": "92.00",
            "reason": "Attempted direct marks correction after result publication",
        },
    )
    assert corr.status_code in (409, 422), f"Expected 409/422, got {corr.status_code}: {corr.text}"


def test_regression_revaluation_apply_handles_is_absent_null_marks(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 2 MINOR-4): apply_revaluation must accept is_absent=True with marks_obtained=None without InvalidOperation."""
    ctrl_h = role_headers["controller"]
    hod_h = role_headers["hod.cse"]
    fac_h = role_headers["faculty.cse"]
    s1_h = role_headers["student1"]

    exam_id, comp_id, reg_by_stu = _create_temp_exam_with_single_comp(client, ctrl_h)
    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={
                "exam_id": exam_id,
                "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                "entries": [
                    {
                        "exam_registration_id": reg_by_stu[str(SEED_STUDENT1_ID)],
                        "exam_component_id": comp_id,
                        "marks_obtained": "70.00",
                        "is_absent": False,
                    }
                ],
            },
        ).status_code
        == 200
    )
    assert client.post("/api/v1/marks/submit", headers=fac_h, json={"exam_id": exam_id}).status_code == 200
    assert client.post("/api/v1/marks/verify", headers=hod_h, json={"exam_id": exam_id}).status_code == 200
    calc = client.post("/api/v1/results/calculate", headers=ctrl_h, json={"exam_id": exam_id}).json()["data"]
    pub_id = calc["publication"]["id"]
    res_id = calc["results"][0]["id"]
    assert client.post("/api/v1/results/lifecycle/approve", headers=ctrl_h, json={"publication_id": pub_id}).status_code == 200
    assert client.post("/api/v1/results/lifecycle/publish", headers=ctrl_h, json={"publication_id": pub_id}).status_code == 200

    res_detail = client.get(f"/api/v1/results/{res_id}", headers=s1_h).json()["data"]
    rs_id = res_detail["subjects"][0]["id"]
    rev = client.post(
        "/api/v1/revaluations",
        headers=s1_h,
        json={
            "result_id": res_id,
            "result_subject_id": rs_id,
            "request_type": "CORRECTION",
            "reason": "Attendance sheet indicates absent status.",
        },
    )
    assert rev.status_code == 201, rev.text
    rev_id = rev.json()["data"]["id"]

    app_rev = client.post(
        f"/api/v1/revaluations/{rev_id}/approve",
        headers=ctrl_h,
        json={
            "reviewer_remarks": "Confirmed absent from attendance register.",
            "revised_marks_payload": {
                "exam_component_id": comp_id,
                "marks_obtained": None,
                "is_absent": True,
            },
        },
    )
    assert app_rev.status_code == 200

    apply_r = client.post(
        f"/api/v1/revaluations/{rev_id}/apply",
        headers=ctrl_h,
        json={"reason": "Apply confirmed absent status."},
    )
    assert apply_r.status_code == 200, apply_r.text
    assert apply_r.json()["data"]["result"]["result_status"] == "ABSENT"


def test_regression_unauthenticated_signed_url_rejected(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 1 MINOR-1): Private signed storage URL must require authentication/authorization."""
    s1_h = role_headers["student1"]
    gen_r = client.post(
        "/api/v1/reports/generate",
        headers=s1_h,
        json={"template_type": "INDIVIDUAL_MARKSHEET", "result_id": str(SEED_RESULT_MAY25_S1_ID)},
    )
    assert gen_r.status_code == 202
    job = wait_for_async_job(client, s1_h, gen_r.json()["data"]["job_id"])
    anon_dl = client.get(job["signed_url"])
    assert anon_dl.status_code in (401, 403)


def test_regression_csrf_origin_enforced_on_refresh_cookie_only() -> None:
    """PENDING FIX (Shard 1 MINOR-4): Cookie-only POST /api/v1/auth/refresh without Origin/Referer must be blocked by CSRF middleware."""
    with TestClient(app) as c:
        lr = c.post(
            "/api/v1/auth/login",
            json={"email": "student1@campuscore.edu", "password": DEV_PASSWORD},
        )
        assert lr.status_code == 200
        c.cookies.delete("cc_access_token")
        resp = c.post("/api/v1/auth/refresh")
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "CSRF_ORIGIN_MISMATCH"


def test_regression_concurrent_marks_import_commit_single_winner(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Challenger Concurrency): Concurrent commits on same batch updating DRAFT marks must allow only 1 winner (200) and reject duplicate (409)."""
    ctrl_h = role_headers["controller"]
    fac_h = role_headers["faculty.cse"]

    exam_id, comp_id, reg_by_stu = _create_temp_exam_with_single_comp(client, ctrl_h)
    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={
                "exam_id": exam_id,
                "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                "entries": [
                    {
                        "exam_registration_id": reg_by_stu[sid],
                        "exam_component_id": comp_id,
                        "marks_obtained": "50.00",
                        "is_absent": False,
                    }
                    for sid in (str(SEED_STUDENT1_ID), str(SEED_STUDENT2_ID), str(SEED_STUDENT3_ID))
                ],
            },
        ).status_code
        == 200
    )

    csv_bytes = b"Roll No,Score\n24CSE001,61\n24CSE002,62\n24CSE003,63\n"
    up = client.post(
        "/api/v1/marks/import/upload",
        headers=fac_h,
        data={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "exam_component_id": comp_id,
        },
        files={"file": ("conc.csv", csv_bytes, "text/csv")},
    )
    assert up.status_code == 201
    batch_id = up.json()["data"]["batch_id"]
    assert (
        client.post(
            f"/api/v1/marks/import/{batch_id}/stage",
            headers=fac_h,
            json={"column_mapping": {"roll_number": "Roll No", "marks_obtained": "Score"}},
        ).status_code
        == 200
    )

    barrier = threading.Barrier(2)

    def _worker(_: int) -> int:
        barrier.wait()
        with TestClient(app) as cw:
            return cw.post(f"/api/v1/marks/import/{batch_id}/commit", headers=fac_h).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(list(pool.map(_worker, range(2))))

    assert statuses == [200, 409], f"Expected single 200 winner and 409 conflict, got {statuses}"


def test_regression_concurrent_refresh_token_single_use(client: TestClient) -> None:
    """PENDING FIX (Challenger Concurrency): Concurrent refresh with same single-use refresh token must yield exactly one 200 and one 401."""
    lr = client.post(
        "/api/v1/auth/login",
        json={"email": "student1@campuscore.edu", "password": DEV_PASSWORD},
    )
    assert lr.status_code == 200
    rt = lr.json()["data"]["refresh_token"]

    barrier = threading.Barrier(2)

    def _worker(_: int) -> int:
        barrier.wait()
        with TestClient(app) as cw:
            return cw.post("/api/v1/auth/refresh", json={"refresh_token": rt}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(list(pool.map(_worker, range(2))))

    assert statuses == [200, 401], f"Expected single 200 and 401 replay rejection, got {statuses}"


def test_regression_put_components_validates_faculty_and_offering_mismatch(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 2 MINOR-2): PUT /exams/{id}/components must return 404 for unknown assigned_faculty_id instead of 409 FK error."""
    ctrl_h = role_headers["controller"]
    exam_id, _comp_id, _regs = _create_temp_exam_with_single_comp(client, ctrl_h)
    resp = client.put(
        f"/api/v1/exams/{exam_id}/components",
        headers=ctrl_h,
        json={
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "components": [
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "component_type": "MID_SEMESTER",
                    "name": "Mid",
                    "max_marks": "100.00",
                    "passing_marks": "40.00",
                    "weight_percentage": "100.00",
                    "assigned_faculty_id": str(uuid4()),
                    "display_order": 1,
                }
            ],
        },
    )
    assert resp.status_code == 404, f"Expected 404 for unknown assigned_faculty_id, got {resp.status_code}"


def test_regression_student_bulk_import_multi_program_semester_disambiguation(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    """PENDING FIX (Shard 1 MINOR-3): Student bulk import must disambiguate semesters by program_id when multiple programs share academic_year_id and semester_number."""
    super_h = role_headers["superadmin"]
    tag = uuid4().hex[:6].upper()
    sem_num = 1

    # Create an isolated academic year so repeated runs remain idempotent
    ay_resp = client.post(
        "/api/v1/academic/academic-years",
        headers=super_h,
        json={
            "institution_id": str(SEED_INSTITUTION_ID),
            "name": f"MultiSem AY {tag}",
            "code": f"MSAY-{tag}",
            "start_date": "2027-08-01",
            "end_date": "2028-05-31",
            "is_current": False,
        },
    )
    assert ay_resp.status_code == 201, ay_resp.text
    ay_id = ay_resp.json()["data"]["id"]

    # Create CSE semester first, then ECE semester for the same academic_year_id and semester_number
    s_cse = client.post(
        "/api/v1/academic/semesters",
        headers=super_h,
        json={
            "institution_id": str(SEED_INSTITUTION_ID),
            "academic_year_id": ay_id,
            "program_id": str(SEED_PROG_BTECH_CSE_ID),
            "semester_number": sem_num,
            "name": f"Sem {sem_num} CSE {tag}",
            "status": "ACTIVE",
        },
    )
    assert s_cse.status_code == 201, s_cse.text
    s_ece = client.post(
        "/api/v1/academic/semesters",
        headers=super_h,
        json={
            "institution_id": str(SEED_INSTITUTION_ID),
            "academic_year_id": ay_id,
            "program_id": str(SEED_PROG_BTECH_ECE_ID),
            "semester_number": sem_num,
            "name": f"Sem {sem_num} ECE {tag}",
            "status": "ACTIVE",
        },
    )
    assert s_ece.status_code == 201, s_ece.text
    ece_sem_id = s_ece.json()["data"]["id"]

    # Import an ECE student: semester lookup must pick ECE's semester, not CSE's!
    csv_content = (
        "student_uid,registration_number,roll_number,full_name,email,department_code,program_code,academic_year_code,semester_number,batch_name,section_name\n"
        f"UID-{tag},REG-{tag},ROLL-{tag},MultiSem ECE Student,ms_{tag.lower()}@campuscore.edu,ECE,BTECH-ECE,MSAY-{tag},{sem_num},2024-2028,A\n"
    ).encode("utf-8")
    imp = client.post(
        "/api/v1/students/import",
        headers=super_h,
        files={"file": ("students_multisem.csv", csv_content, "text/csv")},
    )
    assert imp.status_code == 201, imp.text
    stu_id = imp.json()["data"]["student_ids"][0]
    stu_detail = client.get(f"/api/v1/students/{stu_id}", headers=super_h).json()["data"]
    assert stu_detail["current_semester_id"] == ece_sem_id
