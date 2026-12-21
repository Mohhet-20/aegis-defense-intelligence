"""Actor index: every person, vehicle or group named in a case chronology, across the cases the reader can open.

Names are matched without regard to case or surrounding spaces. For each actor: how many entries and cases
mention them, when they were first and last placed, their most frequent places and the actors they most often
appear with. An actor's timeline merges their entries from every visible case and runs the chronology conflict
check across cases too: the same actor placed in two different places at overlapping times in two different
investigations is exactly what single-case review misses. Nothing is stored.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.investigation import Investigation
from app.models.tradecraft import ChronologyEntry
from app.services import chronology_service, investigation_service
from app.services.workspace_errors import invalid

MAX_ACTORS = 300


def _visible_cases(db: Session, user: AuthenticatedUser) -> dict[str, Investigation]:
    stmt = investigation_service.list_investigations_query(user.organization_id, user=user).order_by(None)
    return {i.id: i for i in db.scalars(stmt)}


def _entries(db: Session, user: AuthenticatedUser) -> tuple[list[ChronologyEntry], dict[str, Investigation]]:
    cases = _visible_cases(db, user)
    if not cases:
        return [], cases
    rows = list(db.scalars(select(ChronologyEntry).where(ChronologyEntry.organization_id == user.organization_id,
                                                         ChronologyEntry.investigation_id.in_(list(cases)))
                           .order_by(ChronologyEntry.starts_at)))
    return rows, cases


def _spelling(counts: Counter) -> str:
    """The most used spelling; on a tie, one with capitals ("Red Van" over "red van")."""
    return max(counts.items(), key=lambda kv: (kv[1], kv[0] != kv[0].lower(), kv[0]))[0] if counts else ""


def _utc(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def index(db: Session, user: AuthenticatedUser, q: str = "") -> dict:
    rows, cases = _entries(db, user)
    q = (q or "").strip().casefold()
    by: dict[str, list[ChronologyEntry]] = defaultdict(list)
    spelling: dict[str, Counter] = defaultdict(Counter)
    for e in rows:
        for a in e.actors or []:
            k = a.strip().casefold()
            by[k].append(e)
            spelling[k][a.strip()] += 1
    actors = []
    for k, entries in by.items():
        if q and q not in k:
            continue
        name = _spelling(spelling[k])
        case_ids = list(dict.fromkeys(e.investigation_id for e in entries))
        places = Counter(e.location for e in entries if e.location)
        partners = Counter(other.strip() for e in entries for other in (e.actors or []) if other.strip().casefold() != k)
        actors.append({
            "key": k, "name": name, "entries": len(entries), "cases": [{"id": c, "title": cases[c].title} for c in case_ids],
            "first_seen": _utc(min(e.starts_at for e in entries)), "last_seen": _utc(max(e.ends_at or e.starts_at for e in entries)),
            "places": [p for p, _ in places.most_common(5)], "with": [p for p, _ in partners.most_common(5)],
        })
    actors.sort(key=lambda a: (-len(a["cases"]), -a["entries"], a["name"].lower()))
    return {"actors": actors[:MAX_ACTORS], "total": len(actors), "multi_case": sum(1 for a in actors if len(a["cases"]) > 1)}


def timeline(db: Session, user: AuthenticatedUser, name: str) -> dict:
    k = (name or "").strip().casefold()
    if not k:
        raise invalid("Give an actor's name.")
    rows, cases = _entries(db, user)
    mine = [e for e in rows if any(a.strip().casefold() == k for a in e.actors or [])]
    analysis = chronology_service.analyse(mine)
    conflicts = [c for c in analysis["conflicts"] if k in {a.casefold() for a in c["actors"]}]
    by_id = {e.id: e for e in mine}
    for c in conflicts:
        c["cross_case"] = by_id[c["a_id"]].investigation_id != by_id[c["b_id"]].investigation_id
    return {
        "name": _spelling(Counter(a.strip() for e in mine for a in e.actors if a.strip().casefold() == k)) or name.strip(),
        "entries": [{"id": e.id, "investigation_id": e.investigation_id, "investigation_title": cases[e.investigation_id].title,
                     "title": e.title, "starts_at": _utc(e.starts_at), "ends_at": _utc(e.ends_at) if e.ends_at else None,
                     "certainty": e.certainty, "location": e.location, "actors": list(e.actors or [])} for e in mine],
        "conflicts": conflicts,
    }
