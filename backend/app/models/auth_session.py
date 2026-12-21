"""Sign-in sessions and their rotating refresh tokens.

One AuthSession row per sign-in (a "token family"). Every refresh token is a row in
RefreshToken, identified by the JWT's `jti` claim and tied to its session. A refresh
token can be exchanged once: the exchange marks it used and issues its successor in
the same session. Presenting a used token again (outside a short grace window for
concurrent tabs) is treated as theft: the whole session is revoked, which also stops
its access tokens (they carry the session id as `sid`). See
app/services/auth_session_service.py and docs/security/AUTHENTICATION_AND_AUTHORIZATION.md.

No token material is stored: only ids, timestamps and a truncated user-agent string
so a person can recognise their own sessions.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime


class AuthSession(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "auth_sessions"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_used_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    # Moves forward on every rotation: a session lasts as long as it keeps being used,
    # up to REFRESH_TOKEN_EXPIRE_MINUTES of inactivity.
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    # logout | user_revoked | refresh_token_reuse
    revoked_reason: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    jti: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("auth_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    issued_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
