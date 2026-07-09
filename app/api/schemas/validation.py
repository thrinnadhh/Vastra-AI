"""Validation API request and response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ValidationIssueSchema(BaseModel):
    code: str
    message: str


class CustomerValidateRequest(BaseModel):
    image_id: str | None = Field(
        default=None,
        alias="imageId",
        description="Object storage key or ID for a previously uploaded customer image.",
    )


class CustomerValidationResponse(BaseModel):
    valid: bool
    quality_score: float = Field(alias="qualityScore")
    errors: list[ValidationIssueSchema] = Field(default_factory=list)
    warnings: list[ValidationIssueSchema] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class GarmentValidateRequest(BaseModel):
    image_id: str | None = Field(
        default=None,
        alias="imageId",
        description="Object storage key or ID for a previously uploaded garment image.",
    )
    category: str | None = Field(
        default=None,
        description="Expected garment category, e.g. MEN_SHIRT.",
    )


class GarmentValidationResponse(BaseModel):
    valid: bool
    quality_score: float = Field(alias="qualityScore")
    supplied_category: str | None = Field(default=None, alias="suppliedCategory")
    validated_category: str | None = Field(default=None, alias="validatedCategory")
    detected_category: str | None = Field(default=None, alias="detectedCategory")
    errors: list[ValidationIssueSchema] = Field(default_factory=list)
    warnings: list[ValidationIssueSchema] = Field(default_factory=list)

    model_config = {"populate_by_name": True}
