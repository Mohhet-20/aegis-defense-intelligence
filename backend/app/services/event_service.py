from __future__ import annotations

import re
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.event import Event

MAX_SEARCH_WORDS = 8


def search_words(raw: Optional[str]) -> list[str]:
    """The words of a keyword search, lower-cased. Shared by the event list and watchlists, so a
    watchlist made from a search matches exactly what that search shows."""
    return [w for w in (raw or "").lower().split() if w]


def keyword_conditions(raw: Optional[str]) -> list:
    """Every word must appear in the title or the description, case-insensitive. LIKE wildcards in
    the input are matched literally."""
    conds = []
    for word in search_words(raw):
        pattern = "%" + re.sub(r"([\\%_])", r"\\\1", word) + "%"
        conds.append(or_(func.lower(Event.title).like(pattern, escape="\\"),
                         func.lower(func.coalesce(Event.description, "")).like(pattern, escape="\\")))
    return conds


def get_event(db: Session, organization_id: str, event_id: str) -> Optional[Event]:
    stmt = select(Event).where(Event.id == event_id, Event.organization_id == organization_id)
    return db.execute(stmt).scalar_one_or_none()


def list_events_query(
    organization_id: str,
    *,
    event_type: Optional[str] = None,
    source_id: Optional[str] = None,
    priority: Optional[str] = None,
    data_origin: Optional[str] = None,
    q: Optional[str] = None,
):
    """Deterministic sort (newest observed_at first, then id as a
    tiebreaker so pagination is stable across requests) -- Section 8
    requires deterministic sorting, not just "sorted by whatever the
    database feels like returning."""
    stmt = select(Event).where(Event.organization_id == organization_id)
    if event_type:
        stmt = stmt.where(Event.event_type == event_type)
    if source_id:
        stmt = stmt.where(Event.source_id == source_id)
    if priority:
        stmt = stmt.where(Event.priority == priority)
    if data_origin:
        stmt = stmt.where(Event.data_origin == data_origin)
    for cond in keyword_conditions(q):
        stmt = stmt.where(cond)
    return stmt.order_by(Event.observed_at.desc(), Event.id)
