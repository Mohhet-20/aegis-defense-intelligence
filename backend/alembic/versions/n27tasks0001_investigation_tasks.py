"""Investigation tasks: a checklist inside each case, with an optional assignee and due date

Revision ID: n27tasks0001
Revises: m26dued4te01
Create Date: 2026-12-14 21:00:00

Non-destructive: one new table. Downgrade drops it (tasks are lost; their audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "n27tasks0001"
down_revision: Union[str, None] = "m26dued4te01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investigation_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("assignee_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("done_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_investigation_tasks_organization_id", "investigation_tasks", ["organization_id"])
    op.create_index("ix_investigation_tasks_investigation_id", "investigation_tasks", ["investigation_id"])
    op.create_index("ix_investigation_tasks_assignee_user_id", "investigation_tasks", ["assignee_user_id"])


def downgrade() -> None:
    op.drop_table("investigation_tasks")
