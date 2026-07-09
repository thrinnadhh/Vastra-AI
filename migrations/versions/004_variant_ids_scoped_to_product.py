"""Scope variant IDs to their product.

Revision ID: 004
Revises: 003
Create Date: 2026-07-09
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "004"
down_revision: str | None = "003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_product_variants_variant_id", table_name="product_variants")
    op.create_index(
        "ix_product_variants_variant_id",
        "product_variants",
        ["variant_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_product_variants_variant_id", table_name="product_variants")
    op.create_index(
        "ix_product_variants_variant_id",
        "product_variants",
        ["variant_id"],
        unique=True,
    )
