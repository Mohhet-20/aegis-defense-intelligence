"""Watchlists: saved event filters, matched against each ingestion job's new events.

Conditions (all must hold; an empty one is ignored):
  * keywords    -- every word appears in the title or description, case-insensitive
  * priorities  -- the event's triage priority is one of these
  * event_types -- the event type is one of these
  * source_id   -- the event came from this source

Matching runs once per completed ingestion job (`notify_for_job`, called by
ingestion_service), as one SQL query per active watchlist restricted to that job's
events, so its cost does not grow with the size of the event table. The owner's access
is re-checked at match time: an owner who was deactivated, moved to another
organization or lost `event:read` gets nothing. Up to DIGEST_AFTER matches from one job
become one notification each; more become a single digest, so a large import cannot
flood anyone's notifications.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from sqlalchemy import and_, delete, func, select
from sqlalchemy.orm import Session

from app.core.security import Permission, Role, has_permission
from app.models.data_source import DataSource
from app.models.event import Event
from app.models.user import User
from app.models.watchlist import Notification, Watchlist
from app.services import event_service

log = logging.getLogger("aegis.watchlists")

MAX_WATCHLISTS_PER_USER = 25
MAX_KEYWORDS = event_service.MAX_SEARCH_WORDS
DIGEST_AFTER = 3
KEEP_NOTIFICATIONS_PER_USER = 500
PREVIEW_DAYS = 30
PREVIEW_LIMIT = 20
PRIORITIES = ("critical", "urgent", "high", "medium", "normal", "low")


class WatchlistError(ValueError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _split(raw: str | None) -> list[str]:
    return [p for p in (s.strip() for s in (raw or "").split(",")) if p]


_words = event_service.search_words


@dataclass(frozen=True)
class WatchlistInput:
    name: str
    keywords: str = ""
    priorities: tuple[str, ...] = ()
    event_types: tuple[str, ...] = ()
    source_id: Optional[str] = None
    is_active: bool = True


def _validate(db: Session, organization_id: str, data: WatchlistInput) -> dict:
    name = data.name.strip()
    if not name:
        raise WatchlistError("Give the watchlist a name")
    words = _words(data.keywords)
    if len(words) > MAX_KEYWORDS:
        raise WatchlistError(f"Use at most {MAX_KEYWORDS} keywords")
    unknown = sorted(set(data.priorities) - set(PRIORITIES))
    if unknown:
        raise WatchlistError(f"Unknown priority: {', '.join(unknown)}")
    types = sorted({t.strip() for t in data.event_types if t.strip()})
    if any("," in t for t in types):
        raise WatchlistError("Event types cannot contain commas")
    if data.source_id:
        src = db.get(DataSource, data.source_id)
        if src is None or src.organization_id != organization_id:
            raise WatchlistError("Source not found")
    if not (words or data.priorities or types or data.source_id):
        raise WatchlistError("Add at least one condition: keywords, a priority, an event type or a source")
    return {
        "name": name[:100],
        "keywords": " ".join(words),
        "priorities": ",".join(p for p in PRIORITIES if p in set(data.priorities)),
        "event_types": ",".join(types),
        "source_id": data.source_id or None,
        "is_active": data.is_active,
    }


def create(db: Session, owner: User, data: WatchlistInput) -> Watchlist:
    count = db.scalar(select(func.count()).select_from(Watchlist).where(Watchlist.owner_user_id == owner.id)) or 0
    if count >= MAX_WATCHLISTS_PER_USER:
        raise WatchlistError(f"You can keep at most {MAX_WATCHLISTS_PER_USER} watchlists")
    wl = Watchlist(organization_id=owner.organization_id, owner_user_id=owner.id, match_count=0,
                   **_validate(db, owner.organization_id, data))
    db.add(wl)
    db.flush()
    return wl


def update(db: Session, wl: Watchlist, data: WatchlistInput) -> Watchlist:
    for key, value in _validate(db, wl.organization_id, data).items():
        setattr(wl, key, value)
    db.flush()
    return wl


def owned(db: Session, user_id: str, watchlist_id: str) -> Optional[Watchlist]:
    wl = db.get(Watchlist, watchlist_id)
    return wl if wl is not None and wl.owner_user_id == user_id else None


def list_for(db: Session, user_id: str) -> list[Watchlist]:
    return list(db.scalars(select(Watchlist).where(Watchlist.owner_user_id == user_id).order_by(Watchlist.created_at)))


def conditions(wl: Watchlist) -> list:
    """SQL conditions equivalent to the watchlist, always scoped to its organization."""
    conds = [Event.organization_id == wl.organization_id]
    conds.extend(event_service.keyword_conditions(wl.keywords))
    if _split(wl.priorities):
        conds.append(Event.priority.in_(_split(wl.priorities)))
    if _split(wl.event_types):
        conds.append(Event.event_type.in_(_split(wl.event_types)))
    if wl.source_id:
        conds.append(Event.source_id == wl.source_id)
    return conds


def preview(db: Session, wl: Watchlist, *, days: int = PREVIEW_DAYS, limit: int = PREVIEW_LIMIT) -> tuple[int, list[Event]]:
    """What the watchlist would have matched over the last `days`: (total, newest `limit`)."""
    conds = [*conditions(wl), Event.observed_at >= _now() - timedelta(days=days)]
    total = db.scalar(select(func.count()).select_from(Event).where(and_(*conds))) or 0
    rows = list(db.scalars(select(Event).where(and_(*conds)).order_by(Event.observed_at.desc()).limit(limit)))
    return int(total), rows


def _owner_can_read_events(owner: Optional[User], organization_id: str) -> bool:
    if owner is None or not owner.is_active or owner.organization_id != organization_id:
        return False
    try:
        return has_permission(Role(owner.role), Permission.EVENT_READ)
    except ValueError:
        return False


def _notify(db: Session, wl: Watchlist, events: list[Event], total: int, now: datetime) -> int:
    rows: list[Notification] = []
    if total <= DIGEST_AFTER:
        for ev in events:
            rows.append(Notification(
                organization_id=wl.organization_id, user_id=wl.owner_user_id, kind="watchlist_match",
                title=f"{wl.name}: {ev.title}"[:300],
                body=", ".join(p for p in (ev.event_type, ev.priority and f"priority {ev.priority}") if p)[:500] or None,
                link=f"/events/{ev.id}", watchlist_id=wl.id, event_id=ev.id, created_at=now,
            ))
    else:
        rows.append(Notification(
            organization_id=wl.organization_id, user_id=wl.owner_user_id, kind="watchlist_digest",
            title=f"{wl.name}: {total} new matching events"[:300],
            body=f"Newest: {events[0].title}"[:500] if events else None,
            link=f"/watchlists/{wl.id}", watchlist_id=wl.id, event_id=None, created_at=now,
        ))
    db.add_all(rows)
    wl.match_count = (wl.match_count or 0) + total
    wl.last_matched_at = now
    return len(rows)


def prune_notifications(db: Session, user_ids: Iterable[str]) -> None:
    """Keep each user's newest KEEP_NOTIFICATIONS_PER_USER notifications. By row, not by a
    timestamp cut-off: rows written in the same instant must not all survive or all go."""
    db.flush()
    for user_id in set(user_ids):
        stale = list(db.scalars(
            select(Notification.id).where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id.desc()).offset(KEEP_NOTIFICATIONS_PER_USER)
        ))
        if stale:
            db.execute(delete(Notification).where(Notification.id.in_(stale)))


def notify_for_job(db: Session, organization_id: str, job_id: str) -> int:
    """Match a finished job's accepted events against every active watchlist in the
    organization; returns the number of notifications written. Commits."""
    lists = list(db.scalars(select(Watchlist).where(Watchlist.organization_id == organization_id, Watchlist.is_active.is_(True))))
    if not lists:
        return 0
    now = _now()
    written, notified = 0, []
    owners: dict[str, Optional[User]] = {}
    for wl in lists:
        if wl.owner_user_id not in owners:
            owners[wl.owner_user_id] = db.get(User, wl.owner_user_id)
        if not _owner_can_read_events(owners[wl.owner_user_id], organization_id):
            continue
        conds = [*conditions(wl), Event.ingestion_job_id == job_id]
        total = db.scalar(select(func.count()).select_from(Event).where(and_(*conds))) or 0
        if not total:
            continue
        newest = list(db.scalars(select(Event).where(and_(*conds)).order_by(Event.observed_at.desc()).limit(DIGEST_AFTER)))
        written += _notify(db, wl, newest, int(total), now)
        notified.append(wl.owner_user_id)
    prune_notifications(db, notified)
    db.commit()
    return written


def safe_notify_for_job(db: Session, organization_id: str, job_id: str) -> None:
    """For the ingestion pipeline: a watchlist failure must never fail an ingestion job."""
    try:
        notify_for_job(db, organization_id, job_id)
    except Exception:  # pragma: no cover - defensive
        log.exception("watchlist matching failed for job %s", job_id)
        db.rollback()


# --- notifications -------------------------------------------------------------------

def unread_count(db: Session, user_id: str) -> int:
    return int(db.scalar(select(func.count()).select_from(Notification)
                         .where(Notification.user_id == user_id, Notification.read_at.is_(None))) or 0)


# Notification kinds by the prefix that groups them (see models/watchlist.NOTIFICATION_KINDS).
NOTIFICATION_CATEGORIES = {"watchlist": "watchlist_", "investigation": "investigation_", "security": "security_"}


def list_notifications(db: Session, user_id: str, *, unread_only: bool = False, limit: int = 50,
                       category: str | None = None) -> list[Notification]:
    q = select(Notification).where(Notification.user_id == user_id)
    if category:
        q = q.where(Notification.kind.startswith(NOTIFICATION_CATEGORIES[category], autoescape=True))
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    return list(db.scalars(q.order_by(Notification.created_at.desc(), Notification.id).limit(limit)))


def mark_read(db: Session, user_id: str, notification_id: str) -> bool:
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user_id:
        return False
    if n.read_at is None:
        n.read_at = _now()
    return True


def mark_all_read(db: Session, user_id: str) -> int:
    rows = list(db.scalars(select(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))))
    now = _now()
    for n in rows:
        n.read_at = now
    return len(rows)
