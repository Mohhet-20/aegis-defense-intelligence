"""Passkeys and security keys (WebAuthn) as a second sign-in factor.

Scope, and why:
  * A passkey is added to an account that already has an authenticator app, and is then the
    faster, phishing-resistant way to complete sign-in. The authenticator app and the recovery
    codes stay the fallback (a lost phone-bound passkey never locks anyone out), and every rule
    that depends on "two-factor is on" -- the per-role policy, administrator reset, the lockout
    counter -- keeps meaning exactly what it meant. Turning two-factor off removes the passkeys.
  * Not passwordless: the password is always checked first.

Verification is done by py_webauthn (Duo Labs, BSD-3): origin and RP ID, challenge, user
presence, signature, and the signature counter (a counter that goes backwards means a cloned
authenticator and is refused). Each challenge is a database row used at most once, expiring
after CHALLENGE_SECONDS, so a captured response cannot be replayed.

Relying party (the domain passkeys are bound to): `relying_party(origin)`; see
WEBAUTHN_RP_ID in app/core/config.py.
"""
from __future__ import annotations

import ipaddress
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlsplit

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    AuthenticatorTransport,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.config import get_settings
from app.models.user import User
from app.models.webauthn import WebAuthnChallenge, WebAuthnCredential

MAX_PASSKEYS_PER_USER = 10
CHALLENGE_SECONDS = 300
TIMEOUT_MS = 120_000
_TRANSPORTS = {t.value for t in AuthenticatorTransport}


class PasskeyError(ValueError):
    """Shown to the person: says what to do, never why a signature failed."""


class NotConfigured(RuntimeError):
    pass


@dataclass(frozen=True)
class RelyingParty:
    id: str
    name: str
    origins: tuple[str, ...]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def relying_party(origin: Optional[str]) -> RelyingParty:
    """The relying party for this deployment. `origin` is the page's Origin header; it is used
    only outside production when WEBAUTHN_RP_ID is empty, so local development needs no setup.
    The browser itself refuses a passkey on any page whose domain does not match the RP ID."""
    s = get_settings()
    if s.WEBAUTHN_RP_ID:
        origins = tuple(o.strip().rstrip("/") for o in s.WEBAUTHN_ORIGINS.split(",") if o.strip()) or (
            f"https://{s.WEBAUTHN_RP_ID}",)
        return RelyingParty(s.WEBAUTHN_RP_ID, s.MFA_ISSUER, origins)
    if s.ENVIRONMENT.lower() == "production":
        raise NotConfigured("Passkeys are not configured on this server (WEBAUTHN_RP_ID)")
    parts = urlsplit(origin or "")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise NotConfigured("Passkeys need the page's origin; open AEGIS in a browser")
    if _is_ip(parts.hostname):
        raise NotConfigured("Browsers allow passkeys only on a domain name: open AEGIS at http://localhost, not an IP address")
    return RelyingParty(parts.hostname, s.MFA_ISSUER, (f"{parts.scheme}://{parts.netloc}",))


# --- challenges ---------------------------------------------------------------


def _new_challenge(db: Session, user_id: str, purpose: str) -> tuple[str, bytes]:
    now = _now()
    db.execute(delete(WebAuthnChallenge).where(WebAuthnChallenge.user_id == user_id, WebAuthnChallenge.expires_at < now))
    raw = secrets.token_bytes(32)
    row = WebAuthnChallenge(user_id=user_id, purpose=purpose, challenge=bytes_to_base64url(raw),
                            expires_at=now + timedelta(seconds=CHALLENGE_SECONDS))
    db.add(row)
    db.flush()
    return row.id, raw


def _take_challenge(db: Session, user_id: str, challenge_id: str, purpose: str) -> Optional[bytes]:
    """The challenge's bytes if it is this user's, for this purpose, unexpired and unused; it is
    marked used in the same statement, so two concurrent attempts cannot both get it."""
    now = _now()
    row = db.get(WebAuthnChallenge, challenge_id)
    if row is None or row.user_id != user_id or row.purpose != purpose:
        return None
    taken = db.execute(
        update(WebAuthnChallenge)
        .where(WebAuthnChallenge.id == challenge_id, WebAuthnChallenge.used_at.is_(None), WebAuthnChallenge.expires_at > now)
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    return base64url_to_bytes(row.challenge) if taken == 1 else None


# --- credentials --------------------------------------------------------------


def list_for(db: Session, user_id: str) -> list[WebAuthnCredential]:
    return list(db.scalars(select(WebAuthnCredential).where(WebAuthnCredential.user_id == user_id)
                           .order_by(WebAuthnCredential.created_at)))


def count_for(db: Session, user_id: str) -> int:
    return len(list_for(db, user_id))


def _descriptors(creds: list[WebAuthnCredential]) -> list[PublicKeyCredentialDescriptor]:
    out = []
    for c in creds:
        transports = [AuthenticatorTransport(t) for t in c.transports.split(",") if t in _TRANSPORTS]
        out.append(PublicKeyCredentialDescriptor(id=base64url_to_bytes(c.credential_id), transports=transports or None))
    return out


def _json(options: Any) -> dict:
    return json.loads(options_to_json(options))


def registration_options(db: Session, user: User, rp: RelyingParty) -> tuple[str, dict]:
    existing = list_for(db, user.id)
    if len(existing) >= MAX_PASSKEYS_PER_USER:
        raise PasskeyError(f"You can register at most {MAX_PASSKEYS_PER_USER} passkeys; remove one first")
    challenge_id, raw = _new_challenge(db, user.id, "register")
    options = generate_registration_options(
        rp_id=rp.id, rp_name=rp.name, user_id=user.id.encode(), user_name=user.username,
        user_display_name=user.display_name or user.username, challenge=raw, timeout=TIMEOUT_MS,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.PREFERRED),
        exclude_credentials=_descriptors(existing),
    )
    return challenge_id, _json(options)


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())[:60]
    if not name:
        raise PasskeyError("Give the passkey a name, for example the device it is on")
    return name


