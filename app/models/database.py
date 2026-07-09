"""SQLAlchemy ORM models for fit profiles, versions, measurements and preferences."""

from __future__ import annotations

from datetime import datetime, UTC
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.domain import FitPreferenceType, MeasurementSource
from app.storage.database import Base


class FitProfile(Base):
    """User profile mapping user IDs to their fit passport versions."""

    __tablename__ = "fit_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    versions: Mapped[list[FitProfileVersion]] = relationship(
        "FitProfileVersion",
        back_populates="profile",
        cascade="all, delete-orphan",
    )


class FitProfileVersion(Base):
    """Specific version of a user's fit profile."""

    __tablename__ = "fit_profile_versions"
    __table_args__ = (UniqueConstraint("profile_id", "version", name="uq_profile_version"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("fit_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(nullable=False, index=True)
    source: Mapped[MeasurementSource] = mapped_column(
        Enum(MeasurementSource), nullable=False, index=True
    )
    verified_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )

    profile: Mapped[FitProfile] = relationship("FitProfile", back_populates="versions")
    measurements: Mapped[BodyMeasurementTable] = relationship(
        "BodyMeasurementTable",
        back_populates="version",
        uselist=False,
        cascade="all, delete-orphan",
    )
    preferences: Mapped[FitPreferenceTable] = relationship(
        "FitPreferenceTable",
        back_populates="version",
        uselist=False,
        cascade="all, delete-orphan",
    )


class BodyMeasurementTable(Base):
    """Body measurements associated with a specific fit profile version."""

    __tablename__ = "body_measurements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(
        ForeignKey("fit_profile_versions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    height: Mapped[float | None] = mapped_column(Float, nullable=True)
    chest: Mapped[float | None] = mapped_column(Float, nullable=True)
    waist: Mapped[float | None] = mapped_column(Float, nullable=True)
    hip: Mapped[float | None] = mapped_column(Float, nullable=True)
    shoulder: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleeve: Mapped[float | None] = mapped_column(Float, nullable=True)
    neck: Mapped[float | None] = mapped_column(Float, nullable=True)
    inseam: Mapped[float | None] = mapped_column(Float, nullable=True)
    outseam: Mapped[float | None] = mapped_column(Float, nullable=True)
    thigh: Mapped[float | None] = mapped_column(Float, nullable=True)

    confidence: Mapped[dict[str, float] | None] = mapped_column(JSON, nullable=True)
    uncertainty: Mapped[dict[str, tuple[float, float]] | None] = mapped_column(JSON, nullable=True)

    version: Mapped[FitProfileVersion] = relationship("FitProfileVersion", back_populates="measurements")


class FitPreferenceTable(Base):
    """Fit preferences associated with a specific fit profile version."""

    __tablename__ = "fit_preferences"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(
        ForeignKey("fit_profile_versions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    default_fit: Mapped[FitPreferenceType] = mapped_column(
        Enum(FitPreferenceType), nullable=False
    )
    category_preferences: Mapped[dict[str, FitPreferenceType] | None] = mapped_column(
        JSON, nullable=True
    )

    version: Mapped[FitProfileVersion] = relationship("FitProfileVersion", back_populates="preferences")
