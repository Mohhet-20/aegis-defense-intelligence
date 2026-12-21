"""Deception checks and intelligence products with coordination

Revision ID: w36products1
Revises: v35srcrevw1
Create Date: 2026-12-18 12:00:00

Non-destructive: three new tables. Downgrade removes them (checks, products and coordination records are
lost; audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "w36products1"
down_revision: Union[str, None] = "v35srcrevw1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _user(name):
    return sa.Column(name, sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def _case():
    return sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False)


def _table(name, *cols):
    op.create_table(
        name,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        *cols,
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(f"ix_{name}_organization_id", name, ["organization_id"])


def upgrade() -> None:
    _table("deception_checks",
           _case(),
           sa.Column("answers", sa.JSON(), nullable=False),
           sa.Column("summary", sa.String(2000), nullable=False),
           sa.Column("risk", sa.Integer(), nullable=False),
           _user("assessed_by_user_id"))
    op.create_index("ix_deception_checks_investigation_id", "deception_checks", ["investigation_id"])
    _table("intel_products",
           _case(),
           sa.Column("title", sa.String(300), nullable=False),
           sa.Column("bluf", sa.String(2000), nullable=False),
           sa.Column("body", sa.String(20000), nullable=False),
           sa.Column("marking", sa.String(20), nullable=False),
           sa.Column("status", sa.String(20), nullable=False),
           sa.Column("version", sa.Integer(), nullable=False),
           sa.Column("judgment_ids", sa.JSON(), nullable=False),
           sa.Column("coordinator_ids", sa.JSON(), nullable=False),
           _user("author_user_id"),
           sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
           _user("published_by_user_id"))
    op.create_index("ix_intel_products_investigation_id", "intel_products", ["investigation_id"])
    _table("product_coordinations",
           sa.Column("product_id", sa.String(36), sa.ForeignKey("intel_products.id", ondelete="CASCADE"), nullable=False),
           _user("user_id"),
           sa.Column("version", sa.Integer(), nullable=False),
           sa.Column("position", sa.String(24), nullable=False),
           sa.Column("comment", sa.String(4000), nullable=False),
           sa.UniqueConstraint("product_id", "user_id", "version", name="uq_product_coordination"))
    op.create_index("ix_product_coordinations_product_id", "product_coordinations", ["product_id"])


def downgrade() -> None:
    for t in ("product_coordinations", "intel_products", "deception_checks"):
        op.drop_table(t)
