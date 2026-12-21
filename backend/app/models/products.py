"""Deception checks and finished intelligence products.

- Deception check: an analyst works through the MOM / POP / MOSES / EVE questions (motive, opportunity and
  means; past opposition practices; manipulability of sources; evaluation of evidence) for a case. Each check
  is kept, so the risk can be followed over time.
- Intelligence product: the finished assessment written from a case: title, bottom line, body, the key
  judgments it carries, a handling marking and a status (draft, in coordination, published, withdrawn).
  Coordination asks named colleagues to concur or not; a non-concurrence must say why and is published with the
  product as an alternative view. Changing the text after coordination has started starts a new version and
  asks again.

See app/services/deception_service.py and product_service.py.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, OrgScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime

PRODUCT_STATUSES = ("draft", "coordination", "published", "withdrawn")
PRODUCT_MARKINGS = ("unclassified", "internal", "restricted")
POSITIONS = ("concur", "concur_with_comment", "non_concur")


class DeceptionCheck(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "deception_checks"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    answers: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)  # {question: {"answer", "note"}}
    summary: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    risk: Mapped[int] = mapped_column(Integer, nullable=False)
    assessed_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class IntelProduct(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "intel_products"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(String(36), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    bluf: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    body: Mapped[str] = mapped_column(String(20000), nullable=False, default="")
    marking: Mapped[str] = mapped_column(String(20), nullable=False, default="internal")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    judgment_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    coordinator_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    author_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    published_by_user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class ProductCoordination(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrgScopedMixin):
    __tablename__ = "product_coordinations"
    __table_args__ = (UniqueConstraint("product_id", "user_id", "version", name="uq_product_coordination"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("intel_products.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[str] = mapped_column(String(24), nullable=False)
    comment: Mapped[str] = mapped_column(String(4000), nullable=False, default="")
