"""Source registry and tradecraft review.

- Intelligence source: a named (usually code-named) origin of reporting, of a kind (human, technical, open
  source, partner, document), with a status, a handler and the reliability it is credited with (A–F). Evidence
  items are attributed to a source; the source's track record (how its reporting was graded and corroborated
  over time) is computed from that evidence, never stored.
- Tradecraft review: a reviewer rates a case against the nine ICD 203 analytic standards (meets, partially,
  not met, not applicable) with comments. Each review is kept as written; the score is computed when it is
  recorded.

See app/services/source_registry_service.py and tradecraft_review_service.py.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin

SOURCE_KINDS = ("human", "technical", "open_source", "partner", "document")
SOURCE_STATUSES = ("active", "under_review", "suspended", "retired")
RELIABILITY = ("A", "B", "C", "D", "E", "F")


class IntelSource(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "intel_sources"
    __table_args__ = (UniqueConstraint("organization_id", "codename", name="uq_intel_source_codename"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    codename: Mapped[str] = mapped_column(String(60), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    stated_reliability: Mapped[Optional[str]] = mapped_column(String(1), nullable=True)
    handler_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class SourceAttribution(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "source_attributions"
    __table_args__ = (UniqueConstraint("evidence_id", name="uq_source_attribution_evidence"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(36), ForeignKey("intel_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False)
    attributed_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class TradecraftReview(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "tradecraft_reviews"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    ratings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)  # {standard: {"rating", "comment"}}
    summary: Mapped[str] = mapped_column(String(4000), nullable=False, default="")
    score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    self_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
