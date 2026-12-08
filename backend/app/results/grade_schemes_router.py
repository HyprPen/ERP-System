from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, delete, select
from sqlalchemy.orm import Session

from app.audit.service import log_audit_event
from app.core.database import get_db
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.models import GradeBand, GradeScheme
from app.core.pagination import ok
from app.core.security import CurrentUser, require_permissions
from app.exams.service import resolve_institution_id
from app.results.engine import GradeBandSpec, validate_grade_bands
from app.results.schemas import (
    GradeBandInput,
    GradeBandOut,
    GradeBandsReplaceRequest,
    GradeSchemeCreate,
    GradeSchemeOut,
    GradeSchemeUpdate,
)

router = APIRouter(prefix="/grade-schemes", tags=["Grading Schemes"])


def _serialize_scheme(db: Session, scheme: GradeScheme) -> dict:
    data = GradeSchemeOut.model_validate(scheme).model_dump(mode="json")
    bands = list(
        db.scalars(
            select(GradeBand)
            .where(GradeBand.grade_scheme_id == scheme.id)
            .order_by(GradeBand.display_order.asc(), GradeBand.min_percentage.desc())
        ).all()
    )
    data["bands"] = [GradeBandOut.model_validate(b).model_dump(mode="json") for b in bands]
    return data


def _validate_and_replace_bands(
    db: Session, scheme_id: UUID, bands_input: list[GradeBandInput]
) -> list[GradeBand]:
    specs = [
        GradeBandSpec(
            min_percentage=Decimal(b.min_percentage),
            max_percentage=Decimal(b.max_percentage),
            grade_letter=b.grade_letter.strip(),
            grade_point=Decimal(b.grade_point),
            is_pass=b.is_pass,
            display_order=b.display_order,
        )
        for b in bands_input
    ]
    errors = validate_grade_bands(specs)
    if errors:
        raise ValidationAppError(
            "Invalid grade bands: bands must be contiguous, non-overlapping, and cover [0.00, 100.00]",
            code="INVALID_GRADE_BANDS",
            details=errors,
        )

    db.execute(delete(GradeBand).where(GradeBand.grade_scheme_id == scheme_id))
    db.flush()

    created: list[GradeBand] = []
    for idx, b in enumerate(bands_input, start=1):
        band = GradeBand(
            grade_scheme_id=scheme_id,
            min_percentage=Decimal(b.min_percentage).quantize(Decimal("0.01")),
            max_percentage=Decimal(b.max_percentage).quantize(Decimal("0.01")),
            grade_letter=b.grade_letter.strip(),
            grade_point=Decimal(b.grade_point).quantize(Decimal("0.01")),
            is_pass=b.is_pass,
            remarks=b.remarks,
            display_order=b.display_order or idx,
        )
        db.add(band)
        created.append(band)
    db.flush()
    return created


@router.get("")
def list_grade_schemes(
    program_id: UUID | None = Query(None),
    academic_year_id: UUID | None = Query(None),
    is_active: bool | None = Query(None),
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    conditions = []
    if program_id:
        conditions.append(GradeScheme.program_id == program_id)
    if academic_year_id:
        conditions.append(GradeScheme.academic_year_id == academic_year_id)
    if is_active is not None:
        conditions.append(GradeScheme.is_active.is_(is_active))
    where_clause = and_(*conditions) if conditions else True
    schemes = db.scalars(
        select(GradeScheme)
        .where(where_clause)
        .order_by(GradeScheme.is_default.desc(), GradeScheme.created_at.desc())
    ).all()
    return ok([_serialize_scheme(db, s) for s in schemes])


@router.get("/{scheme_id}")
def get_grade_scheme(
    scheme_id: UUID,
    _user: CurrentUser = Depends(require_permissions("academic.read")),
    db: Session = Depends(get_db),
):
    scheme = db.get(GradeScheme, scheme_id)
    if not scheme:
        raise NotFoundError("Grade scheme not found")
    return ok(_serialize_scheme(db, scheme))


@router.post("", status_code=201)
def create_grade_scheme(
    body: GradeSchemeCreate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    inst_id = resolve_institution_id(db, body.institution_id, user)
    if body.bands is not None:
        specs = [
            GradeBandSpec(
                min_percentage=Decimal(b.min_percentage),
                max_percentage=Decimal(b.max_percentage),
                grade_letter=b.grade_letter.strip(),
                grade_point=Decimal(b.grade_point),
                is_pass=b.is_pass,
                display_order=b.display_order,
            )
            for b in body.bands
        ]
        errors = validate_grade_bands(specs)
        if errors:
            raise ValidationAppError(
                "Invalid grade bands: bands must be contiguous, non-overlapping, and cover [0.00, 100.00]",
                code="INVALID_GRADE_BANDS",
                details=errors,
            )

    scheme = GradeScheme(
        institution_id=inst_id,
        program_id=body.program_id,
        academic_year_id=body.academic_year_id,
        name=body.name.strip(),
        code=body.code.strip().upper(),
        version=body.version,
        rounding_scale=body.rounding_scale,
        rounding_mode=body.rounding_mode,
        pass_percentage=body.pass_percentage,
        is_default=body.is_default,
        is_active=body.is_active,
    )
    db.add(scheme)
    db.flush()

    if body.bands is not None:
        _validate_and_replace_bands(db, scheme.id, body.bands)

    log_audit_event(
        action="GRADE_SCHEME_CREATED",
        resource_type="grade_scheme",
        resource_id=scheme.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_scheme(db, scheme))


@router.patch("/{scheme_id}")
def update_grade_scheme(
    scheme_id: UUID,
    body: GradeSchemeUpdate,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    scheme = db.get(GradeScheme, scheme_id)
    if not scheme:
        raise NotFoundError("Grade scheme not found")
    for field, val in body.model_dump(exclude_unset=True).items():
        setattr(scheme, field, val.strip() if isinstance(val, str) else val)
    db.flush()
    log_audit_event(
        action="GRADE_SCHEME_UPDATED",
        resource_type="grade_scheme",
        resource_id=scheme.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        status="SUCCESS",
        request=request,
    )
    return ok(_serialize_scheme(db, scheme))


@router.put("/{scheme_id}/bands")
def replace_grade_bands(
    scheme_id: UUID,
    body: GradeBandsReplaceRequest,
    request: Request,
    user: CurrentUser = Depends(require_permissions("exams.manage")),
    db: Session = Depends(get_db),
):
    scheme = db.get(GradeScheme, scheme_id)
    if not scheme:
        raise NotFoundError("Grade scheme not found")
    _validate_and_replace_bands(db, scheme.id, body.bands)
    log_audit_event(
        action="GRADE_BANDS_UPDATED",
        resource_type="grade_scheme",
        resource_id=scheme.id,
        actor_profile_id=user.profile_id,
        actor_email=user.email,
        actor_role=", ".join(user.roles),
        status="SUCCESS",
        metadata={"band_count": len(body.bands)},
        request=request,
    )
    return ok(_serialize_scheme(db, scheme))
