"""Bayesian evidence ledgers on key judgments, and reporting chains between evidence items.

- Bayes entry: one piece of evidence weighed against a key judgment: how likely it would be if the judgment
  were true (p_if_true) and if it were false (p_if_false), in percent. Their ratio is the likelihood ratio;
  starting from the judgment's first estimate, the entries give the probability the evidence implies.
- Reporting link: one evidence item repeats, cites or shares an origin with another. Following the links
  to their roots shows how many independent origins really stand behind a case's reporting, and exposes
  circular reporting.

See app/services/bayes_service.py and reporting_chain_service.py.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin

REPORTING_RELATIONS = ("repeats", "cites", "same_origin")


class BayesEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "bayes_entries"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    judgment_id: Mapped[str] = mapped_column(String(36), ForeignKey("key_judgments.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="SET NULL"), nullable=True)
    label: Mapped[str] = mapped_column(String(300), nullable=False)
    p_if_true: Mapped[int] = mapped_column(Integer, nullable=False)
    p_if_false: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    author_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class ReportingLink(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "reporting_links"
    __table_args__ = (UniqueConstraint("evidence_id", "source_evidence_id", name="uq_reporting_link"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False, index=True)
    source_evidence_id: Mapped[str] = mapped_column(String(36), ForeignKey("evidence_items.id", ondelete="CASCADE"), nullable=False, index=True)
    relation: Mapped[str] = mapped_column(String(20), nullable=False, default="repeats")
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
