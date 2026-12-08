from __future__ import annotations

import io
from uuid import uuid4

import pandas as pd
from fastapi.testclient import TestClient

from tests.conftest import (
    SEED_AY_2025_ID,
    SEED_BATCH_CSE_2024_ID,
    SEED_COURSE_EC301_ID,
    SEED_DEPT_CSE_ID,
    SEED_DEPT_ECE_ID,
    SEED_FACULTY_CSE_ID,
    SEED_INSTITUTION_ID,
    SEED_OFFERING_CSE_CS301_ID,
    SEED_PROG_BTECH_CSE_ID,
    SEED_PROG_BTECH_ECE_ID,
    SEED_SECTION_CSE_A_ID,
    SEED_SEM_3_ID,
    SEED_SEM_4_ID,
    SEED_USERS,
)


def test_multi_session_academic_crud_duplicates_and_hod_scoping(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    admin_h = role_headers["admin"]
    hod_h = role_headers["hod.cse"]
    tag = uuid4().hex[:6].upper()

    # Institution list & get
    inst_list = client.get("/api/v1/academic/institutions", headers=admin_h)
    assert inst_list.status_code == 200
    assert any(i["id"] == str(SEED_INSTITUTION_ID) for i in inst_list.json()["data"])

    # Create Department + Duplicate rejection (409)
    dept_payload = {"code": f"ME{tag}", "name": f"Mechanical Engineering {tag}"}
    d_resp = client.post("/api/v1/academic/departments", headers=admin_h, json=dept_payload)
    assert d_resp.status_code == 201, d_resp.text
    dept_id = d_resp.json()["data"]["id"]

    d_dup = client.post("/api/v1/academic/departments", headers=admin_h, json=dept_payload)
    assert d_dup.status_code in (409, 422)

    # Create Program under new department
    p_resp = client.post(
        "/api/v1/academic/programs",
        headers=admin_h,
        json={
            "department_id": dept_id,
            "code": f"BTECH-ME-{tag}",
            "name": f"B.Tech Mechanical {tag}",
            "degree_type": "UG",
            "duration_semesters": 8,
            "total_credits": "160.00",
        },
    )
    assert p_resp.status_code == 201, p_resp.text
    prog_id = p_resp.json()["data"]["id"]

    # Create Academic Year (invalid dates rejected 422)
    bad_ay = client.post(
        "/api/v1/academic/academic-years",
        headers=admin_h,
        json={
            "name": f"Bad AY {tag}",
            "code": f"BAD{tag}",
            "start_date": "2027-06-01",
            "end_date": "2026-08-01",
        },
    )
    assert bad_ay.status_code == 422

    ay_resp = client.post(
        "/api/v1/academic/academic-years",
        headers=admin_h,
        json={
            "name": f"2026-2027-{tag}",
            "code": f"AY26-{tag}",
            "start_date": "2026-08-01",
            "end_date": "2027-06-30",
            "is_current": False,
        },
    )
    assert ay_resp.status_code == 201, ay_resp.text
    ay_id = ay_resp.json()["data"]["id"]

    # Create Semester, Batch, Section, Course
    sem_resp = client.post(
        "/api/v1/academic/semesters",
        headers=admin_h,
        json={
            "academic_year_id": ay_id,
            "program_id": prog_id,
            "semester_number": 1,
            "name": f"Semester 1 ({tag})",
            "start_date": "2026-08-01",
            "end_date": "2026-12-20",
            "status": "PLANNED",
        },
    )
    assert sem_resp.status_code == 201, sem_resp.text
    sem_id = sem_resp.json()["data"]["id"]

    batch_resp = client.post(
        "/api/v1/academic/batches",
        headers=admin_h,
        json={"program_id": prog_id, "name": f"2026-2030-{tag}", "admission_year": 2026},
    )
    assert batch_resp.status_code == 201, batch_resp.text
    batch_id = batch_resp.json()["data"]["id"]

    sec_resp = client.post(
        "/api/v1/academic/sections",
        headers=admin_h,
        json={"batch_id": batch_id, "name": "A", "capacity": 60},
    )
    assert sec_resp.status_code == 201, sec_resp.text
    sec_id = sec_resp.json()["data"]["id"]

    course_resp = client.post(
        "/api/v1/academic/courses",
        headers=admin_h,
        json={
            "department_id": dept_id,
            "code": f"ME101-{tag}",
            "title": f"Engineering Mechanics {tag}",
            "credits": "4.00",
            "course_type": "CORE",
            "max_marks": "100.00",
            "passing_percentage": "40.00",
        },
    )
    assert course_resp.status_code == 201, course_resp.text
    course_id = course_resp.json()["data"]["id"]

    # Course offering + duplicate offering check
    off_payload = {
        "course_id": course_id,
        "department_id": dept_id,
        "program_id": prog_id,
        "academic_year_id": ay_id,
        "semester_id": sem_id,
        "batch_id": batch_id,
        "section_id": sec_id,
    }
    off_resp = client.post("/api/v1/academic/course-offerings", headers=admin_h, json=off_payload)
    assert off_resp.status_code == 201, off_resp.text
    off_dup = client.post("/api/v1/academic/course-offerings", headers=admin_h, json=off_payload)
    assert off_dup.status_code in (409, 422)

    # HOD CSE scoping on course offerings: allowed on CSE, blocked (403) on ECE
    cse_course = client.post(
        "/api/v1/academic/courses",
        headers=admin_h,
        json={
            "department_id": str(SEED_DEPT_CSE_ID),
            "code": f"CS999-{tag}",
            "title": f"Special Topics {tag}",
            "credits": "3.00",
        },
    )
    assert cse_course.status_code == 201
    cse_off = client.post(
        "/api/v1/academic/course-offerings",
        headers=hod_h,
        json={
            "course_id": cse_course.json()["data"]["id"],
            "department_id": str(SEED_DEPT_CSE_ID),
            "program_id": str(SEED_PROG_BTECH_CSE_ID),
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_4_ID),
            "batch_id": str(SEED_BATCH_CSE_2024_ID),
            "section_id": str(SEED_SECTION_CSE_A_ID),
            "faculty_id": str(SEED_FACULTY_CSE_ID),
        },
    )
    assert cse_off.status_code == 201, cse_off.text

    ece_off_blocked = client.post(
        "/api/v1/academic/course-offerings",
        headers=hod_h,
        json={
            "course_id": str(SEED_COURSE_EC301_ID),
            "department_id": str(SEED_DEPT_ECE_ID),
            "program_id": str(SEED_PROG_BTECH_ECE_ID),
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_4_ID),
            "batch_id": str(SEED_BATCH_CSE_2024_ID),
        },
    )
    assert ece_off_blocked.status_code == 403


