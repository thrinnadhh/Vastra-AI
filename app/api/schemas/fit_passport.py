"""Pydantic request and response schemas for Fit Passport."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.domain import FitPreferenceType, MeasurementSource


class BodyMeasurementsSchema(BaseModel):
    """Subject's body measurements."""

    height: float | None = Field(default=None, description="Height in cm/in")
    chest: float | None = Field(default=None, description="Chest or bust circumference")
    waist: float | None = Field(default=None, description="Waist circumference")
    hip: float | None = Field(default=None, description="Hip circumference")
    shoulder: float | None = Field(default=None, description="Shoulder width")
    sleeve: float | None = Field(default=None, description="Sleeve length")
    neck: float | None = Field(default=None, description="Neck circumference")
    inseam: float | None = Field(default=None, description="Inseam length")
    outseam: float | None = Field(default=None, description="Outseam length")
    thigh: float | None = Field(default=None, description="Thigh circumference")

    model_config = {"populate_by_name": True}


class FitPreferencesSchema(BaseModel):
    """Subject's fit preferences."""

    default_fit: FitPreferenceType = Field(alias="defaultFit")
    category_preferences: dict[str, FitPreferenceType] | None = Field(
        default=None, alias="categoryPreferences"
    )

    model_config = {"populate_by_name": True}


class CreatePassportRequest(BaseModel):
    """Payload to create a new fit profile and first version."""

    user_id: str = Field(alias="userId")
    source: MeasurementSource
    verified_at: datetime | None = Field(default=None, alias="verifiedAt")
    measurements: BodyMeasurementsSchema
    confidence: dict[str, float] | None = Field(default=None)
    uncertainty: dict[str, tuple[float, float]] | None = Field(default=None)
    fit_preferences: FitPreferencesSchema = Field(alias="fitPreferences")
    unit: Literal["CM", "IN"] = Field(default="CM")

    model_config = {"populate_by_name": True}


class CreateVersionRequest(BaseModel):
    """Payload to append a new version to an existing profile."""

    source: MeasurementSource
    verified_at: datetime | None = Field(default=None, alias="verifiedAt")
    measurements: BodyMeasurementsSchema
    confidence: dict[str, float] | None = Field(default=None)
    uncertainty: dict[str, tuple[float, float]] | None = Field(default=None)
    fit_preferences: FitPreferencesSchema = Field(alias="fitPreferences")
    unit: Literal["CM", "IN"] = Field(default="CM")

    model_config = {"populate_by_name": True}


class FitProfileVersionResponse(BaseModel):
    """A detailed version of a fit profile."""

    version: int
    source: MeasurementSource
    verified_at: datetime = Field(alias="verifiedAt")
    created_at: datetime = Field(alias="createdAt")
    measurements: BodyMeasurementsSchema
    confidence: dict[str, float] | None = Field(default=None)
    uncertainty: dict[str, tuple[float, float]] | None = Field(default=None)
    fit_preferences: FitPreferencesSchema = Field(alias="fitPreferences")

    model_config = {"populate_by_name": True}


class FitPassportResponse(BaseModel):
    """Top-level Fit Passport response for a user."""

    user_id: str = Field(alias="userId")
    latest_version: int = Field(alias="latestVersion")
    profile: FitProfileVersionResponse
    complete_categories: list[str] = Field(default_factory=list, alias="completeCategories")

    model_config = {"populate_by_name": True}


class VersionMetadataResponse(BaseModel):
    """Basic metadata summary of a historical version."""

    version: int
    source: MeasurementSource
    verified_at: datetime = Field(alias="verifiedAt")
    created_at: datetime = Field(alias="createdAt")
    default_fit: FitPreferenceType = Field(alias="defaultFit")

    model_config = {"populate_by_name": True}
