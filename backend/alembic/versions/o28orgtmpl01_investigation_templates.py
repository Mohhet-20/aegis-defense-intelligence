"""Organization investigation templates: starting points an administrator defines

Revision ID: o28orgtmpl01
Revises: n27tasks0001
Create Date: 2026-12-14 23:00:00

Non-destructive: one new table. Downgrade drops it (the templates are lost; cases created from them
keep their copied values, and the audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "o28orgtmpl01"
down_revision: Union[str, None] = "n27tasks0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investigation_templates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("purpose", sa.String(2000), nullable=False),
        sa.Column("tasks", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "name", name="uq_investigation_template_name"),
    )
    op.create_index("ix_investigation_templates_organization_id", "investigation_templates", ["organization_id"])


def downgrade() -> None:
    op.drop_table("investigation_templates")
