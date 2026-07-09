"""Image validation API routes."""

from __future__ import annotations

import anyio
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from app.api.dependencies import get_settings, get_storage
from app.api.schemas.validation import (
    CustomerValidateRequest,
    CustomerValidationResponse,
    GarmentValidateRequest,
    GarmentValidationResponse,
    ValidationIssueSchema,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import verify_api_key
from app.storage.object_storage import ObjectStorage
from app.validation.customer_image import validate_customer_image_bytes
from app.validation.garment_image import validate_garment_image_bytes
from app.validation.image_loader import validate_image_security
from app.validation.rules import CustomerValidationResult, GarmentValidationResult, ValidationIssue

customer_router = APIRouter(prefix="/images/customer", tags=["validation"])
garment_router = APIRouter(prefix="/images/garment", tags=["validation"])


def _to_issue_schema(issues: list[ValidationIssue]) -> list[ValidationIssueSchema]:
    return [ValidationIssueSchema(code=issue.code, message=issue.message) for issue in issues]


def _customer_response(result: CustomerValidationResult) -> CustomerValidationResponse:
    return CustomerValidationResponse(
        valid=result.valid,
        quality_score=result.quality_score,
        errors=_to_issue_schema(result.errors),
        warnings=_to_issue_schema(result.warnings),
    )


def _garment_response(
    result: GarmentValidationResult,
    supplied_category: str | None,
) -> GarmentValidationResponse:
    validated_category = supplied_category if (result.valid and supplied_category) else None
    return GarmentValidationResponse(
        valid=result.valid,
        quality_score=result.quality_score,
        supplied_category=supplied_category,
        validated_category=validated_category,
        detected_category=None,  # No image-based classifier model exists yet
        errors=_to_issue_schema(result.errors),
        warnings=_to_issue_schema(result.warnings),
    )


async def _resolve_image_bytes(
    storage: ObjectStorage,
    upload: UploadFile | None,
    image_id: str | None,
    asset_type: str,
    settings: Settings,
) -> bytes:
    code = "CUSTOMER_IMAGE_INVALID" if asset_type == "customer" else "GARMENT_IMAGE_INVALID"

    if upload is not None:
        data = await upload.read()
        validate_image_security(data, settings, asset_type)
        return data

    if image_id:
        key = image_id if "/" in image_id else f"images/{asset_type}/{image_id}"
        try:
            data = await storage.get_object(key)
        except FileNotFoundError as exc:
            raise AppError(
                code="STORAGE_FAILURE",
                message="Referenced image was not found in object storage.",
                details={"field": "imageId", "imageId": image_id},
            ) from exc
        validate_image_security(data, settings, asset_type)
        return data

    raise AppError(
        code=code,
        message="Provide either an image file upload or an imageId.",
        details={"field": "file"},
    )


@customer_router.post(
    "/validate",
    response_model=CustomerValidationResponse,
    response_model_by_alias=True,
    summary="Validate customer photograph",
)
async def validate_customer_image(
    request: Request,
    _: str = Depends(verify_api_key),
    storage: ObjectStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    file: UploadFile | None = File(default=None),
    image_id: str | None = Form(default=None, alias="imageId"),
) -> CustomerValidationResponse:
    """
    Validate a customer full-body photograph before measurement or virtual try-on.

    Accepts `multipart/form-data` with `file` or `imageId`, or `application/json`
    with `{ "imageId": "..." }`.
    """
    resolved_id = image_id
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type and file is None:
        payload = CustomerValidateRequest.model_validate(await request.json())
        resolved_id = payload.image_id

    image_bytes = await _resolve_image_bytes(storage, file, resolved_id, "customer", settings)

    # Offload CPU-heavy MediaPipe/OpenCV operations to thread pool
    result = await anyio.to_thread.run_sync(validate_customer_image_bytes, image_bytes)
    return _customer_response(result)


@garment_router.post(
    "/validate",
    response_model=GarmentValidationResponse,
    response_model_by_alias=True,
    summary="Validate garment catalogue image",
)
async def validate_garment_image(
    request: Request,
    _: str = Depends(verify_api_key),
    storage: ObjectStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    file: UploadFile | None = File(default=None),
    image_id: str | None = Form(default=None, alias="imageId"),
    category: str | None = Form(default=None),
) -> GarmentValidationResponse:
    """
    Validate a garment catalogue image before virtual try-on or fit processing.

    Accepts `multipart/form-data` with `file` or `imageId`, or `application/json`
    with `{ "imageId": "...", "category": "MEN_SHIRT" }`.
    """
    resolved_id = image_id
    resolved_category = category
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type and file is None:
        raw = await request.json()
        payload = GarmentValidateRequest.model_validate(raw)
        resolved_id = payload.image_id
        resolved_category = payload.category

    image_bytes = await _resolve_image_bytes(storage, file, resolved_id, "garment", settings)

    # Offload CPU-heavy OpenCV operations to thread pool
    result = await anyio.to_thread.run_sync(
        validate_garment_image_bytes, image_bytes, resolved_category
    )
    return _garment_response(result, resolved_category)
