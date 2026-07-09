"""SQLAlchemy ORM models for fit profiles, versions, measurements and preferences."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.domain import (
    FabricStretchType,
    FitPreferenceType,
    GarmentCategory,
    MeasurementSource,
    TryOnJobStatus,
)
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

    version: Mapped[FitProfileVersion] = relationship(
        "FitProfileVersion", back_populates="measurements"
    )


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

    default_fit: Mapped[FitPreferenceType] = mapped_column(Enum(FitPreferenceType), nullable=False)
    category_preferences: Mapped[dict[str, FitPreferenceType] | None] = mapped_column(
        JSON, nullable=True
    )

    version: Mapped[FitProfileVersion] = relationship(
        "FitProfileVersion", back_populates="preferences"
    )


class Product(Base):
    """Product model representing a garment product."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    category: Mapped[GarmentCategory] = mapped_column(Enum(GarmentCategory), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    variants: Mapped[list[ProductVariant]] = relationship(
        "ProductVariant",
        back_populates="product",
        cascade="all, delete-orphan",
    )


class ProductVariant(Base):
    """Size variant of a product."""

    __tablename__ = "product_variants"
    __table_args__ = (UniqueConstraint("product_id", "variant_id", name="uq_product_variant"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    variant_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    label_size: Mapped[str] = mapped_column(String(50), nullable=False)
    fit_type: Mapped[FitPreferenceType] = mapped_column(Enum(FitPreferenceType), nullable=False)
    fabric: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fabric_stretch: Mapped[FabricStretchType] = mapped_column(
        Enum(FabricStretchType), nullable=False
    )
    merchant_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    product: Mapped[Product] = relationship("Product", back_populates="variants")
    measurement_versions: Mapped[list[GarmentMeasurementVersion]] = relationship(
        "GarmentMeasurementVersion",
        back_populates="variant",
        cascade="all, delete-orphan",
    )


class GarmentMeasurementVersion(Base):
    """Versioned measurement set for a variant."""

    __tablename__ = "garment_measurement_versions"
    __table_args__ = (UniqueConstraint("variant_id", "version", name="uq_variant_version"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )

    variant: Mapped[ProductVariant] = relationship(
        "ProductVariant", back_populates="measurement_versions"
    )
    measurements: Mapped[GarmentMeasurementTable] = relationship(
        "GarmentMeasurementTable",
        back_populates="version",
        uselist=False,
        cascade="all, delete-orphan",
    )
    alteration_limits: Mapped[AlterationLimitTable] = relationship(
        "AlterationLimitTable",
        back_populates="version",
        uselist=False,
        cascade="all, delete-orphan",
    )


class GarmentMeasurementTable(Base):
    """Actual garment measurements in cm."""

    __tablename__ = "garment_measurements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(
        ForeignKey("garment_measurement_versions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # Upper-body
    chest: Mapped[float | None] = mapped_column(Float, nullable=True)
    waist: Mapped[float | None] = mapped_column(Float, nullable=True)
    shoulder: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleeve: Mapped[float | None] = mapped_column(Float, nullable=True)
    length: Mapped[float | None] = mapped_column(Float, nullable=True)
    collar: Mapped[float | None] = mapped_column(Float, nullable=True)
    bicep: Mapped[float | None] = mapped_column(Float, nullable=True)
    cuff: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Lower-body
    hip: Mapped[float | None] = mapped_column(Float, nullable=True)
    thigh: Mapped[float | None] = mapped_column(Float, nullable=True)
    rise: Mapped[float | None] = mapped_column(Float, nullable=True)
    inseam: Mapped[float | None] = mapped_column(Float, nullable=True)
    outseam: Mapped[float | None] = mapped_column(Float, nullable=True)
    leg_opening: Mapped[float | None] = mapped_column(Float, nullable=True)

    version: Mapped[GarmentMeasurementVersion] = relationship(
        "GarmentMeasurementVersion", back_populates="measurements"
    )


class AlterationLimitTable(Base):
    """Allowable alterations in cm."""

    __tablename__ = "alteration_limits"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(
        ForeignKey("garment_measurement_versions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    waist_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    waist_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    length_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    length_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleeve_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleeve_max: Mapped[float | None] = mapped_column(Float, nullable=True)

    version: Mapped[GarmentMeasurementVersion] = relationship(
        "GarmentMeasurementVersion", back_populates="alteration_limits"
    )


class MeasurementImportJob(Base):
    """Import job execution metadata."""

    __tablename__ = "measurement_import_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    total_rows: Mapped[int] = mapped_column(nullable=False, default=0)
    success_rows: Mapped[int] = mapped_column(nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )

    errors: Mapped[list[MeasurementImportError]] = relationship(
        "MeasurementImportError",
        back_populates="job",
        cascade="all, delete-orphan",
    )


class MeasurementImportError(Base):
    """Row-level import errors."""

    __tablename__ = "measurement_import_errors"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        ForeignKey("measurement_import_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_number: Mapped[int] = mapped_column(nullable=False)
    field: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str] = mapped_column(String(1000), nullable=False)

    job: Mapped[MeasurementImportJob] = relationship(
        "MeasurementImportJob", back_populates="errors"
    )


class TryOnJobTable(Base):
    """Virtual try-on job execution and cache record."""

    __tablename__ = "tryon_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[TryOnJobStatus] = mapped_column(Enum(TryOnJobStatus), nullable=False)
    customer_image_key: Mapped[str] = mapped_column(String(512), nullable=False)
    garment_image_key: Mapped[str] = mapped_column(String(512), nullable=False)
    customer_image_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    garment_image_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    result_image_key: Mapped[str | None] = mapped_column(String(512), nullable=True)

    provider: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    preprocessing_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    inference_duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    warnings: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