def test_student_directory_progression_guardians_archive_and_import_export(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    admin_h = role_headers["admin"]
    hod_h = role_headers["hod.cse"]
    tag = uuid4().hex[:6].upper()

    # Search, filter, sort, pagination
    q_resp = client.get(
        "/api/v1/students?search=Ananya&page=1&page_size=10&sort_by=roll_number&sort_order=asc",
        headers=admin_h,
    )
    assert q_resp.status_code == 200
    assert q_resp.json()["meta"]["total"] >= 1
    assert any(s["roll_number"] == "24CSE001" for s in q_resp.json()["data"])

    # Create student -> edit -> progression -> guardian link/verify/unlink -> archive
    stu_resp = client.post(
        "/api/v1/students",
        headers=hod_h,
        json={
            "student_uid": f"CCIT-TEST-{tag}",
            "registration_number": f"REG-TEST-{tag}",
            "roll_number": f"24CSE9{tag[:3]}",
            "full_name": f"Test Student {tag}",
            "email": f"stu_{tag.lower()}@campuscore.edu",
            "department_id": str(SEED_DEPT_CSE_ID),
            "program_id": str(SEED_PROG_BTECH_CSE_ID),
            "academic_year_id": str(SEED_AY_2025_ID),
            "current_semester_id": str(SEED_SEM_3_ID),
            "batch_id": str(SEED_BATCH_CSE_2024_ID),
            "section_id": str(SEED_SECTION_CSE_A_ID),
        },
    )
    assert stu_resp.status_code == 201, stu_resp.text
    stu_id = stu_resp.json()["data"]["id"]

    # Edit
    patch_resp = client.patch(
        f"/api/v1/students/{stu_id}",
        headers=hod_h,
        json={"full_name": f"Edited Student {tag}", "phone": "+91-9899000111"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["full_name"] == f"Edited Student {tag}"

    # Progression & history
    prog_resp = client.post(
        f"/api/v1/students/{stu_id}/progression",
        headers=hod_h,
        json={
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_4_ID),
            "progression_status": "PROMOTED",
            "remarks": "Promoted to Sem 4",
        },
    )
    assert prog_resp.status_code == 201, prog_resp.text
    hist = client.get(f"/api/v1/students/{stu_id}/history", headers=hod_h).json()["data"]
    assert any(h["progression_status"] == "PROMOTED" for h in hist)

    # Guardian link, verify, unlink (only admins can link guardians)
    g_pid = str(SEED_USERS["guardian1"]["profile_id"])
    hod_link_denied = client.post(
        f"/api/v1/students/{stu_id}/guardians",
        headers=hod_h,
        json={"guardian_profile_id": g_pid, "relationship": "GUARDIAN", "is_verified": False},
    )
    assert hod_link_denied.status_code == 403

    link_resp = client.post(
        f"/api/v1/students/{stu_id}/guardians",
        headers=admin_h,
        json={"guardian_profile_id": g_pid, "relationship": "GUARDIAN", "is_verified": False},
    )
    assert link_resp.status_code == 201, link_resp.text
    link_id = link_resp.json()["data"]["id"]

    verify_link = client.patch(
        f"/api/v1/students/{stu_id}/guardians/{link_id}",
        headers=admin_h,
        json={"is_verified": True},
    )
    assert verify_link.status_code == 200
    assert verify_link.json()["data"]["is_verified"] is True

    unlink = client.delete(
        f"/api/v1/students/{stu_id}/guardians/{link_id}",
        headers=admin_h,
    )
    assert unlink.status_code == 200

    # Archive student
    arch_resp = client.post(f"/api/v1/students/{stu_id}/archive", headers=admin_h)
    assert arch_resp.status_code == 200
    assert arch_resp.json()["data"]["is_archived"] is True
    assert arch_resp.json()["data"]["enrollment_status"] == "ARCHIVED"

    # CSV Import: invalid file fails atomically with 0 imports
    bad_csv = (
        "student_uid,registration_number,roll_number,full_name,email,department_code,program_code,academic_year_code,semester_number,batch_name,section_name\n"
        f"IMP-OK-{tag},REG-IMP-OK-{tag},24CSE701,Valid Row,imp_ok_{tag}@campuscore.edu,CSE,BTECH-CSE,AY2025-26,3,2024-2028,A\n"
        f"IMP-BAD-{tag},REG-IMP-BAD-{tag},24CSE702,Bad Dept,imp_bad_{tag}@campuscore.edu,NOPE,BTECH-CSE,AY2025-26,3,2024-2028,A\n"
    ).encode("utf-8")
    bad_imp = client.post(
        "/api/v1/students/import",
        headers=admin_h,
        files={"file": ("students_bad.csv", bad_csv, "text/csv")},
    )
    assert bad_imp.status_code == 422
    assert (
        client.get(f"/api/v1/students?search=IMP-OK-{tag}", headers=admin_h).json()["meta"]["total"]
        == 0
    )

    # Valid XLSX Import + Export CSV/XLSX
    df = pd.DataFrame(
        [
            {
                "student_uid": f"IMP-XLSX-{tag}",
                "registration_number": f"REG-XLSX-{tag}",
                "roll_number": f"24CSE8{tag[:2]}",
                "full_name": f"Imported XLSX {tag}",
                "email": f"imp_xlsx_{tag.lower()}@campuscore.edu",
                "department_code": "CSE",
                "program_code": "BTECH-CSE",
                "academic_year_code": "AY2025-26",
                "semester_number": "3",
                "batch_name": "2024-2028",
                "section_name": "A",
            }
        ]
    )
    xlsx_buf = io.BytesIO()
    df.to_excel(xlsx_buf, index=False, engine="openpyxl")
    ok_imp = client.post(
        "/api/v1/students/import",
        headers=admin_h,
        files={
            "file": (
                "students.xlsx",
                xlsx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert ok_imp.status_code == 201, ok_imp.text
    assert ok_imp.json()["data"]["imported_count"] == 1

    exp_csv = client.get("/api/v1/students/export?format=csv", headers=admin_h)
    assert exp_csv.status_code == 200
    assert "24CSE001" in exp_csv.text

    exp_xlsx = client.get("/api/v1/students/export?format=xlsx", headers=admin_h)
    assert exp_xlsx.status_code == 200
    assert exp_xlsx.content[:2] == b"PK"


def test_faculty_directory_assignments_archive_and_import_export(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    admin_h = role_headers["admin"]
    tag = uuid4().hex[:6].upper()

    # Search & list faculty
    lst = client.get("/api/v1/faculty?search=Vikram", headers=admin_h)
    assert lst.status_code == 200
    assert lst.json()["meta"]["total"] >= 1

    # Create, update, assign offering, archive
    fac_resp = client.post(
        "/api/v1/faculty",
        headers=admin_h,
        json={
            "faculty_code": f"FAC-TEST-{tag}",
            "full_name": f"Dr. Faculty {tag}",
            "email": f"fac_{tag.lower()}@campuscore.edu",
            "department_id": str(SEED_DEPT_CSE_ID),
            "designation": "Assistant Professor",
            "qualification": "Ph.D. (CS)",
        },
    )
    assert fac_resp.status_code == 201, fac_resp.text
    fac_id = fac_resp.json()["data"]["id"]

    upd = client.patch(
        f"/api/v1/faculty/{fac_id}",
        headers=admin_h,
        json={"designation": "Associate Professor"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["designation"] == "Associate Professor"

    # CSV Import & Export
    fac_csv = (
        "faculty_code,full_name,email,department_code,designation,qualification\n"
        f"FAC-IMP-{tag},Prof. Imported {tag},fac_imp_{tag.lower()}@campuscore.edu,CSE,Lecturer,M.Tech\n"
    ).encode("utf-8")
    imp = client.post(
        "/api/v1/faculty/import",
        headers=admin_h,
        files={"file": ("faculty.csv", fac_csv, "text/csv")},
    )
    assert imp.status_code == 201, imp.text
    assert imp.json()["data"]["imported_count"] == 1

    exp_csv = client.get("/api/v1/faculty/export?format=csv", headers=admin_h)
    assert exp_csv.status_code == 200
    assert "FAC-CSE-001" in exp_csv.text

    exp_xlsx = client.get("/api/v1/faculty/export?format=xlsx", headers=admin_h)
    assert exp_xlsx.status_code == 200
    assert exp_xlsx.content[:2] == b"PK"

    arch = client.post(f"/api/v1/faculty/{fac_id}/archive", headers=admin_h)
    assert arch.status_code == 200
    assert arch.json()["data"]["is_archived"] is True

    # View seeded CSE faculty assignments
    assigns = client.get(f"/api/v1/faculty/{SEED_FACULTY_CSE_ID}/assignments", headers=admin_h)
    assert assigns.status_code == 200
    assert any(a["course_offering_id"] == str(SEED_OFFERING_CSE_CS301_ID) for a in assigns.json()["data"])
