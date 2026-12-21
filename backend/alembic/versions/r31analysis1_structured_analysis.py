"""Structured analysis: ACH matrix, key assumptions, challenges, evidence grading, challenge close rule

Revision ID: r31analysis1
Revises: q30casepol01
Create Date: 2026-12-15 05:00:00

Non-destructive: five new tables, four nullable evidence columns and one organization boolean
defaulting to false. Downgrade removes them (the analysis and grades are lost; audit records remain).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "r31analysis1"
down_revision: Union[str, None] = "q30casepol01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _base(*cols):
    return [
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", sa.String(36), sa.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False),
        *cols,
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _user(name):
    return sa.Column(name, sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


def _indexes(table):
    op.create_index(f"ix_{table}_organization_id", table, ["organization_id"])
    op.create_index(f"ix_{table}_investigation_id", table, ["investigation_id"])


def upgrade() -> None:
    op.create_table("ach_hypotheses", *_base(
        sa.Column("title", sa.String(200), nullable=False), sa.Column("description", sa.String(2000), nullable=False),
        sa.Column("status", sa.String(20), nullable=False), sa.Column("position", sa.Integer(), nullable=False),
        _user("created_by_user_id")))
    _indexes("ach_hypotheses")
    op.create_table("ach_items", *_base(
        sa.Column("label", sa.String(300), nullable=False),
        sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("weight", sa.String(10), nullable=False), sa.Column("position", sa.Integer(), nullable=False),
        _user("created_by_user_id")))
    _indexes("ach_items")
    op.create_table("ach_ratings", *_base(
        sa.Column("item_id", sa.String(36), sa.ForeignKey("ach_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("hypothesis_id", sa.String(36), sa.ForeignKey("ach_hypotheses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.String(2), nullable=False), _user("rated_by_user_id")),
        sa.UniqueConstraint("item_id", "hypothesis_id", name="uq_ach_rating"))
    _indexes("ach_ratings")
    op.create_index("ix_ach_ratings_item_id", "ach_ratings", ["item_id"])
    op.create_index("ix_ach_ratings_hypothesis_id", "ach_ratings", ["hypothesis_id"])
    op.create_table("key_assumptions", *_base(
        sa.Column("statement", sa.String(500), nullable=False), sa.Column("status", sa.String(20), nullable=False),
        sa.Column("basis", sa.String(1000), nullable=False), sa.Column("wrong_if", sa.String(1000), nullable=False),
        sa.Column("hypothesis_id", sa.String(36), sa.ForeignKey("ach_hypotheses.id", ondelete="SET NULL"), nullable=True),
        _user("created_by_user_id"), _user("reviewed_by_user_id"), sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True)))
    _indexes("key_assumptions")
    op.create_table("analytic_challenges", *_base(
        sa.Column("target_type", sa.String(20), nullable=False), sa.Column("target_id", sa.String(36), nullable=True),
        sa.Column("body", sa.String(2000), nullable=False), sa.Column("status", sa.String(20), nullable=False),
        _user("raised_by_user_id"), sa.Column("response", sa.String(2000), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=True), _user("responded_by_user_id"),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True)))
    _indexes("analytic_challenges")
    op.create_index("ix_analytic_challenges_status", "analytic_challenges", ["status"])
    with op.batch_alter_table("evidence_items") as batch:
        batch.add_column(sa.Column("source_reliability", sa.String(1), nullable=True))
        batch.add_column(sa.Column("info_credibility", sa.String(1), nullable=True))
        batch.add_column(sa.Column("graded_by_user_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("graded_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_evidence_items_graded_by_user_id_users", "users", ["graded_by_user_id"], ["id"], ondelete="SET NULL")
    with op.batch_alter_table("organizations") as batch:
        batch.add_column(sa.Column("close_requires_challenges_answered", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("organizations") as batch:
        batch.drop_column("close_requires_challenges_answered")
    with op.batch_alter_table("evidence_items") as batch:
        batch.drop_constraint("fk_evidence_items_graded_by_user_id_users", type_="foreignkey")
        for c in ("graded_at", "graded_by_user_id", "info_credibility", "source_reliability"):
            batch.drop_column(c)
    for t in ("analytic_challenges", "key_assumptions", "ach_ratings", "ach_items", "ach_hypotheses"):
        op.drop_table(t)
