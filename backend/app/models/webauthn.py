"""Passkeys and security keys (WebAuthn) as a second sign-in factor.

A credential stores only what the server needs to check signatures: the authenticator's
public key and signature counter. The private key never leaves the authenticator. Challenges
are single-use rows so that a captured response cannot be replayed. See
app/services/webauthn_service.py and docs/security/AUTHENTICATION_AND_AUTHORIZATION.md.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime


class WebAuthnCredential(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "webauthn_credentials"
    __table_args__ = (UniqueConstraint("credential_id", name="uq_webauthn_credentials_credential_id"),)

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    # base64url, as the browser reports it; unique across the deployment.
    credential_id: Mapped[str] = mapped_column(String(1400), nullable=False)
    # COSE public key, base64url. Public: storing it in clear text is safe.
    public_key: Mapped[str] = mapped_column(String(1400), nullable=False)
    sign_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transports: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    # True for a passkey that syncs between devices (for example through a platform account).
    backed_up: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)


class WebAuthnChallenge(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "webauthn_challenges"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)  # "register" | "authenticate"
    challenge: Mapped[str] = mapped_column(String(100), nullable=False)  # base64url of 32 random bytes
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
