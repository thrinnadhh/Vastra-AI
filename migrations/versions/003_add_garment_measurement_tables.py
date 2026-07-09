"""Add garment measurement tables.

Revision ID: 003
Revises: 002
Create Date: 2026-07-09
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create products table
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("product_id", sa.String(length=255), nullable=False),
        sa.Column(
            "category",
            sa.Enum(
                "MEN_SHIRT",
                "TSHIRT",
                "MEN_KURTA",
                "WOMEN_KURTI",
                "SIMPLE_DRESS",
                "TROUSERS",
                "JEANS",
                name="garmentcategory",
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_products_product_id", "products", ["product_id"], unique=True)

    # 2. Create product_variants table
    op.create_table(
        "product_variants",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("variant_id", sa.String(length=255), nullable=False),
        sa.Column("label_size", sa.String(length=50), nullable=False),
        sa.Column(
            "fit_type",
            sa.Enum("SLIM", "REGULAR", "RELAXED", "OVERSIZED", name="fitpreferencetype"),
            nullable=False,
        ),
        sa.Column("fabric", sa.String(length=255), nullable=True),
        sa.Column(
            "fabric_stretch",
            sa.Enum("NONE", "LOW", "MEDIUM", "HIGH", name="fabricstretchtype"),
            nullable=False,
        ),
        sa.Column("merchant_reference", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("product_id", "variant_id", name="uq_product_variant"),
    )
    op.create_index("ix_product_variants_product_id", "product_variants", ["product_id"])
    op.create_index(
        "ix_product_variants_variant_id", "product_variants", ["variant_id"], unique=True
    )

    # 3. Create garment_measurement_versions table
    op.create_table(
        "garment_measurement_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("variant_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("verification_status", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("variant_id", "version", name="uq_variant_version"),
    )
    op.create_index(
        "ix_garment_measurement_versions_variant_id",
        "garment_measurement_versions",
        ["variant_id"],
    )
    op.create_index(
        "ix_garment_measurement_versions_version", "garment_measurement_versions", ["version"]
    )

    # 4. Create garment_measurements table
    op.create_table(
        "garment_measurements",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("chest", sa.Float(), nullable=True),
        sa.Column("waist", sa.Float(), nullable=True),
        sa.Column("shoulder", sa.Float(), nullable=True),
        sa.Column("sleeve", sa.Float(), nullable=True),
        sa.Column("length", sa.Float(), nullable=True),
        sa.Column("collar", sa.Float(), nullable=True),
        sa.Column("bicep", sa.Float(), nullable=True),
        sa.Column("cuff", sa.Float(), nullable=True),
        sa.Column("hip", sa.Float(), nullable=True),
        sa.Column("thigh", sa.Float(), nullable=True),
        sa.Column("rise", sa.Float(), nullable=True),
        sa.Column("inseam", sa.Float(), nullable=True),
        sa.Column("outseam", sa.Float(), nullable=True),
        sa.Column("leg_opening", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["version_id"], ["garment_measurement_versions.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_garment_measurements_version_id", "garment_measurements", ["version_id"], unique=True
    )

    # 5. Create alteration_limits table
    op.create_table(
        "alteration_limits",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("waist_min", sa.Float(), nullable=True),
        sa.Column("waist_max", sa.Float(), nullable=True),
        sa.Column("length_min", sa.Float(), nullable=True),
        sa.Column("length_max", sa.Float(), nullable=True),
        sa.Column("sleeve_min", sa.Float(), nullable=True),
        sa.Column("sleeve_max", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["version_id"], ["garment_measurement_versions.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_alteration_limits_version_id", "alteration_limits", ["version_id"], unique=True
    )

    # 6. Create measurement_import_jobs table
    op.create_table(
        "measurement_import_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("success_rows", sa.Integer(), nullable=False),
        sa.Column("error_rows", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    # 7. Create measurement_import_errors table
    op.create_table(
        "measurement_import_errors",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("field", sa.String(length=100), nullable=True),
        sa.Column("error_message", sa.String(length=1000), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["measurement_import_jobs.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_measurement_import_errors_job_id", "measurement_import_errors", ["job_id"])


def downgrade() -> None:
    op.drop_table("measurement_import_errors")
    op.drop_table("measurement_import_jobs")
    op.drop_table("alteration_limits")
    op.drop_table("garment_measurements")
    op.drop_table("garment_measurement_versions")
    op.drop_table("product_variants")
    op.drop_table("products")

    # Drop custom enums in PostgreSQL
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sa.Enum(name="garmentcategory").drop(bind, checkfirst=True)
        sa.Enum(name="fabricstretchtype").drop(bind, checkfirst=True)
