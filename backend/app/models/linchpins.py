"""Linchpins and product feedback.

- Judgment dependency: a key judgment rests on a key assumption or an evidence item. When the assumption is
  found unsupported or caveated, or the evidence is downgraded, superseded or its source suspended, the
  judgment (and any product carrying it) is flagged at risk.
- Product feedback: a reader of a published product rates its timeliness, relevance, usefulness and clarity
  (1-5) with an optional comment; one answer per reader, which they can change.

See app/services/linchpin_service.py and product_feedback_service.py.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin

FEEDBACK_CRITERIA = ("timeliness", "relevance", "usefulness", "clarity")


class JudgmentDependency(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "judgment_dependencies"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    judgment_id: Mapped[str] = mapped_column(String(36), ForeignKey("key_judgments.id", ondelete="CASCADE"), nullable=False, index=True)
    assumption_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("key_assumptions.id", ondelete="CASCADE"), nullable=True)
    evidence_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=True)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class ProductFeedback(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "product_feedback"
    __table_args__ = (UniqueConstraint("product_id", "user_id", name="uq_product_feedback"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("intel_products.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    timeliness: Mapped[int] = mapped_column(Integer, nullable=False)
    relevance: Mapped[int] = mapped_column(Integer, nullable=False)
    usefulness: Mapped[int] = mapped_column(Integer, nullable=False)
    clarity: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
