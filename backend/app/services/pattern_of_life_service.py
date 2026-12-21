"""Pattern of life: when things happen, by day of week and hour of day, from case chronologies.

Scope: one case's chronology, or one actor's entries across every case the caller can open. Each entry
counts once, at its start time, shifted by the caller's UTC offset so hours read as local time.
- peak: the busiest day and hour; quiet: the longest run of hours (wrapping midnight) with no entries.
- off pattern: with 10 or more entries, those in an hour holding under 10% of all entries and at most a
  tenth of the busiest hour, so evenly spread activity flags nothing.
"""
from __future__ import annotations

from collections import Counter
from datetime import timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.investigation import Investigation
from app.models.tradecraft import ChronologyEntry
from app.services import actor_index_service as actors
from app.services.workspace_errors import invalid

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MIN_FOR_OUTLIERS = 10
OUTLIER_SHARE = 0.10
OUTLIER_OF_PEAK = 0.10


def _local(dt, offset: int):
    dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return dt.astimezone(timezone.utc) + timedelta(minutes=offset)


def compute(entries: list[ChronologyEntry], offset: int, titles: dict[str, str]) -> dict:
    grid = [[0] * 24 for _ in range(7)]
    hours: Counter = Counter()
    placed = []
    for e in entries:
        t = _local(e.starts_at, offset)
        grid[t.weekday()][t.hour] += 1
        hours[t.hour] += 1
        placed.append((e, t))
    total = len(placed)
    by_day = [sum(r) for r in grid]
    by_hour = [sum(grid[d][h] for d in range(7)) for h in range(24)]
    peak = None
    if total:
        d, h = max(((d, h) for d in range(7) for h in range(24)), key=lambda dh: (grid[dh[0]][dh[1]], -dh[0], -dh[1]))
        peak = {"day": DAYS[d], "hour": h, "count": grid[d][h], "busiest_day": DAYS[max(range(7), key=lambda i: (by_day[i], -i))],
                "busiest_hour": max(range(24), key=lambda i: (by_hour[i], -i))}
    quiet = None
    if total:
        best = (0, 0)
        for start in range(24):
            n = 0
            while n < 24 and by_hour[(start + n) % 24] == 0:
                n += 1
            if n > best[0]:
                best = (n, start)
        if best[0]:
            quiet = {"from_hour": best[1], "to_hour": (best[1] + best[0]) % 24, "hours": best[0]}
    off = []
    if total >= MIN_FOR_OUTLIERS:
        top = max(hours.values())
        for e, t in placed:
            if hours[t.hour] / total < OUTLIER_SHARE and hours[t.hour] <= OUTLIER_OF_PEAK * top:
                off.append({"id": e.id, "title": e.title, "investigation_id": e.investigation_id, "investigation_title": titles.get(e.investigation_id, ""),
                            "day": DAYS[t.weekday()], "hour": t.hour, "at": e.starts_at})
    return {"grid": grid, "by_day": by_day, "by_hour": by_hour, "total": total, "peak": peak, "quiet": quiet, "off_pattern": off, "days": list(DAYS)}


def for_case(db: Session, inv: Investigation, offset: int, actor: Optional[str] = None) -> dict:
    _check(offset)
    rows = list(db.scalars(select(ChronologyEntry).where(ChronologyEntry.investigation_id == inv.id)))
    names = Counter(a.strip() for e in rows for a in (e.actors or []) if a.strip())
    if actor:
        key = actor.strip().lower()
        rows = [e for e in rows if any(a.strip().lower() == key for a in (e.actors or []))]
    return {**compute(rows, offset, {inv.id: inv.title}), "scope": "case", "actor": actor or None,
            "actors": [a for a, _ in names.most_common(30)]}


def for_actor(db: Session, user: AuthenticatedUser, name: str, offset: int) -> dict:
    _check(offset)
    key = (name or "").strip().lower()
    if not key:
        raise invalid("Name an actor.")
    rows, cases = actors._entries(db, user)
    mine = [e for e in rows if any(a.strip().lower() == key for a in (e.actors or []))]
    return {**compute(mine, offset, {i: c.title for i, c in cases.items()}), "scope": "actor", "actor": name.strip(),
            "actors": [], "cases": len({e.investigation_id for e in mine})}


def _check(offset: int) -> None:
    if not -720 <= offset <= 840:
        raise invalid("The UTC offset is between -720 and 840 minutes.")
