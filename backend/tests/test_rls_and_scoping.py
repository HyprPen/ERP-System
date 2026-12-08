from __future__ import annotations

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.core.database import SessionLocal
from tests.conftest import (
    SEED_COMP_DEC25_CS301_IA_ID,
    SEED_COMP_DEC25_EC301_IA_ID,
    SEED_DEPT_ECE_ID,
    SEED_EXAM_DEC25_ID,
    SEED_EXAM_MAY25_ID,
    SEED_OFFERING_CSE_CS301_ID,
    SEED_OFFERING_ECE_EC301_ID,
    SEED_REG_DEC25_S1_CS301_ID,
    SEED_REG_DEC25_S4_EC301_ID,
    SEED_RESULT_MAY25_S1_ID,
    SEED_RESULT_MAY25_S2_ID,
    SEED_STUDENT1_ID,
    SEED_STUDENT2_ID,
    SEED_STUDENT4_ECE_ID,
    SEED_USERS,
    db_role_info,
    rls_authenticated_session,
    rls_service_session,
)


def test_student_data_isolation_and_idor_blocked(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    s1_h = role_headers["student1"]

    # Student1 sees only self in directory
    list_resp = client.get("/api/v1/students", headers=s1_h)
    assert list_resp.status_code == 200
    students = list_resp.json()["data"]
    assert len(students) == 1
    assert students[0]["id"] == str(SEED_STUDENT1_ID)

    # Own profile & published results allowed
    assert client.get(f"/api/v1/students/{SEED_STUDENT1_ID}", headers=s1_h).status_code == 200
    assert client.get(f"/api/v1/results/student/{SEED_STUDENT1_ID}", headers=s1_h).status_code == 200
    assert client.get(f"/api/v1/results/{SEED_RESULT_MAY25_S1_ID}", headers=s1_h).status_code == 200

    # IDOR attempts on student2 blocked with 403/404 (RLS hides row -> 404)
    assert client.get(f"/api/v1/students/{SEED_STUDENT2_ID}", headers=s1_h).status_code in (403, 404)
    assert client.get(f"/api/v1/results/student/{SEED_STUDENT2_ID}", headers=s1_h).status_code in (403, 404)
    assert client.get(f"/api/v1/results/{SEED_RESULT_MAY25_S2_ID}", headers=s1_h).status_code in (403, 404)

    # Direct raw marks & marks history blocked
    assert (
        client.get(
            f"/api/v1/marks/grid?exam_id={SEED_EXAM_DEC25_ID}&course_offering_id={SEED_OFFERING_CSE_CS301_ID}",
            headers=s1_h,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/marks/history", headers=s1_h).status_code == 403


def test_guardian_linked_student_isolation(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    g1_h = role_headers["guardian1"]

    # Guardian1 sees only linked verified student1
    list_resp = client.get("/api/v1/students", headers=g1_h)
    assert list_resp.status_code == 200
    students = list_resp.json()["data"]
    assert len(students) == 1
    assert students[0]["id"] == str(SEED_STUDENT1_ID)

    assert client.get(f"/api/v1/students/{SEED_STUDENT1_ID}", headers=g1_h).status_code == 200
    assert client.get(f"/api/v1/results/student/{SEED_STUDENT1_ID}", headers=g1_h).status_code == 200

    # Unlinked students blocked with 403/404
    assert client.get(f"/api/v1/students/{SEED_STUDENT2_ID}", headers=g1_h).status_code in (403, 404)
    assert client.get(f"/api/v1/students/{SEED_STUDENT4_ECE_ID}", headers=g1_h).status_code in (403, 404)
    assert client.get(f"/api/v1/results/student/{SEED_STUDENT2_ID}", headers=g1_h).status_code in (403, 404)
    assert client.get(f"/api/v1/results/{SEED_RESULT_MAY25_S2_ID}", headers=g1_h).status_code in (403, 404)

    # Zero direct marks access
    assert (
        client.get(
            f"/api/v1/marks/grid?exam_id={SEED_EXAM_DEC25_ID}&course_offering_id={SEED_OFFERING_CSE_CS301_ID}",
            headers=g1_h,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/marks/history", headers=g1_h).status_code == 403


def test_faculty_assignment_scoping(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    fac_h = role_headers["faculty.cse"]

    # Assigned CSE offering grid allowed
    cse_grid = client.get(
        f"/api/v1/marks/grid?exam_id={SEED_EXAM_DEC25_ID}&course_offering_id={SEED_OFFERING_CSE_CS301_ID}",
        headers=fac_h,
    )
    assert cse_grid.status_code == 200
    assert len(cse_grid.json()["data"]["rows"]) == 3

    # Unassigned ECE offering grid & mutation blocked (403)
    ece_grid = client.get(
        f"/api/v1/marks/grid?exam_id={SEED_EXAM_DEC25_ID}&course_offering_id={SEED_OFFERING_ECE_EC301_ID}",
        headers=fac_h,
    )
    assert ece_grid.status_code == 403

    ece_save = client.put(
        "/api/v1/marks/grid",
        headers=fac_h,
        json={
            "exam_id": str(SEED_EXAM_DEC25_ID),
            "course_offering_id": str(SEED_OFFERING_ECE_EC301_ID),
            "entries": [
                {
                    "exam_registration_id": str(SEED_REG_DEC25_S4_EC301_ID),
                    "exam_component_id": str(SEED_COMP_DEC25_EC301_IA_ID),
                    "marks_obtained": "25.00",
                    "is_absent": False,
                }
            ],
        },
    )
    assert ece_save.status_code == 403

    # Faculty sees enrolled CSE students, blocked from ECE student4
    stu_list = client.get("/api/v1/students", headers=fac_h).json()["data"]
    stu_ids = {s["id"] for s in stu_list}
    assert str(SEED_STUDENT1_ID) in stu_ids
    assert str(SEED_STUDENT4_ECE_ID) not in stu_ids
    assert client.get(f"/api/v1/students/{SEED_STUDENT4_ECE_ID}", headers=fac_h).status_code in (403, 404)


def test_hod_department_scoping(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    hod_h = role_headers["hod.cse"]

    # HOD CSE can access CSE marks grid and CSE students
    assert (
        client.get(
            f"/api/v1/marks/grid?exam_id={SEED_EXAM_DEC25_ID}&course_offering_id={SEED_OFFERING_CSE_CS301_ID}",
            headers=hod_h,
        ).status_code
        == 200
    )
    stu_list = client.get("/api/v1/students", headers=hod_h).json()["data"]
    assert all(s["department_id"] != str(SEED_DEPT_ECE_ID) for s in stu_list)

    # HOD CSE blocked from ECE marks grid & ECE student record
    assert (
        client.get(
            f"/api/v1/marks/grid?exam_id={SEED_EXAM_DEC25_ID}&course_offering_id={SEED_OFFERING_ECE_EC301_ID}",
            headers=hod_h,
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/students/{SEED_STUDENT4_ECE_ID}", headers=hod_h).status_code in (403, 404)
    assert (
        client.get(f"/api/v1/results/student/{SEED_STUDENT4_ECE_ID}", headers=hod_h).status_code
        in (403, 404)
    )


def test_direct_postgresql_rls_policies_and_immutability_triggers() -> None:
    # 1. Verify runtime DB connection uses least-privilege NOBYPASSRLS role
    is_super, bypass_rls, role_name = db_role_info()
    assert role_name == "campuscore_app"
    assert is_super is False
    assert bypass_rls is False

    # Verify all 40 public tables have ENABLE + FORCE ROW LEVEL SECURITY
    with rls_service_session() as db:
        counts = db.execute(
            text(
                """
                SELECT
                  count(*) FILTER (WHERE c.relrowsecurity = true) AS rls_enabled,
                  count(*) FILTER (WHERE c.relforcerowsecurity = true) AS rls_forced,
                  count(*) AS total_tables
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind = 'r'
                """
            )
        ).first()
        assert counts is not None
        assert counts[2] >= 40
        assert counts[0] == counts[2]
        assert counts[1] == counts[2]

    # 2. Student gets 0 rows on marks & marks_change_history, and only own published results
    with rls_authenticated_session("student1") as db:
        marks_cnt = db.execute(text("SELECT count(*) FROM public.marks")).scalar_one()
        hist_cnt = db.execute(text("SELECT count(*) FROM public.marks_change_history")).scalar_one()
        unpub_res_cnt = db.execute(
            text("SELECT count(*) FROM public.results WHERE is_published = false")
        ).scalar_one()
        visible_students = db.execute(text("SELECT id FROM public.students")).scalars().all()
        assert marks_cnt == 0
        assert hist_cnt == 0
        assert unpub_res_cnt == 0
        assert visible_students == [SEED_STUDENT1_ID]

    # 3. Guardian gets 0 rows on marks & marks_change_history, and only linked student1
    with rls_authenticated_session("guardian1") as db:
        assert db.execute(text("SELECT count(*) FROM public.marks")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM public.marks_change_history")).scalar_one() == 0
        visible_students = db.execute(text("SELECT id FROM public.students")).scalars().all()
        assert visible_students == [SEED_STUDENT1_ID]

    # 4. RLS WITH CHECK transitions in PostgreSQL: Faculty DRAFT -> SUBMITTED, HOD SUBMITTED -> VERIFIED
    db = SessionLocal()
    try:
        db.execute(text("SET LOCAL ROLE authenticated"))

        # Set claims for faculty.cse
        fac_claims = json.dumps(
            {
                "sub": str(SEED_USERS["faculty.cse"]["profile_id"]),
                "email": SEED_USERS["faculty.cse"]["email"],
                "role": "authenticated",
                "aud": "authenticated",
            }
        )
        db.execute(
            text("SELECT set_config('request.jwt.claims', :claims, true)"),
            {"claims": fac_claims},
        )

        # Faculty cannot insert directly as SUBMITTED (WITH CHECK requires DRAFT)
        db.execute(text("SAVEPOINT sp_fac_bad_insert"))
        with pytest.raises((ProgrammingError, DBAPIError)):
            db.execute(
                text(
                    """
                    INSERT INTO public.marks (id, exam_registration_id, exam_component_id, marks_obtained, is_absent, workflow_status, entered_by)
                    VALUES (:id, :reg_id, :comp_id, 25.00, false, 'SUBMITTED', :uid)
                    """
                ),
                {
                    "id": str(uuid4()),
                    "reg_id": str(SEED_REG_DEC25_S1_CS301_ID),
                    "comp_id": str(SEED_COMP_DEC25_CS301_IA_ID),
                    "uid": str(SEED_USERS["faculty.cse"]["profile_id"]),
                },
            )
        db.execute(text("ROLLBACK TO SAVEPOINT sp_fac_bad_insert"))

        # Faculty can insert DRAFT for assigned CSE component
        mark_id = uuid4()
        db.execute(
            text(
                """
                INSERT INTO public.marks (id, exam_registration_id, exam_component_id, marks_obtained, is_absent, workflow_status, entered_by)
                VALUES (:id, :reg_id, :comp_id, 26.00, false, 'DRAFT', :uid)
                """
            ),
            {
                "id": str(mark_id),
                "reg_id": str(SEED_REG_DEC25_S1_CS301_ID),
                "comp_id": str(SEED_COMP_DEC25_CS301_IA_ID),
                "uid": str(SEED_USERS["faculty.cse"]["profile_id"]),
            },
        )

        # Faculty transitions DRAFT -> SUBMITTED (allowed by WITH CHECK)
        upd_sub = db.execute(
            text(
                "UPDATE public.marks SET workflow_status = 'SUBMITTED' WHERE id = :id"
            ),
            {"id": str(mark_id)},
        )
        assert upd_sub.rowcount == 1

        # Faculty cannot transition SUBMITTED -> VERIFIED (blocked by USING/WITH CHECK)
        db.execute(text("SAVEPOINT sp_fac_verify_blocked"))
        upd_fac_ver = db.execute(
            text(
                "UPDATE public.marks SET workflow_status = 'VERIFIED' WHERE id = :id"
            ),
            {"id": str(mark_id)},
        )
        assert upd_fac_ver.rowcount == 0
        db.execute(text("ROLLBACK TO SAVEPOINT sp_fac_verify_blocked"))

        # Switch claims to hod.cse -> SUBMITTED -> VERIFIED succeeds!
        hod_claims = json.dumps(
            {
                "sub": str(SEED_USERS["hod.cse"]["profile_id"]),
                "email": SEED_USERS["hod.cse"]["email"],
                "role": "authenticated",
                "aud": "authenticated",
            }
        )
        db.execute(
            text("SELECT set_config('request.jwt.claims', :claims, true)"),
            {"claims": hod_claims},
        )
        upd_hod_ver = db.execute(
            text(
                "UPDATE public.marks SET workflow_status = 'VERIFIED' WHERE id = :id"
            ),
            {"id": str(mark_id)},
        )
        assert upd_hod_ver.rowcount == 1
    finally:
        db.rollback()
        db.close()

    # 5. Student unpublished result visibility check via direct DB RLS (in rolled-back tx)
    db2 = SessionLocal()
    try:
        db2.execute(text("SET LOCAL ROLE service_role"))
        unpub_exam_id = SEED_EXAM_DEC25_ID
        unpub_res_id = uuid4()
        db2.execute(
            text(
                """
                INSERT INTO public.results (
                  id, institution_id, student_id, exam_id, academic_year_id, semester_id,
                  department_id, program_id, batch_id, total_marks_obtained, max_total_marks,
                  percentage, sgpa, cgpa, credits_attempted, credits_earned, backlog_count,
                  result_status, lifecycle_status, is_published
                ) VALUES (
                  :id, '10000000-0000-4000-8000-000000000001', :sid, :eid,
                  '42000000-0000-4000-8000-000000000002', '43000000-0000-4000-8000-000000000003',
                  '40000000-0000-4000-8000-000000000001', '41000000-0000-4000-8000-000000000001',
                  '44000000-0000-4000-8000-000000000001', 100, 100, 100, 10, 10, 4, 4, 0,
                  'PASS', 'CALCULATED', false
                )
                """
            ),
            {"id": str(unpub_res_id), "sid": str(SEED_STUDENT1_ID), "eid": str(unpub_exam_id)},
        )
        db2.execute(text("SET LOCAL ROLE authenticated"))
        s1_claims = json.dumps(
            {
                "sub": str(SEED_USERS["student1"]["profile_id"]),
                "email": SEED_USERS["student1"]["email"],
                "role": "authenticated",
                "aud": "authenticated",
            }
        )
        db2.execute(
            text("SELECT set_config('request.jwt.claims', :claims, true)"),
            {"claims": s1_claims},
        )
        seen = db2.execute(
            text("SELECT count(*) FROM public.results WHERE id = :id"),
            {"id": str(unpub_res_id)},
        ).scalar_one()
        assert seen == 0
    finally:
        db2.rollback()
        db2.close()

    # 6. DB triggers: audit_logs DELETE prohibited & silent UPDATE on published results prohibited
    with rls_service_session() as db:
        db.execute(text("SAVEPOINT sp_audit_del"))
        with pytest.raises((ProgrammingError, DBAPIError)) as exc_info:
            db.execute(text("DELETE FROM public.audit_logs"))
        assert "immutable" in str(exc_info.value).lower() or isinstance(
            exc_info.value.orig, InsufficientPrivilege
        )
        db.execute(text("ROLLBACK TO SAVEPOINT sp_audit_del"))

        db.execute(text("SAVEPOINT sp_pub_upd"))
        with pytest.raises((ProgrammingError, DBAPIError)) as exc_info2:
            db.execute(
                text(
                    "UPDATE public.results SET sgpa = 1.00 WHERE id = :rid"
                ),
                {"rid": str(SEED_RESULT_MAY25_S1_ID)},
            )
        assert "published results cannot be silently overwritten" in str(exc_info2.value).lower()
        db.execute(text("ROLLBACK TO SAVEPOINT sp_pub_upd"))
