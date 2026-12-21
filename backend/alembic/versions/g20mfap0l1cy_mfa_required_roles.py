"""Organization policy: roles that must use two-factor sign-in

Revision ID: g20mfap0l1cy
Revises: f19mfat0tp01
Create Date: 2026-12-14 01:00:00

Non-destructive: one new column, empty by default, so two-factor stays opt-in until an
administrator chooses roles in Access administration. Downgrade drops the column (the
policy is forgotten; enrolments are untouched).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "g20mfap0l1cy"
down_revision: Union[str, None] = "f19mfat0tp01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("organizations") as batch:
        batch.add_column(sa.Column("mfa_required_roles", sa.String(200), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("organizations") as batch:
        batch.drop_column("mfa_required_roles")
