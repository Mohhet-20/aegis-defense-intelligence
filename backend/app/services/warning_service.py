"""Indicators & warnings: warning problems, their indicators, and the computed warning level.

Warning level of a problem = the weighted share of its indicators that have been seen, where an indicator
counts 0 when not observed, ½ when possible, and 1 when observed or confirmed, times its weight (1 minor,
2 significant, 3 critical):

    level % = 100 × Σ weight × factor / Σ weight

0–19 % low, 20–44 % elevated, 45–69 % high, 70 % and above critical. A confirmed critical indicator
lifts the level to at least "high" whatever the share. The trend compares today's level with the level
seven days ago, rebuilt from the status-change events.

Organization-wide; reading needs `investigation:read`, changes `investigation:manage`. Every change is
audited and every status change is kept as an event with an optional note.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.investigation import Investigation
from app.models.user import User
from app.models.warning_intel import INDICATOR_STATUSES, WarningIndicator, WarningIndicatorEvent, WarningProblem
from app.services import audit_service, investigation_service
from app.services.workspace_errors import conflict, invalid, not_found

FACTOR = {"not_observed": 0.0, "possible": 0.5, "observed": 1.0, "confirmed": 1.0}
LEVELS = (("critical", 70), ("high", 45), ("elevated", 20), ("low", 0))
MAX_PROBLEMS = 50
MAX_INDICATORS = 60
TREND_DAYS = 7


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt):
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _audit(db: Session, user: AuthenticatedUser, action: str, problem_id: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"warning.{action}", actor_user_id=user.id, organization_id=user.organization_id,
                         target_type="warning_problem", target_id=problem_id, request_id=request_id, context_metadata=meta)


def _text(value: Optional[str], field: str, limit: int, required: bool = False) -> str:
    v = (value or "").strip()
    if required and not v:
        raise invalid(f"{field} is required.")
    if len(v) > limit:
        raise invalid(f"{field} is longer than {limit} characters.")
    return v


def level_of(indicators: list[tuple[int, str]]) -> dict:
    """[(weight, status)] -> {"percent", "level"}."""
    total = sum(w for w, _ in indicators)
    pct = round(100 * sum(w * FACTOR.get(s, 0) for w, s in indicators) / total) if total else 0
    level = next(name for name, floor in LEVELS if pct >= floor)
    if any(w >= 3 and s == "confirmed" for w, s in indicators) and level in ("low", "elevated"):
        level = "high"
    return {"percent": pct, "level": level}


def _status_at(ind: WarningIndicator, events: list[WarningIndicatorEvent], when: datetime) -> Optional[str]:
    """The indicator's status at `when`, or None if it did not exist yet."""
    if _aware(ind.created_at) > when:
        return None
    status = "not_observed"
    for e in events:  # oldest first
        if _aware(e.created_at) <= when:
            status = e.to_status
    return status


def _problem(db: Session, user: AuthenticatedUser, problem_id: str) -> WarningProblem:
    p = db.get(WarningProblem, problem_id)
    if p is None or p.organization_id != user.organization_id:
        raise not_found("Warning problem")
    return p


def _indicators(db: Session, problem_id: str) -> list[WarningIndicator]:
    return list(db.scalars(select(WarningIndicator).where(WarningIndicator.problem_id == problem_id)
                           .order_by(WarningIndicator.weight.desc(), WarningIndicator.created_at)))


def summarize(db: Session, problem: WarningProblem, now: Optional[datetime] = None) -> dict:
    now = now or _now()
    inds = _indicators(db, problem.id)
    events = list(db.scalars(select(WarningIndicatorEvent).where(WarningIndicatorEvent.indicator_id.in_([i.id for i in inds]))
                             .order_by(WarningIndicatorEvent.created_at))) if inds else []
    by_ind: dict[str, list] = {}
    for e in events:
        by_ind.setdefault(e.indicator_id, []).append(e)
    current = level_of([(i.weight, i.status) for i in inds])
    then = now - timedelta(days=TREND_DAYS)
    past_pairs = [(i.weight, s) for i in inds if (s := _status_at(i, by_ind.get(i.id, []), then)) is not None]
    past = level_of(past_pairs)
    counts = {s: 0 for s in INDICATOR_STATUSES}
    for i in inds:
        counts[i.status] = counts.get(i.status, 0) + 1
    last = max((_aware(e.created_at) for e in events), default=None)
    return {"id": problem.id, "title": problem.title, "description": problem.description, "indicator_count": len(inds),
            "counts": counts, "percent": current["percent"], "level": current["level"],
            "trend": current["percent"] - past["percent"], "last_change_at": last, "created_at": problem.created_at}


