"""Add fit profile tables.

Revision ID: 002
Revises: 001
Create Date: 2026-07-09
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: str | None = "001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Create fit_profiles table
    op.create_table(
        "fit_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_fit_profiles_user_id", "fit_profiles", ["user_id"], unique=True)

    # 2. Create fit_profile_versions table
    op.create_table(
        "fit_profile_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "USER_REPORTED",
                "PHOTO_ESTIMATED",
                "TAILOR_VERIFIED",
                "ALTERATION_VERIFIED",
                "PURCHASE_LEARNED",
                name="measurementsource",
            ),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["profile_id"], ["fit_profiles.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("profile_id", "version", name="uq_profile_version"),
    )
    op.create_index("ix_fit_profile_versions_profile_id", "fit_profile_versions", ["profile_id"])
    op.create_index("ix_fit_profile_versions_version", "fit_profile_versions", ["version"])
    op.create_index("ix_fit_profile_versions_source", "fit_profile_versions", ["source"])
    op.create_index("ix_fit_profile_versions_verified_at", "fit_profile_versions", ["verified_at"])

    # 3. Create body_measurements table
    op.create_table(
        "body_measurements",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("height", sa.Float(), nullable=True),
        sa.Column("chest", sa.Float(), nullable=True),
        sa.Column("waist", sa.Float(), nullable=True),
        sa.Column("hip", sa.Float(), nullable=True),
        sa.Column("shoulder", sa.Float(), nullable=True),
        sa.Column("sleeve", sa.Float(), nullable=True),
        sa.Column("neck", sa.Float(), nullable=True),
        sa.Column("inseam", sa.Float(), nullable=True),
        sa.Column("outseam", sa.Float(), nullable=True),
        sa.Column("thigh", sa.Float(), nullable=True),
        sa.Column("confidence", sa.JSON(), nullable=True),
        sa.Column("uncertainty", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["version_id"], ["fit_profile_versions.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_body_measurements_version_id", "body_measurements", ["version_id"], unique=True
    )

    # 4. Create fit_preferences table
    op.create_table(
        "fit_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column(
            "default_fit",
            sa.Enum("SLIM", "REGULAR", "RELAXED", "OVERSIZED", name="fitpreferencetype"),
            nullable=False,
        ),
        sa.Column("category_preferences", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["version_id"], ["fit_profile_versions.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_fit_preferences_version_id", "fit_preferences", ["version_id"], unique=True)


def downgrade() -> None:
    op.drop_table("fit_preferences")
    op.drop_table("body_measurements")
    op.drop_table("fit_profile_versions")
    op.drop_table("fit_profiles")

    # Drop custom enums in PostgreSQL
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sa.Enum(name="measurementsource").drop(bind, checkfirst=True)
        sa.Enum(name="fitpreferencetype").drop(bind, checkfirst=True)
