"""Domain-level enums and core types."""

from __future__ import annotations

from enum import StrEnum


class MeasurementSource(StrEnum):
    USER_REPORTED = "USER_REPORTED"
    PHOTO_ESTIMATED = "PHOTO_ESTIMATED"
    TAILOR_VERIFIED = "TAILOR_VERIFIED"
    ALTERATION_VERIFIED = "ALTERATION_VERIFIED"
    PURCHASE_LEARNED = "PURCHASE_LEARNED"


class FitPreferenceType(StrEnum):
    SLIM = "SLIM"
    REGULAR = "REGULAR"
    RELAXED = "RELAXED"
    OVERSIZED = "OVERSIZED"


class TryOnCategory(StrEnum):
    UPPER_BODY = "UPPER_BODY"
    LOWER_BODY = "LOWER_BODY"
    FULL_BODY = "FULL_BODY"


class JobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class FabricStretchType(StrEnum):
    NONE = "NONE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class GarmentCategory(StrEnum):
    MEN_SHIRT = "MEN_SHIRT"
    TSHIRT = "TSHIRT"
    MEN_KURTA = "MEN_KURTA"
    WOMEN_KURTI = "WOMEN_KURTI"
    SIMPLE_DRESS = "SIMPLE_DRESS"
    TROUSERS = "TROUSERS"
    JEANS = "JEANS"


class TryOnJobStatus(StrEnum):
    QUEUED = "QUEUED"
    VALIDATING = "VALIDATING"
    PREPROCESSING = "PREPROCESSING"
    GENERATING = "GENERATING"
    POSTPROCESSING = "POSTPROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