def register(db: Session, user: User, rp: RelyingParty, challenge_id: str, credential: dict, name: str) -> WebAuthnCredential:
    label = _clean_name(name)
    challenge = _take_challenge(db, user.id, challenge_id, "register")
    if challenge is None:
        raise PasskeyError("This request has expired; start again")
    try:
        verified = verify_registration_response(credential=credential, expected_challenge=challenge,
                                                expected_rp_id=rp.id, expected_origin=list(rp.origins))
    except (WebAuthnException, ValueError, KeyError, TypeError) as exc:
        raise PasskeyError("The passkey could not be verified; try again") from exc
    cred_id = bytes_to_base64url(verified.credential_id)
    if db.scalar(select(WebAuthnCredential.id).where(WebAuthnCredential.credential_id == cred_id)):
        raise PasskeyError("This passkey is already registered")
    transports = credential.get("response", {}).get("transports") if isinstance(credential, dict) else None
    row = WebAuthnCredential(
        user_id=user.id, organization_id=user.organization_id, credential_id=cred_id,
        public_key=bytes_to_base64url(verified.credential_public_key), sign_count=verified.sign_count,
        transports=",".join(t for t in (transports or []) if t in _TRANSPORTS)[:100], name=label,
        backed_up=bool(verified.credential_backed_up), created_at=_now(),
    )
    db.add(row)
    db.flush()
    return row


def authentication_options(db: Session, user: User, rp: RelyingParty) -> tuple[str, dict]:
    creds = list_for(db, user.id)
    if not creds:
        raise PasskeyError("No passkey is registered for this account")
    challenge_id, raw = _new_challenge(db, user.id, "authenticate")
    options = generate_authentication_options(rp_id=rp.id, challenge=raw, timeout=TIMEOUT_MS,
                                              allow_credentials=_descriptors(creds),
                                              user_verification=UserVerificationRequirement.PREFERRED)
    return challenge_id, _json(options)


def authenticate(db: Session, user: User, rp: RelyingParty, challenge_id: str, credential: dict) -> Optional[WebAuthnCredential]:
    """The credential that signed, with its counter and last use updated; None if anything fails
    (wrong key, other user's key, replayed or expired challenge, cloned authenticator)."""
    challenge = _take_challenge(db, user.id, challenge_id, "authenticate")
    if challenge is None or not isinstance(credential, dict):
        return None
    raw_id = credential.get("rawId") or credential.get("id")
    row = db.scalar(select(WebAuthnCredential).where(WebAuthnCredential.user_id == user.id,
                                                     WebAuthnCredential.credential_id == raw_id)) if isinstance(raw_id, str) else None
    if row is None:
        return None
    try:
        verified = verify_authentication_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=rp.id, expected_origin=list(rp.origins),
            credential_public_key=base64url_to_bytes(row.public_key), credential_current_sign_count=row.sign_count)
    except (WebAuthnException, ValueError, KeyError, TypeError):
        return None
    row.sign_count = verified.new_sign_count
    row.backed_up = bool(verified.credential_backed_up)
    row.last_used_at = _now()
    db.flush()
    return row


def rename(db: Session, user_id: str, credential_id: str, name: str) -> Optional[WebAuthnCredential]:
    row = db.get(WebAuthnCredential, credential_id)
    if row is None or row.user_id != user_id:
        return None
    row.name = _clean_name(name)
    db.flush()
    return row


def remove(db: Session, user_id: str, credential_id: str) -> Optional[WebAuthnCredential]:
    row = db.get(WebAuthnCredential, credential_id)
    if row is None or row.user_id != user_id:
        return None
    db.delete(row)
    db.flush()
    return row


def remove_all(db: Session, user_id: str) -> int:
    n = db.execute(delete(WebAuthnCredential).where(WebAuthnCredential.user_id == user_id)).rowcount or 0
    db.execute(delete(WebAuthnChallenge).where(WebAuthnChallenge.user_id == user_id))
    db.flush()
    return n
