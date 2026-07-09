"""Add try on tables.

Revision ID: 005
Revises: 004
Create Date: 2026-07-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "005"
down_revision: str | None = "004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tryon_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "status",
            sa.Enum(
                "QUEUED",
                "VALIDATING",
                "PREPROCESSING",
                "GENERATING",
                "POSTPROCESSING",
                "COMPLETED",
                "FAILED",
                "CANCELLED",
                "EXPIRED",
                name="tryonjobstatus",
            ),
            nullable=False,
        ),
        sa.Column("customer_image_key", sa.String(length=512), nullable=False),
        sa.Column("garment_image_key", sa.String(length=512), nullable=False),
        sa.Column("customer_image_hash", sa.String(length=64), nullable=False),
        sa.Column("garment_image_hash", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("result_image_key", sa.String(length=512), nullable=True),
        sa.Column("provider", sa.String(length=100), nullable=True),
        sa.Column("model_version", sa.String(length=100), nullable=True),
        sa.Column("preprocessing_version", sa.String(length=100), nullable=True),
        sa.Column("inference_duration", sa.Float(), nullable=True),
        sa.Column("quality_score", sa.Float(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_message", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_tryon_jobs_content_hash", "tryon_jobs", ["content_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_tryon_jobs_content_hash", table_name="tryon_jobs")
    op.drop_table("tryon_jobs")

    # Drop custom enums in PostgreSQL if applicable
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sa.Enum(name="tryonjobstatus").drop(bind, checkfirst=True)
