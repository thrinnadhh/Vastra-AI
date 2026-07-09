"""FastAPI route handlers for fit recommendations."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db_session
from app.api.schemas.fit_recommendations import (
    FitRecommendationRequest,
    FitRecommendationResponse,
)
from app.core.errors import AppError
from app.core.security import verify_api_key
from app.fit.garment_service import GarmentMeasurementService
from app.fit.recommendation_engine import (
    FitInput,
    FitRecommendationEngine,
    VariantInput,
    inline_variant_to_input,
)
from app.fit.service import FitPassportService
from app.models.database import FitProfileVersion, GarmentMeasurementVersion, ProductVariant
from app.models.domain import FitPreferenceType, GarmentCategory

router = APIRouter(
    prefix="/fit",
    tags=["fit"],
    dependencies=[Depends(verify_api_key)],
)

passport_service = FitPassportService()
garment_service = GarmentMeasurementService()
engine = FitRecommendationEngine()


def _fit_input_from_version(version: FitProfileVersion) -> FitInput:
    m = version.measurements
    preferences = version.preferences
    return FitInput(
        source=version.source,
        measurements={
            "height": m.height,
            "chest": m.chest,
            "waist": m.waist,
            "hip": m.hip,
            "shoulder": m.shoulder,
            "sleeve": m.sleeve,
            "neck": m.neck,
            "inseam": m.inseam,
            "outseam": m.outseam,
            "thigh": m.thigh,
        },
        default_fit=preferences.default_fit,
        category_preferences=preferences.category_preferences,
    )


def _variant_input_from_orm(
    variant: ProductVariant, version: GarmentMeasurementVersion
) -> VariantInput:
    m = version.measurements
    return VariantInput(
        variant_id=variant.variant_id,
        label_size=variant.label_size,
        fit_type=variant.fit_type,
        fabric_stretch=variant.fabric_stretch.value,
        measurements={
            "chest": m.chest,
            "waist": m.waist,
            "shoulder": m.shoulder,
            "sleeve": m.sleeve,
            "length": m.length,
            "collar": m.collar,
            "bicep": m.bicep,
            "cuff": m.cuff,
            "hip": m.hip,
            "thigh": m.thigh,
            "rise": m.rise,
            "inseam": m.inseam,
            "outseam": m.outseam,
            "leg_opening": m.leg_opening,
        },
        verification_status=version.verification_status,
        version=version.version,
    )


def _select_measurement_version(
    variant: ProductVariant, requested_version: int | None
) -> GarmentMeasurementVersion | None:
    if not variant.measurement_versions:
        return None
    if requested_version is not None:
        for version in variant.measurement_versions:
            if version.version == requested_version:
                return version
        return None
    return max(variant.measurement_versions, key=lambda item: item.version)


async def _load_fit_input(payload: FitRecommendationRequest, session: AsyncSession) -> FitInput:
    if payload.fit_passport:
        preferences = payload.fit_passport.fit_preferences
        return FitInput(
            source=payload.fit_passport.source,
            measurements=payload.fit_passport.measurements.model_dump(),
            default_fit=preferences.default_fit if preferences else FitPreferenceType.REGULAR,
            category_preferences=preferences.category_preferences if preferences else None,
        )

    if payload.fit_passport_ref is None:
        raise AppError(
            code="FIT_PASSPORT_REQUIRED",
            message="Provide either inline Fit Passport data or a Fit Passport reference.",
            status_code=400,
        )
    if payload.fit_passport_ref.version is None:
        version, _ = await passport_service.get_latest_version(
            session, payload.fit_passport_ref.user_id
        )
    else:
        version, _ = await passport_service.get_version(
            session,
            payload.fit_passport_ref.user_id,
            payload.fit_passport_ref.version,
        )
    return _fit_input_from_version(version)


async def _load_garment_inputs(
    payload: FitRecommendationRequest, session: AsyncSession
) -> tuple[GarmentCategory, list[VariantInput]]:
    if payload.garment:
        return (
            payload.garment.category,
            [inline_variant_to_input(variant) for variant in payload.garment.variants],
        )

    if payload.product_ref is None:
        raise AppError(
            code="GARMENT_REQUIRED",
            message="Provide either inline garment variants or a product reference.",
            status_code=400,
        )
    product = await garment_service.get_product_by_id(session, payload.product_ref.product_id)
    if not product:
        raise AppError(
            code="PRODUCT_NOT_FOUND",
            message=f"Product '{payload.product_ref.product_id}' not found.",
            status_code=404,
        )

    variants: list[VariantInput] = []
    missing_versions: list[str] = []
    for variant in product.variants:
        selected_version = _select_measurement_version(variant, payload.product_ref.version)
        if selected_version is None:
            missing_versions.append(variant.variant_id)
            continue
        variants.append(_variant_input_from_orm(variant, selected_version))

    if not variants:
        raise AppError(
            code="MEASUREMENTS_NOT_FOUND",
            message="No garment measurement versions were found for the referenced product.",
            status_code=404,
            details={"variantsWithoutRequestedVersion": missing_versions},
        )
    return product.category, variants


@router.post(
    "/recommendations",
    response_model=FitRecommendationResponse,
    status_code=status.HTTP_200_OK,
    summary="Recommend a garment size with deterministic fit rules",
)
async def create_fit_recommendation(
    payload: FitRecommendationRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    fit_input = await _load_fit_input(payload, session)
    garment_category, variants = await _load_garment_inputs(payload, session)
    category = payload.category or garment_category
    return engine.recommend(
        category=category,
        fit=fit_input,
        variants=variants,
        requested_fit=payload.fit_preference,
    )
