"""Tamper-evident audit log: per-organization SHA-256 hash chain

Revision ID: e18aud1tcha1n
Revises: d17auth5e55
Create Date: 2026-12-13 14:00:00

Non-destructive: four nullable columns on audit_records (no existing row is changed;
adding a column does not fire the append-only triggers), a unique index on the chain
position, and the audit_chain_heads table. Rows written before this revision stay
unchained and are counted as such by the verifier. Downgrade drops exactly these.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e18aud1tcha1n"
down_revision: Union[str, None] = "d17auth5e55"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("audit_records", recreate="never") as batch:
        batch.add_column(sa.Column("chain_key", sa.String(36), nullable=True))
        batch.add_column(sa.Column("chain_seq", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("prev_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("record_hash", sa.String(64), nullable=True))
    # A unique index (not a table constraint) so SQLite needs no table rebuild, which the
    # append-only triggers would otherwise have to survive.
    op.create_index("uq_audit_records_chain_position", "audit_records", ["chain_key", "chain_seq"], unique=True)
    op.create_table(
        "audit_chain_heads",
        sa.Column("chain_key", sa.String(36), primary_key=True),
        sa.Column("last_seq", sa.Integer(), nullable=False),
        sa.Column("last_hash", sa.String(64), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("audit_chain_heads")
    op.drop_index("uq_audit_records_chain_position", table_name="audit_records")
    with op.batch_alter_table("audit_records", recreate="never") as batch:
        batch.drop_column("record_hash")
        batch.drop_column("prev_hash")
        batch.drop_column("chain_seq")
        batch.drop_column("chain_key")
