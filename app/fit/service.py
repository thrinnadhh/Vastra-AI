"""Service layer for Fit Passport business logic and operations."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.database import (
    BodyMeasurementTable,
    FitPreferenceTable,
    FitProfile,
    FitProfileVersion,
)
from app.models.domain import FitPreferenceType, MeasurementSource
from app.storage.repositories import FitProfileRepository
from app.validation.fit_rules import (
    load_category_requirements,
    validate_body_measurements,
)


class FitPassportService:
    """Orchestrates validation, unit conversion, versioning and anonymization."""

    def __init__(self) -> None:
        self.repository = FitProfileRepository()

    def _convert_to_cm(
        self,
        measurements: dict[str, float | None],
        uncertainty: dict[str, tuple[float, float]] | None,
        unit: str,
    ) -> tuple[dict[str, float | None], dict[str, tuple[float, float]] | None]:
        """Convert measurements and uncertainty bounds from inches to centimeters if requested."""
        if unit.upper() != "IN":
            return measurements, uncertainty

        # 1 inch = 2.54 cm
        scale = 2.54
        converted_m = {
            k: (round(v * scale, 2) if v is not None else None) for k, v in measurements.items()
        }

        converted_u = None
        if uncertainty:
            converted_u = {}
            for k, bounds in uncertainty.items():
                if bounds and len(bounds) == 2:
                    converted_u[k] = (round(bounds[0] * scale, 2), round(bounds[1] * scale, 2))

        return converted_m, converted_u

    def _get_complete_categories(self, measurements: dict[str, float | None]) -> list[str]:
        """Determine which clothing categories have all their required measurements present."""
        requirements = load_category_requirements()
        complete = []
        for cat, fields in requirements.items():
            if all(measurements.get(f) is not None for f in fields):
                complete.append(cat)
        return complete

    async def create_passport(
        self,
        session: AsyncSession,
        user_id: str,
        source: MeasurementSource,
        verified_at: datetime | None,
        measurements: dict[str, float | None],
        confidence: dict[str, float] | None,
        uncertainty: dict[str, tuple[float, float]] | None,
        default_fit: FitPreferenceType,
        category_preferences: dict[str, FitPreferenceType] | None,
        unit: str = "CM",
    ) -> FitProfile:
        """Create a user's first Fit Passport version."""
        # Check if profile already exists
        existing = await self.repository.get_profile_by_user_id(session, user_id)
        if existing:
            raise AppError(
                code="PROFILE_ALREADY_EXISTS",
                message=f"Fit profile for user '{user_id}' already exists.",
                status_code=400,
            )

        # Validate and convert units
        conv_m, conv_u = self._convert_to_cm(measurements, uncertainty, unit)
        errors = validate_body_measurements(conv_m)
        if errors:
            raise AppError(
                code="INVALID_MEASUREMENTS",
                message="; ".join(errors),
                status_code=400,
            )

        # Create Profile
        profile = FitProfile(user_id=user_id)
        session.add(profile)
        await session.flush()  # Obtain profile ID

        # Create first version
        v_time = verified_at or datetime.now(UTC)
        version = FitProfileVersion(
            profile_id=profile.id,
            version=1,
            source=source,
            verified_at=v_time,
        )
        session.add(version)
        await session.flush()

        # Add measurements and preferences
        measure_row = BodyMeasurementTable(
            version_id=version.id,
            height=conv_m.get("height"),
            chest=conv_m.get("chest"),
            waist=conv_m.get("waist"),
            hip=conv_m.get("hip"),
            shoulder=conv_m.get("shoulder"),
            sleeve=conv_m.get("sleeve"),
            neck=conv_m.get("neck"),
            inseam=conv_m.get("inseam"),
            outseam=conv_m.get("outseam"),
            thigh=conv_m.get("thigh"),
            confidence=confidence,
            uncertainty=conv_u,
        )
        pref_row = FitPreferenceTable(
            version_id=version.id,
            default_fit=default_fit,
            category_preferences=category_preferences,
        )
        session.add(measure_row)
        session.add(pref_row)

        await session.commit()
        # Refresh to eager load relationships on returned object
        return await self.repository.get_profile_by_user_id(session, user_id)  # type: ignore[return-value]

    async def create_version(
        self,
        session: AsyncSession,
        user_id: str,
        source: MeasurementSource,
        verified_at: datetime | None,
        measurements: dict[str, float | None],
        confidence: dict[str, float] | None,
        uncertainty: dict[str, tuple[float, float]] | None,
        default_fit: FitPreferenceType,
        category_preferences: dict[str, FitPreferenceType] | None,
        unit: str = "CM",
    ) -> FitProfileVersion:
        """Create a new version of the user's Fit Passport."""
        profile = await self.repository.get_profile_by_user_id(session, user_id)
        if not profile:
            raise AppError(
                code="PROFILE_NOT_FOUND",
                message=f"Fit profile for user '{user_id}' not found.",
                status_code=404,
            )

        # Validate and convert units
        conv_m, conv_u = self._convert_to_cm(measurements, uncertainty, unit)
        errors = validate_body_measurements(conv_m)
        if errors:
            raise AppError(
                code="INVALID_MEASUREMENTS",
                message="; ".join(errors),
                status_code=400,
            )

        # Determine next version number
        next_ver = 1
        if profile.versions:
            next_ver = max(v.version for v in profile.versions) + 1

        v_time = verified_at or datetime.now(UTC)
        version = FitProfileVersion(
            profile_id=profile.id,
            version=next_ver,
            source=source,
            verified_at=v_time,
        )
        session.add(version)
        await session.flush()

        measure_row = BodyMeasurementTable(
            version_id=version.id,
            height=conv_m.get("height"),
            chest=conv_m.get("chest"),
            waist=conv_m.get("waist"),
            hip=conv_m.get("hip"),
            shoulder=conv_m.get("shoulder"),
            sleeve=conv_m.get("sleeve"),
            neck=conv_m.get("neck"),
            inseam=conv_m.get("inseam"),
            outseam=conv_m.get("outseam"),
            thigh=conv_m.get("thigh"),
            confidence=confidence,
            uncertainty=conv_u,
        )
        pref_row = FitPreferenceTable(
            version_id=version.id,
            default_fit=default_fit,
            category_preferences=category_preferences,
        )
        session.add(measure_row)
        session.add(pref_row)

        await session.commit()
        # Return fully loaded version object
        res = await self.repository.get_version_by_number(session, int(profile.id), next_ver)
        if not res:
            raise AppError(
                code="STORAGE_FAILURE",
                message="Failed to retrieve newly created profile version.",
                status_code=500,
            )
        return res

    async def get_latest_version(
        self, session: AsyncSession, user_id: str
    ) -> tuple[FitProfileVersion, list[str]]:
        """Fetch the latest active version metadata and complete categories."""
        profile = await self.repository.get_profile_by_user_id(session, user_id)
        if not profile or not profile.versions:
            raise AppError(
                code="PROFILE_NOT_FOUND",
                message=f"Fit profile for user '{user_id}' not found.",
                status_code=404,
            )

        latest_version = max(profile.versions, key=lambda v: v.version)
        measurements = {
            "height": latest_version.measurements.height,
            "chest": latest_version.measurements.chest,
            "waist": latest_version.measurements.waist,
            "hip": latest_version.measurements.hip,
            "shoulder": latest_version.measurements.shoulder,
            "sleeve": latest_version.measurements.sleeve,
            "neck": latest_version.measurements.neck,
            "inseam": latest_version.measurements.inseam,
            "outseam": latest_version.measurements.outseam,
            "thigh": latest_version.measurements.thigh,
        }
        complete_categories = self._get_complete_categories(measurements)
        return latest_version, complete_categories

    async def get_version(
        self, session: AsyncSession, user_id: str, version_num: int
    ) -> tuple[FitProfileVersion, list[str]]:
        """Fetch a specific version of a fit profile."""
        profile = await self.repository.get_profile_by_user_id(session, user_id)
        if not profile:
            raise AppError(
                code="PROFILE_NOT_FOUND",
                message=f"Fit profile for user '{user_id}' not found.",
                status_code=404,
            )

        version = await self.repository.get_version_by_number(session, int(profile.id), version_num)
        if not version:
            raise AppError(
                code="VERSION_NOT_FOUND",
                message=f"Version {version_num} of fit profile for user '{user_id}' not found.",
                status_code=404,
            )

        measurements = {
            "height": version.measurements.height,
            "chest": version.measurements.chest,
            "waist": version.measurements.waist,
            "hip": version.measurements.hip,
            "shoulder": version.measurements.shoulder,
            "sleeve": version.measurements.sleeve,
            "neck": version.measurements.neck,
            "inseam": version.measurements.inseam,
            "outseam": version.measurements.outseam,
            "thigh": version.measurements.thigh,
        }
        complete_categories = self._get_complete_categories(measurements)
        return version, complete_categories

    async def get_versions_list(self, session: AsyncSession, user_id: str) -> list[dict[str, Any]]:
        """Fetch basic metadata list of all versions for a user."""
        profile = await self.repository.get_profile_by_user_id(session, user_id)
        if not profile:
            raise AppError(
                code="PROFILE_NOT_FOUND",
                message=f"Fit profile for user '{user_id}' not found.",
                status_code=404,
            )

        versions = await self.repository.get_versions(session, int(profile.id))
        return [
            {
                "version": v.version,
                "source": v.source,
                "verifiedAt": v.verified_at,
                "createdAt": v.created_at,
                "defaultFit": v.preferences.default_fit,
            }
            for v in versions
        ]

    async def delete_passport(self, session: AsyncSession, user_id: str) -> None:
        """
        Soft-delete and anonymize the user's fit profile.
        Replaces the userId with a random UUID, retaining measurement values for audit/analytics.
        """
        profile = await self.repository.get_profile_by_user_id(session, user_id)
        if not profile:
            raise AppError(
                code="PROFILE_NOT_FOUND",
                message=f"Fit profile for user '{user_id}' not found.",
                status_code=404,
            )

        # Cryptographically hash the userId to create a unique, anonymous tombstone key
        salt = uuid.uuid4().hex
        tombstone_hash = hashlib.sha256((user_id + salt).encode()).hexdigest()[:32]
        tombstone_id = f"tombstone-{tombstone_hash}"

        profile.user_id = tombstone_id
        profile.is_deleted = True
        profile.updated_at = datetime.now(UTC)

        await session.commit()
