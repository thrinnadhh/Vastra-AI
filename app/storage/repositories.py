"""Repository layer for database access patterns."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.database import FitProfile, FitProfileVersion


class FitProfileRepository:
    """Handles database persistence for fit profiles and versions."""

    async def get_profile_by_user_id(
        self, session: AsyncSession, user_id: str
    ) -> FitProfile | None:
        """Fetch active fit profile by user ID with eager-loaded relationships."""
        stmt = (
            select(FitProfile)
            .where(FitProfile.user_id == user_id, FitProfile.is_deleted.is_(False))
            .options(
                selectinload(FitProfile.versions).selectinload(FitProfileVersion.measurements),
                selectinload(FitProfile.versions).selectinload(FitProfileVersion.preferences),
            )
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_version_by_number(
        self, session: AsyncSession, profile_id: int, version: int
    ) -> FitProfileVersion | None:
        """Fetch a specific version of a fit profile."""
        stmt = (
            select(FitProfileVersion)
            .where(
                FitProfileVersion.profile_id == profile_id,
                FitProfileVersion.version == version,
            )
            .options(
                selectinload(FitProfileVersion.measurements),
                selectinload(FitProfileVersion.preferences),
            )
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_versions(
        self, session: AsyncSession, profile_id: int
    ) -> Sequence[FitProfileVersion]:
        """Fetch all versions of a fit profile ordered by version number descending."""
        stmt = (
            select(FitProfileVersion)
            .where(FitProfileVersion.profile_id == profile_id)
            .options(
                selectinload(FitProfileVersion.measurements),
                selectinload(FitProfileVersion.preferences),
            )
            .order_by(FitProfileVersion.version.desc())
        )
        result = await session.execute(stmt)
        return result.scalars().all()
