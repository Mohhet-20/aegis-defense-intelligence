"""Organization security policy: which roles must use two-factor sign-in.

Enforcement is carried in the access token, so no request pays an extra query. When a
user whose role is on the list signs in (or refreshes) without two-factor turned on,
their access token gets an `enrol` claim; `get_current_user` then admits that token
only to the endpoints needed to set two-factor up (ENROLMENT_ENDPOINTS) and answers every
other route with 403. The refresh endpoint re-evaluates the policy each time, so a
policy change reaches existing sessions within one access-token lifetime, and finishing
enrolment followed by a refresh lifts the restriction.

Shared public-demo accounts are exempt: they cannot enrol (app/core/demo.py), and
requiring it would lock every visitor out.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.demo import is_protected_demo_account
from app.core.security import Role
from app.models.mfa import UserMfa
from app.models.organization import Organization
from app.models.user import User

ROLE_NAMES: tuple[str, ...] = tuple(r.value for r in Role)

# The route handlers an enrolment-only token may reach, matched by the resolved endpoint
# function (not by URL text, which a proxy prefix or path trick could bend). Sign-out and
# refresh take no access token, so they always work.
ENROLMENT_ENDPOINTS: frozenset[str] = frozenset(f"app.api.routes.auth.{name}" for name in (
    "me", "mfa_status", "mfa_setup", "mfa_enable", "list_my_sessions", "revoke_my_sessions",
))

ENROLMENT_REQUIRED_DETAIL = "Your organization requires two-factor sign-in for your role. Set it up to continue."


class PolicyError(ValueError):
    pass


def _parse(raw: str | None) -> list[str]:
    return [r for r in ROLE_NAMES if r in {p.strip() for p in (raw or "").split(",")}]


def required_roles(db: Session, organization_id: str) -> list[str]:
    org = db.get(Organization, organization_id)
    return _parse(org.mfa_required_roles if org else "")


def set_required_roles(db: Session, organization_id: str, roles: list[str]) -> list[str]:
    unknown = sorted(set(roles) - set(ROLE_NAMES))
    if unknown:
        raise PolicyError(f"Unknown role: {', '.join(unknown)}")
    org = db.get(Organization, organization_id)
    if org is None:
        raise PolicyError("Organization not found")
    ordered = [r for r in ROLE_NAMES if r in set(roles)]
    org.mfa_required_roles = ",".join(ordered)
    db.flush()
    return ordered


def _has_mfa(db: Session, user_id: str) -> bool:
    return db.scalar(select(UserMfa.user_id).where(UserMfa.user_id == user_id, UserMfa.enabled_at.is_not(None))) is not None


def enrolment_required(db: Session, user: User) -> bool:
    """True when policy requires two-factor for this user's role and they have not turned it on."""
    if is_protected_demo_account(user.username):
        return False
    if user.role not in required_roles(db, user.organization_id):
        return False
    return not _has_mfa(db, user.id)


@dataclass(frozen=True)
class RoleCoverage:
    role: str
    required: bool
    active_users: int
    enrolled: int


def coverage(db: Session, organization_id: str) -> list[RoleCoverage]:
    """Per role: active users and how many have two-factor on, so an administrator can see
    who a policy change will send to the setup screen before saving it."""
    required = set(required_roles(db, organization_id))
    enrolled_ids = select(UserMfa.user_id).where(UserMfa.enabled_at.is_not(None))
    totals = dict(db.execute(
        select(User.role, func.count()).where(User.organization_id == organization_id, User.is_active.is_(True))
        .group_by(User.role)
    ).all())
    enrolled = dict(db.execute(
        select(User.role, func.count()).where(
            User.organization_id == organization_id, User.is_active.is_(True), User.id.in_(enrolled_ids)
        ).group_by(User.role)
    ).all())
    return [RoleCoverage(r, r in required, int(totals.get(r, 0)), int(enrolled.get(r, 0))) for r in ROLE_NAMES]
