"""Pydantic schemas for deterministic alteration estimates."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from app.api.schemas.fit_passport import BodyMeasurementsSchema
from app.api.schemas.garment_measurements import (
    AlterationLimitsSchema,
    GarmentMeasurementsSchema,
)
from app.models.domain import FabricStretchType, GarmentCategory, MeasurementSource


class AlterationOperation(StrEnum):
    SHORTEN = "SHORTEN"
    LENGTHEN = "LENGTHEN"
    REDUCE = "REDUCE"
    EXPAND = "EXPAND"
    TAPER = "TAPER"
    HEM = "HEM"
    WAIST_TAKE_IN = "WAIST_TAKE_IN"
    SLEEVE_SHORTEN = "SLEEVE_SHORTEN"
    TROUSER_LENGTH_SHORTEN = "TROUSER_LENGTH_SHORTEN"


class AlterationFeasibility(StrEnum):
    LIKELY = "LIKELY"
    UNCERTAIN = "UNCERTAIN"
    UNLIKELY = "UNLIKELY"
    NOT_SUPPORTED = "NOT_SUPPORTED"


class AlterationFitPassport(BaseModel):
    """Fit Passport values accepted by the alteration estimator."""

    source: MeasurementSource = MeasurementSource.USER_REPORTED
    measurements: BodyMeasurementsSchema
    confidence: dict[str, float] | None = None

    model_config = {"populate_by_name": True}


class SelectedGarmentVariant(BaseModel):
    """Base variant selected by the fit recommendation stage."""

    variant_id: str = Field(alias="variantId")
    label_size: str = Field(alias="labelSize")
    category: GarmentCategory

    model_config = {"populate_by_name": True}


class LiningInfo(BaseModel):
    """Lining metadata that can affect alteration complexity."""

    present: bool = False
    regions: list[str] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class ConstructionMetadata(BaseModel):
    """Garment construction metadata used by deterministic alteration rules."""

    seam_allowance_cm: dict[str, float] = Field(default_factory=dict, alias="seamAllowanceCm")
    complex_regions: list[str] = Field(default_factory=list, alias="complexRegions")
    unsupported_regions: list[str] = Field(default_factory=list, alias="unsupportedRegions")
    notes: dict[str, str] | None = None

    model_config = {"populate_by_name": True}


class AlterationEstimateRequest(BaseModel):
    """Request for a deterministic alteration estimate after base-size selection."""

    fit_passport: AlterationFitPassport = Field(alias="fitPassport")
    selected_variant: SelectedGarmentVariant = Field(alias="selectedVariant")
    target_garment_measurements: GarmentMeasurementsSchema = Field(
        alias="targetGarmentMeasurements"
    )
    actual_garment_measurements: GarmentMeasurementsSchema = Field(
        alias="actualGarmentMeasurements"
    )
    alteration_limits: AlterationLimitsSchema = Field(
        default_factory=AlterationLimitsSchema, alias="alterationLimits"
    )
    fabric_stretch: FabricStretchType = Field(alias="fabricStretch")
    lining: LiningInfo = Field(default_factory=LiningInfo)
    embroidery_placement: list[str] = Field(default_factory=list, alias="embroideryPlacement")
    zip_placement: list[str] = Field(default_factory=list, alias="zipPlacement")
    pocket_placement: list[str] = Field(default_factory=list, alias="pocketPlacement")
    construction_metadata: ConstructionMetadata = Field(
        default_factory=ConstructionMetadata, alias="constructionMetadata"
    )

    model_config = {"populate_by_name": True}


class AlterationOperationResponse(BaseModel):
    """One alteration operation estimate."""

    operation: AlterationOperation
    region: str
    amount_cm: float = Field(alias="amountCm")
    feasibility: AlterationFeasibility
    confidence: float
    reason: str
    tailor_confirmation_required: bool = Field(alias="tailorConfirmationRequired")
    flags: list[str] = Field(default_factory=list)
    rule_version: str = Field(alias="ruleVersion")

    model_config = {"populate_by_name": True}


class AlterationEstimateResponse(BaseModel):
    """Deterministic alteration estimate response."""

    base_variant: str = Field(alias="baseVariant")
    base_label_size: str = Field(alias="baseLabelSize")
    recommended_operations: list[AlterationOperationResponse] = Field(alias="recommendedOperations")
    no_alteration_required: bool = Field(alias="noAlterationRequired")
    rule_version: str = Field(alias="ruleVersion")

    model_config = {"populate_by_name": True}
