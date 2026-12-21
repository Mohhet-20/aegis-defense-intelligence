"""Bayesian evidence ledgers and reporting chains

Revision ID: y38bayeschain1
Revises: x37foresight1
Create Date: 2026-12-20 12:00:00

Non-destructive: two new tables. Downgrade removes them (ledger entries and reporting links are lost; audit
records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "y38bayeschain1"
down_revision: Union[str, None] = "x37foresight1"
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
    _table("bayes_entries",
           sa.Column("judgment_id", sa.String(36), sa.ForeignKey("key_judgments.id", ondelete="CASCADE"), nullable=False),
           sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True),
           sa.Column("label", sa.String(300), nullable=False),
           sa.Column("p_if_true", sa.Integer(), nullable=False),
           sa.Column("p_if_false", sa.Integer(), nullable=False),
           sa.Column("note", sa.String(1000), nullable=False),
           sa.Column("author_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_bayes_entries_judgment_id", "bayes_entries", ["judgment_id"])
    _table("reporting_links",
           sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False),
           sa.Column("source_evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False),
           sa.Column("relation", sa.String(20), nullable=False),
           sa.Column("note", sa.String(500), nullable=False),
           sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
           sa.UniqueConstraint("evidence_id", "source_evidence_id", name="uq_reporting_link"))
    op.create_index("ix_reporting_links_evidence_id", "reporting_links", ["evidence_id"])
    op.create_index("ix_reporting_links_source_evidence_id", "reporting_links", ["source_evidence_id"])


def downgrade() -> None:
    for t in ("reporting_links", "bayes_entries"):
        op.drop_table(t)
