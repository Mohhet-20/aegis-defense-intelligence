"""Judgment dependencies (linchpins) and product feedback

Revision ID: a40linchpin1
Revises: z39argmap1
Create Date: 2026-12-22 12:00:00

Non-destructive: two new tables. Downgrade removes them (dependencies and feedback are lost; audit records
remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a40linchpin1"
down_revision: Union[str, None] = "z39argmap1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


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
    _table("judgment_dependencies",
           sa.Column("judgment_id", sa.String(36), sa.ForeignKey("key_judgments.id", ondelete="CASCADE"), nullable=False),
           sa.Column("assumption_id", sa.String(36), sa.ForeignKey("key_assumptions.id", ondelete="CASCADE"), nullable=True),
           sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=True),
           sa.Column("note", sa.String(500), nullable=False),
           sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_judgment_dependencies_judgment_id", "judgment_dependencies", ["judgment_id"])
    _table("product_feedback",
           sa.Column("product_id", sa.String(36), sa.ForeignKey("intel_products.id", ondelete="CASCADE"), nullable=False),
           sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
           *(sa.Column(c, sa.Integer(), nullable=False) for c in ("timeliness", "relevance", "usefulness", "clarity")),
           sa.Column("comment", sa.String(2000), nullable=False),
           sa.UniqueConstraint("product_id", "user_id", name="uq_product_feedback"))
    op.create_index("ix_product_feedback_product_id", "product_feedback", ["product_id"])


def downgrade() -> None:
    for t in ("product_feedback", "judgment_dependencies"):
        op.drop_table(t)
