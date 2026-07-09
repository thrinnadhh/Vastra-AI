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
