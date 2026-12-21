"""Collaboration notices: in-app notifications about investigation work aimed at a person.

Raised when someone
* mentions `@username` in an investigation note (a new note, or a mention newly added by an edit),
* assigns them a review question,
* assigns them an investigation,
* adds them as a member of an investigation,
* sends an investigation they review for review (to its `reviewer` members), or
* closes, archives or reopens an investigation they are assigned to, a member of or follow, or
* adds a note to an investigation they follow, or
* assigns them a task in an investigation.

A notice is only written for someone who can open the investigation: an active user of the same
organization whose role can read investigations and who passes the investigation's own
restriction (restricted cases: administrators, the assignee and members). Anyone else is skipped
silently, so a mention can never reveal a restricted case, or its text, to a person outside it.
Nobody is notified about their own action, and the shared public-demo accounts get none.

Notices use the same notifications as watchlists (the header bell) and are added to the caller's
transaction, so they commit with the change that caused them. Nothing leaves the application.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.demo import is_protected_demo_account
from app.core.security import AuthenticatedUser, Permission, Role, has_permission
from app.models.investigation import Investigation
from app.models.investigation_workspace import InvestigationFollower, InvestigationMember
from app.models.user import User
from app.models.watchlist import Notification
from app.services import investigation_service, notification_preferences, watchlist_service

# `@name` not preceded by a word character, "@" or "." (so e-mail addresses are not mentions).
_MENTION = re.compile(r"(?<![\w@.])@([A-Za-z0-9_][A-Za-z0-9_.-]{1,99})")
MAX_MENTIONS_PER_NOTE = 20
EXCERPT_CHARS = 200


def mentioned_usernames(text: Optional[str]) -> list[str]:
    """Lower-cased usernames mentioned in `text`, first occurrence order, at most 20. A trailing
    full stop or hyphen is punctuation, not part of the name ("thanks @alex.")."""
    seen: list[str] = []
    for match in _MENTION.finditer(text or ""):
        name = match.group(1).rstrip(".-").lower()
        if len(name) >= 2 and name not in seen:
            seen.append(name)
        if len(seen) == MAX_MENTIONS_PER_NOTE:
            break
    return seen


def _principal(user: User) -> AuthenticatedUser:
    return AuthenticatedUser(id=user.id, role=Role(user.role), is_active=user.is_active, organization_id=user.organization_id)


def can_see(db: Session, user: User, investigation: Investigation) -> bool:
    if not user.is_active or user.organization_id != investigation.organization_id:
        return False
    try:
        role = Role(user.role)
    except ValueError:
        return False
    if not has_permission(role, Permission.INVESTIGATION_READ):
        return False
    return investigation_service.user_can_access(db, _principal(user), investigation)


def mentionable(db: Session, investigation: Investigation) -> list[User]:
    """People who would be notified if mentioned: everyone who can open this investigation."""
    users = db.execute(
        select(User).where(User.organization_id == investigation.organization_id, User.is_active.is_(True))
        .order_by(func.lower(User.username))
    ).scalars()
    return [u for u in users if can_see(db, u, investigation)]


def _users_by_name(db: Session, organization_id: str, names: Iterable[str]) -> list[User]:
    names = list(names)
    if not names:
        return []
    return list(db.execute(
        select(User).where(User.organization_id == organization_id, func.lower(User.username).in_(names))
    ).scalars())


def _excerpt(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= EXCERPT_CHARS else flat[: EXCERPT_CHARS - 1].rstrip() + "…"


def _actor_name(db: Session, actor_user_id: Optional[str]) -> str:
    actor = db.get(User, actor_user_id) if actor_user_id else None
    return (actor.display_name or actor.username) if actor else "Someone"


def _notify(db: Session, investigation: Investigation, recipients: Iterable[User], *, actor_user_id: Optional[str],
            kind: str, title: str, body: str, link: str) -> list[str]:
    """Writes one notice per eligible recipient; returns their ids."""
    sent: list[str] = []
    now = datetime.now(timezone.utc)
    for user in recipients:
        if user.id == actor_user_id or user.id in sent or is_protected_demo_account(user.username):
            continue
        if notification_preferences.is_muted(user, kind) or not can_see(db, user, investigation):
            continue
        db.add(Notification(organization_id=investigation.organization_id, user_id=user.id, kind=kind,
                            title=title[:300], body=body[:500], link=link[:300], created_at=now))
        sent.append(user.id)
    if sent:
        watchlist_service.prune_notifications(db, sent)
    return sent


def _link(investigation: Investigation, tab: Optional[str] = None) -> str:
    return f"/investigations/{investigation.id}" + (f"?tab={tab}" if tab else "")


def note_mentions(db: Session, investigation: Investigation, *, actor_user_id: Optional[str], body: str,
                  previous_body: Optional[str] = None) -> list[str]:
    """Notifies people mentioned in a note. For an edit, only mentions the earlier text did not
    already contain, so fixing a typo does not notify everyone again."""
    names = [n for n in mentioned_usernames(body) if n not in set(mentioned_usernames(previous_body))]
    users = _users_by_name(db, investigation.organization_id, names)
    return _notify(db, investigation, users, actor_user_id=actor_user_id, kind="investigation_mention",
                   title=f"{_actor_name(db, actor_user_id)} mentioned you in “{investigation.title}”",
                   body=_excerpt(body), link=_link(investigation, "notes"))


def review_question_assigned(db: Session, investigation: Investigation, *, actor_user_id: Optional[str],
                             assignee_user_id: Optional[str], body: str) -> list[str]:
    assignee = db.get(User, assignee_user_id) if assignee_user_id else None
    if assignee is None:
        return []
    return _notify(db, investigation, [assignee], actor_user_id=actor_user_id, kind="investigation_question",
                   title=f"{_actor_name(db, actor_user_id)} asked you a review question in “{investigation.title}”",
                   body=_excerpt(body), link=_link(investigation, "notes"))


def investigation_assigned(db: Session, investigation: Investigation, *, actor_user_id: Optional[str],
                           assignee_user_id: Optional[str]) -> list[str]:
    assignee = db.get(User, assignee_user_id) if assignee_user_id else None
    if assignee is None:
        return []
    return _notify(db, investigation, [assignee], actor_user_id=actor_user_id, kind="investigation_assigned",
                   title=f"{_actor_name(db, actor_user_id)} assigned you “{investigation.title}”",
                   body=f"Priority {investigation.priority}, status {investigation.status.replace('_', ' ')}.",
                   link=_link(investigation))


def member_added(db: Session, investigation: Investigation, *, actor_user_id: Optional[str], user_id: str,
                 role: str) -> list[str]:
    member = db.get(User, user_id)
    if member is None:
        return []
    return _notify(db, investigation, [member], actor_user_id=actor_user_id, kind="investigation_member",
                   title=f"{_actor_name(db, actor_user_id)} added you to “{investigation.title}”",
                   body=f"Your role on this investigation: {role.replace('_', ' ')}.", link=_link(investigation))


def follower_users(db: Session, investigation: Investigation, exclude: Iterable[str] = ()) -> list[User]:
    skip = set(exclude)
    rows = db.execute(
        select(User).join(InvestigationFollower, InvestigationFollower.user_id == User.id)
        .where(InvestigationFollower.investigation_id == investigation.id)
        .order_by(InvestigationFollower.created_at)
    ).scalars()
    return [u for u in rows if u.id not in skip]


def is_following(db: Session, investigation: Investigation, user_id: str) -> bool:
    return db.execute(select(InvestigationFollower.id).where(
        InvestigationFollower.investigation_id == investigation.id, InvestigationFollower.user_id == user_id,
    )).first() is not None


def follower_count(db: Session, investigation: Investigation) -> int:
    return db.execute(select(func.count()).select_from(InvestigationFollower).where(
        InvestigationFollower.investigation_id == investigation.id)).scalar_one()


def set_following(db: Session, investigation: Investigation, user_id: str, following: bool) -> None:
    """Idempotent: following twice, or unfollowing a case you do not follow, changes nothing."""
    row = db.execute(select(InvestigationFollower).where(
        InvestigationFollower.investigation_id == investigation.id, InvestigationFollower.user_id == user_id,
    )).scalar_one_or_none()
    if following and row is None:
        db.add(InvestigationFollower(organization_id=investigation.organization_id,
                                     investigation_id=investigation.id, user_id=user_id))
    elif not following and row is not None:
        db.delete(row)
    db.flush()


def note_added(db: Session, investigation: Investigation, *, actor_user_id: Optional[str], body: str,
               already_told: Iterable[str] = ()) -> list[str]:
    """Tells followers about a new note, except those already told about it (mentioned or asked)."""
    return _notify(db, investigation, follower_users(db, investigation, exclude=already_told),
                   actor_user_id=actor_user_id, kind="investigation_activity",
                   title=f"{_actor_name(db, actor_user_id)} added a note to “{investigation.title}”",
                   body=_excerpt(body), link=_link(investigation, "notes"))


_STATUS_VERBS = {"closed": "closed", "archived": "archived"}


def status_changed(db: Session, investigation: Investigation, *, actor_user_id: Optional[str], from_status: str,
                   to_status: str, reason: Optional[str] = None) -> list[str]:
    """Pending review: tells the reviewers. Closed, archived or reopened: tells the assignee and
    members. Other moves (open <-> active, back from review) are routine and raise nothing."""
    members = list(db.execute(
        select(InvestigationMember).where(InvestigationMember.investigation_id == investigation.id)
    ).scalars())
    actor = _actor_name(db, actor_user_id)
    body = _excerpt(reason) if reason and reason.strip() else ""
    if to_status == "pending_review":
        reviewers = [db.get(User, m.user_id) for m in members if m.role == "reviewer"]
        sent = _notify(db, investigation, [u for u in reviewers if u], actor_user_id=actor_user_id,
                       kind="investigation_review", title=f"{actor} sent “{investigation.title}” for your review",
                       body=body or "It is waiting in My Work.", link=_link(investigation))
        return sent + _notify(db, investigation, follower_users(db, investigation, exclude=sent),
                              actor_user_id=actor_user_id, kind="investigation_status",
                              title=f"{actor} sent “{investigation.title}” for review", body=body,
                              link=_link(investigation))
    if to_status in _STATUS_VERBS:
        verb = _STATUS_VERBS[to_status]
    elif from_status == "closed" and to_status == "open":
        verb = "reopened"
    else:
        return []
    ids = [investigation.assigned_user_id] + [m.user_id for m in members]
    people = [db.get(User, i) for i in dict.fromkeys(i for i in ids if i)] + follower_users(db, investigation)
    return _notify(db, investigation, [u for u in people if u], actor_user_id=actor_user_id,
                   kind="investigation_status", title=f"{actor} {verb} “{investigation.title}”",
                   body=body, link=_link(investigation))


def task_assigned(db: Session, investigation: Investigation, *, actor_user_id: Optional[str], task) -> list[str]:
    assignee = db.get(User, task.assignee_user_id) if task.assignee_user_id else None
    if assignee is None:
        return []
    due = f" Due {task.due_date.isoformat()}." if task.due_date else ""
    return _notify(db, investigation, [assignee], actor_user_id=actor_user_id, kind="investigation_task",
                   title=f"{_actor_name(db, actor_user_id)} gave you a task in “{investigation.title}”",
                   body=f"{task.title}{due}"[:500], link=_link(investigation))
