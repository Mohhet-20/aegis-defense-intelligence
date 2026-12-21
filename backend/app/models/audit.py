from __future__ import annotations

from typing import Optional

from sqlalchemy import JSON, Index, Integer, String, event
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

AUDIT_OUTCOMES = ("success", "failure", "denied")


class AuditRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Append-only. No API route updates or deletes a row of this
    table -- see docs/security/SECURITY_BASELINE.md "Audit history" for
    the explicit append-oriented-vs-tamper-evident distinction Section
    16 requires."""

    __tablename__ = "audit_records"

    organization_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    actor_user_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    target_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False, default="success")
    request_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    context_metadata: Mapped[dict] = mapped_column(JSON, default=dict)

    # Tamper evidence (app/services/audit_chain.py): every row written since migration
    # e18aud1tcha1n is a link in its organization's hash chain. Rows written before it
    # have NULLs here and are reported as "unchained" by the verifier.
    chain_key: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    chain_seq: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    prev_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    record_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    __table_args__ = (Index("uq_audit_records_chain_position", "chain_key", "chain_seq", unique=True),)


class AuditChainHead(Base):
    """The latest link of one hash chain (one per organization, plus `__system__` for rows
    without an organization). Advanced with UPDATE ... RETURNING inside the writer's
    transaction, which serialises concurrent writers of the same chain, so links never fork."""

    __tablename__ = "audit_chain_heads"

    chain_key: Mapped[str] = mapped_column(String(36), primary_key=True)
    last_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class AuditImmutableError(RuntimeError):
    """Raised when application code tries to UPDATE or DELETE an audit row
    through the ORM. This is an application-level guard only: raw SQL, bulk
    Core statements and anyone with direct database privileges can still
    modify the table (migration c-series adds DB triggers as a second
    layer, which a database administrator can also drop). See
    docs/security/AUDIT_GOVERNANCE.md."""


@event.listens_for(AuditRecord, "before_update")
def _block_audit_update(mapper, connection, target):  # noqa: ARG001
    raise AuditImmutableError("audit records are append-only and cannot be updated")


@event.listens_for(AuditRecord, "before_delete")
def _block_audit_delete(mapper, connection, target):  # noqa: ARG001
    raise AuditImmutableError("audit records are append-only and cannot be deleted")
