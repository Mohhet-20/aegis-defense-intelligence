"""Watchlists (saved event filters a person follows) and the in-app notifications they raise.

A watchlist belongs to one user and is private to them. After each ingestion job,
app/services/watchlist_service.py matches the job's newly accepted events against the
organization's active watchlists and writes Notification rows for the owners. Nothing is
sent outside the application: no e-mail, no webhook.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime

# Watchlist matches, account-security notices (app/services/account_notice_service.py) and
# collaboration notices (app/services/collaboration_notice_service.py).
NOTIFICATION_KINDS = (
    "watchlist_match", "watchlist_digest",
    "security_new_sign_in", "security_recovery_code", "security_password", "security_mfa",
    "security_signed_out", "security_token_reuse", "security_passkey",
    "investigation_mention", "investigation_question", "investigation_assigned", "investigation_member",
    "investigation_review", "investigation_status", "investigation_activity", "investigation_task", "investigation_challenge", "investigation_handover",
    "investigation_product",
)


class Watchlist(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "watchlists"

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Every whitespace-separated word must appear in the event's title or description
    # (case-insensitive). Empty: no keyword condition.
    keywords: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    # Comma-separated sets; empty means "any".
    priorities: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    event_types: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    source_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    match_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_matched_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)


class Notification(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "read_at"),)

    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    # In-app route the notification opens (never an external URL).
    link: Mapped[str] = mapped_column(String(300), nullable=False)
    watchlist_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("watchlists.id", ondelete="SET NULL"), nullable=True)
    event_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("events.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
