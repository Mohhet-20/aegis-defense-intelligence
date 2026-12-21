"""Argument maps

Revision ID: z39argmap1
Revises: y38bayeschain1
Create Date: 2026-12-21 12:00:00

Non-destructive: one new table. Downgrade removes it (argument maps are lost; audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "z39argmap1"
down_revision: Union[str, None] = "y38bayeschain1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "argument_nodes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_id", sa.String(36), sa.ForeignKey("argument_nodes.id", ondelete="CASCADE"), nullable=True),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("text", sa.String(1000), nullable=False),
        sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("strength", sa.Integer(), nullable=False),
        sa.Column("author_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("organization_id", "investigation_id", "parent_id"):
        op.create_index(f"ix_argument_nodes_{col}", "argument_nodes", [col])


def downgrade() -> None:
    op.drop_table("argument_nodes")
