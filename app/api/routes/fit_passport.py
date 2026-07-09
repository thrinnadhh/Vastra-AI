"""FastAPI route handlers for Fit Passport endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db_session
from app.api.schemas.fit_passport import (
    BodyMeasurementsSchema,
    CreatePassportRequest,
    CreateVersionRequest,
    FitPassportResponse,
    FitPreferencesSchema,
    FitProfileVersionResponse,
    VersionMetadataResponse,
)
from app.core.security import verify_api_key
from app.fit.service import FitPassportService
from app.models.database import FitProfileVersion

router = APIRouter(
    prefix="/fit-passports",
    tags=["fit-passport"],
    dependencies=[Depends(verify_api_key)],
)

service = FitPassportService()


def _map_version(version: FitProfileVersion) -> FitProfileVersionResponse:
    """Map DB version row to API version response schema."""
    m = version.measurements
    m_schema = BodyMeasurementsSchema(
        height=m.height,
        chest=m.chest,
        waist=m.waist,
        hip=m.hip,
        shoulder=m.shoulder,
        sleeve=m.sleeve,
        neck=m.neck,
        inseam=m.inseam,
        outseam=m.outseam,
        thigh=m.thigh,
    )
    p = version.preferences
    p_schema = FitPreferencesSchema(
        default_fit=p.default_fit,
        category_preferences=p.category_preferences,
    )
    return FitProfileVersionResponse(
        version=version.version,
        source=version.source,
        verified_at=version.verified_at,
        created_at=version.created_at,
        measurements=m_schema,
        confidence=m.confidence,
        uncertainty=m.uncertainty,
        fit_preferences=p_schema,
    )


def _map_passport(
    user_id: str, version: FitProfileVersion, complete_categories: list[str]
) -> FitPassportResponse:
    """Map DB row and categories to top-level API response schema."""
    return FitPassportResponse(
        user_id=user_id,
        latest_version=version.version,
        profile=_map_version(version),
        complete_categories=complete_categories,
    )


@router.post(
    "",
    response_model=FitPassportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a user's initial Fit Passport version",
)
async def create_passport(
    payload: CreatePassportRequest,
    session: AsyncSession = Depends(get_db_session),
) -> FitPassportResponse:
    profile = await service.create_passport(
        session=session,
        user_id=payload.user_id,
        source=payload.source,
        verified_at=payload.verified_at,
        measurements=payload.measurements.model_dump(),
        confidence=payload.confidence,
        uncertainty=payload.uncertainty,
        default_fit=payload.fit_preferences.default_fit,
        category_preferences=payload.fit_preferences.category_preferences,
        unit=payload.unit,
    )
    # The created profile has versions list populated.
    # Get the version created (first version: v=1)
    first_v = profile.versions[0]
    complete = service._get_complete_categories(payload.measurements.model_dump())
    return _map_passport(payload.user_id, first_v, complete)


@router.get(
    "/{user_id}",
    response_model=FitPassportResponse,
    summary="Get the latest version of a user's Fit Passport",
)
async def get_latest_passport(
    user_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> FitPassportResponse:
    version, complete = await service.get_latest_version(session, user_id)
    return _map_passport(user_id, version, complete)


@router.get(
    "/{user_id}/versions",
    response_model=list[VersionMetadataResponse],
    summary="Get basic metadata of all historical versions of a Fit Passport",
)
async def get_passport_versions(
    user_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> list[VersionMetadataResponse]:
    versions = await service.get_versions_list(session, user_id)
    return [VersionMetadataResponse(**v) for v in versions]


@router.get(
    "/{user_id}/versions/{version}",
    response_model=FitPassportResponse,
    summary="Get a specific historical version of a user's Fit Passport",
)
async def get_passport_version(
    user_id: str,
    version: int,
    session: AsyncSession = Depends(get_db_session),
) -> FitPassportResponse:
    v_obj, complete = await service.get_version(session, user_id, version)
    return _map_passport(user_id, v_obj, complete)


@router.post(
    "/{user_id}/versions",
    response_model=FitPassportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new version of a user's Fit Passport",
)
async def create_passport_version(
    user_id: str,
    payload: CreateVersionRequest,
    session: AsyncSession = Depends(get_db_session),
) -> FitPassportResponse:
    version = await service.create_version(
        session=session,
        user_id=user_id,
        source=payload.source,
        verified_at=payload.verified_at,
        measurements=payload.measurements.model_dump(),
        confidence=payload.confidence,
        uncertainty=payload.uncertainty,
        default_fit=payload.fit_preferences.default_fit,
        category_preferences=payload.fit_preferences.category_preferences,
        unit=payload.unit,
    )
    complete = service._get_complete_categories(payload.measurements.model_dump())
    return _map_passport(user_id, version, complete)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete and anonymize a user's Fit Passport",
)
async def delete_passport(
    user_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await service.delete_passport(session, user_id)
