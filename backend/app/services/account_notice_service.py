"""Account-security notices: in-app notifications to a user about their own account.

Raised for a sign-in from a browser or device the account has not used recently, a sign-in with
a recovery code, a password change or administrator reset, two-factor sign-in being turned off,
an administrator signing the user out, a passkey added or removed, and a session ended because
its refresh token was replayed.
They use the same notifications as watchlists (the header bell), link to *My Account*, and are
added to the caller's transaction: they commit with the audit record of the same action, so an
action that fails leaves no notice behind.

"Recently used" means: another sign-in session of this account still on record (sessions are kept
until a day after they expire) from the same browser family and operating system, for example
"Chrome on Windows". The exact user-agent string is not compared, because it changes with every
browser update and would raise a false alarm each time. The flip side: a sign-in by someone else
using the same browser on the same operating system is not reported as new. The notice is a
prompt to check *My Account*, not a detection guarantee. Nothing is sent outside the application.
Shared public-demo accounts get none of these.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.demo import is_protected_demo_account
from app.models.auth_session import AuthSession
from app.models.user import User
from app.models.watchlist import Notification
from app.services import watchlist_service

ACCOUNT_LINK = "/account"
_CHECK = "If this was not you, change your password and sign out your other sessions under My Account."

_BROWSERS = (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
             ("CriOS/", "Chrome"), ("Safari/", "Safari"))
_SYSTEMS = (("Windows", "Windows"), ("iPhone", "iOS"), ("iPad", "iPadOS"), ("Android", "Android"),
            ("Mac OS X", "macOS"), ("CrOS", "ChromeOS"), ("Linux", "Linux"))


def describe_device(user_agent: Optional[str]) -> str:
    """'Chrome on Windows' from a user-agent string; order matters (Edge also says Chrome, Android
    also says Linux, an iPhone also says Mac OS X)."""
    ua = user_agent or ""
    browser = next((name for token, name in _BROWSERS if token in ua), None)
    system = next((name for token, name in _SYSTEMS if token in ua), None)
    if browser and system:
        return f"{browser} on {system}"
    return browser or system or "a client that did not identify itself"


def _add(db: Session, user: User, kind: str, title: str, body: str) -> None:
    if is_protected_demo_account(user.username):
        return
    db.add(Notification(organization_id=user.organization_id, user_id=user.id, kind=kind, title=title[:300],
                        body=body[:500], link=ACCOUNT_LINK, created_at=datetime.now(timezone.utc)))
    watchlist_service.prune_notifications(db, [user.id])


def on_sign_in(db: Session, user: User, user_agent: Optional[str], session_id: str) -> bool:
    """After a successful sign-in has started `session_id`. Returns whether a notice was added.
    The very first sign-in on record raises nothing: there is nothing to compare it with."""
    others = list(db.scalars(select(AuthSession.user_agent).where(AuthSession.user_id == user.id,
                                                                    AuthSession.id != session_id)))
    if not others:
        return False
    device = describe_device(user_agent)
    if any(describe_device(ua) == device for ua in others):
        return False
    _add(db, user, "security_new_sign_in", "New sign-in to your account", f"From {device}. {_CHECK}")
    return True


def recovery_code_used(db: Session, user: User, remaining: int) -> None:
    left = "No recovery codes are left: create new ones under My Account." if remaining == 0 else (
        f"{remaining} recovery code{'s' if remaining != 1 else ''} left.")
    _add(db, user, "security_recovery_code", "A recovery code was used to sign in", f"{left} {_CHECK}")


def password_changed(db: Session, user: User, *, by_admin: bool) -> None:
    if by_admin:
        _add(db, user, "security_password", "An administrator reset your password",
             "All your sessions were signed out. If you did not ask for this, contact your administrator.")
    else:
        _add(db, user, "security_password", "Your password was changed",
             "Your other sessions were signed out. If you did not do this, contact your administrator now.")


def mfa_turned_off(db: Session, user: User, *, by_admin: bool) -> None:
    if by_admin:
        _add(db, user, "security_mfa", "An administrator turned off two-factor sign-in",
             "Your sessions were signed out. Set it up again under My Account.")
    else:
        _add(db, user, "security_mfa", "Two-factor sign-in was turned off",
             "Your account is now protected by its password alone. " + _CHECK)


def signed_out_by_admin(db: Session, user: User) -> None:
    _add(db, user, "security_signed_out", "An administrator signed you out everywhere",
         "Every session of your account was ended. Sign in again to continue.")


def refresh_token_replayed(db: Session, user: User, session: Optional[AuthSession]) -> None:
    device = describe_device(session.user_agent if session else None)
    _add(db, user, "security_token_reuse", "A session was signed out to protect your account",
         f"A sign-in token for the session on {device} was used twice, which can mean it was copied. "
         f"That session was ended. {_CHECK}")


def passkey_changed(db: Session, user: User, name: str, *, added: bool) -> None:
    if added:
        _add(db, user, "security_passkey", "A passkey was added to your account",
             f"\u201c{name}\u201d can now complete your sign-in. {_CHECK}")
    else:
        _add(db, user, "security_passkey", "A passkey was removed from your account",
             f"\u201c{name}\u201d no longer works for sign-in. {_CHECK}")
