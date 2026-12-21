"""Case chronology: what happened when, how sure we are, and where the story does not hold together.

An entry has a time (`starts_at`) or a window (`starts_at` to `ends_at`: "sometime between"), a certainty
(confirmed, reported, inferred), the people or things involved (`actors`), a place, and optionally the
evidence it rests on (which must be evidence on this case the reader can see).

Computed on read, never stored:

- Conflicts: the same actor at two different places at overlapping times. Both entries confirmed is a
  *contradiction* (one record is wrong); otherwise a *tension* (one report may be wrong).
- Gaps: the three longest stretches between consecutive entries, when there are at least three entries.
- Unsupported: inferred entries with no evidence behind them.
"""
from __future__ import annotations

from datetime import datetime, timezone
from itertools import combinations
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.tradecraft import CHRONOLOGY_CERTAINTY, ChronologyEntry
from app.services import audit_service, evidence_registry_service as registry, investigation_links_service as links
from app.services.investigation_service import assert_mutable
from app.services.workspace_errors import conflict, invalid, not_found

MAX_ENTRIES = 500
MAX_ACTORS = 12


def _audit(db: Session, inv: Investigation, user_id: str, action: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"investigation.{action}", actor_user_id=user_id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id, context_metadata=meta)


def _text(value: Optional[str], field: str, limit: int, required: bool = False) -> str:
    v = (value or "").strip()
    if required and not v:
        raise invalid(f"{field} is required.")
    if len(v) > limit:
        raise invalid(f"{field} is longer than {limit} characters.")
    return v


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _actors(raw: Optional[list[str]]) -> list[str]:
    out, seen = [], set()
    for a in raw or []:
        a = (a or "").strip()
        if not a:
            continue
        if len(a) > 100:
            raise invalid("An actor's name is longer than 100 characters.")
        if a.casefold() not in seen:
            seen.add(a.casefold())
            out.append(a)
    if len(out) > MAX_ACTORS:
        raise invalid(f"At most {MAX_ACTORS} actors per entry.")
    return out


