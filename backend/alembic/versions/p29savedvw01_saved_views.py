"""Saved views: personal named filter sets for list pages

Revision ID: p29savedvw01
Revises: o28orgtmpl01
Create Date: 2026-12-15 01:00:00

Non-destructive: one new table. Downgrade drops it (people lose their saved views; nothing else).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "p29savedvw01"
down_revision: Union[str, None] = "o28orgtmpl01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "saved_views",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page", sa.String(40), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("query", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner_user_id", "page", "name", name="uq_saved_view_name"),
    )
    op.create_index("ix_saved_views_organization_id", "saved_views", ["organization_id"])
    op.create_index("ix_saved_views_owner_user_id", "saved_views", ["owner_user_id"])


def downgrade() -> None:
    op.drop_table("saved_views")
