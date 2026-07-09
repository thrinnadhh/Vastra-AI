"""Pydantic request and response schemas for Garment Measurements."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.domain import FabricStretchType, FitPreferenceType, GarmentCategory


class GarmentMeasurementsSchema(BaseModel):
    """Garment measurements in centimeters."""

    # Upper-body
    chest: float | None = Field(default=None, description="Chest width/circumference")
    waist: float | None = Field(default=None, description="Waist circumference")
    shoulder: float | None = Field(default=None, description="Shoulder width")
    sleeve: float | None = Field(default=None, description="Sleeve length")
    length: float | None = Field(default=None, description="Garment length")
    collar: float | None = Field(default=None, description="Collar circumference")
    bicep: float | None = Field(default=None, description="Bicep width")
    cuff: float | None = Field(default=None, description="Cuff width")

    # Lower-body
    hip: float | None = Field(default=None, description="Hip width/circumference")
    thigh: float | None = Field(default=None, description="Thigh width")
    rise: float | None = Field(default=None, description="Rise length")
    inseam: float | None = Field(default=None, description="Inseam length")
    outseam: float | None = Field(default=None, description="Outseam length")
    leg_opening: float | None = Field(
        default=None, alias="legOpening", description="Leg opening width"
    )

    model_config = {"populate_by_name": True}


class AlterationLimitsSchema(BaseModel):
    """Allowable alterations in centimeters."""

    waist_min: float | None = Field(default=None, alias="waistMin")
    waist_max: float | None = Field(default=None, alias="waistMax")
    length_min: float | None = Field(default=None, alias="lengthMin")
    length_max: float | None = Field(default=None, alias="lengthMax")
    sleeve_min: float | None = Field(default=None, alias="sleeveMin")
    sleeve_max: float | None = Field(default=None, alias="sleeveMax")

    model_config = {"populate_by_name": True}


class CreateVariantMeasurement(BaseModel):
    """Variant payload within product creation/update."""

    variant_id: str = Field(alias="variantId")
    label_size: str = Field(alias="labelSize")
    fit_type: FitPreferenceType = Field(alias="fitType")
    fabric: str | None = Field(default=None)
    fabric_stretch: FabricStretchType = Field(alias="fabricStretch")
    merchant_reference: str | None = Field(default=None, alias="merchantReference")
    verification_status: str | None = Field(default=None, alias="verificationStatus")
    measurements: GarmentMeasurementsSchema
    alteration_limits: AlterationLimitsSchema = Field(
        default_factory=AlterationLimitsSchema, alias="alterationLimits"
    )

    model_config = {"populate_by_name": True}


class CreateProductMeasurementsRequest(BaseModel):
    """Payload to create or update product measurements for multiple variants."""

    category: GarmentCategory
    variants: list[CreateVariantMeasurement]

    model_config = {"populate_by_name": True}


class CreateGarmentVersionRequest(BaseModel):
    """Payload to append a new measurement version to a variant."""

    source: str = Field(default="MERCHANT_INGEST")
    verification_status: str | None = Field(default=None, alias="verificationStatus")
    measurements: GarmentMeasurementsSchema
    alteration_limits: AlterationLimitsSchema = Field(
        default_factory=AlterationLimitsSchema, alias="alterationLimits"
    )

    model_config = {"populate_by_name": True}


class VariantMeasurementResponse(BaseModel):
    """Complete versioned variant measurement response schema."""

    product_id: str = Field(alias="productId")
    variant_id: str = Field(alias="variantId")
    label_size: str = Field(alias="labelSize")
    category: GarmentCategory
    fit_type: FitPreferenceType = Field(alias="fitType")
    fabric: str | None = Field(default=None)
    fabric_stretch: FabricStretchType = Field(alias="fabricStretch")
    merchant_reference: str | None = Field(default=None, alias="merchantReference")
    version: int
    source: str
    verification_status: str = Field(alias="verificationStatus")
    created_at: datetime = Field(alias="createdAt")
    measurements: GarmentMeasurementsSchema
    alteration_limits: AlterationLimitsSchema = Field(alias="alterationLimits")

    model_config = {"populate_by_name": True}


class BulkImportErrorSchema(BaseModel):
    """Row-level import error details."""

    row: int
    field: str | None = Field(default=None)
    message: str

    model_config = {"populate_by_name": True}


class BulkImportResponse(BaseModel):
    """Response of a bulk upload/import job."""

    job_id: str = Field(alias="jobId")
    status: str
    total_rows: int = Field(alias="totalRows")
    success_rows: int = Field(alias="successRows")
    error_rows: int = Field(alias="errorRows")
    errors: list[BulkImportErrorSchema] = Field(default_factory=list)
    warnings: list[BulkImportErrorSchema] = Field(default_factory=list)

    model_config = {"populate_by_name": True}
