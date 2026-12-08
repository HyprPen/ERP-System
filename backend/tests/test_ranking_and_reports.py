from __future__ import annotations

import io
import time
from uuid import uuid4

import openpyxl
from fastapi.testclient import TestClient

from app.storage.provider import sign_storage_payload
from tests.conftest import (
    SEED_AY_2024_ID,
    SEED_AY_2025_ID,
    SEED_BATCH_CSE_2024_ID,
    SEED_COURSE_CS201_ID,
    SEED_DEPT_CSE_ID,
    SEED_EXAM_MAY25_ID,
    SEED_FACULTY_CSE_ID,
    SEED_OFFERING_CSE_CS301_ID,
    SEED_PROG_BTECH_CSE_ID,
    SEED_RANKING_MAY25_ID,
    SEED_RESULT_MAY25_S1_ID,
    SEED_RESULT_MAY25_S2_ID,
    SEED_SECTION_CSE_A_ID,
    SEED_SEM_2_ID,
    SEED_SEM_3_ID,
    SEED_STUDENT1_ID,
    SEED_STUDENT2_ID,
    SEED_STUDENT3_ID,
    wait_for_async_job,
)


def test_ranking_tie_breaking_policies_and_scopes(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    ctrl_h = role_headers["controller"]
    s1_h = role_headers["student1"]

    # 1. Seeded toppers verify COMPETITION (1, 1, 3) on 9.50, 9.50, 7.92
    toppers_resp = client.get(
        f"/api/v1/rankings/toppers?exam_id={SEED_EXAM_MAY25_ID}&scope_type=DEPARTMENT&scope_id={SEED_DEPT_CSE_ID}",
        headers=s1_h,
    )
    assert toppers_resp.status_code == 200, toppers_resp.text
    toppers = toppers_resp.json()["data"]["toppers"]
    assert len(toppers) == 3
    assert [(t["roll_number"], t["rank_position"], t["score_value"], t["tie_count"]) for t in toppers] == [
        ("24CSE001", 1, "9.50", 2),
        ("24CSE002", 1, "9.50", 2),
        ("24CSE003", 3, "7.92", 1),
    ]

    # 2. Compute DENSE ranking (1, 1, 2)
    dense_resp = client.post(
        "/api/v1/rankings/compute",
        headers=ctrl_h,
        json={
            "exam_id": str(SEED_EXAM_MAY25_ID),
            "academic_year_id": str(SEED_AY_2024_ID),
            "semester_id": str(SEED_SEM_2_ID),
            "scope_type": "DEPARTMENT",
            "scope_id": str(SEED_DEPT_CSE_ID),
            "criteria": "SGPA",
            "tie_break_policy": "DENSE",
            "preview": False,
        },
    )
    assert dense_resp.status_code == 201, dense_resp.text
    dense_entries = dense_resp.json()["data"]["entries"]
    assert [(e["roll_number"], e["rank_position"]) for e in dense_entries] == [
        ("24CSE001", 1),
        ("24CSE002", 1),
        ("24CSE003", 2),
    ]

    # 3. Compute SECONDARY_PERCENTAGE (86.25% > 85.75% breaks 9.50 tie -> 1, 2, 3)
    sec_resp = client.post(
        "/api/v1/rankings/compute",
        headers=ctrl_h,
        json={
            "exam_id": str(SEED_EXAM_MAY25_ID),
            "academic_year_id": str(SEED_AY_2024_ID),
            "semester_id": str(SEED_SEM_2_ID),
            "scope_type": "PROGRAM_CLASS",
            "scope_id": str(SEED_PROG_BTECH_CSE_ID),
            "criteria": "SGPA",
            "tie_break_policy": "SECONDARY_PERCENTAGE",
            "preview": False,
        },
    )
    assert sec_resp.status_code == 201, sec_resp.text
    sec_entries = sec_resp.json()["data"]["entries"]
    assert [(e["roll_number"], e["rank_position"]) for e in sec_entries] == [
        ("24CSE001", 1),
        ("24CSE002", 2),
        ("24CSE003", 3),
    ]

    # 4. Verify remaining ranking scopes (OVERALL_SEMESTER, SECTION, BATCH, EXAM, SUBJECT, HISTORICAL)
    scope_requests = [
        {"scope_type": "OVERALL_SEMESTER", "scope_id": None},
        {"scope_type": "SECTION", "scope_id": str(SEED_SECTION_CSE_A_ID)},
        {"scope_type": "BATCH", "scope_id": str(SEED_BATCH_CSE_2024_ID)},
        {"scope_type": "EXAM", "scope_id": str(SEED_EXAM_MAY25_ID)},
        {"scope_type": "HISTORICAL", "scope_id": None},
        {"scope_type": "SUBJECT", "scope_id": str(SEED_COURSE_CS201_ID), "criteria": "SUBJECT_MARKS"},
    ]
    for sr in scope_requests:
        r = client.post(
            "/api/v1/rankings/compute",
            headers=ctrl_h,
            json={
                "exam_id": str(SEED_EXAM_MAY25_ID),
                "academic_year_id": str(SEED_AY_2024_ID),
                "semester_id": str(SEED_SEM_2_ID),
                "scope_type": sr["scope_type"],
                "scope_id": sr["scope_id"],
                "criteria": sr.get("criteria", "SGPA"),
                "tie_break_policy": "COMPETITION",
                "preview": False,
            },
        )
        assert r.status_code == 201, f"Scope {sr['scope_type']} failed: {r.text}"
        assert len(r.json()["data"]["entries"]) == 3


def test_ranking_exclusion_of_fail_absent_and_preview_vs_official_guard(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    ctrl_h = role_headers["controller"]
    hod_h = role_headers["hod.cse"]
    fac_h = role_headers["faculty.cse"]
    s1_h = role_headers["student1"]
    g1_h = role_headers["guardian1"]

    # Student, Faculty, Guardian cannot compute rankings or request preview=true
    for denied_h in (s1_h, fac_h, g1_h):
        assert (
            client.post(
                "/api/v1/rankings/compute",
                headers=denied_h,
                json={
                    "exam_id": str(SEED_EXAM_MAY25_ID),
                    "academic_year_id": str(SEED_AY_2024_ID),
                    "preview": True,
                },
            ).status_code
            == 403
        )

    # Create an unpublished CALCULATED exam where:
    # student1 PASS (90%), student2 PASS (80%), student3 FAIL (20%)
    tag = uuid4().hex[:6].upper()
    ex_id = client.post(
        "/api/v1/exams",
        headers=ctrl_h,
        json={
            "name": f"Rank Guard Exam {tag}",
            "exam_code": f"RG-{tag}",
            "exam_type": "MID_SEM",
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_3_ID),
            "department_id": str(SEED_DEPT_CSE_ID),
            "program_id": str(SEED_PROG_BTECH_CSE_ID),
            "status": "MARKS_ENTRY",
        },
    ).json()["data"]["id"]

    comps = client.post(
        f"/api/v1/exams/{ex_id}/components",
        headers=ctrl_h,
        json={
            "components": [
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "component_type": "MID_SEMESTER",
                    "name": "MidSem",
                    "max_marks": "100.00",
                    "passing_marks": "40.00",
                    "weight_percentage": "100.00",
                    "assigned_faculty_id": str(SEED_FACULTY_CSE_ID),
                    "display_order": 1,
                }
            ]
        },
    ).json()["data"]
    comp_id = comps[0]["id"]

    regs = client.post(
        f"/api/v1/exams/{ex_id}/registrations",
        headers=ctrl_h,
        json={"auto_sync": True, "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
    ).json()["data"]["registrations"]
    reg_by_stu = {r["student_id"]: r["id"] for r in regs}

    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={
                "exam_id": ex_id,
                "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                "entries": [
                    {"exam_registration_id": reg_by_stu[str(SEED_STUDENT1_ID)], "exam_component_id": comp_id, "marks_obtained": "90.00", "is_absent": False},
                    {"exam_registration_id": reg_by_stu[str(SEED_STUDENT2_ID)], "exam_component_id": comp_id, "marks_obtained": "80.00", "is_absent": False},
                    {"exam_registration_id": reg_by_stu[str(SEED_STUDENT3_ID)], "exam_component_id": comp_id, "marks_obtained": "20.00", "is_absent": False},
                ],
            },
        ).status_code
        == 200
    )
    assert client.post("/api/v1/marks/submit", headers=fac_h, json={"exam_id": ex_id}).status_code == 200
    assert client.post("/api/v1/marks/verify", headers=hod_h, json={"exam_id": ex_id}).status_code == 200
    assert client.post("/api/v1/results/calculate", headers=ctrl_h, json={"exam_id": ex_id}).status_code == 200

    # Official ranking (preview=false) on UNPUBLISHED exam excludes all unpublished results -> 0 entries
    official_unpub = client.post(
        "/api/v1/rankings/compute",
        headers=ctrl_h,
        json={
            "exam_id": ex_id,
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_3_ID),
            "scope_type": "DEPARTMENT",
            "scope_id": str(SEED_DEPT_CSE_ID),
            "preview": False,
        },
    )
    assert official_unpub.status_code == 201
    assert official_unpub.json()["data"]["entry_count"] == 0

    # Preview ranking (preview=true) includes CALCULATED PASS students and EXCLUDES FAIL student3!
    preview_run = client.post(
        "/api/v1/rankings/compute",
        headers=hod_h,
        json={
            "exam_id": ex_id,
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_3_ID),
            "scope_type": "DEPARTMENT",
            "scope_id": str(SEED_DEPT_CSE_ID),
            "preview": True,
        },
    )
    assert preview_run.status_code == 201, preview_run.text
    pdata = preview_run.json()["data"]
    assert pdata["is_preview"] is True
    assert pdata["is_official"] is False
    assert pdata["entry_count"] == 2
    assert [e["roll_number"] for e in pdata["entries"]] == ["24CSE001", "24CSE002"]

    # Student cannot view preview ranking run (RLS hides row -> 403/404)
    assert client.get(f"/api/v1/rankings/runs/{pdata['id']}", headers=s1_h).status_code in (403, 404)


