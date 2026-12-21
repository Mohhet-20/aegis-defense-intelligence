"""Pre-mortem and alternative futures on a case. See app/models/foresight.py.

Pre-mortem scoring: risk = likelihood x impact (1-9); 6 or more is high. The summary gives a 3x3 grid of
open-cause counts, the categories most causes fall in, and the high-risk causes with no mitigation yet.

Scenario matrix: positions are x, y in -100..100; the quadrant is taken from the signs (0 counts as high).
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.foresight import CAUSE_CATEGORIES, CAUSE_STATUSES, QUADRANTS, PremortemCause, ScenarioMatrix
from app.models.investigation import Investigation
from app.models.user import User
from app.models.warning_intel import WarningIndicator
from app.services import audit_service, warning_service
from app.services.investigation_service import assert_mutable
from app.services.workspace_errors import conflict, invalid, not_found

MAX_CAUSES = 60
MAX_MATRICES = 5
MAX_POSITIONS = 100
MAX_SIGNPOSTS = 8
HIGH = 6


def _audit(db: Session, user: AuthenticatedUser, inv: Investigation, action: str, target_type: str, target_id: str,
           request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"foresight.{action}", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type=target_type, target_id=target_id, request_id=request_id,
                         context_metadata={"investigation_id": inv.id, **meta})


def _text(value: Optional[str], field: str, limit: int, required: bool = False) -> str:
    v = (value or "").strip()
    if required and not v:
        raise invalid(f"{field} is required.")
    if len(v) > limit:
        raise invalid(f"{field} is longer than {limit} characters.")
    return v


def _names(db: Session, ids: Iterable[Optional[str]]) -> dict[str, str]:
    ids = {i for i in ids if i}
    return {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def _scale(v, field: str) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 3:
        raise invalid(f"{field} is 1 (low), 2 (medium) or 3 (high).")
    return v


# ---- pre-mortem --------------------------------------------------------------------------------

def _causes(db: Session, inv: Investigation) -> list[PremortemCause]:
    return list(db.scalars(select(PremortemCause).where(PremortemCause.investigation_id == inv.id).order_by(PremortemCause.created_at)))


def premortem_summary(causes: list[dict]) -> dict:
    live = [c for c in causes if c["status"] == "open"]
    grid = [[0, 0, 0] for _ in range(3)]  # grid[likelihood-1][impact-1]
    for c in live:
        grid[c["likelihood"] - 1][c["impact"] - 1] += 1
    cats = Counter(c["category"] for c in live)
    return {
        "grid": grid, "open": len(live), "mitigated": sum(1 for c in causes if c["status"] == "mitigated"),
        "dismissed": sum(1 for c in causes if c["status"] == "dismissed"),
        "high": sum(1 for c in live if c["risk"] >= HIGH),
        "unmitigated_high": sum(1 for c in live if c["risk"] >= HIGH and not c["mitigation"]),
        "watched": sum(1 for c in causes if c["indicator_id"]),
        "categories": [{"category": k, "count": n} for k, n in cats.most_common()],
    }


def _cause_out(c: PremortemCause, names: dict[str, str], indicators: dict[str, WarningIndicator]) -> dict:
    ind = indicators.get(c.indicator_id or "")
    return {"id": c.id, "text": c.text, "category": c.category, "likelihood": c.likelihood, "impact": c.impact,
            "risk": c.likelihood * c.impact, "mitigation": c.mitigation, "signpost": c.signpost, "status": c.status,
            "indicator_id": c.indicator_id if ind else None,
            "indicator": {"id": ind.id, "problem_id": ind.problem_id, "status": ind.status} if ind else None,
            "author_name": names.get(c.author_user_id or ""), "created_at": c.created_at, "updated_at": c.updated_at}


def premortem(db: Session, inv: Investigation) -> dict:
    rows = _causes(db, inv)
    names = _names(db, [c.author_user_id for c in rows])
    ids = [c.indicator_id for c in rows if c.indicator_id]
    inds = {i.id: i for i in db.scalars(select(WarningIndicator).where(WarningIndicator.id.in_(ids)))} if ids else {}
    out = [_cause_out(c, names, inds) for c in rows]
    out.sort(key=lambda c: (c["status"] != "open", -c["risk"], c["created_at"]))
    return {"causes": out, "summary": premortem_summary(out), "categories": list(CAUSE_CATEGORIES)}


def _get_cause(db: Session, inv: Investigation, cid: str) -> PremortemCause:
    c = db.get(PremortemCause, cid)
    if c is None or c.investigation_id != inv.id:
        raise not_found("Cause")
    return c


def _category(v: str) -> str:
    if v not in CAUSE_CATEGORIES:
        raise invalid(f"Category must be one of: {', '.join(CAUSE_CATEGORIES)}.")
    return v


def add_cause(db: Session, user: AuthenticatedUser, inv: Investigation, *, text: str, category: str, likelihood: int, impact: int,
              mitigation: str, signpost: str, request_id: Optional[str]) -> PremortemCause:
    assert_mutable(inv)
    if len(_causes(db, inv)) >= MAX_CAUSES:
        raise conflict(f"A case holds at most {MAX_CAUSES} pre-mortem causes.")
    c = PremortemCause(organization_id=inv.organization_id, investigation_id=inv.id, text=_text(text, "Cause", 1000, True),
                       category=_category(category), likelihood=_scale(likelihood, "Likelihood"), impact=_scale(impact, "Impact"),
                       mitigation=_text(mitigation, "Mitigation", 1000), signpost=_text(signpost, "Signpost", 500), status="open",
                       author_user_id=user.id)
    db.add(c)
    db.flush()
    _audit(db, user, inv, "cause_add", "premortem_cause", c.id, request_id, risk=c.likelihood * c.impact)
    return c


def update_cause(db: Session, user: AuthenticatedUser, inv: Investigation, cid: str, fields: dict, request_id: Optional[str]) -> PremortemCause:
    assert_mutable(inv)
    c = _get_cause(db, inv, cid)
    if "text" in fields and fields["text"] is not None:
        c.text = _text(fields["text"], "Cause", 1000, True)
    if fields.get("category") is not None:
        c.category = _category(fields["category"])
    if fields.get("likelihood") is not None:
        c.likelihood = _scale(fields["likelihood"], "Likelihood")
    if fields.get("impact") is not None:
        c.impact = _scale(fields["impact"], "Impact")
    if fields.get("mitigation") is not None:
        c.mitigation = _text(fields["mitigation"], "Mitigation", 1000)
    if fields.get("signpost") is not None:
        c.signpost = _text(fields["signpost"], "Signpost", 500)
    if fields.get("status") is not None:
        if fields["status"] not in CAUSE_STATUSES:
            raise invalid(f"Status must be one of: {', '.join(CAUSE_STATUSES)}.")
        if fields["status"] == "mitigated" and not c.mitigation:
            raise invalid("Say how it was mitigated before marking it mitigated.")
        c.status = fields["status"]
    db.flush()
    _audit(db, user, inv, "cause_update", "premortem_cause", c.id, request_id, fields=sorted(k for k, v in fields.items() if v is not None))
    return c


def delete_cause(db: Session, user: AuthenticatedUser, inv: Investigation, cid: str, request_id: Optional[str]) -> None:
    assert_mutable(inv)
    c = _get_cause(db, inv, cid)
    _audit(db, user, inv, "cause_delete", "premortem_cause", c.id, request_id)
    db.delete(c)
    db.flush()


def watch_cause(db: Session, user: AuthenticatedUser, inv: Investigation, cid: str, *, problem_id: str, weight: int,
                request_id: Optional[str]) -> PremortemCause:
    """Put the cause's signpost on a warning problem as an indicator linked to this case."""
    assert_mutable(inv)
    c = _get_cause(db, inv, cid)
    if c.indicator_id and db.get(WarningIndicator, c.indicator_id) is not None:
        raise conflict("This cause is already watched.")
    if not c.signpost:
        raise invalid("Write a signpost first: what would show this is happening?")
    ind = warning_service.add_indicator(db, user, problem_id, title=c.signpost[:300], description=f"Pre-mortem: {c.text}"[:2000],
                                        weight=weight, status="not_observed", investigation_id=inv.id, request_id=request_id)
    c.indicator_id = ind.id
    db.flush()
    _audit(db, user, inv, "cause_watch", "premortem_cause", c.id, request_id, indicator_id=ind.id, problem_id=problem_id)
    return c


