"""Structured analytic techniques inside an investigation (the case's *Analysis* tab).

- Analysis of Competing Hypotheses (ACH): hypotheses, the items of evidence or argument weighed against
  them, and a rating for each pair. Scores are computed, never stored (app/services/analysis_service.py).
- Key assumptions check: the assumptions a conclusion rests on, how well each is supported, and what
  would make it wrong.
- Devil's-advocate challenges: a formal objection that the case owner must answer.

All org-scoped and audited; an archived case is read-only.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime

HYPOTHESIS_STATUSES = ("open", "favoured", "rejected")
ITEM_WEIGHTS = ("low", "medium", "high")
# Heuer's scale: very consistent, consistent, neutral, inconsistent, very inconsistent, not applicable.
ACH_RATINGS = ("CC", "C", "N", "I", "II", "NA")
ASSUMPTION_STATUSES = ("untested", "supported", "caveated", "unsupported")
CHALLENGE_TARGETS = ("case", "hypothesis", "assumption")
CHALLENGE_STATUSES = ("open", "answered", "withdrawn")
CHALLENGE_OUTCOMES = ("accepted", "rebutted")


class AchHypothesis(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "ach_hypotheses"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class AchItem(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    """A piece of evidence or argument in the matrix; optionally the case's own evidence record."""
    __tablename__ = "ach_items"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(300), nullable=False)
    evidence_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True)
    weight: Mapped[str] = mapped_column(String(10), nullable=False, default="medium")
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class AchRating(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "ach_ratings"
    __table_args__ = (UniqueConstraint("item_id", "hypothesis_id", name="uq_ach_rating"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id: Mapped[str] = mapped_column(String(36), ForeignKey("ach_items.id", ondelete="CASCADE"), nullable=False, index=True)
    hypothesis_id: Mapped[str] = mapped_column(String(36), ForeignKey("ach_hypotheses.id", ondelete="CASCADE"), nullable=False, index=True)
    rating: Mapped[str] = mapped_column(String(2), nullable=False)
    rated_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class KeyAssumption(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "key_assumptions"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    statement: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="untested")
    basis: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    wrong_if: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    hypothesis_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("ach_hypotheses.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)


class AnalyticChallenge(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "analytic_challenges"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(20), nullable=False, default="case")
    target_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    body: Mapped[str] = mapped_column(String(2000), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", index=True)
    raised_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    response: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    outcome: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    responded_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    responded_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
