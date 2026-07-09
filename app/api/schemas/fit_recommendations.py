"""Pydantic schemas for deterministic fit recommendations."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from app.api.schemas.fit_passport import BodyMeasurementsSchema, FitPreferencesSchema
from app.api.schemas.garment_measurements import GarmentMeasurementsSchema
from app.models.domain import (
    FabricStretchType,
    FitPreferenceType,
    GarmentCategory,
    MeasurementSource,
)


class RegionalFitState(StrEnum):
    VERY_TIGHT = "VERY_TIGHT"
    TIGHT = "TIGHT"
    SLIGHTLY_TIGHT = "SLIGHTLY_TIGHT"
    GOOD = "GOOD"
    COMFORTABLE = "COMFORTABLE"
    SLIGHTLY_RELAXED = "SLIGHTLY_RELAXED"
    RELAXED = "RELAXED"
    TOO_LOOSE = "TOO_LOOSE"
    TOO_SHORT = "TOO_SHORT"
    SLIGHTLY_SHORT = "SLIGHTLY_SHORT"
    SLIGHTLY_LONG = "SLIGHTLY_LONG"
    TOO_LONG = "TOO_LONG"
    UNKNOWN = "UNKNOWN"


class RecommendationCode(StrEnum):
    RECOMMENDED = "RECOMMENDED"
    NO_COMPATIBLE_SIZE = "NO_COMPATIBLE_SIZE"


class FitPassportReference(BaseModel):
    """Reference to an existing Fit Passport version."""

    user_id: str = Field(alias="userId")
    version: int | None = None

    model_config = {"populate_by_name": True}


class InlineFitPassport(BaseModel):
    """Inline Fit Passport data for recommendation without persistence."""

    source: MeasurementSource = MeasurementSource.USER_REPORTED
    measurements: BodyMeasurementsSchema
    confidence: dict[str, float] | None = None
    fit_preferences: FitPreferencesSchema | None = Field(default=None, alias="fitPreferences")

    model_config = {"populate_by_name": True}


class ProductReference(BaseModel):
    """Reference to persisted product garment measurements."""

    product_id: str = Field(alias="productId")
    version: int | None = None

    model_config = {"populate_by_name": True}


class InlineGarmentVariant(BaseModel):
    """Inline garment measurements for one size variant."""

    variant_id: str = Field(alias="variantId")
    label_size: str = Field(alias="labelSize")
    fit_type: FitPreferenceType = Field(default=FitPreferenceType.REGULAR, alias="fitType")
    fabric: str | None = None
    fabric_stretch: FabricStretchType = Field(default=FabricStretchType.NONE, alias="fabricStretch")
    measurements: GarmentMeasurementsSchema
    verification_status: str = Field(default="USER_REPORTED", alias="verificationStatus")
    version: int | None = None

    model_config = {"populate_by_name": True}


class InlineGarment(BaseModel):
    """Inline garment variants and product category."""

    category: GarmentCategory
    variants: list[InlineGarmentVariant]

    model_config = {"populate_by_name": True}


class FitRecommendationRequest(BaseModel):
    """Request for deterministic fit recommendation.

    Provide either fit_passport or fit_passport_ref, and either garment or product_ref.
    """

    category: GarmentCategory | None = None
    fit_preference: FitPreferenceType | None = Field(default=None, alias="fitPreference")
    fit_passport: InlineFitPassport | None = Field(default=None, alias="fitPassport")
    fit_passport_ref: FitPassportReference | None = Field(default=None, alias="fitPassportRef")
    garment: InlineGarment | None = None
    product_ref: ProductReference | None = Field(default=None, alias="productRef")

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def validate_sources(self) -> FitRecommendationRequest:
        if (self.fit_passport is None) == (self.fit_passport_ref is None):
            msg = "Provide exactly one of fitPassport or fitPassportRef."
            raise ValueError(msg)
        if (self.garment is None) == (self.product_ref is None):
            msg = "Provide exactly one of garment or productRef."
            raise ValueError(msg)
        return self


class RegionFitResponse(BaseModel):
    """Fit assessment for one body/garment region."""

    status: RegionalFitState
    body_measurement: float | None = Field(default=None, alias="bodyMeasurement")
    preferred_ease: float | None = Field(default=None, alias="preferredEase")
    target_garment_measurement: float | None = Field(default=None, alias="targetGarmentMeasurement")
    garment_measurement: float | None = Field(default=None, alias="garmentMeasurement")
    difference: float | None = None
    reason: str

    model_config = {"populate_by_name": True}


class RankedAlternativeResponse(BaseModel):
    """Ranked variant candidate with explainable fit details."""

    rank: int
    variant_id: str = Field(alias="variantId")
    label_size: str = Field(alias="labelSize")
    score: float
    expected_fit: str = Field(alias="expectedFit")
    violates_critical_region: bool = Field(alias="violatesCriticalRegion")
    per_region_status: dict[str, RegionalFitState] = Field(alias="perRegionStatus")
    measurement_differences: dict[str, float | None] = Field(alias="measurementDifferences")
    reasons: list[str]

    model_config = {"populate_by_name": True}


class FitRecommendationResponse(BaseModel):
    """Deterministic, explainable fit recommendation result."""

    code: RecommendationCode
    recommended_variant: str | None = Field(default=None, alias="recommendedVariant")
    recommended_label_size: str | None = Field(default=None, alias="recommendedLabelSize")
    confidence: float
    confidence_note: str = Field(alias="confidenceNote")
    expected_fit: str = Field(alias="expectedFit")
    ranked_alternatives: list[RankedAlternativeResponse] = Field(alias="rankedAlternatives")
    per_region_status: dict[str, RegionFitResponse] = Field(alias="perRegionStatus")
    measurement_differences: dict[str, float | None] = Field(alias="measurementDifferences")
    reasons: list[str]
    missing_data_warnings: list[str] = Field(alias="missingDataWarnings")
    rule_version: str = Field(alias="ruleVersion")

    model_config = {"populate_by_name": True}