# ---- scenario matrix ---------------------------------------------------------------------------

def quadrant_of(x: float, y: float) -> str:
    return f"{'high' if x >= 0 else 'low'}_{'high' if y >= 0 else 'low'}"


def _clean_quadrants(q: Optional[dict]) -> dict:
    q = q or {}
    if set(q) - set(QUADRANTS):
        raise invalid(f"Quadrants are: {', '.join(QUADRANTS)}.")
    out = {}
    for k in QUADRANTS:
        v = q.get(k) or {}
        signposts = [s.strip() for s in (v.get("signposts") or []) if isinstance(s, str) and s.strip()]
        if len(signposts) > MAX_SIGNPOSTS:
            raise invalid(f"At most {MAX_SIGNPOSTS} signposts per future.")
        if any(len(s) > 300 for s in signposts):
            raise invalid("A signpost is longer than 300 characters.")
        out[k] = {"title": _text(v.get("title"), "Future title", 120), "narrative": _text(v.get("narrative"), "Narrative", 3000),
                  "signposts": signposts}
    return out


def _matrix_out(m: ScenarioMatrix, names: dict[str, str]) -> dict:
    traj = list(m.trajectory or [])
    now = traj[-1] if traj else None
    prev = traj[-2] if len(traj) > 1 else None
    drift = None
    if now and prev:
        dist = math.hypot(now["x"] - prev["x"], now["y"] - prev["y"])
        drift = {"distance": round(dist), "from_quadrant": quadrant_of(prev["x"], prev["y"]), "to_quadrant": quadrant_of(now["x"], now["y"]),
                 "crossed": quadrant_of(prev["x"], prev["y"]) != quadrant_of(now["x"], now["y"])}
    return {"id": m.id, "investigation_id": m.investigation_id, "focal_question": m.focal_question,
            "x": {"name": m.x_name, "low": m.x_low, "high": m.x_high}, "y": {"name": m.y_name, "low": m.y_low, "high": m.y_high},
            "quadrants": _clean_quadrants(m.quadrants),
            "trajectory": [{**p, "quadrant": quadrant_of(p["x"], p["y"]), "by_name": names.get(p.get("by") or "", "Former member")} for p in traj],
            "current": quadrant_of(now["x"], now["y"]) if now else None, "drift": drift,
            "author_name": names.get(m.author_user_id or ""), "created_at": m.created_at, "updated_at": m.updated_at}


