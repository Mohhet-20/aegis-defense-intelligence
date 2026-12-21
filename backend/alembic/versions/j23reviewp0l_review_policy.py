"""Organization review policy: require a second person to publish an assessment

Revision ID: j23reviewp0l
Revises: i22passkeys1
Create Date: 2026-12-14 14:00:00

Non-destructive: one boolean column with a false default, so behaviour is unchanged until an
administrator turns the policy on. Downgrade drops the column (the policy turns off).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "j23reviewp0l"
down_revision: Union[str, None] = "i22passkeys1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("organizations") as batch:
        batch.add_column(sa.Column("assessment_two_person_publish", sa.Boolean(), nullable=False,
                                   server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("organizations") as batch:
        batch.drop_column("assessment_two_person_publish")
