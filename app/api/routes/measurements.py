"""FastAPI routes for still-image body measurement jobs."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from pydantic import ValidationError

from app.api.dependencies import get_settings
from app.api.schemas.body_measurements import ConsentMetadata, MeasurementJobResponse
from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import verify_api_key
from app.measurements.estimator import ImageInput
from app.measurements.job_service import measurement_job_service
from app.validation.image_loader import validate_image_security

router = APIRouter(
    prefix="/measurements",
    tags=["measurements"],
    dependencies=[Depends(verify_api_key)],
)


def _parse_consent_metadata(raw: str | None) -> ConsentMetadata:
    if raw is None:
        raise AppError(
            code="CONSENT_REQUIRED",
            message="Customer consent metadata is required.",
            details={"field": "consentMetadata"},
        )
    try:
        payload = json.loads(raw)
        consent = ConsentMetadata.model_validate(payload)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise AppError(
            code="CONSENT_INVALID",
            message="Customer consent metadata must be valid JSON.",
            details={"field": "consentMetadata"},
        ) from exc
    if not consent.consent_given:
        raise AppError(
            code="CONSENT_REQUIRED",
            message="Customer consent is required before measurement estimation.",
            details={"field": "consentMetadata.consentGiven"},
        )
    return consent


async def _image_input(upload: UploadFile, settings: Settings, view: str) -> ImageInput:
    data = await upload.read()
    validate_image_security(data, settings, "customer")
    return ImageInput(
        data=data,
        filename=upload.filename or f"{view}.jpg",
        content_type=upload.content_type or "application/octet-stream",
    )


@router.post(
    "/jobs",
    response_model=MeasurementJobResponse,
    response_model_by_alias=True,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Create a still-image body measurement job",
)
async def create_measurement_job(
    front_image: UploadFile = File(alias="frontImage"),
    side_image: UploadFile = File(alias="sideImage"),
    verified_height_cm: float = Form(alias="verifiedHeightCm"),
    settings: Settings = Depends(get_settings),
    weight_kg: float | None = Form(default=None, alias="weightKg"),
    consent_metadata: str | None = Form(default=None, alias="consentMetadata"),
) -> MeasurementJobResponse:
    """Create an asynchronous research-grade body measurement job."""
    _ = weight_kg
    if verified_height_cm <= 0:
        raise AppError(
            code="VERIFIED_HEIGHT_REQUIRED",
            message="verifiedHeightCm must be greater than zero.",
            details={"field": "verifiedHeightCm"},
        )
    _parse_consent_metadata(consent_metadata)
    front = await _image_input(front_image, settings, "front")
    side = await _image_input(side_image, settings, "side")
    return await measurement_job_service.create_job(
        front_image=front,
        side_image=side,
        verified_height_cm=verified_height_cm,
    )


@router.get(
    "/jobs/{job_id}",
    response_model=MeasurementJobResponse,
    response_model_by_alias=True,
    summary="Get a still-image body measurement job",
)
async def get_measurement_job(job_id: str) -> MeasurementJobResponse:
    job = await measurement_job_service.get_job(job_id)
    if job is None:
        raise AppError(
            code="MEASUREMENT_JOB_NOT_FOUND",
            message=f"Measurement job '{job_id}' was not found.",
            status_code=404,
        )
    return job


@router.delete(
    "/jobs/{job_id}",
    response_model=MeasurementJobResponse,
    response_model_by_alias=True,
    summary="Cancel a still-image body measurement job",
)
async def delete_measurement_job(job_id: str) -> MeasurementJobResponse:
    job = await measurement_job_service.cancel_job(job_id)
    if job is None:
        raise AppError(
            code="MEASUREMENT_JOB_NOT_FOUND",
            message=f"Measurement job '{job_id}' was not found.",
            status_code=404,
        )
    return job
