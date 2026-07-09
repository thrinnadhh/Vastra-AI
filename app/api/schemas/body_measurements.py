"""Pydantic schemas for still-image body measurement jobs."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class MeasurementJobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class MeasurementQuality(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ConsentMetadata(BaseModel):
    """Customer consent metadata supplied with measurement photos."""

    consent_given: bool = Field(alias="consentGiven")
    consent_version: str | None = Field(default=None, alias="consentVersion")
    capture_purpose: str | None = Field(default=None, alias="capturePurpose")
    captured_at: datetime | None = Field(default=None, alias="capturedAt")

    model_config = {"populate_by_name": True}


class MeasurementEstimateSchema(BaseModel):
    """One measurement estimate with uncertainty metadata."""

    value: float
    confidence: float
    lower_bound: float = Field(alias="lowerBound")
    upper_bound: float = Field(alias="upperBound")
    source: str
    model_version: str = Field(alias="modelVersion")

    model_config = {"populate_by_name": True}


class MeasurementResultSchema(BaseModel):
    """Completed measurement PoC result."""

    measurements: dict[str, MeasurementEstimateSchema]
    quality: MeasurementQuality
    failure_rate: float = Field(alias="failureRate")
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str
    model_version: str = Field(alias="modelVersion")

    model_config = {"populate_by_name": True}


class MeasurementJobErrorSchema(BaseModel):
    """Measurement job failure details."""

    code: str
    message: str


class MeasurementJobResponse(BaseModel):
    """Asynchronous measurement job response."""

    job_id: str = Field(alias="jobId")
    status: MeasurementJobStatus
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    result: MeasurementResultSchema | None = None
    error: MeasurementJobErrorSchema | None = None
    disclaimer: str

    model_config = {"populate_by_name": True}
