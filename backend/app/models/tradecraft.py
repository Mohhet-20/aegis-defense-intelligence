"""Analytic tradecraft records: key judgments with their outcome (for calibration), the case chronology,
and the collection plan behind each intelligence requirement.

- Key judgment: a statement about the world with a probability (1–99%) and a confidence level, optionally a
  date by which it should be known. Its probability can be revised while open (each revision is kept); once
  the outcome is known it is resolved as having happened or not, which feeds the author's Brier score.
- Chronology entry: something that happened, with a time or a window ("between A and B"), how sure we are
  (confirmed, reported, inferred), who was involved and where, and optionally the evidence it rests on.
  Conflicts (one actor in two places at once) and gaps are computed on read, never stored.
- Collection task: what will be collected to answer a requirement, through which kind of source, by whom
  and by when, and what came back.

See app/services/judgment_service.py, chronology_service.py and collection_service.py.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime

JUDGMENT_CONFIDENCE = ("low", "moderate", "high")
JUDGMENT_STATUSES = ("open", "resolved", "withdrawn")
CHRONOLOGY_CERTAINTY = ("confirmed", "reported", "inferred")
COLLECTION_SOURCES = ("human", "signals", "imagery", "open_source", "sensor", "records", "partner", "other")
COLLECTION_STATUSES = ("planned", "tasked", "collecting", "reported", "cancelled")


class KeyJudgment(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "key_judgments"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    statement: Mapped[str] = mapped_column(String(1000), nullable=False)
    probability: Mapped[int] = mapped_column(Integer, nullable=False)  # percent, 1-99
    confidence: Mapped[str] = mapped_column(String(10), nullable=False, default="moderate")
    resolve_by: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open")
    outcome: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    outcome_note: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    resolved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    resolved_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    author_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    revisions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)  # [{"probability", "confidence", "at", "by", "reason"}]


class ChronologyEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "chronology_entries"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    detail: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    ends_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)  # set: "sometime between"
    certainty: Mapped[str] = mapped_column(String(10), nullable=False, default="reported")
    actors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    location: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    evidence_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class CollectionTask(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "collection_tasks"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    requirement_id: Mapped[str] = mapped_column(String(36), ForeignKey("intelligence_requirements.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="planned")
    assigned_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    result: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    investigation_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