def list_problems(db: Session, user: AuthenticatedUser) -> list[dict]:
    problems = db.scalars(select(WarningProblem).where(WarningProblem.organization_id == user.organization_id)
                          .order_by(WarningProblem.title))
    out = [summarize(db, p) for p in problems]
    order = {name: i for i, (name, _) in enumerate(LEVELS)}
    out.sort(key=lambda s: (order[s["level"]], -s["percent"], s["title"].lower()))
    return out


def detail(db: Session, user: AuthenticatedUser, problem_id: str) -> dict:
    p = _problem(db, user, problem_id)
    inds = _indicators(db, p.id)
    visible_cases = {}
    case_ids = {i.investigation_id for i in inds if i.investigation_id}
    for inv in db.scalars(select(Investigation).where(Investigation.id.in_(case_ids))) if case_ids else []:
        if investigation_service.user_can_access(db, user, inv):
            visible_cases[inv.id] = inv.title
    events = list(db.scalars(select(WarningIndicatorEvent).where(WarningIndicatorEvent.indicator_id.in_([i.id for i in inds]))
                             .order_by(WarningIndicatorEvent.created_at.desc()).limit(50))) if inds else []
    names = {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(
        User.id.in_({e.user_id for e in events if e.user_id} | {i.changed_by_user_id for i in inds if i.changed_by_user_id})))}
    titles = {i.id: i.title for i in inds}
    return {
        **summarize(db, p),
        "indicators": [{
            "id": i.id, "title": i.title, "description": i.description, "weight": i.weight, "status": i.status,
            "investigation_id": i.investigation_id if i.investigation_id in visible_cases else None,
            "investigation_title": visible_cases.get(i.investigation_id or ""),
            "investigation_hidden": bool(i.investigation_id and i.investigation_id not in visible_cases),
            "changed_at": i.changed_at, "changed_by": names.get(i.changed_by_user_id or ""),
        } for i in inds],
        "events": [{"id": e.id, "indicator_id": e.indicator_id, "indicator_title": titles.get(e.indicator_id, ""),
                    "from_status": e.from_status, "to_status": e.to_status, "note": e.note,
                    "user_name": names.get(e.user_id or ""), "created_at": e.created_at} for e in events],
    }


def create_problem(db: Session, user: AuthenticatedUser, *, title: str, description: str, request_id: Optional[str]) -> WarningProblem:
    n = len(list(db.scalars(select(WarningProblem.id).where(WarningProblem.organization_id == user.organization_id))))
    if n >= MAX_PROBLEMS:
        raise conflict(f"At most {MAX_PROBLEMS} warning problems per organization.")
    p = WarningProblem(organization_id=user.organization_id, title=_text(title, "Title", 200, True),
                       description=_text(description, "Description", 2000), created_by_user_id=user.id)
    db.add(p)
    db.flush()
    _audit(db, user, "problem_create", p.id, request_id)
    return p


def update_problem(db: Session, user: AuthenticatedUser, problem_id: str, *, fields: dict, request_id: Optional[str]) -> WarningProblem:
    p = _problem(db, user, problem_id)
    if fields.get("title") is not None:
        p.title = _text(fields["title"], "Title", 200, True)
    if fields.get("description") is not None:
        p.description = _text(fields["description"], "Description", 2000)
    _audit(db, user, "problem_update", p.id, request_id, fields=sorted(fields))
    db.flush()
    return p


def delete_problem(db: Session, user: AuthenticatedUser, problem_id: str, *, request_id: Optional[str]) -> None:
    p = _problem(db, user, problem_id)
    _audit(db, user, "problem_delete", p.id, request_id, title=p.title)
    for ind in _indicators(db, p.id):
        for e in db.scalars(select(WarningIndicatorEvent).where(WarningIndicatorEvent.indicator_id == ind.id)):
            db.delete(e)
        db.delete(ind)
    db.delete(p)
    db.flush()


