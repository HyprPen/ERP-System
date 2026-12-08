from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from app.results.engine import (
    ComponentMarkInput,
    GradeBandSpec,
    GradeSchemeSpec,
    HistoricalAttempt,
    SubjectCalculationInput,
    compute_student_exam_result,
    compute_subject_result,
    quantize_decimal,
    validate_grade_bands,
)
from tests.conftest import (
    SEED_AY_2025_ID,
    SEED_COURSE_CS201_ID,
    SEED_COURSE_CS301_ID,
    SEED_DEPT_CSE_ID,
    SEED_FACULTY_CSE_ID,
    SEED_OFFERING_CSE_CS301_ID,
    SEED_PROG_BTECH_CSE_ID,
    SEED_SEM_3_ID,
    SEED_STUDENT1_ID,
    SEED_STUDENT2_ID,
    SEED_STUDENT3_ID,
)


def _ug_scheme() -> GradeSchemeSpec:
    return GradeSchemeSpec(
        scheme_id=None,
        version=1,
        rounding_scale=2,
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


def test_engine_decimal_rounding_boundaries_and_band_validation() -> None:
    scheme = _ug_scheme()
    assert validate_grade_bands(scheme.bands) == []

    # Gap detection
    gapped = list(scheme.bands)
    gapped[0] = GradeBandSpec(Decimal("90.05"), Decimal("100.00"), "O", Decimal("10.00"), True, 1)
    assert any("Gap" in e for e in validate_grade_bands(gapped))

    # Overlap detection
    overlapped = list(scheme.bands)
    overlapped[0] = GradeBandSpec(Decimal("89.50"), Decimal("100.00"), "O", Decimal("10.00"), True, 1)
    assert any("Overlapping" in e for e in validate_grade_bands(overlapped))

    # ROUND_HALF_UP boundary checks: 89.994 -> 89.99 (A+), 89.995 -> 90.00 (O), 90.00 -> 90.00 (O)
    assert quantize_decimal(Decimal("89.994"), 2) == Decimal("89.99")
    assert quantize_decimal(Decimal("89.995"), 2) == Decimal("90.00")

    def _single_comp_subject(marks_val: Decimal, max_val: Decimal) -> SubjectCalculationInput:
        return SubjectCalculationInput(
            course_offering_id=SEED_OFFERING_CSE_CS301_ID,
            course_id=SEED_COURSE_CS301_ID,
            course_code="CS301",
            course_title="DBMS",
            credits=Decimal("4.00"),
            exam_registration_id=uuid4(),
            registration_status="REGISTERED",
            is_eligible=True,
            components=[
                ComponentMarkInput(
                    component_id=uuid4(),
                    component_type="END_SEMESTER",
                    name="Theory",
                    max_marks=max_val,
                    passing_marks=Decimal("0.00"),
                    weight_percentage=Decimal("100.00"),
                    is_mandatory_to_pass=True,
                    marks_obtained=marks_val,
                    is_absent=False,
                    has_mark_record=True,
                )
            ],
        )

    res_89_994 = compute_subject_result(_single_comp_subject(Decimal("89.994"), Decimal("100.00")), scheme)
    assert res_89_994.weighted_percentage == Decimal("89.99")
    assert res_89_994.grade_letter == "A+"
    assert res_89_994.grade_point == Decimal("9.00")

    res_89_995 = compute_subject_result(_single_comp_subject(Decimal("89.995"), Decimal("100.00")), scheme)
    assert res_89_995.weighted_percentage == Decimal("90.00")
    assert res_89_995.grade_letter == "O"
    assert res_89_995.grade_point == Decimal("10.00")

    res_90_00 = compute_subject_result(_single_comp_subject(Decimal("90.00"), Decimal("100.00")), scheme)
    assert res_90_00.grade_letter == "O"


def test_engine_component_fail_sgpa_cgpa_dedup_and_status_precedence() -> None:
    scheme = _ug_scheme()

    # Student scores 30/30 in IA (100%) and 20/70 in EndSem (passing=28) -> total 50/100 (50% >= 40%),
    # yet MUST FAIL because mandatory EndSem component failed!
    comp_fail_subj = SubjectCalculationInput(
        course_offering_id=uuid4(),
        course_id=SEED_COURSE_CS301_ID,
        course_code="CS301",
        course_title="DBMS",
        credits=Decimal("4.00"),
        exam_registration_id=uuid4(),
        registration_status="REGISTERED",
        is_eligible=True,
        components=[
            ComponentMarkInput(uuid4(), "INTERNAL_ASSESSMENT", "IA", Decimal("30"), Decimal("12"), Decimal("30"), True, Decimal("30"), False, True),
            ComponentMarkInput(uuid4(), "END_SEMESTER", "EndSem", Decimal("70"), Decimal("28"), Decimal("70"), True, Decimal("20"), False, True),
        ],
    )
    comp_pass_subj = SubjectCalculationInput(
        course_offering_id=uuid4(),
        course_id=SEED_COURSE_CS201_ID,
        course_code="CS201",
        course_title="DSA (Cleared Backlog)",
        credits=Decimal("4.00"),
        exam_registration_id=uuid4(),
        registration_status="REGISTERED",
        is_eligible=True,
        components=[
            ComponentMarkInput(uuid4(), "END_SEMESTER", "EndSem", Decimal("100"), Decimal("40"), Decimal("100"), True, Decimal("85"), False, True),
        ],
    )

    # Historical attempt had CS201 as FAIL (GP=0.00) in Sem 2; current Sem 3 clears CS201 with A+ (GP=9.00)!
    # Also CS301 failed -> SGPA = (0*4 + 9*4) / 8 = 4.50, backlog_count = 1, status = FAIL
    # CGPA deduplicates CS201 keeping Sem 3 PASS (GP=9.00) + CS301 FAIL (GP=0.00) -> 4.50
    now = datetime.now(timezone.utc)
    hist = [
        HistoricalAttempt(
            course_id=SEED_COURSE_CS201_ID,
            academic_year_start_date=date(2024, 8, 1),
            semester_number=2,
            calculated_at=now - timedelta(days=90),
            credits=Decimal("4.00"),
            grade_point=Decimal("0.00"),
            subject_status="FAIL",
        )
    ]
    calc = compute_student_exam_result(
        [comp_fail_subj, comp_pass_subj],
        scheme,
        current_ay_start_date=date(2025, 8, 1),
        current_semester_number=3,
        current_calculated_at=now,
        historical_attempts=hist,
    )
    assert calc.subjects[0].subject_status == "FAIL"
    assert calc.subjects[0].grade_point == Decimal("0.00")
    assert calc.subjects[0].is_backlog is True
    assert calc.subjects[1].subject_status == "PASS"
    assert calc.sgpa == Decimal("4.50")
    assert calc.cgpa == Decimal("4.50")
    assert calc.credits_attempted == Decimal("8.00")
    assert calc.credits_earned == Decimal("4.00")
    assert calc.backlog_count == 1
    assert calc.result_status == "FAIL"

    # Status precedence: MALPRACTICE > WITHHELD > INCOMPLETE > ABSENT > FAIL > PASS
    def _status_subj(reg_status: str, missing: bool = False, absent: bool = False) -> SubjectCalculationInput:
        return SubjectCalculationInput(
            course_offering_id=uuid4(),
            course_id=uuid4(),
            course_code="X",
            course_title="X",
            credits=Decimal("3.00"),
            exam_registration_id=uuid4(),
            registration_status=reg_status,
            is_eligible=True,
            components=[
                ComponentMarkInput(
                    uuid4(),
                    "END_SEMESTER",
                    "Theory",
                    Decimal("100"),
                    Decimal("40"),
                    Decimal("100"),
                    True,
                    None if (missing or absent) else Decimal("80"),
                    absent,
                    not missing,
                )
            ],
        )

    assert compute_student_exam_result(
        [_status_subj("REGISTERED", absent=True), _status_subj("REGISTERED", missing=True)],
        scheme,
        current_ay_start_date=date(2025, 8, 1),
        current_semester_number=3,
        current_calculated_at=now,
    ).result_status == "INCOMPLETE"

    assert compute_student_exam_result(
        [_status_subj("WITHHELD"), _status_subj("REGISTERED", missing=True)],
        scheme,
        current_ay_start_date=date(2025, 8, 1),
        current_semester_number=3,
        current_calculated_at=now,
    ).result_status == "WITHHELD"

    assert compute_student_exam_result(
        [_status_subj("MALPRACTICE"), _status_subj("WITHHELD")],
        scheme,
        current_ay_start_date=date(2025, 8, 1),
        current_semester_number=3,
        current_calculated_at=now,
    ).result_status == "MALPRACTICE"


def test_grade_schemes_api_rejects_invalid_bands_and_accepts_valid_scheme(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    ctrl_h = role_headers["controller"]
    tag = uuid4().hex[:6].upper()

    # Gapped bands rejected 422
    bad_scheme = client.post(
        "/api/v1/grade-schemes",
        headers=ctrl_h,
        json={
            "name": f"Bad Gapped Scheme {tag}",
            "code": f"BAD-{tag}",
            "bands": [
                {"min_percentage": "50.00", "max_percentage": "100.00", "grade_letter": "P", "grade_point": "6.00", "is_pass": True, "display_order": 1},
                {"min_percentage": "0.00", "max_percentage": "40.00", "grade_letter": "F", "grade_point": "0.00", "is_pass": False, "display_order": 2},
            ],
        },
    )
    assert bad_scheme.status_code == 422
    assert bad_scheme.json()["error"]["code"] == "INVALID_GRADE_BANDS"

    # Valid gapless scheme accepted
    good_scheme = client.post(
        "/api/v1/grade-schemes",
        headers=ctrl_h,
        json={
            "name": f"Custom Scheme {tag}",
            "code": f"CUST-{tag}",
            "pass_percentage": "40.00",
            "bands": [
                {"min_percentage": "75.00", "max_percentage": "100.00", "grade_letter": "D", "grade_point": "10.00", "is_pass": True, "display_order": 1},
                {"min_percentage": "40.00", "max_percentage": "74.99", "grade_letter": "P", "grade_point": "6.00", "is_pass": True, "display_order": 2},
                {"min_percentage": "0.00", "max_percentage": "39.99", "grade_letter": "F", "grade_point": "0.00", "is_pass": False, "display_order": 3},
            ],
        },
    )
    assert good_scheme.status_code == 201, good_scheme.text
    assert len(good_scheme.json()["data"]["bands"]) == 3


def test_full_result_lifecycle_scheduled_publish_revision_and_revaluation(
    client: TestClient, role_headers: dict[str, dict[str, str]]
) -> None:
    ctrl_h = role_headers["controller"]
    hod_h = role_headers["hod.cse"]
    fac_h = role_headers["faculty.cse"]
    s1_h = role_headers["student1"]
    g1_h = role_headers["guardian1"]
    super_h = role_headers["superadmin"]

    tag = uuid4().hex[:6].upper()
    ex_resp = client.post(
        "/api/v1/exams",
        headers=ctrl_h,
        json={
            "name": f"Lifecycle Test Exam {tag}",
            "exam_code": f"LC-{tag}",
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

    comps = client.post(
        f"/api/v1/exams/{exam_id}/components",
        headers=ctrl_h,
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
                    "weight_percentage": "70.00",
                    "assigned_faculty_id": str(SEED_FACULTY_CSE_ID),
                    "display_order": 2,
                },
            ]
        },
    ).json()["data"]
    ia_id = next(c["id"] for c in comps if c["component_type"] == "INTERNAL_ASSESSMENT")
    end_id = next(c["id"] for c in comps if c["component_type"] == "END_SEMESTER")

    regs = client.post(
        f"/api/v1/exams/{exam_id}/registrations",
        headers=ctrl_h,
        json={"auto_sync": True, "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID)},
    ).json()["data"]["registrations"]
    reg_by_stu = {r["student_id"]: r["id"] for r in regs}

    # Save DRAFT marks: student1=85 (A+), student2=92 (O), student3=65 (B+)
    entries = [
        {"exam_registration_id": reg_by_stu[str(SEED_STUDENT1_ID)], "exam_component_id": ia_id, "marks_obtained": "25.00", "is_absent": False},
        {"exam_registration_id": reg_by_stu[str(SEED_STUDENT1_ID)], "exam_component_id": end_id, "marks_obtained": "60.00", "is_absent": False},
        {"exam_registration_id": reg_by_stu[str(SEED_STUDENT2_ID)], "exam_component_id": ia_id, "marks_obtained": "28.00", "is_absent": False},
        {"exam_registration_id": reg_by_stu[str(SEED_STUDENT2_ID)], "exam_component_id": end_id, "marks_obtained": "64.00", "is_absent": False},
        {"exam_registration_id": reg_by_stu[str(SEED_STUDENT3_ID)], "exam_component_id": ia_id, "marks_obtained": "20.00", "is_absent": False},
        {"exam_registration_id": reg_by_stu[str(SEED_STUDENT3_ID)], "exam_component_id": end_id, "marks_obtained": "45.00", "is_absent": False},
    ]
    assert (
        client.put(
            "/api/v1/marks/grid",
            headers=fac_h,
            json={"exam_id": exam_id, "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID), "entries": entries},
        ).status_code
        == 200
    )

    # Non-mutating calculation preview
    prev_resp = client.post("/api/v1/results/preview", headers=hod_h, json={"exam_id": exam_id})
    assert prev_resp.status_code == 200, prev_resp.text
    assert prev_resp.json()["data"]["is_preview"] is True
    assert prev_resp.json()["data"]["student_count"] == 3
    # Verify preview did not persist results
    assert len(client.get(f"/api/v1/results?exam_id={exam_id}", headers=ctrl_h).json()["data"]) == 0

    # Marks submit -> verify, then Result lifecycle submit -> verify -> calculate
    assert client.post("/api/v1/marks/submit", headers=fac_h, json={"exam_id": exam_id}).status_code == 200
    sub_lc = client.post(
        "/api/v1/results/lifecycle/submit",
        headers=hod_h,
        json={"exam_id": exam_id, "department_id": str(SEED_DEPT_CSE_ID)},
    )
    assert sub_lc.status_code == 200, sub_lc.text
    pub_id = sub_lc.json()["data"]["id"]
    assert sub_lc.json()["data"]["lifecycle_status"] == "SUBMITTED"

    assert client.post("/api/v1/marks/verify", headers=hod_h, json={"exam_id": exam_id}).status_code == 200
    ver_lc = client.post(
        "/api/v1/results/lifecycle/verify",
        headers=hod_h,
        json={"publication_id": pub_id},
    )
    assert ver_lc.status_code == 200
    assert ver_lc.json()["data"]["lifecycle_status"] == "VERIFIED"

    calc_resp = client.post(
        "/api/v1/results/calculate",
        headers=ctrl_h,
        json={"exam_id": exam_id, "publication_id": pub_id},
    )
    assert calc_resp.status_code == 200, calc_resp.text
    assert calc_resp.json()["data"]["publication"]["lifecycle_status"] == "CALCULATED"
    calc_results = {r["student_id"]: r for r in calc_resp.json()["data"]["results"]}
    s1_res_id = calc_results[str(SEED_STUDENT1_ID)]["id"]

    # Before publish, student1 & guardian1 CANNOT see unpublished result (RLS hides row -> 403/404)
    assert client.get(f"/api/v1/results/{s1_res_id}", headers=s1_h).status_code in (403, 404)
    assert client.get(f"/api/v1/results/{s1_res_id}", headers=g1_h).status_code in (403, 404)
    assert all(r["exam_id"] != exam_id for r in client.get("/api/v1/results", headers=s1_h).json()["data"])

    # Approve with scheduled_publish_at in the past -> locks marks atomically
    due_time = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
    app_resp = client.post(
        "/api/v1/results/lifecycle/approve",
        headers=ctrl_h,
        json={"publication_id": pub_id, "scheduled_publish_at": due_time},
    )
    assert app_resp.status_code == 200, app_resp.text
    assert app_resp.json()["data"]["lifecycle_status"] == "APPROVED"

    grid_locked = client.get(
        f"/api/v1/marks/grid?exam_id={exam_id}&course_offering_id={SEED_OFFERING_CSE_CS301_ID}",
        headers=ctrl_h,
    ).json()["data"]
    for row in grid_locked["rows"]:
        assert row["components"][ia_id]["workflow_status"] == "LOCKED"
        assert row["components"][end_id]["workflow_status"] == "LOCKED"

    # Trigger scheduled publication deterministically
    sched_resp = client.post("/api/v1/results/publications/process-scheduled", headers=ctrl_h)
    assert sched_resp.status_code == 200, sched_resp.text
    assert any(p["publication_id"] == pub_id for p in sched_resp.json()["data"]["publications"])

    # Now student1 & guardian1 CAN view published result and received notifications
    s1_detail = client.get(f"/api/v1/results/{s1_res_id}", headers=s1_h)
    assert s1_detail.status_code == 200
    assert s1_detail.json()["data"]["is_published"] is True
    assert s1_detail.json()["data"]["percentage"] == "85.00"
    assert client.get(f"/api/v1/results/{s1_res_id}", headers=g1_h).status_code == 200

    s1_notifs = client.get("/api/v1/notifications", headers=s1_h).json()["data"]
    assert any(f"Lifecycle Test Exam {tag}" in n["title"] for n in s1_notifs)

    # Immutable post-publication revision (85 -> 91 => A+ -> O, rev #2)
    rev_resp = client.post(
        f"/api/v1/results/{s1_res_id}/revise",
        headers=ctrl_h,
        json={
            "reason": "Totaling discrepancy corrected by Examination Controller",
            "mark_updates": [
                {
                    "course_offering_id": str(SEED_OFFERING_CSE_CS301_ID),
                    "exam_component_id": end_id,
                    "marks_obtained": "66.00",
                    "is_absent": False,
                }
            ],
        },
    )
    assert rev_resp.status_code == 200, rev_resp.text
    assert rev_resp.json()["data"]["result"]["current_revision_no"] == 2
    assert rev_resp.json()["data"]["result"]["percentage"] == "91.00"
    assert rev_resp.json()["data"]["revision"]["previous_snapshot"]["percentage"] == "85.00"
    assert rev_resp.json()["data"]["revision"]["new_snapshot"]["percentage"] == "91.00"

    # Student1 submits revaluation -> HOD reviews -> Controller approves & applies (rev #3)
    s1_subj_id = rev_resp.json()["data"]["result"]["subjects"][0]["id"]
    rev_req = client.post(
        "/api/v1/revaluations",
        headers=s1_h,
        json={
            "result_id": s1_res_id,
            "result_subject_id": s1_subj_id,
            "request_type": "REVALUATION",
            "reason": "Requesting script re-evaluation for Q4.",
        },
    )
    assert rev_req.status_code == 201, rev_req.text
    rev_req_id = rev_req.json()["data"]["id"]

    assert (
        client.post(
            f"/api/v1/revaluations/{rev_req_id}/review",
            headers=hod_h,
            json={"reviewer_remarks": "Forwarded to exam cell for re-evaluation."},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/revaluations/{rev_req_id}/approve",
            headers=ctrl_h,
            json={
                "reviewer_remarks": "2 marks awarded after re-evaluation.",
                "revised_marks_payload": {
                    "exam_component_id": end_id,
                    "marks_obtained": "68.00",
                },
            },
        ).status_code
        == 200
    )
    apply_resp = client.post(
        f"/api/v1/revaluations/{rev_req_id}/apply",
        headers=ctrl_h,
        json={"reason": "Applied approved revaluation marks update."},
    )
    assert apply_resp.status_code == 200, apply_resp.text
    assert apply_resp.json()["data"]["revaluation"]["status"] == "APPLIED"
    assert apply_resp.json()["data"]["revision_no"] == 3
    assert apply_resp.json()["data"]["result"]["percentage"] == "93.00"

    revs_list = client.get(f"/api/v1/results/{s1_res_id}/revisions", headers=super_h).json()["data"]
    assert len(revs_list) == 2

    # Archive published result batch
    arch_resp = client.post(
        "/api/v1/results/lifecycle/archive",
        headers=ctrl_h,
        json={"publication_id": pub_id},
    )
    assert arch_resp.status_code == 200
    assert arch_resp.json()["data"]["lifecycle_status"] == "ARCHIVED"
