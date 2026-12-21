"""Case continuity: decision log and handover briefs

Revision ID: s32contin01
Revises: r31analysis1
Create Date: 2026-12-15 09:00:00

Non-destructive: two new tables. Downgrade removes them (decisions and handover briefs are lost; audit
records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "s32contin01"
down_revision: Union[str, None] = "r31analysis1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _user(name):
    return sa.Column(name, sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def _base(*cols):
    return [
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        *cols,
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table("investigation_decisions", *_base(
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("decision", sa.String(2000), nullable=False),
        sa.Column("rationale", sa.String(4000), nullable=False),
        sa.Column("alternatives", sa.String(2000), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        _user("decided_by_user_id"),
        sa.Column("supersedes_id", sa.String(36), sa.ForeignKey("investigation_decisions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("superseded_by_id", sa.String(36), sa.ForeignKey("investigation_decisions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reversed_reason", sa.String(2000), nullable=False),
        _user("reversed_by_user_id"),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
    ))
    op.create_index("ix_investigation_decisions_organization_id", "investigation_decisions", ["organization_id"])
    op.create_index("ix_investigation_decisions_investigation_id", "investigation_decisions", ["investigation_id"])

    op.create_table("investigation_handovers", *_base(
        _user("from_user_id"),
        _user("to_user_id"),
        sa.Column("summary", sa.String(4000), nullable=False),
        sa.Column("next_steps", sa.String(2000), nullable=False),
        sa.Column("open_questions", sa.String(2000), nullable=False),
        sa.Column("risks", sa.String(2000), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("reassigned", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ack_note", sa.String(1000), nullable=False),
    ))
    op.create_index("ix_investigation_handovers_organization_id", "investigation_handovers", ["organization_id"])
    op.create_index("ix_investigation_handovers_investigation_id", "investigation_handovers", ["investigation_id"])
    op.create_index("ix_investigation_handovers_to_user_id", "investigation_handovers", ["to_user_id"])


def downgrade() -> None:
    op.drop_table("investigation_handovers")
    op.drop_table("investigation_decisions")
