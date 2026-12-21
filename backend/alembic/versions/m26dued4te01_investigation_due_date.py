"""Investigation due date: an optional target date for finishing a case

Revision ID: m26dued4te01
Revises: l25n0t1fpref
Create Date: 2026-12-14 20:00:00

Non-destructive: one nullable date column and its index. Downgrade drops both (due dates are lost).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "m26dued4te01"
down_revision: Union[str, None] = "l25n0t1fpref"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("investigations") as batch:
        batch.add_column(sa.Column("due_date", sa.Date(), nullable=True))
        batch.create_index("ix_investigations_due_date", ["due_date"])


def downgrade() -> None:
    with op.batch_alter_table("investigations") as batch:
        batch.drop_index("ix_investigations_due_date")
        batch.drop_column("due_date")
