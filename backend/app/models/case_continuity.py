"""Continuity of an investigation over time and between people.

- Decision log: an append-only record of what was decided, why, and what else was considered. A decision
  is never edited: it is superseded by a newer one or reversed with a reason, so the history stays readable.
- Handover brief: when a case passes to someone else, a written brief (summary, next steps, open questions,
  risks) plus a snapshot of the case's state at that moment. The recipient acknowledges it.

Both are org-scoped and audited on the case; an archived case is read-only.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime

DECISION_STATUSES = ("active", "superseded", "reversed")
HANDOVER_STATUSES = ("pending", "acknowledged", "cancelled")


class InvestigationDecision(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "investigation_decisions"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    decision: Mapped[str] = mapped_column(String(2000), nullable=False)
    rationale: Mapped[str] = mapped_column(String(4000), nullable=False, default="")
    alternatives: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    decided_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    supersedes_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("investigation_decisions.id", ondelete="SET NULL"), nullable=True)
    superseded_by_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("investigation_decisions.id", ondelete="SET NULL"), nullable=True)
    reversed_reason: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    reversed_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reversed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)


class InvestigationHandover(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "investigation_handovers"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    from_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    to_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    summary: Mapped[str] = mapped_column(String(4000), nullable=False)
    next_steps: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    open_questions: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    risks: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    reassigned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    ack_note: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