def test_reportlab_all_six_pdf_templates_and_csv_xlsx_exports_and_signed_url_security(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    ctrl_h = role_headers["controller"]
    s1_h = role_headers["student1"]
    g1_h = role_headers["guardian1"]

    templates_and_payloads = [
        (
            "INDIVIDUAL_MARKSHEET",
            {"result_id": str(SEED_RESULT_MAY25_S1_ID)},
        ),
        (
            "SEMESTER_TRANSCRIPT",
            {"student_id": str(SEED_STUDENT1_ID)},
        ),
        (
            "ACADEMIC_PERFORMANCE_REPORT",
            {"exam_id": str(SEED_EXAM_MAY25_ID), "department_id": str(SEED_DEPT_CSE_ID)},
        ),
        (
            "DEPARTMENT_SUMMARY",
            {"exam_id": str(SEED_EXAM_MAY25_ID), "department_id": str(SEED_DEPT_CSE_ID)},
        ),
        (
            "MERIT_LIST",
            {"ranking_run_id": str(SEED_RANKING_MAY25_ID)},
        ),
        (
            "EXAM_STATISTICS",
            {"exam_id": str(SEED_EXAM_MAY25_ID)},
        ),
    ]

    for tmpl, extra in templates_and_payloads:
        gen_resp = client.post(
            "/api/v1/reports/generate",
            headers=ctrl_h,
            json={"template_type": tmpl, **extra},
        )
        assert gen_resp.status_code == 202, f"{tmpl} failed: {gen_resp.text}"
        job_id = gen_resp.json()["data"]["job_id"]
        job = wait_for_async_job(client, ctrl_h, job_id)
        assert job["status"] == "COMPLETED", f"{tmpl} job failed: {job}"
        assert job["signed_url"]

        dl = client.get(job["signed_url"], headers=ctrl_h)
        assert dl.status_code == 200
        assert dl.headers.get("Content-Type", "").startswith("application/pdf")
        assert dl.content.startswith(b"%PDF-"), f"{tmpl} output missing %PDF- header"
        assert len(dl.content) > 500

    # CSV export
    csv_job_resp = client.post(
        "/api/v1/reports/export-csv",
        headers=ctrl_h,
        json={"export_scope": "RESULTS", "exam_id": str(SEED_EXAM_MAY25_ID)},
    )
    assert csv_job_resp.status_code == 202
    csv_job = wait_for_async_job(client, ctrl_h, csv_job_resp.json()["data"]["job_id"])
    assert csv_job["status"] == "COMPLETED"
    csv_dl = client.get(csv_job["signed_url"], headers=ctrl_h)
    assert csv_dl.status_code == 200
    assert "24CSE001" in csv_dl.text

    # XLSX export
    xlsx_job_resp = client.post(
        "/api/v1/reports/export-xlsx",
        headers=ctrl_h,
        json={"export_scope": "MERIT_LIST", "ranking_run_id": str(SEED_RANKING_MAY25_ID)},
    )
    assert xlsx_job_resp.status_code == 202
    xlsx_job = wait_for_async_job(client, ctrl_h, xlsx_job_resp.json()["data"]["job_id"])
    assert xlsx_job["status"] == "COMPLETED"
    xlsx_dl = client.get(xlsx_job["signed_url"], headers=ctrl_h)
    assert xlsx_dl.status_code == 200
    assert xlsx_dl.content[:2] == b"PK"
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_dl.content))
    assert wb.active.max_row >= 4  # header + 3 ranked students

    # Signed URL signature tampering & expiry rejection
    valid_url = csv_job["signed_url"]
    tampered_url = valid_url[:-4] + ("abcd" if not valid_url.endswith("abcd") else "ef01")
    assert client.get(tampered_url).status_code == 403

    expired_token = sign_storage_payload(
        {
            "asset_id": csv_job["file_asset_id"],
            "bucket": "reports",
            "path": "expired.csv",
            "exp": int(time.time()) - 60,
        }
    )
    exp_resp = client.get(f"/api/v1/storage/signed?token={expired_token}")
    assert exp_resp.status_code == 403
    assert exp_resp.json()["error"]["code"] == "SIGNED_URL_EXPIRED"

    # Student isolation on marksheets & transcripts
    own_ms = client.post(
        "/api/v1/reports/generate",
        headers=s1_h,
        json={"template_type": "INDIVIDUAL_MARKSHEET", "result_id": str(SEED_RESULT_MAY25_S1_ID)},
    )
    assert own_ms.status_code == 202
    own_job = wait_for_async_job(client, s1_h, own_ms.json()["data"]["job_id"])
    assert own_job["status"] == "COMPLETED"
    assert client.get(own_job["signed_url"], headers=s1_h).content.startswith(b"%PDF-")

    # Guardian can generate linked student1 marksheet
    g_ms = client.post(
        "/api/v1/reports/generate",
        headers=g1_h,
        json={"template_type": "INDIVIDUAL_MARKSHEET", "result_id": str(SEED_RESULT_MAY25_S1_ID)},
    )
    assert g_ms.status_code == 202

    # Student1 blocked from generating student2's marksheet/transcript or institutional reports
    assert (
        client.post(
            "/api/v1/reports/generate",
            headers=s1_h,
            json={"template_type": "INDIVIDUAL_MARKSHEET", "result_id": str(SEED_RESULT_MAY25_S2_ID)},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/reports/generate",
            headers=s1_h,
            json={"template_type": "SEMESTER_TRANSCRIPT", "student_id": str(SEED_STUDENT2_ID)},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/reports/generate",
            headers=s1_h,
            json={"template_type": "EXAM_STATISTICS", "exam_id": str(SEED_EXAM_MAY25_ID)},
        ).status_code
        == 403
    )

    # Controller generates student2 marksheet -> student1 cannot access that asset via signed URL or mint
    s2_ms = client.post(
        "/api/v1/reports/generate",
        headers=ctrl_h,
        json={"template_type": "INDIVIDUAL_MARKSHEET", "result_id": str(SEED_RESULT_MAY25_S2_ID)},
    )
    s2_job = wait_for_async_job(client, ctrl_h, s2_ms.json()["data"]["job_id"])
    assert (
        client.post(
            f"/api/v1/storage/assets/{s2_job['file_asset_id']}/signed-url",
            headers=s1_h,
        ).status_code
        in (403, 404)
    )
    assert client.get(s2_job["signed_url"], headers=s1_h).status_code == 403

    # Dashboard summary & global search smoke check
    assert client.get("/api/v1/dashboard/summary", headers=ctrl_h).status_code == 200
    assert client.get("/api/v1/dashboard/summary", headers=s1_h).status_code == 200
    search_resp = client.get("/api/v1/search?q=Ananya", headers=ctrl_h)
    assert search_resp.status_code == 200
