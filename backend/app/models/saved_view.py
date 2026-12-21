"""Saved views: a person's named filter sets for a list page (for example the investigations list).

Personal and private: only the owner lists, opens or deletes them. A view stores only the page's
address query (``status=open&sort=due_date:asc``), never results, so opening it always shows what
the person may see now. Not audited: like following a case, it changes nothing anyone else sees.
"""
from __future__ import annotations

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SavedView(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "saved_views"
    __table_args__ = (UniqueConstraint("owner_user_id", "page", "name", name="uq_saved_view_name"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    page: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    query: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
