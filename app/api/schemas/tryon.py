"""Pydantic schemas for the Virtual Try-On API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.domain import GarmentCategory, TryOnJobStatus

VISUAL_PREVIEW_DISCLAIMER = (
    "Virtual Try-On generates a visual styling preview only. "
    "Actual physical fit must be verified using the Fit Passport and size recommendations."
)


class TryOnJobRequest(BaseModel):
    """Request payload to initiate a virtual try-on job."""

    customer_image_key: str = Field(
        ...,
        alias="customerImageKey",
        description="Object storage key for the customer full-body photo.",
    )
    garment_image_key: str = Field(
        ...,
        alias="garmentImageKey",
        description="Object storage key for the garment product photo.",
    )
    category: GarmentCategory = Field(
        ...,
        description="The product category of the garment to try on.",
    )

    model_config = {
        "populate_by_name": True,
        "json_schema_extra": {
            "example": {
                "customerImageKey": "uploads/customer-123.jpg",
                "garmentImageKey": "uploads/garment-456.jpg",
                "category": "TSHIRT",
            }
        },
    }


class TryOnJobResponse(BaseModel):
    """Response payload representing a virtual try-on job status and results."""

    job_id: str = Field(..., alias="jobId")
    status: TryOnJobStatus = Field(...)
    customer_image_key: str = Field(..., alias="customerImageKey")
    garment_image_key: str = Field(..., alias="garmentImageKey")
    category: str = Field(...)

    result_url: str | None = Field(None, alias="resultUrl")
    expires_at: datetime | None = Field(None, alias="expiresAt")

    model_version: str | None = Field(None, alias="modelVersion")
    provider: str | None = Field(None, alias="provider")
    inference_duration: float | None = Field(None, alias="inferenceDuration")
    quality_score: float | None = Field(None, alias="qualityScore")
    warnings: list[str] | None = Field(None)

    disclaimer: str = Field(default=VISUAL_PREVIEW_DISCLAIMER)

    error_code: str | None = Field(None, alias="errorCode")
    error_message: str | None = Field(None, alias="errorMessage")

    created_at: datetime = Field(..., alias="createdAt")
    updated_at: datetime = Field(..., alias="updatedAt")

    model_config = {
        "populate_by_name": True,
        "json_schema_extra": {
            "example": {
                "jobId": "tryon-abc123xyz",
                "status": "QUEUED",
                "customerImageKey": "uploads/customer-123.jpg",
                "garmentImageKey": "uploads/garment-456.jpg",
                "category": "TSHIRT",
                "disclaimer": VISUAL_PREVIEW_DISCLAIMER,
                "createdAt": "2026-07-10T00:15:00Z",
                "updatedAt": "2026-07-10T00:15:00Z",
            }
        },
    }
