"""Refresh-token rotation with reuse detection, and per-device sessions.

Follows the OAuth 2.0 Security Best Current Practice (RFC 9700, section 4.14):
each refresh token is single-use; exchanging it issues a successor in the same
session ("token family"); if an already-exchanged token is presented again, someone
holds a copy, so the whole session is revoked (the legitimate client signs in again,
the thief's copy is dead).

One allowance: a browser restoring several tabs at once sends the same refresh cookie
concurrently. A token reused within REFRESH_REUSE_GRACE_SECONDS of its exchange is
treated as that race and receives a sibling token in the same session instead of
revoking it. Outside the window, reuse revokes.

Functions flush, never commit: the route commits together with its audit record.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import new_uuid
from app.models.auth_session import AuthSession, RefreshToken
from app.models.user import User

USER_AGENT_MAX = 200


class RefreshRejected(Exception):
    """The refresh token cannot be exchanged. `reuse_detected` means the session was just revoked for it."""

    def __init__(self, detail: str, *, reuse_detected: bool = False, session: Optional[AuthSession] = None):
        super().__init__(detail)
        self.detail = detail
        self.reuse_detected = reuse_detected
        self.session = session


@dataclass(frozen=True)
class IssuedRefresh:
    session_id: str
    jti: str
    expires_at: datetime


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _lifetime() -> timedelta:
    return timedelta(minutes=get_settings().REFRESH_TOKEN_EXPIRE_MINUTES)


def _issue_token(db: Session, session: AuthSession, now: datetime) -> IssuedRefresh:
    expires = now + _lifetime()
    token = RefreshToken(jti=new_uuid(), session_id=session.id, issued_at=now, expires_at=expires)
    session.last_used_at = now
    session.expires_at = expires
    db.add(token)
    db.flush()
    return IssuedRefresh(session_id=session.id, jti=token.jti, expires_at=expires)


def start_session(db: Session, user: User, user_agent: Optional[str] = None) -> IssuedRefresh:
    """A new sign-in: a new session and its first refresh token."""
    now = _now()
    purge_expired(db, user.id, now)
    session = AuthSession(
        user_id=user.id, organization_id=user.organization_id, created_at=now, last_used_at=now,
        expires_at=now + _lifetime(), user_agent=(user_agent or "")[:USER_AGENT_MAX] or None,
    )
    db.add(session)
    db.flush()
    return _issue_token(db, session, now)


def rotate(db: Session, user: User, jti: Optional[str], session_id: Optional[str]) -> IssuedRefresh:
    """Exchange one refresh token for its successor, or raise RefreshRejected."""
    if not jti or not session_id:
        # Issued before rotation existed: not tracked, so it cannot be trusted to be single-use.
        raise RefreshRejected("Session has expired; sign in again")
    now = _now()
    token = db.get(RefreshToken, jti)
    session = db.get(AuthSession, session_id)
    if token is None or session is None or token.session_id != session.id or session.user_id != user.id:
        raise RefreshRejected("Session has been revoked")
    if session.revoked_at is not None:
        raise RefreshRejected("Session has been revoked")
    if _aware(token.expires_at) <= now or _aware(session.expires_at) <= now:
        raise RefreshRejected("Session has expired; sign in again")

    # Atomic single use: exactly one concurrent exchange can set used_at.
    claimed = db.execute(
        update(RefreshToken).where(RefreshToken.jti == jti, RefreshToken.used_at.is_(None)).values(used_at=now)
    ).rowcount
    if claimed == 1:
        db.expire(token)
        return _issue_token(db, session, now)

    db.refresh(token)
    grace = timedelta(seconds=get_settings().REFRESH_REUSE_GRACE_SECONDS)
    if token.used_at is not None and now - _aware(token.used_at) <= grace:
        return _issue_token(db, session, now)  # concurrent tabs: a sibling in the same session

    revoke(db, session, "refresh_token_reuse", now)
    raise RefreshRejected("Session has been revoked", reuse_detected=True, session=session)


def revoke(db: Session, session: AuthSession, reason: str, now: Optional[datetime] = None) -> bool:
    """Revoke one session (its refresh tokens and, via `sid`, its access tokens). False if already revoked."""
    if session.revoked_at is not None:
        return False
    session.revoked_at = now or _now()
    session.revoked_reason = reason
    db.add(session)
    db.flush()
    return True


def revoke_all(db: Session, user_id: str, reason: str) -> int:
    """Mark every live session of the user revoked (their tokens already fail the token-version check)."""
    now = _now()
    return db.execute(
        update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    ).rowcount


def is_active(db: Session, session_id: str, user_id: str) -> bool:
    """For access tokens: their session exists, belongs to the user, is not revoked and has not expired."""
    session = db.get(AuthSession, session_id)
    return (session is not None and session.user_id == user_id and session.revoked_at is None
            and _aware(session.expires_at) > _now())


def active_sessions(db: Session, user_id: str) -> list[AuthSession]:
    now = _now()
    rows = (db.query(AuthSession)
            .filter(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None), AuthSession.expires_at > now)
            .order_by(AuthSession.last_used_at.desc())
            .all())
    return rows


def get_owned(db: Session, session_id: str, user_id: str) -> Optional[AuthSession]:
    session = db.get(AuthSession, session_id)
    return session if session is not None and session.user_id == user_id else None


def purge_expired(db: Session, user_id: str, now: Optional[datetime] = None) -> None:
    """Delete this user's sessions that ended more than a day ago (keeps recent revocations visible)."""
    cutoff = (now or _now()) - timedelta(days=1)
    old = [s.id for s in db.query(AuthSession.id).filter(AuthSession.user_id == user_id, AuthSession.expires_at < cutoff)]
    if old:
        db.execute(delete(RefreshToken).where(RefreshToken.session_id.in_(old)))
        db.execute(delete(AuthSession).where(AuthSession.id.in_(old)))
