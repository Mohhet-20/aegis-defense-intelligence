"""Foresight techniques on a case: the pre-mortem and the alternative futures (scenario) matrix.

- Pre-mortem: the team imagines the case's assessment has turned out wrong and lists why. Each cause is rated
  for likelihood and impact (1-3), given a mitigation and a signpost: what would show it is happening. A
  signpost can be put on an indicators & warnings board, so the cause is watched rather than just noted.
- Scenario matrix: two key uncertainties (axes, each with a low and a high end) make four futures, each named
  with a narrative and its signposts. Analysts plot where things stand now (x, y in -100..100) as evidence
  arrives; every position is kept, so the drift between futures is visible.

See app/services/foresight_service.py.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin

CAUSE_CATEGORIES = ("evidence", "source", "assumption", "deception", "bias", "events", "other")
CAUSE_STATUSES = ("open", "mitigated", "dismissed")
QUADRANTS = ("high_high", "low_high", "low_low", "high_low")  # x_y


class PremortemCause(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "premortem_causes"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    text: Mapped[str] = mapped_column(String(1000), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False, default="other")
    likelihood: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    impact: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    mitigation: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    signpost: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    indicator_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("warning_indicators.id", ondelete="SET NULL"), nullable=True)
    author_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class ScenarioMatrix(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "scenario_matrices"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    focal_question: Mapped[str] = mapped_column(String(500), nullable=False)
    x_name: Mapped[str] = mapped_column(String(120), nullable=False)
    x_low: Mapped[str] = mapped_column(String(120), nullable=False)
    x_high: Mapped[str] = mapped_column(String(120), nullable=False)
    y_name: Mapped[str] = mapped_column(String(120), nullable=False)
    y_low: Mapped[str] = mapped_column(String(120), nullable=False)
    y_high: Mapped[str] = mapped_column(String(120), nullable=False)
    quadrants: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)  # {quadrant: {"title", "narrative", "signposts": [..]}}
    trajectory: Mapped[list] = mapped_column(JSON, nullable=False, default=list)  # [{"x", "y", "note", "at", "by"}]
    author_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
