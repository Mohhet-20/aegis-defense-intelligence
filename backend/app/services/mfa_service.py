"""Time-based one-time passwords (RFC 6238) and recovery codes.

* Secrets: 160 random bits (the RFC 4226 recommendation), shown once as base32 and as
  an otpauth:// URI for authenticator apps. Stored with AES-256-GCM under a key derived
  (HKDF-SHA256) from MFA_ENCRYPTION_KEY, or from SECRET_KEY when that is unset. The
  user id is the associated data, so a ciphertext copied to another account fails.
* Codes: HMAC-SHA1, 6 digits, 30-second steps, one step of clock drift either way.
  A step is accepted at most once per user (an atomic UPDATE ... WHERE last_used_step
  < step), so an observed code cannot be replayed, even by two concurrent requests.
* Recovery codes: ten single-use codes of 50 random bits, stored as HMAC-SHA256 under a
  second derived key; consumed with an atomic UPDATE ... WHERE used_at IS NULL.

Every function here only flushes; callers commit together with their audit record.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from typing import Optional
from urllib.parse import quote, urlencode

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.mfa import MfaRecoveryCode, UserMfa
from app.models.user import User

STEP_SECONDS = 30
DIGITS = 6
DRIFT_STEPS = 1
SECRET_BYTES = 20
RECOVERY_CODE_COUNT = 10
_RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i
_CIPHER_PREFIX = "v1:"


class MfaError(Exception):
    """A request the caller can fix (wrong state or wrong code)."""


class MfaUnavailable(Exception):
    """The stored secret cannot be decrypted (the encryption key changed)."""


# --- keys and secret storage -------------------------------------------------------

@lru_cache(maxsize=8)
def _derive(master: str, purpose: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"aegis/mfa/" + purpose).derive(master.encode())


def _master_key() -> str:
    settings = get_settings()
    return settings.MFA_ENCRYPTION_KEY or settings.SECRET_KEY


def encrypt_secret(secret: bytes, user_id: str) -> str:
    nonce = secrets.token_bytes(12)
    sealed = AESGCM(_derive(_master_key(), b"totp-secret/v1")).encrypt(nonce, secret, user_id.encode())
    return _CIPHER_PREFIX + base64.urlsafe_b64encode(nonce + sealed).decode()


def decrypt_secret(ciphertext: str, user_id: str) -> bytes:
    if not ciphertext.startswith(_CIPHER_PREFIX):
        raise MfaUnavailable("unknown secret format")
    raw = base64.urlsafe_b64decode(ciphertext[len(_CIPHER_PREFIX):])
    try:
        return AESGCM(_derive(_master_key(), b"totp-secret/v1")).decrypt(raw[:12], raw[12:], user_id.encode())
    except InvalidTag as exc:
        raise MfaUnavailable("the two-factor secret cannot be decrypted with the current key") from exc


def _recovery_hash(user_id: str, code: str) -> str:
    key = _derive(_master_key(), b"recovery-code/v1")
    return hmac.new(key, f"{user_id}:{normalize_recovery_code(code)}".encode(), hashlib.sha256).hexdigest()


# --- TOTP ----------------------------------------------------------------------------

def current_step(now: Optional[float] = None) -> int:
    return int((time.time() if now is None else now) // STEP_SECONDS)


def totp(secret: bytes, step: int) -> str:
    """RFC 4226 HOTP over the RFC 6238 time step."""
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def _matching_step(secret: bytes, code: str, now: Optional[float] = None) -> Optional[int]:
    code = "".join(code.split())
    if len(code) != DIGITS or not code.isdigit():
        return None
    step = current_step(now)
    match = None
    for candidate in range(step - DRIFT_STEPS, step + DRIFT_STEPS + 1):
        if hmac.compare_digest(totp(secret, candidate), code):
            match = candidate  # keep looping: constant work whichever step matches
    return match


def provisioning_uri(secret_b32: str, account: str, issuer: str) -> str:
    label = quote(f"{issuer}:{account}", safe="")
    query = urlencode({"secret": secret_b32, "issuer": issuer, "algorithm": "SHA1", "digits": DIGITS, "period": STEP_SECONDS})
    return f"otpauth://totp/{label}?{query}"


def normalize_recovery_code(code: str) -> str:
    return "".join(ch for ch in code.lower() if ch.isalnum())


def looks_like_totp(code: str) -> bool:
    stripped = "".join(code.split())
    return len(stripped) == DIGITS and stripped.isdigit()


# --- state ---------------------------------------------------------------------------

def _row(db: Session, user_id: str) -> Optional[UserMfa]:
    return db.get(UserMfa, user_id)


def is_enabled(db: Session, user_id: str) -> bool:
    row = _row(db, user_id)
    return row is not None and row.enabled_at is not None


@dataclass
class MfaStatus:
    enabled: bool
    pending: bool
    enabled_at: Optional[datetime]
    recovery_codes_remaining: int


def status(db: Session, user_id: str) -> MfaStatus:
    row = _row(db, user_id)
    remaining = db.scalar(
        select(func.count()).select_from(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id, MfaRecoveryCode.used_at.is_(None))
    ) or 0
    return MfaStatus(
        enabled=bool(row and row.enabled_at), pending=bool(row and not row.enabled_at),
        enabled_at=row.enabled_at if row else None, recovery_codes_remaining=int(remaining),
    )


@dataclass
class Enrolment:
    secret: str  # base32, for manual entry
    uri: str  # otpauth:// for QR codes


def begin_enrolment(db: Session, user: User) -> Enrolment:
    """Creates (or replaces) a pending secret. Refuses when MFA is already on."""
    row = _row(db, user.id)
    if row is not None and row.enabled_at is not None:
        raise MfaError("Two-factor authentication is already on. Turn it off first to enrol a new authenticator.")
    secret = secrets.token_bytes(SECRET_BYTES)
    now = datetime.now(timezone.utc)
    if row is None:
        row = UserMfa(user_id=user.id, created_at=now, last_used_step=0, secret_ciphertext="")
        db.add(row)
    row.secret_ciphertext = encrypt_secret(secret, user.id)
    row.created_at = now
    row.last_used_step = 0
    db.flush()
    b32 = base64.b32encode(secret).decode().rstrip("=")
    return Enrolment(secret=b32, uri=provisioning_uri(b32, user.username, get_settings().MFA_ISSUER))


def _accept_step(db: Session, user_id: str, step: int) -> bool:
    """Atomically records `step` as used; False when it (or a later one) already was."""
    result = db.execute(
        update(UserMfa).where(UserMfa.user_id == user_id, UserMfa.last_used_step < step).values(last_used_step=step)
    )
    return result.rowcount == 1


def confirm_enrolment(db: Session, user: User, code: str, now: Optional[float] = None) -> list[str]:
    """Turns MFA on once the person proves they hold the pending secret; returns recovery codes."""
    row = _row(db, user.id)
    if row is None or row.enabled_at is not None:
        raise MfaError("There is no pending two-factor enrolment. Start the setup again.")
    step = _matching_step(decrypt_secret(row.secret_ciphertext, user.id), code, now)
    if step is None or not _accept_step(db, user.id, step):
        raise MfaError("That code is not valid. Check the time on your device and try the current code.")
    row.enabled_at = datetime.now(timezone.utc)
    db.flush()
    return replace_recovery_codes(db, user.id)


def verify_code(db: Session, user: User, code: str, now: Optional[float] = None) -> Optional[str]:
    """Checks a sign-in code: a TOTP code, or else a recovery code (which is then used up).
    Returns "totp" or "recovery_code" on success, None on failure."""
    row = _row(db, user.id)
    if row is None or row.enabled_at is None:
        return None
    if looks_like_totp(code):
        step = _matching_step(decrypt_secret(row.secret_ciphertext, user.id), code, now)
        return "totp" if step is not None and _accept_step(db, user.id, step) else None
    normalized = normalize_recovery_code(code)
    if len(normalized) != 10:
        return None
    used = db.execute(
        update(MfaRecoveryCode)
        .where(MfaRecoveryCode.user_id == user.id, MfaRecoveryCode.code_hash == _recovery_hash(user.id, normalized),
               MfaRecoveryCode.used_at.is_(None))
        .values(used_at=datetime.now(timezone.utc))
    )
    return "recovery_code" if used.rowcount == 1 else None


def replace_recovery_codes(db: Session, user_id: str) -> list[str]:
    """Invalidates every earlier recovery code and returns ten new ones (shown once)."""
    db.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id))
    now = datetime.now(timezone.utc)
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
        db.add(MfaRecoveryCode(user_id=user_id, code_hash=_recovery_hash(user_id, raw), created_at=now))
    db.flush()
    return codes


def disable(db: Session, user_id: str) -> bool:
    """Removes the authenticator, all recovery codes and every passkey (a passkey is only ever an
    addition to the authenticator: see webauthn_service). True if MFA had been on."""
    from app.services import webauthn_service  # local import keeps module loading order simple

    was_on = is_enabled(db, user_id)
    webauthn_service.remove_all(db, user_id)
    db.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id))
    db.execute(delete(UserMfa).where(UserMfa.user_id == user_id))
    db.flush()
    return was_on
