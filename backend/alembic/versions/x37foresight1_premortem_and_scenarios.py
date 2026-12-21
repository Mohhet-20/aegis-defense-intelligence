"""Pre-mortem causes and alternative futures matrices

Revision ID: x37foresight1
Revises: w36products1
Create Date: 2026-12-19 12:00:00

Non-destructive: two new tables. Downgrade removes them (causes and matrices are lost; warning indicators made
from causes stay on their boards; audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "x37foresight1"
down_revision: Union[str, None] = "w36products1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table(name, *cols):
    op.create_table(
        name,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        *cols,
        sa.Column("author_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(f"ix_{name}_organization_id", name, ["organization_id"])
    op.create_index(f"ix_{name}_investigation_id", name, ["investigation_id"])


def upgrade() -> None:
    _table("premortem_causes",
           sa.Column("text", sa.String(1000), nullable=False),
           sa.Column("category", sa.String(20), nullable=False),
           sa.Column("likelihood", sa.Integer(), nullable=False),
           sa.Column("impact", sa.Integer(), nullable=False),
           sa.Column("mitigation", sa.String(1000), nullable=False),
           sa.Column("signpost", sa.String(500), nullable=False),
           sa.Column("status", sa.String(20), nullable=False),
           sa.Column("indicator_id", sa.String(36), sa.ForeignKey("warning_indicators.id", ondelete="SET NULL"), nullable=True))
    _table("scenario_matrices",
           sa.Column("focal_question", sa.String(500), nullable=False),
           *(sa.Column(c, sa.String(120), nullable=False) for c in ("x_name", "x_low", "x_high", "y_name", "y_low", "y_high")),
           sa.Column("quadrants", sa.JSON(), nullable=False),
           sa.Column("trajectory", sa.JSON(), nullable=False))


def downgrade() -> None:
    for t in ("scenario_matrices", "premortem_causes"):
        op.drop_table(t)