def _visible_evidence(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict[str, Evidence]:
    return {r["row"].id: r["row"] for r in links.effective_records(db, inv)
            if r["record_type"] == "evidence" and r["row"] is not None and registry.evidence_visible(user, r["row"])}


def _evidence(db: Session, user: AuthenticatedUser, inv: Investigation, evidence_id: Optional[str]) -> Optional[str]:
    if not evidence_id:
        return None
    if evidence_id not in _visible_evidence(db, user, inv):
        raise invalid("The evidence must be on this case.")
    return evidence_id


def _window(starts_at: datetime, ends_at: Optional[datetime]) -> tuple[datetime, Optional[datetime]]:
    s = _utc(starts_at)
    e = _utc(ends_at) if ends_at else None
    if e is not None and e < s:
        raise invalid("The end of the window is before its start.")
    if e == s:
        e = None
    return s, e


def _get(db: Session, inv: Investigation, eid: str) -> ChronologyEntry:
    e = db.get(ChronologyEntry, eid)
    if e is None or e.investigation_id != inv.id:
        raise not_found("Chronology entry")
    return e


def create(db: Session, inv: Investigation, user: AuthenticatedUser, *, title: str, detail: str, starts_at: datetime,
           ends_at: Optional[datetime], certainty: str, actors: list[str], location: str, evidence_id: Optional[str],
           request_id: Optional[str]) -> ChronologyEntry:
    assert_mutable(inv)
    if len(list(db.scalars(select(ChronologyEntry.id).where(ChronologyEntry.investigation_id == inv.id)))) >= MAX_ENTRIES:
        raise conflict(f"A chronology holds at most {MAX_ENTRIES} entries.")
    if certainty not in CHRONOLOGY_CERTAINTY:
        raise invalid(f"Certainty must be one of {', '.join(CHRONOLOGY_CERTAINTY)}.")
    s, e = _window(starts_at, ends_at)
    entry = ChronologyEntry(organization_id=inv.organization_id, investigation_id=inv.id, title=_text(title, "Title", 300, True),
                            detail=_text(detail, "Detail", 2000), starts_at=s, ends_at=e, certainty=certainty,
                            actors=_actors(actors), location=_text(location, "Location", 200),
                            evidence_id=_evidence(db, user, inv, evidence_id), created_by_user_id=user.id)
    db.add(entry)
    db.flush()
    _audit(db, inv, user.id, "chronology_add", request_id, entry_id=entry.id)
    return entry


def update(db: Session, inv: Investigation, user: AuthenticatedUser, eid: str, fields: dict, request_id: Optional[str]) -> ChronologyEntry:
    assert_mutable(inv)
    entry = _get(db, inv, eid)
    if "title" in fields:
        entry.title = _text(fields["title"], "Title", 300, True)
    if "detail" in fields:
        entry.detail = _text(fields["detail"], "Detail", 2000)
    if "certainty" in fields:
        if fields["certainty"] not in CHRONOLOGY_CERTAINTY:
            raise invalid(f"Certainty must be one of {', '.join(CHRONOLOGY_CERTAINTY)}.")
        entry.certainty = fields["certainty"]
    if "actors" in fields:
        entry.actors = _actors(fields["actors"])
    if "location" in fields:
        entry.location = _text(fields["location"], "Location", 200)
    if "evidence_id" in fields:
        entry.evidence_id = _evidence(db, user, inv, fields["evidence_id"])
    if "starts_at" in fields or "ends_at" in fields:
        start = fields.get("starts_at") or entry.starts_at
        if start is None:
            raise invalid("An entry needs a time.")
        entry.starts_at, entry.ends_at = _window(start, fields["ends_at"] if "ends_at" in fields else entry.ends_at)
    _audit(db, inv, user.id, "chronology_update", request_id, entry_id=entry.id, fields=sorted(fields))
    return entry


def delete(db: Session, inv: Investigation, user: AuthenticatedUser, eid: str, request_id: Optional[str]) -> None:
    assert_mutable(inv)
    entry = _get(db, inv, eid)
    db.delete(entry)
    _audit(db, inv, user.id, "chronology_delete", request_id, entry_id=eid, title=entry.title[:100])


def _span(e: ChronologyEntry) -> tuple[datetime, datetime]:
    s = _utc(e.starts_at)
    return s, _utc(e.ends_at) if e.ends_at else s


def analyse(entries: list[ChronologyEntry]) -> dict:
    """Conflicts, gaps and unsupported inferences for entries sorted by start."""
    conflicts = []
    for a, b in combinations(entries, 2):
        shared = sorted({x.casefold() for x in a.actors or []} & {x.casefold() for x in b.actors or []})
        if not shared or not a.location or not b.location or a.location.strip().casefold() == b.location.strip().casefold():
            continue
        (s1, e1), (s2, e2) = _span(a), _span(b)
        if s1 <= e2 and s2 <= e1:
            names = [next(x for x in a.actors if x.casefold() == k) for k in shared]
            kind = "contradiction" if a.certainty == b.certainty == "confirmed" else "tension"
            conflicts.append({"a_id": a.id, "b_id": b.id, "actors": names, "locations": [a.location, b.location], "kind": kind,
                              "message": f"{', '.join(names)} placed at {a.location} and at {b.location} at overlapping times."})
    gaps = []
    if len(entries) >= 3:
        latest_end = None
        for prev, nxt in zip(entries, entries[1:]):
            end = max(latest_end, _span(prev)[1]) if latest_end else _span(prev)[1]
            latest_end = end
            start = _span(nxt)[0]
            if start > end:
                gaps.append({"after_id": prev.id, "before_id": nxt.id, "from": end, "to": start,
                             "hours": round((start - end).total_seconds() / 3600, 1)})
        gaps = sorted(gaps, key=lambda g: -g["hours"])[:3]
    unsupported = [e.id for e in entries if e.certainty == "inferred" and not e.evidence_id]
    return {"conflicts": conflicts, "gaps": gaps, "unsupported": unsupported}


def chronology(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict:
    entries = list(db.scalars(select(ChronologyEntry).where(ChronologyEntry.investigation_id == inv.id)
                              .order_by(ChronologyEntry.starts_at, ChronologyEntry.created_at)))
    evidence = _visible_evidence(db, user, inv)
    analysis = analyse(entries)
    out = [{
        "id": e.id, "title": e.title, "detail": e.detail, "starts_at": _utc(e.starts_at), "ends_at": _utc(e.ends_at) if e.ends_at else None,
        "certainty": e.certainty, "actors": list(e.actors or []), "location": e.location,
        "evidence_id": e.evidence_id if e.evidence_id in evidence else None,
        "evidence_title": evidence[e.evidence_id].title if e.evidence_id in evidence else None,
        "evidence_hidden": bool(e.evidence_id and e.evidence_id not in evidence),
        "created_at": e.created_at,
    } for e in entries]
    span = {"from": out[0]["starts_at"], "to": max((x["ends_at"] or x["starts_at"]) for x in out)} if out else None
    return {"entries": out, **analysis, "span": span}