def _case_for(db: Session, user: AuthenticatedUser, investigation_id: Optional[str]) -> Optional[str]:
    if not investigation_id:
        return None
    inv = db.get(Investigation, investigation_id)
    if inv is None or not investigation_service.user_can_access(db, user, inv):
        raise not_found("Investigation")
    return inv.id


def _indicator(db: Session, p: WarningProblem, indicator_id: str) -> WarningIndicator:
    i = db.get(WarningIndicator, indicator_id)
    if i is None or i.problem_id != p.id:
        raise not_found("Indicator")
    return i


def _check_status(status: str) -> str:
    if status not in INDICATOR_STATUSES:
        raise invalid(f"Status must be one of: {', '.join(INDICATOR_STATUSES)}.")
    return status


def _check_weight(weight: int) -> int:
    if weight not in (1, 2, 3):
        raise invalid("Weight must be 1 (minor), 2 (significant) or 3 (critical).")
    return weight


def add_indicator(db: Session, user: AuthenticatedUser, problem_id: str, *, title: str, description: str, weight: int,
                  status: str, investigation_id: Optional[str], request_id: Optional[str]) -> WarningIndicator:
    p = _problem(db, user, problem_id)
    if len(_indicators(db, p.id)) >= MAX_INDICATORS:
        raise conflict(f"At most {MAX_INDICATORS} indicators per warning problem.")
    i = WarningIndicator(organization_id=p.organization_id, problem_id=p.id, title=_text(title, "Title", 300, True),
                         description=_text(description, "Description", 2000), weight=_check_weight(weight),
                         status=_check_status(status), investigation_id=_case_for(db, user, investigation_id))
    db.add(i)
    db.flush()
    if i.status != "not_observed":
        i.changed_at, i.changed_by_user_id = _now(), user.id
        db.add(WarningIndicatorEvent(organization_id=p.organization_id, indicator_id=i.id, from_status="not_observed",
                                     to_status=i.status, note="Added with this status", user_id=user.id))
    _audit(db, user, "indicator_add", p.id, request_id, indicator_id=i.id, status=i.status)
    db.flush()
    return i


def update_indicator(db: Session, user: AuthenticatedUser, problem_id: str, indicator_id: str, *, fields: dict,
                     request_id: Optional[str]) -> WarningIndicator:
    p = _problem(db, user, problem_id)
    i = _indicator(db, p, indicator_id)
    if fields.get("title") is not None:
        i.title = _text(fields["title"], "Title", 300, True)
    if fields.get("description") is not None:
        i.description = _text(fields["description"], "Description", 2000)
    if fields.get("weight") is not None:
        i.weight = _check_weight(fields["weight"])
    if "investigation_id" in fields:
        i.investigation_id = _case_for(db, user, fields["investigation_id"])
    _audit(db, user, "indicator_update", p.id, request_id, indicator_id=i.id, fields=sorted(fields))
    db.flush()
    return i


def set_status(db: Session, user: AuthenticatedUser, problem_id: str, indicator_id: str, *, status: str, note: str,
               request_id: Optional[str]) -> WarningIndicator:
    p = _problem(db, user, problem_id)
    i = _indicator(db, p, indicator_id)
    status = _check_status(status)
    if status == i.status:
        return i
    db.add(WarningIndicatorEvent(organization_id=p.organization_id, indicator_id=i.id, from_status=i.status, to_status=status,
                                 note=_text(note, "Note", 1000), user_id=user.id))
    before = i.status
    i.status, i.changed_at, i.changed_by_user_id = status, _now(), user.id
    _audit(db, user, "indicator_status", p.id, request_id, indicator_id=i.id, before=before, after=status)
    db.flush()
    return i


def delete_indicator(db: Session, user: AuthenticatedUser, problem_id: str, indicator_id: str, *, request_id: Optional[str]) -> None:
    p = _problem(db, user, problem_id)
    i = _indicator(db, p, indicator_id)
    for e in db.scalars(select(WarningIndicatorEvent).where(WarningIndicatorEvent.indicator_id == i.id)):
        db.delete(e)
    _audit(db, user, "indicator_delete", p.id, request_id, indicator_id=i.id, title=i.title)
    db.delete(i)
    db.flush()
