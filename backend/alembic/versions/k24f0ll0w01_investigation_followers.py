"""Investigation followers: people who asked to hear about a case's notes and status changes

Revision ID: k24f0ll0w01
Revises: j23reviewp0l
Create Date: 2026-12-14 18:00:00

Non-destructive: one new table. Downgrade drops it (everyone stops following).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "k24f0ll0w01"
down_revision: Union[str, None] = "j23reviewp0l"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investigation_followers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("investigation_id", "user_id", name="uq_investigation_follower"),
    )
    op.create_index("ix_investigation_followers_organization_id", "investigation_followers", ["organization_id"])
    op.create_index("ix_investigation_followers_investigation_id", "investigation_followers", ["investigation_id"])
    op.create_index("ix_investigation_followers_user_id", "investigation_followers", ["user_id"])


def downgrade() -> None:
    op.drop_table("investigation_followers")
