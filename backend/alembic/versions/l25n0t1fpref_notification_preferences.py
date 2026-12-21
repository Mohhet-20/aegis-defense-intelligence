"""Notification preferences: kinds a person chose not to receive

Revision ID: l25n0t1fpref
Revises: k24f0ll0w01
Create Date: 2026-12-14 19:00:00

Non-destructive: one string column with an empty default (nothing muted). Downgrade drops it
(everyone receives every notice again).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "l25n0t1fpref"
down_revision: Union[str, None] = "k24f0ll0w01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("muted_notification_kinds", sa.String(300), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("muted_notification_kinds")
