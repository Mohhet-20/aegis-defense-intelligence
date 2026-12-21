"""Source registry and tradecraft reviews

Revision ID: v35srcrevw1
Revises: u34tradecr1
Create Date: 2026-12-17 12:00:00

Non-destructive: three new tables. Downgrade removes them (sources, attributions and reviews are lost;
evidence and audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "v35srcrevw1"
down_revision: Union[str, None] = "u34tradecr1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _user(name):
    return sa.Column(name, sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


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
    _table("intel_sources",
           sa.Column("codename", sa.String(60), nullable=False),
           sa.Column("kind", sa.String(20), nullable=False),
           sa.Column("description", sa.String(2000), nullable=False),
           sa.Column("status", sa.String(20), nullable=False),
           sa.Column("stated_reliability", sa.String(1), nullable=True),
           _user("handler_user_id"),
           _user("created_by_user_id"),
           sa.UniqueConstraint("organization_id", "codename", name="uq_intel_source_codename"))
    _table("source_attributions",
           sa.Column("source_id", sa.String(36), sa.ForeignKey("intel_sources.id", ondelete="CASCADE"), nullable=False),
           sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False),
           _user("attributed_by_user_id"),
           sa.UniqueConstraint("evidence_id", name="uq_source_attribution_evidence"))
    op.create_index("ix_source_attributions_source_id", "source_attributions", ["source_id"])
    _table("tradecraft_reviews",
           sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
           _user("reviewer_user_id"),
           sa.Column("ratings", sa.JSON(), nullable=False),
           sa.Column("summary", sa.String(4000), nullable=False),
           sa.Column("score", sa.Integer(), nullable=True),
           sa.Column("self_review", sa.Boolean(), nullable=False))
    op.create_index("ix_tradecraft_reviews_investigation_id", "tradecraft_reviews", ["investigation_id"])


def downgrade() -> None:
    for t in ("tradecraft_reviews", "source_attributions", "intel_sources"):
        op.drop_table(t)
