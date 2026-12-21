"""Two-factor authentication: a TOTP authenticator per user, plus single-use recovery codes.

The TOTP shared secret is stored encrypted (AES-256-GCM, bound to the user id), because
the server must read it back to check codes. Recovery codes are stored only as keyed
hashes. See app/services/mfa_service.py and docs/security/AUTHENTICATION_AND_AUTHORIZATION.md.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime


class UserMfa(Base):
    __tablename__ = "user_mfa"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    # "v1:" + base64url(nonce || ciphertext || tag); never logged or returned after setup.
    secret_ciphertext: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    # NULL while enrolment is pending (the person has not yet proved they hold the secret).
    enabled_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    # Highest 30-second step already accepted: a code is good once (RFC 6238 section 5.2).
    last_used_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class MfaRecoveryCode(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "mfa_recovery_codes"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