def matrices(db: Session, inv: Investigation) -> list[dict]:
    rows = list(db.scalars(select(ScenarioMatrix).where(ScenarioMatrix.investigation_id == inv.id).order_by(ScenarioMatrix.created_at)))
    names = _names(db, [m.author_user_id for m in rows] + [p.get("by") for m in rows for p in (m.trajectory or [])])
    return [_matrix_out(m, names) for m in rows]


def _get_matrix(db: Session, inv: Investigation, mid: str) -> ScenarioMatrix:
    m = db.get(ScenarioMatrix, mid)
    if m is None or m.investigation_id != inv.id:
        raise not_found("Scenario matrix")
    return m


def _axis(a: dict, which: str) -> tuple[str, str, str]:
    a = a or {}
    return (_text(a.get("name"), f"{which} axis name", 120, True), _text(a.get("low"), f"{which} axis low end", 120, True),
            _text(a.get("high"), f"{which} axis high end", 120, True))


def create_matrix(db: Session, user: AuthenticatedUser, inv: Investigation, *, focal_question: str, x: dict, y: dict,
                  quadrants: Optional[dict], request_id: Optional[str]) -> ScenarioMatrix:
    assert_mutable(inv)
    if len(list(db.scalars(select(ScenarioMatrix.id).where(ScenarioMatrix.investigation_id == inv.id)))) >= MAX_MATRICES:
        raise conflict(f"A case holds at most {MAX_MATRICES} scenario matrices.")
    xn, xl, xh = _axis(x, "Horizontal")
    yn, yl, yh = _axis(y, "Vertical")
    if xn.lower() == yn.lower():
        raise invalid("The two axes must be different uncertainties.")
    m = ScenarioMatrix(organization_id=inv.organization_id, investigation_id=inv.id, focal_question=_text(focal_question, "Focal question", 500, True),
                       x_name=xn, x_low=xl, x_high=xh, y_name=yn, y_low=yl, y_high=yh, quadrants=_clean_quadrants(quadrants),
                       trajectory=[], author_user_id=user.id)
    db.add(m)
    db.flush()
    _audit(db, user, inv, "matrix_create", "scenario_matrix", m.id, request_id)
    return m


