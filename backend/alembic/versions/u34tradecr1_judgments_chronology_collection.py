"""Key judgments, case chronology and collection plans

Revision ID: u34tradecr1
Revises: t33warnpir1
Create Date: 2026-12-16 12:00:00

Non-destructive: three new tables. Downgrade removes them (judgments, chronology entries and collection
tasks are lost; audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "u34tradecr1"
down_revision: Union[str, None] = "t33warnpir1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _user(name, index=False):
    return sa.Column(name, sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=index)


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


def _case(nullable=False, ondelete="CASCADE"):
    return sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete=ondelete), nullable=nullable)


def upgrade() -> None:
    _table("key_judgments",
           _case(),
           sa.Column("statement", sa.String(1000), nullable=False),
           sa.Column("probability", sa.Integer(), nullable=False),
           sa.Column("confidence", sa.String(10), nullable=False),
           sa.Column("resolve_by", sa.Date(), nullable=True),
           sa.Column("status", sa.String(10), nullable=False),
           sa.Column("outcome", sa.Boolean(), nullable=True),
           sa.Column("outcome_note", sa.String(2000), nullable=False),
           sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
           _user("resolved_by_user_id"),
           _user("author_user_id"),
           sa.Column("revisions", sa.JSON(), nullable=False))
    op.create_index("ix_key_judgments_investigation_id", "key_judgments", ["investigation_id"])
    op.create_index("ix_key_judgments_author_user_id", "key_judgments", ["author_user_id"])
    _table("chronology_entries",
           _case(),
           sa.Column("title", sa.String(300), nullable=False),
           sa.Column("detail", sa.String(2000), nullable=False),
           sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
           sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
           sa.Column("certainty", sa.String(10), nullable=False),
           sa.Column("actors", sa.JSON(), nullable=False),
           sa.Column("location", sa.String(200), nullable=False),
           sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True),
           _user("created_by_user_id"))
    op.create_index("ix_chronology_entries_investigation_id", "chronology_entries", ["investigation_id"])
    _table("collection_tasks",
           sa.Column("requirement_id", sa.String(36), sa.ForeignKey("intelligence_requirements.id", ondelete="CASCADE"), nullable=False),
           sa.Column("title", sa.String(300), nullable=False),
           sa.Column("source_type", sa.String(20), nullable=False),
           sa.Column("status", sa.String(12), nullable=False),
           _user("assigned_user_id"),
           sa.Column("due_date", sa.Date(), nullable=True),
           sa.Column("result", sa.String(2000), nullable=False),
           _case(nullable=True, ondelete="SET NULL"),
           _user("created_by_user_id"))
    op.create_index("ix_collection_tasks_requirement_id", "collection_tasks", ["requirement_id"])
    op.create_index("ix_collection_tasks_assigned_user_id", "collection_tasks", ["assigned_user_id"])


def downgrade() -> None:
    for t in ("collection_tasks", "chronology_entries", "key_judgments"):
        op.drop_table(t)
