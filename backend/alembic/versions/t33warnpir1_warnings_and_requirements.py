"""Indicators & warnings and intelligence requirements

Revision ID: t33warnpir1
Revises: s32contin01
Create Date: 2026-12-15 12:00:00

Non-destructive: five new tables. Downgrade removes them (warning boards and requirements are lost; audit
records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "t33warnpir1"
down_revision: Union[str, None] = "s32contin01"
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
    _table("warning_problems",
           sa.Column("title", sa.String(200), nullable=False),
           sa.Column("description", sa.String(2000), nullable=False),
           _user("created_by_user_id"))
    _table("warning_indicators",
           sa.Column("problem_id", sa.String(36), sa.ForeignKey("warning_problems.id", ondelete="CASCADE"), nullable=False),
           sa.Column("title", sa.String(300), nullable=False),
           sa.Column("description", sa.String(2000), nullable=False),
           sa.Column("weight", sa.Integer(), nullable=False),
           sa.Column("status", sa.String(20), nullable=False),
           sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True),
           sa.Column("changed_at", sa.DateTime(timezone=True), nullable=True),
           _user("changed_by_user_id"))
    op.create_index("ix_warning_indicators_problem_id", "warning_indicators", ["problem_id"])
    _table("warning_indicator_events",
           sa.Column("indicator_id", sa.String(36), sa.ForeignKey("warning_indicators.id", ondelete="CASCADE"), nullable=False),
           sa.Column("from_status", sa.String(20), nullable=False),
           sa.Column("to_status", sa.String(20), nullable=False),
           sa.Column("note", sa.String(1000), nullable=False),
           _user("user_id"))
    op.create_index("ix_warning_indicator_events_indicator_id", "warning_indicator_events", ["indicator_id"])
    _table("intelligence_requirements",
           sa.Column("code", sa.String(20), nullable=False),
           sa.Column("question", sa.String(1000), nullable=False),
           sa.Column("priority", sa.Integer(), nullable=False),
           sa.Column("status", sa.String(20), nullable=False),
           sa.Column("ltiov", sa.Date(), nullable=True),
           _user("owner_user_id"),
           sa.Column("answer", sa.String(4000), nullable=False),
           _user("created_by_user_id"),
           sa.UniqueConstraint("organization_id", "code", name="uq_requirement_code"))
    _table("requirement_links",
           sa.Column("requirement_id", sa.String(36), sa.ForeignKey("intelligence_requirements.id", ondelete="CASCADE"), nullable=False),
           sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
           _user("linked_by_user_id"),
           sa.UniqueConstraint("requirement_id", "investigation_id", name="uq_requirement_link"))
    op.create_index("ix_requirement_links_requirement_id", "requirement_links", ["requirement_id"])
    op.create_index("ix_requirement_links_investigation_id", "requirement_links", ["investigation_id"])


def downgrade() -> None:
    for t in ("requirement_links", "intelligence_requirements", "warning_indicator_events", "warning_indicators", "warning_problems"):
        op.drop_table(t)
