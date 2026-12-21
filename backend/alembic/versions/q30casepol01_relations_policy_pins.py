"""Related investigations, the organization case policy, and pinned notes

Revision ID: q30casepol01
Revises: p29savedvw01
Create Date: 2026-12-15 03:00:00

Non-destructive: one new table (investigation_relations), five organization columns (four nullable
integers and a boolean defaulting to false) and two nullable note columns. Downgrade removes them
(relations, the case policy and pins are lost; their audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "q30casepol01"
down_revision: Union[str, None] = "p29savedvw01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "investigation_relations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("to_investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("note", sa.String(300), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("from_investigation_id", "to_investigation_id", name="uq_investigation_relation"),
    )
    op.create_index("ix_investigation_relations_organization_id", "investigation_relations", ["organization_id"])
    op.create_index("ix_investigation_relations_from_investigation_id", "investigation_relations", ["from_investigation_id"])
    op.create_index("ix_investigation_relations_to_investigation_id", "investigation_relations", ["to_investigation_id"])
    with op.batch_alter_table("organizations") as batch:
        for col in ("due_days_low", "due_days_normal", "due_days_high", "due_days_urgent"):
            batch.add_column(sa.Column(col, sa.Integer(), nullable=True))
        batch.add_column(sa.Column("close_requires_tasks_done", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("investigation_notes") as batch:
        batch.add_column(sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("pinned_by_user_id", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_investigation_notes_pinned_by_user_id_users", "users", ["pinned_by_user_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    with op.batch_alter_table("investigation_notes") as batch:
        batch.drop_constraint("fk_investigation_notes_pinned_by_user_id_users", type_="foreignkey")
        batch.drop_column("pinned_by_user_id")
        batch.drop_column("pinned_at")
    with op.batch_alter_table("organizations") as batch:
        batch.drop_column("close_requires_tasks_done")
        for col in ("due_days_urgent", "due_days_high", "due_days_normal", "due_days_low"):
            batch.drop_column(col)
    op.drop_table("investigation_relations")
