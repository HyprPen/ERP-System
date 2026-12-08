from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import UUID

CALCULATION_VERSION = "1.0.0"

STATUS_PRECEDENCE = {
    "MALPRACTICE": 6,
    "WITHHELD": 5,
    "INCOMPLETE": 4,
    "ABSENT": 3,
    "FAIL": 2,
    "PASS": 1,
}


def quantize_decimal(value: Decimal, scale: int = 2) -> Decimal:
    q = Decimal("1") if scale == 0 else Decimal("1." + ("0" * scale))
    return Decimal(value).quantize(q, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class GradeBandSpec:
    min_percentage: Decimal
    max_percentage: Decimal
    grade_letter: str
    grade_point: Decimal
    is_pass: bool
    display_order: int = 1


@dataclass(frozen=True)
class GradeSchemeSpec:
    scheme_id: UUID | None
    version: int
    rounding_scale: int
    pass_percentage: Decimal
    bands: list[GradeBandSpec]


@dataclass(frozen=True)
class ComponentMarkInput:
    component_id: UUID
    component_type: str
    name: str
    max_marks: Decimal
    passing_marks: Decimal
    weight_percentage: Decimal
    is_mandatory_to_pass: bool
    marks_obtained: Decimal | None
    is_absent: bool
    has_mark_record: bool


@dataclass(frozen=True)
class SubjectCalculationInput:
    course_offering_id: UUID
    course_id: UUID
    course_code: str
    course_title: str
    credits: Decimal
    exam_registration_id: UUID
    registration_status: str
    is_eligible: bool
    components: list[ComponentMarkInput]


@dataclass(frozen=True)
class SubjectCalculationResult:
    course_offering_id: UUID
    course_id: UUID
    exam_registration_id: UUID
    raw_marks_obtained: Decimal
    raw_max_marks: Decimal
    weighted_percentage: Decimal
    grade_letter: str
    grade_point: Decimal
    credits: Decimal
    credits_earned: Decimal
    component_breakdown: list[dict[str, Any]]
    subject_status: str
    is_backlog: bool


@dataclass(frozen=True)
class HistoricalAttempt:
    course_id: UUID
    academic_year_start_date: date
    semester_number: int
    calculated_at: datetime
    credits: Decimal
    grade_point: Decimal
    subject_status: str


@dataclass(frozen=True)
class StudentResultCalculation:
    total_marks_obtained: Decimal
    max_total_marks: Decimal
    percentage: Decimal
    sgpa: Decimal
    cgpa: Decimal
    credits_attempted: Decimal
    credits_earned: Decimal
    backlog_count: int
    result_status: str
    calculation_version: str
    subjects: list[SubjectCalculationResult] = field(default_factory=list)


def validate_grade_bands(bands: list[GradeBandSpec]) -> list[str]:
    """Validate that grade bands strictly cover [0.00, 100.00] without gaps or overlaps."""
    errors: list[str] = []
    if not bands:
        return ["At least one grade band is required"]

    normalized = sorted(
        [
            GradeBandSpec(
                min_percentage=quantize_decimal(b.min_percentage, 2),
                max_percentage=quantize_decimal(b.max_percentage, 2),
                grade_letter=b.grade_letter.strip(),
                grade_point=quantize_decimal(b.grade_point, 2),
                is_pass=b.is_pass,
                display_order=b.display_order,
            )
            for b in bands
        ],
        key=lambda x: (x.min_percentage, x.max_percentage),
    )

    seen_letters: set[str] = set()
    for idx, band in enumerate(normalized):
        if not band.grade_letter:
            errors.append(f"Band {idx + 1}: grade_letter cannot be empty")
        if band.grade_letter in seen_letters:
            errors.append(f"Duplicate grade_letter '{band.grade_letter}'")
        seen_letters.add(band.grade_letter)

        if band.min_percentage < Decimal("0.00") or band.max_percentage > Decimal("100.00"):
            errors.append(
                f"Band '{band.grade_letter}': bounds must be within [0.00, 100.00]"
            )
        if band.min_percentage > band.max_percentage:
            errors.append(
                f"Band '{band.grade_letter}': min_percentage ({band.min_percentage}) > max_percentage ({band.max_percentage})"
            )

    if normalized[0].min_percentage != Decimal("0.00"):
        errors.append(
            f"Lowest grade band must start at 0.00 (got {normalized[0].min_percentage})"
        )
    if normalized[-1].max_percentage != Decimal("100.00"):
        errors.append(
            f"Highest grade band must end at 100.00 (got {normalized[-1].max_percentage})"
        )

    for i in range(1, len(normalized)):
        prev = normalized[i - 1]
        curr = normalized[i]
        expected_next = prev.max_percentage + Decimal("0.01")
        if curr.min_percentage < expected_next:
            errors.append(
                f"Overlapping grade bands between '{prev.grade_letter}' (max {prev.max_percentage}) and '{curr.grade_letter}' (min {curr.min_percentage})"
            )
        elif curr.min_percentage > expected_next:
            errors.append(
                f"Gap between grade bands '{prev.grade_letter}' (max {prev.max_percentage}) and '{curr.grade_letter}' (min {curr.min_percentage}); expected {expected_next}"
            )

    return errors


def lookup_grade_band(rounded_percentage: Decimal, bands: list[GradeBandSpec]) -> GradeBandSpec:
    pct = quantize_decimal(rounded_percentage, 2)
    ordered = sorted(bands, key=lambda b: b.min_percentage, reverse=True)
    for band in ordered:
        if band.min_percentage <= pct <= band.max_percentage:
            return band
    for band in ordered:
        if rounded_percentage >= band.min_percentage:
            return band
    raise ValueError(
        f"No grade band matched rounded percentage {rounded_percentage}"
    )


def compute_subject_result(
    subject: SubjectCalculationInput,
    scheme: GradeSchemeSpec,
) -> SubjectCalculationResult:
    components = subject.components
    raw_marks_obtained = quantize_decimal(
        sum(
            (
                Decimal(c.marks_obtained)
                for c in components
                if not c.is_absent and c.marks_obtained is not None
            ),
            Decimal("0.00"),
        ),
        2,
    )
    raw_max_marks = quantize_decimal(
        sum((Decimal(c.max_marks) for c in components), Decimal("0.00")),
        2,
    )

    total_weight = quantize_decimal(
        sum((Decimal(c.weight_percentage) for c in components), Decimal("0.00")),
        2,
    )
    use_weighted = total_weight == Decimal("100.00")

    if not components or raw_max_marks <= Decimal("0.00"):
        weighted_pct = Decimal("0.00")
    elif use_weighted:
        raw_weighted = sum(
            (
                (
                    (
                        Decimal(c.marks_obtained)
                        if (not c.is_absent and c.marks_obtained is not None)
                        else Decimal("0.00")
                    )
                    / Decimal(c.max_marks)
                )
                * Decimal(c.weight_percentage)
                for c in components
            ),
            Decimal("0.00"),
        )
        weighted_pct = quantize_decimal(raw_weighted, scheme.rounding_scale)
    else:
        raw_pct = (raw_marks_obtained / raw_max_marks) * Decimal("100.00")
        weighted_pct = quantize_decimal(raw_pct, scheme.rounding_scale)

    breakdown: list[dict[str, Any]] = []
    all_mandatory_passed = True
    missing_mandatory_mark = False

    for c in components:
        comp_passed = True
        if not c.has_mark_record:
            if c.is_mandatory_to_pass:
                missing_mandatory_mark = True
                comp_passed = False
        elif c.is_absent:
            if c.is_mandatory_to_pass:
                comp_passed = False
        elif c.marks_obtained is None:
            if c.is_mandatory_to_pass:
                missing_mandatory_mark = True
                comp_passed = False
        else:
            if c.is_mandatory_to_pass and Decimal(c.marks_obtained) < Decimal(c.passing_marks):
                comp_passed = False

        if not comp_passed:
            all_mandatory_passed = False

        breakdown.append(
            {
                "component_id": str(c.component_id),
                "component_type": c.component_type,
                "component": c.name,
                "marks": float(c.marks_obtained) if c.marks_obtained is not None else None,
                "max": float(c.max_marks),
                "passing_marks": float(c.passing_marks),
                "weight_percentage": float(c.weight_percentage),
                "is_absent": c.is_absent,
                "is_mandatory_to_pass": c.is_mandatory_to_pass,
                "passed": comp_passed,
            }
        )

    reg_status = (subject.registration_status or "REGISTERED").upper()
    if reg_status == "MALPRACTICE":
        subject_status = "MALPRACTICE"
    elif reg_status == "WITHHELD" or not subject.is_eligible:
        subject_status = "WITHHELD"
    elif not components or missing_mandatory_mark:
        subject_status = "INCOMPLETE"
    elif reg_status == "ABSENT" or (
        components and all(c.has_mark_record and c.is_absent for c in components)
    ):
        subject_status = "ABSENT"
    else:
        band = lookup_grade_band(weighted_pct, scheme.bands)
        passed_overall = (
            all_mandatory_passed
            and weighted_pct >= quantize_decimal(scheme.pass_percentage, scheme.rounding_scale)
            and band.is_pass
        )
        subject_status = "PASS" if passed_overall else "FAIL"

    if subject_status == "PASS":
        band = lookup_grade_band(weighted_pct, scheme.bands)
        grade_letter = band.grade_letter
        grade_point = quantize_decimal(band.grade_point, 2)
        credits_earned = quantize_decimal(subject.credits, 2)
        is_backlog = False
    else:
        status_letter_map = {
            "FAIL": "F",
            "ABSENT": "AB",
            "WITHHELD": "WH",
            "INCOMPLETE": "I",
            "MALPRACTICE": "MP",
        }
        grade_letter = status_letter_map.get(subject_status, "F")
        grade_point = Decimal("0.00")
        credits_earned = Decimal("0.00")
        is_backlog = subject_status in {"FAIL", "ABSENT", "MALPRACTICE"}

    return SubjectCalculationResult(
        course_offering_id=subject.course_offering_id,
        course_id=subject.course_id,
        exam_registration_id=subject.exam_registration_id,
        raw_marks_obtained=raw_marks_obtained,
        raw_max_marks=raw_max_marks,
        weighted_percentage=weighted_pct,
        grade_letter=grade_letter,
        grade_point=grade_point,
        credits=quantize_decimal(subject.credits, 2),
        credits_earned=credits_earned,
        component_breakdown=breakdown,
        subject_status=subject_status,
        is_backlog=is_backlog,
    )


def compute_student_exam_result(
    subjects_input: list[SubjectCalculationInput],
    scheme: GradeSchemeSpec,
    *,
    current_ay_start_date: date,
    current_semester_number: int,
    current_calculated_at: datetime,
    historical_attempts: list[HistoricalAttempt] | None = None,
) -> StudentResultCalculation:
    computed_subjects = [compute_subject_result(s, scheme) for s in subjects_input]

    total_marks_obtained = quantize_decimal(
        sum((s.raw_marks_obtained for s in computed_subjects), Decimal("0.00")), 2
    )
    max_total_marks = quantize_decimal(
        sum((s.raw_max_marks for s in computed_subjects), Decimal("0.00")), 2
    )
    if max_total_marks > Decimal("0.00"):
        percentage = quantize_decimal(
            (total_marks_obtained / max_total_marks) * Decimal("100.00"),
            scheme.rounding_scale,
        )
    else:
        percentage = Decimal("0.00")

    credits_attempted = quantize_decimal(
        sum((s.credits for s in computed_subjects), Decimal("0.00")), 2
    )
    credits_earned = quantize_decimal(
        sum((s.credits_earned for s in computed_subjects), Decimal("0.00")), 2
    )
    backlog_count = sum(1 for s in computed_subjects if s.is_backlog)

    if credits_attempted > Decimal("0.00"):
        weighted_gp_sum = sum(
            (s.grade_point * s.credits for s in computed_subjects), Decimal("0.00")
        )
        sgpa = quantize_decimal(weighted_gp_sum / credits_attempted, 2)
    else:
        sgpa = Decimal("0.00")

    if not computed_subjects:
        result_status = "INCOMPLETE"
    else:
        result_status = max(
            (s.subject_status for s in computed_subjects),
            key=lambda st: STATUS_PRECEDENCE.get(st, 0),
        )

    # CGPA with course attempt deduplication across published history + current exam
    all_attempts: list[HistoricalAttempt] = list(historical_attempts or [])
    for s in computed_subjects:
        all_attempts.append(
            HistoricalAttempt(
                course_id=s.course_id,
                academic_year_start_date=current_ay_start_date,
                semester_number=current_semester_number,
                calculated_at=current_calculated_at,
                credits=s.credits,
                grade_point=s.grade_point,
                subject_status=s.subject_status,
            )
        )

    dedup: dict[UUID, HistoricalAttempt] = {}
    for attempt in all_attempts:
        existing = dedup.get(attempt.course_id)
        if existing is None:
            dedup[attempt.course_id] = attempt
        else:
            existing_key = (
                1 if existing.subject_status == "PASS" else 0,
                existing.academic_year_start_date,
                existing.semester_number,
                existing.calculated_at,
            )
            new_key = (
                1 if attempt.subject_status == "PASS" else 0,
                attempt.academic_year_start_date,
                attempt.semester_number,
                attempt.calculated_at,
            )
            if new_key >= existing_key:
                dedup[attempt.course_id] = attempt

    dedup_credits = sum((a.credits for a in dedup.values()), Decimal("0.00"))
    if dedup_credits > Decimal("0.00"):
        dedup_gp = sum(
            (a.grade_point * a.credits for a in dedup.values()), Decimal("0.00")
        )
        cgpa = quantize_decimal(dedup_gp / dedup_credits, 2)
    else:
        cgpa = Decimal("0.00")

    return StudentResultCalculation(
        total_marks_obtained=total_marks_obtained,
        max_total_marks=max_total_marks,
        percentage=percentage,
        sgpa=sgpa,
        cgpa=cgpa,
        credits_attempted=credits_attempted,
        credits_earned=credits_earned,
        backlog_count=backlog_count,
        result_status=result_status,
        calculation_version=CALCULATION_VERSION,
        subjects=computed_subjects,
    )