def update_matrix(db: Session, user: AuthenticatedUser, inv: Investigation, mid: str, fields: dict, request_id: Optional[str]) -> ScenarioMatrix:
    assert_mutable(inv)
    m = _get_matrix(db, inv, mid)
    if fields.get("focal_question") is not None:
        m.focal_question = _text(fields["focal_question"], "Focal question", 500, True)
    if fields.get("x") is not None:
        m.x_name, m.x_low, m.x_high = _axis(fields["x"], "Horizontal")
    if fields.get("y") is not None:
        m.y_name, m.y_low, m.y_high = _axis(fields["y"], "Vertical")
    if m.x_name.lower() == m.y_name.lower():
        raise invalid("The two axes must be different uncertainties.")
    if fields.get("quadrants") is not None:
        merged = {**_clean_quadrants(m.quadrants), **{k: v for k, v in fields["quadrants"].items()}}
        m.quadrants = _clean_quadrants(merged)
    db.flush()
    _audit(db, user, inv, "matrix_update", "scenario_matrix", m.id, request_id)
    return m


def add_position(db: Session, user: AuthenticatedUser, inv: Investigation, mid: str, *, x: int, y: int, note: str,
                 request_id: Optional[str]) -> ScenarioMatrix:
    assert_mutable(inv)
    m = _get_matrix(db, inv, mid)
    for v, n in ((x, "x"), (y, "y")):
        if not isinstance(v, int) or isinstance(v, bool) or not -100 <= v <= 100:
            raise invalid(f"{n} is a whole number from -100 to 100.")
    traj = list(m.trajectory or [])
    if len(traj) >= MAX_POSITIONS:
        raise conflict(f"A matrix keeps at most {MAX_POSITIONS} positions.")
    note = _text(note, "Note", 500, True)  # a move without a reason is not analysis
    traj.append({"x": x, "y": y, "note": note, "at": datetime.now(timezone.utc).isoformat(), "by": user.id})
    m.trajectory = traj
    db.flush()
    _audit(db, user, inv, "matrix_position", "scenario_matrix", m.id, request_id, x=x, y=y, quadrant=quadrant_of(x, y))
    return m


def delete_matrix(db: Session, user: AuthenticatedUser, inv: Investigation, mid: str, request_id: Optional[str]) -> None:
    assert_mutable(inv)
    m = _get_matrix(db, inv, mid)
    _audit(db, user, inv, "matrix_delete", "scenario_matrix", m.id, request_id)
    db.delete(m)
    db.flush()


def one_matrix(db: Session, inv: Investigation, mid: str) -> dict:
    m = _get_matrix(db, inv, mid)
    names = _names(db, [m.author_user_id] + [p.get("by") for p in (m.trajectory or [])])
    return _matrix_out(m, names)
