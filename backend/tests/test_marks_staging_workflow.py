from __future__ import annotations

import io
from uuid import uuid4

import pandas as pd
from fastapi.testclient import TestClient

from tests.conftest import (
    SEED_AY_2025_ID,
    SEED_DEPT_CSE_ID,
    SEED_FACULTY_CSE_ID,
    SEED_OFFERING_CSE_CS301_ID,
    SEED_PROG_BTECH_CSE_ID,
    SEED_SEM_3_ID,
    SEED_STUDENT1_ID,
    SEED_STUDENT2_ID,
    SEED_STUDENT3_ID,
)


def _create_isolated_exam_and_components(
    client: TestClient,
    controller_h: dict[str, str],
) -> tuple[str, list[dict], list[dict]]:
    tag = uuid4().hex[:6].upper()
    ex_resp = client.post(
        "/api/v1/exams",
        headers=controller_h,
        json={
            "name": f"Marks Workflow Exam {tag}",
            "exam_code": f"MWF-{tag}",
            "exam_type": "END_SEM",
            "academic_year_id": str(SEED_AY_2025_ID),
            "semester_id": str(SEED_SEM_3_ID),
            "department_id": str(SEED_DEPT_CSE_ID),
            "program_id": str(SEED_PROG_BTECH_CSE_ID),
            "eligibility_min_attendance_pct": "75.00",
            "status": "MARKS_ENTRY",
        },
    )
    assert ex_resp.status_code == 201, ex_resp.text
    exam_id = ex_resp.json()["data"]["id"]

    # Partial component weights (30 + 50 = 80 != 100 and != 0) -> 422
    bad_weights = client.post(
        f"/api/v1/exams/{exam_id}/components",
        headers=controller_h,
        json={
            "components": [
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "component_type": "INTERNAL_ASSESSMENT",
                    "name": "IA",
                    "max_marks": "30.00",
                    "passing_marks": "12.00",
                    "weight_percentage": "30.00",
                    "assigned_faculty_id": str(SEED_FACULTY_CSE_ID),
                    "display_order": 1,
                },
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "component_type": "END_SEMESTER",
                    "name": "EndSem",
                    "max_marks": "70.00",
                    "passing_marks": "28.00",
                    "weight_percentage": "50.00",
                    "assigned_faculty_id": str(SEED_FACULTY_CSE_ID),
                    "display_order": 2,
                },
            ]
        },
    )
    assert bad_weights.status_code == 422

    # Raw-sum mode (0.00 + 0.00) allowed, then replaced with 30 + 70 = 100 weighted mode
    raw_ok = client.post(
        f"/api/v1/exams/{exam_id}/components",
        headers=controller_h,
        json={
            "components": [
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "component_type": "INTERNAL_ASSESSMENT",
                    "name": "IA Raw",
                    "max_marks": "30.00",
                    "passing_marks": "12.00",
                    "weight_percentage": "0.00",
                    "assigned_faculty_id": str(SEED_FACULTY_CSE_ID),
                    "display_order": 1,
                },
            ]
        },
    )
    assert raw_ok.status_code == 201

    weighted_ok = client.put(
        f"/api/v1/exams/{exam_id}/components",
        headers=controller_h,
        json={
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "components": [
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "component_type": "INTERNAL_ASSESSMENT",
                    "name": "Internal Assessment",
                    "max_marks": "30.00",
                    "passing_marks": "12.00",
                    "weight_percentage": "30.00",
                    "assigned_faculty_id": str(SEED_FACULTY_CSE_ID),
                    "display_order": 1,
                },
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "component_type": "END_SEMESTER",
                    "name": "End Semester Theory",
                    "max_marks": "70.00",
                    "passing_marks": "28.00",
                    "weight_percentage": "70.00",
                    "assigned_faculty_id": str(SEED_FACULTY_CSE_ID),
                    "display_order": 2,
                },
            ],
        },
    )
    assert weighted_ok.status_code == 200, weighted_ok.text
    components = weighted_ok.json()["data"]

    # Sync registrations from enrollments for CS301
    sync_resp = client.post(
        f"/api/v1/exams/{exam_id}/registrations",
        headers=controller_h,
        json={"auto_sync": True, "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
    )
    assert sync_resp.status_code == 201, sync_resp.text
    regs = sync_resp.json()["data"]["registrations"]
    assert len(regs) == 3

    return exam_id, components, regs


def test_exam_eligibility_and_manual_marks_grid_validation(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    ctrl_h = role_headers["controller"]
    fac_h = role_headers["faculty.cse"]

    exam_id, comps, regs = _create_isolated_exam_and_components(client, ctrl_h)
    ia_comp = next(c for c in comps if c["component_type"] == "INTERNAL_ASSESSMENT")
    reg_by_stu = {r["student_id"]: r for r in regs}
    reg1_id = reg_by_stu[str(SEED_STUDENT1_ID)]["id"]
    reg2_id = reg_by_stu[str(SEED_STUDENT2_ID)]["id"]
    reg3_id = reg_by_stu[str(SEED_STUDENT3_ID)]["id"]

    # Eligibility check: mark student3 low attendance -> DEBARRED, then restore REGISTERED
    elig_bad = client.post(
        f"/api/v1/exams/{exam_id}/eligibility",
        headers=ctrl_h,
        json={
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "min_attendance_pct": "75.00",
            "records": [{"registration_id": reg3_id, "attendance_pct": "60.00"}],
        },
    )
    assert elig_bad.status_code == 200
    assert elig_bad.json()["data"]["ineligible_count"] == 1

    elig_restore = client.post(
        f"/api/v1/exams/{exam_id}/eligibility",
        headers=ctrl_h,
        json={
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "records": [{"registration_id": reg3_id, "attendance_pct": "90.00"}],
        },
    )
    assert elig_restore.status_code == 200
    assert elig_restore.json()["data"]["ineligible_count"] == 0

    # Invalid manual grid entries: is_absent=true with marks -> 422
    bad_absent = client.put(
        "/api/v1/marks/grid",
        headers=fac_h,
        json={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "entries": [
                {
                    "exam_registration_id": reg1_id,
                    "exam_component_id": ia_comp["id"],
                    "marks_obtained": "10.00",
                    "is_absent": True,
                }
            ],
        },
    )
    assert bad_absent.status_code == 422

    # Negative marks -> 422
    bad_neg = client.put(
        "/api/v1/marks/grid",
        headers=fac_h,
        json={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "entries": [
                {
                    "exam_registration_id": reg1_id,
                    "exam_component_id": ia_comp["id"],
                    "marks_obtained": "-1.00",
                    "is_absent": False,
                }
            ],
        },
    )
    assert bad_neg.status_code == 422

    # Over max_marks (31 > 30) -> 422
    bad_over = client.put(
        "/api/v1/marks/grid",
        headers=fac_h,
        json={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "entries": [
                {
                    "exam_registration_id": reg1_id,
                    "exam_component_id": ia_comp["id"],
                    "marks_obtained": "31.00",
                    "is_absent": False,
                }
            ],
        },
    )
    assert bad_over.status_code == 422

    # Valid DRAFT save including is_absent=true with marks_obtained=None
    ok_save = client.put(
        "/api/v1/marks/grid",
        headers=fac_h,
        json={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "entries": [
                {
                    "exam_registration_id": reg1_id,
                    "exam_component_id": ia_comp["id"],
                    "marks_obtained": "28.00",
                    "is_absent": False,
                },
                {
                    "exam_registration_id": reg2_id,
                    "exam_component_id": ia_comp["id"],
                    "marks_obtained": "24.50",
                    "is_absent": False,
                },
                {
                    "exam_registration_id": reg3_id,
                    "exam_component_id": ia_comp["id"],
                    "marks_obtained": None,
                    "is_absent": True,
                    "remarks": "Medical leave",
                },
            ],
        },
    )
    assert ok_save.status_code == 200, ok_save.text
    assert ok_save.json()["data"]["saved_count"] == 3

    grid = client.get(
        f"/api/v1/marks/grid?exam_id={exam_id}&course_offering_id={SEED_OFFERING_CSE_CS301_ID}",
        headers=fac_h,
    )
    assert grid.status_code == 200
    rows = {r["roll_number"]: r for r in grid.json()["data"]["rows"]}
    assert rows["24CSE001"]["components"][ia_comp["id"]]["marks_obtained"] == "28.00"
    assert rows["24CSE003"]["components"][ia_comp["id"]]["is_absent"] is True
    assert rows["24CSE003"]["components"][ia_comp["id"]]["marks_obtained"] is None


def test_two_step_csv_and_xlsx_bulk_import_atomic_rollback_and_workflow_lock_correct(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    ctrl_h = role_headers["controller"]
    hod_h = role_headers["hod.cse"]
    fac_h = role_headers["faculty.cse"]
    super_h = role_headers["superadmin"]

    exam_id, comps, _regs = _create_isolated_exam_and_components(client, ctrl_h)
    ia_comp = next(c for c in comps if c["component_type"] == "INTERNAL_ASSESSMENT")
    end_comp = next(c for c in comps if c["component_type"] == "END_SEMESTER")

    # 1. Invalid CSV (valid row + duplicate roll + unknown student + out-of-range + missing marks)
    bad_csv = (
        "Roll No,Score,Absent\n"
        "24CSE001,25,no\n"
        "24CSE001,26,no\n"
        "UNKNOWN_ROLL,20,no\n"
        "24CSE002,99,no\n"
        "24CSE003,,no\n"
    ).encode("utf-8")

    up_bad = client.post(
        "/api/v1/marks/import/upload",
        headers=fac_h,
        data={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "exam_component_id": ia_comp["id"],
        },
        files={"file": ("bad_ia.csv", bad_csv, "text/csv")},
    )
    assert up_bad.status_code == 201, up_bad.text
    bad_batch_id = up_bad.json()["data"]["batch_id"]
    assert up_bad.json()["data"]["headers"] == ["Roll No", "Score", "Absent"]

    stage_bad = client.post(
        f"/api/v1/marks/import/{bad_batch_id}/stage",
        headers=fac_h,
        json={
            "column_mapping": {
                "roll_number": "Roll No",
                "marks_obtained": "Score",
                "is_absent": "Absent",
            }
        },
    )
    assert stage_bad.status_code == 200, stage_bad.text
    assert stage_bad.json()["data"]["valid_rows"] == 1
    assert stage_bad.json()["data"]["error_rows"] == 4

    prev_bad = client.get(f"/api/v1/marks/import/{bad_batch_id}/preview", headers=fac_h)
    assert prev_bad.status_code == 200
    assert prev_bad.json()["data"]["error_rows"] == 4

    commit_bad = client.post(f"/api/v1/marks/import/{bad_batch_id}/commit", headers=fac_h)
    assert commit_bad.status_code == 422
    assert commit_bad.json()["error"]["code"] == "IMPORT_VALIDATION_FAILED"

    # Verify ZERO partial writes to marks!
    grid_after_fail = client.get(
        f"/api/v1/marks/grid?exam_id={exam_id}&course_offering_id={SEED_OFFERING_CSE_CS301_ID}",
        headers=fac_h,
    ).json()["data"]
    for row in grid_after_fail["rows"]:
        assert row["components"][ia_comp["id"]]["mark_id"] is None

    # 2. Valid CSV upload -> stage -> preview -> commit for IA
    good_csv = (
        "Roll No,Score,Absent\n"
        "24CSE001,27.5,no\n"
        "24CSE002,26,no\n"
        "24CSE003,22,no\n"
    ).encode("utf-8")
    up_csv = client.post(
        "/api/v1/marks/import/upload",
        headers=fac_h,
        data={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "exam_component_id": ia_comp["id"],
        },
        files={"file": ("good_ia.csv", good_csv, "text/csv")},
    )
    assert up_csv.status_code == 201
    csv_batch_id = up_csv.json()["data"]["batch_id"]

    st_csv = client.post(
        f"/api/v1/marks/import/{csv_batch_id}/stage",
        headers=fac_h,
        json={
            "column_mapping": {
                "roll_number": "Roll No",
                "marks_obtained": "Score",
                "is_absent": "Absent",
            }
        },
    )
    assert st_csv.status_code == 200
    assert st_csv.json()["data"]["error_rows"] == 0
    assert st_csv.json()["data"]["valid_rows"] == 3

    cm_csv = client.post(f"/api/v1/marks/import/{csv_batch_id}/commit", headers=fac_h)
    assert cm_csv.status_code == 200
    assert cm_csv.json()["data"]["status"] == "COMMITTED"
    assert cm_csv.json()["data"]["committed_count"] == 3

    # 3. Valid XLSX upload -> stage -> commit for EndSem
    df = pd.DataFrame(
        [
            {"Roll": "24CSE001", "EndMarks": 64, "IsAbs": "false"},
            {"Roll": "24CSE002", "EndMarks": 62, "IsAbs": "false"},
            {"Roll": "24CSE003", "EndMarks": 50, "IsAbs": "false"},
        ]
    )
    xlsx_buf = io.BytesIO()
    df.to_excel(xlsx_buf, index=False, engine="openpyxl")

    up_xlsx = client.post(
        "/api/v1/marks/import/upload",
        headers=fac_h,
        data={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "exam_component_id": end_comp["id"],
        },
        files={
            "file": (
                "good_end.xlsx",
                xlsx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up_xlsx.status_code == 201, up_xlsx.text
    xlsx_batch_id = up_xlsx.json()["data"]["batch_id"]

    st_xlsx = client.post(
        f"/api/v1/marks/import/{xlsx_batch_id}/stage",
        headers=fac_h,
        json={
            "column_mapping": {
                "roll_number": "Roll",
                "marks_obtained": "EndMarks",
                "is_absent": "IsAbs",
            }
        },
    )
    assert st_xlsx.status_code == 200
    assert st_xlsx.json()["data"]["error_rows"] == 0

    cm_xlsx = client.post(f"/api/v1/marks/import/{xlsx_batch_id}/commit", headers=fac_h)
    assert cm_xlsx.status_code == 200
    assert cm_xlsx.json()["data"]["committed_count"] == 6 - 3  # 3 marks

    # 4. Workflow transitions: submit -> verify -> lock
    sub_resp = client.post(
        "/api/v1/marks/submit",
        headers=fac_h,
        json={"exam_id": exam_id, "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
    )
    assert sub_resp.status_code == 200
    assert sub_resp.json()["data"]["transitioned_count"] == 6

    # Faculty blocked from editing SUBMITTED marks
    grid_sub = client.get(
        f"/api/v1/marks/grid?exam_id={exam_id}&course_offering_id={SEED_OFFERING_CSE_CS301_ID}",
        headers=fac_h,
    ).json()["data"]
    s1_row = next(r for r in grid_sub["rows"] if r["roll_number"] == "24CSE001")
    s1_reg_id = s1_row["exam_registration_id"]
    s1_ia_mark_id = s1_row["components"][ia_comp["id"]]["mark_id"]

    edit_submitted = client.put(
        "/api/v1/marks/grid",
        headers=fac_h,
        json={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "entries": [
                {
                    "exam_registration_id": s1_reg_id,
                    "exam_component_id": ia_comp["id"],
                    "marks_obtained": "29.00",
                    "is_absent": False,
                }
            ],
        },
    )
    assert edit_submitted.status_code == 422
    assert edit_submitted.json()["error"]["code"] == "MARK_NOT_DRAFT"

    # HOD verifies SUBMITTED -> VERIFIED
    ver_resp = client.post(
        "/api/v1/marks/verify",
        headers=hod_h,
        json={"exam_id": exam_id, "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
    )
    assert ver_resp.status_code == 200
    assert ver_resp.json()["data"]["transitioned_count"] == 6

    # Controller locks VERIFIED -> LOCKED
    lock_resp = client.post(
        "/api/v1/marks/lock",
        headers=ctrl_h,
        json={"exam_id": exam_id, "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
    )
    assert lock_resp.status_code == 200
    assert lock_resp.json()["data"]["transitioned_count"] == 6

    # Faculty blocked from editing LOCKED marks
    edit_locked = client.put(
        "/api/v1/marks/grid",
        headers=fac_h,
        json={
            "exam_id": exam_id,
            "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
            "entries": [
                {
                    "exam_registration_id": s1_reg_id,
                    "exam_component_id": ia_comp["id"],
                    "marks_obtained": "30.00",
                    "is_absent": False,
                }
            ],
        },
    )
    assert edit_locked.status_code == 422

    # Controlled correction: reason < 10 chars rejected 422; valid reason succeeds and logs history + audit
    short_corr = client.post(
        "/api/v1/marks/correct",
        headers=ctrl_h,
        json={"mark_id": s1_ia_mark_id, "marks_obtained": "29.00", "reason": "too short"},
    )
    assert short_corr.status_code == 422

    ok_corr = client.post(
        "/api/v1/marks/correct",
        headers=ctrl_h,
        json={
            "mark_id": s1_ia_mark_id,
            "marks_obtained": "29.00",
            "reason": "Recounted internal assessment script verified by exam cell.",
        },
    )
    assert ok_corr.status_code == 200
    assert ok_corr.json()["data"]["marks_obtained"] == "29.00"

    hist_resp = client.get(f"/api/v1/marks/history?mark_id={s1_ia_mark_id}", headers=ctrl_h)
    assert hist_resp.status_code == 200
    actions = [h["action"] for h in hist_resp.json()["data"]]
    assert {"CREATE", "SUBMIT", "VERIFY", "LOCK", "CORRECT"}.issubset(set(actions))

    audit_resp = client.get("/api/v1/admin/audit-logs?action=MARKS_CORRECTED", headers=super_h)
    assert audit_resp.status_code == 200
    assert any(a["resource_id"] == s1_ia_mark_id for a in audit_resp.json()["data"])
