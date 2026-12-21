"""Key judgments and analyst calibration.

A key judgment states what the analyst thinks is true or will happen, with a probability (1–99%) and a
confidence level. While open it can be revised; every revision is kept, so the record shows how the estimate
moved. When the outcome is known, someone with `investigation:manage` resolves it as having happened or not,
with a note. Withdrawn judgments (overtaken, badly worded) do not count.

Calibration uses the latest probability of each resolved judgment:

- Brier score: the mean of (p - outcome)², 0 is perfect, 0.25 is what always saying 50% earns.
- Skill: 1 - Brier / Brier of always forecasting the observed base rate; above 0 beats that baseline.
- Overconfidence: fold each judgment onto the side it leaned to (p > 50% says "yes", p < 50% says "no"), then
  the mean stated certainty minus the share that came out that way, in percentage points; positive means the
  analyst was more sure than the results justified.
- Reliability bins: per probability decile, how many judgments, the mean stated probability and how often
  they happened. A calibrated analyst's points lie on the diagonal.

Statements are listed only for cases the reader can open; calibration numbers cover every resolved judgment
in the organization (they reveal no case content).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.investigation import Investigation
from app.models.tradecraft import JUDGMENT_CONFIDENCE, KeyJudgment
from app.models.user import User
from app.services import audit_service, investigation_service
from app.services.estimative_language import BANDS
from app.services.investigation_service import assert_mutable
from app.services.workspace_errors import conflict, invalid, not_found

MAX_PER_CASE = 200
MIN_RELIABLE = 10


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


def _prob(p: int) -> int:
    if not isinstance(p, int) or isinstance(p, bool) or not 1 <= p <= 99:
        raise invalid("Probability must be a whole percentage from 1 to 99.")
    return p


def _conf(c: str) -> str:
    if c not in JUDGMENT_CONFIDENCE:
        raise invalid(f"Confidence must be one of {', '.join(JUDGMENT_CONFIDENCE)}.")
    return c


def term_for(p: int) -> str:
    """The ICD 203 term whose band holds `p` (a boundary value goes to the higher band)."""
    for name, lo, hi, _ in reversed(BANDS):
        if p >= lo:
            return name
    return BANDS[0][0]


def _names(db: Session, ids: Iterable[Optional[str]]) -> dict[str, str]:
    ids = {i for i in ids if i}
    return {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def serialize(db: Session, rows: list[KeyJudgment]) -> list[dict]:
    names = _names(db, [j.author_user_id for j in rows] + [j.resolved_by_user_id for j in rows])
    today = datetime.now(timezone.utc).date()
    return [{
        "id": j.id, "investigation_id": j.investigation_id, "statement": j.statement, "probability": j.probability,
        "term": term_for(j.probability), "confidence": j.confidence, "resolve_by": j.resolve_by, "status": j.status,
        "outcome": j.outcome, "outcome_note": j.outcome_note, "resolved_at": j.resolved_at,
        "resolved_by_name": names.get(j.resolved_by_user_id or ""), "author_user_id": j.author_user_id,
        "author_name": names.get(j.author_user_id or ""), "revisions": list(j.revisions or []),
        "overdue": bool(j.status == "open" and j.resolve_by and j.resolve_by < today),
        "brier": round((j.probability / 100 - (1 if j.outcome else 0)) ** 2, 4) if j.status == "resolved" else None,
        "created_at": j.created_at,
    } for j in rows]


def list_for_case(db: Session, inv: Investigation) -> list[dict]:
    rows = list(db.scalars(select(KeyJudgment).where(KeyJudgment.investigation_id == inv.id)
                           .order_by(KeyJudgment.created_at.desc()).limit(MAX_PER_CASE)))
    return serialize(db, rows)


def _get(db: Session, inv: Investigation, jid: str) -> KeyJudgment:
    j = db.get(KeyJudgment, jid)
    if j is None or j.investigation_id != inv.id:
        raise not_found("Judgment")
    return j


def _stamp(user: AuthenticatedUser, p: int, c: str, reason: str) -> dict:
    return {"probability": p, "confidence": c, "at": datetime.now(timezone.utc).isoformat(), "by": user.id, "reason": reason}


def create(db: Session, inv: Investigation, user: AuthenticatedUser, *, statement: str, probability: int, confidence: str,
           resolve_by: Optional[date], request_id: Optional[str]) -> KeyJudgment:
    assert_mutable(inv)
    count = len(list(db.scalars(select(KeyJudgment.id).where(KeyJudgment.investigation_id == inv.id))))
    if count >= MAX_PER_CASE:
        raise conflict(f"A case holds at most {MAX_PER_CASE} judgments.")
    p, c = _prob(probability), _conf(confidence)
    j = KeyJudgment(organization_id=inv.organization_id, investigation_id=inv.id, statement=_text(statement, "Statement", 1000, True),
                    probability=p, confidence=c, resolve_by=resolve_by, status="open", outcome_note="", author_user_id=user.id,
                    revisions=[_stamp(user, p, c, "First estimate")])
    db.add(j)
    db.flush()
    _audit(db, inv, user.id, "judgment_record", request_id, judgment_id=j.id, probability=p, confidence=c)
    return j


def revise(db: Session, inv: Investigation, user: AuthenticatedUser, jid: str, *, statement: Optional[str] = None,
           probability: Optional[int] = None, confidence: Optional[str] = None, resolve_by: Optional[date] = None,
           clear_resolve_by: bool = False, reason: str = "", request_id: Optional[str]) -> KeyJudgment:
    assert_mutable(inv)
    j = _get(db, inv, jid)
    if j.status != "open":
        raise conflict("Only an open judgment can be revised.")
    changed = {}
    if statement is not None:
        j.statement = _text(statement, "Statement", 1000, True)
        changed["statement"] = True
    p = _prob(probability) if probability is not None else j.probability
    c = _conf(confidence) if confidence is not None else j.confidence
    if (p, c) != (j.probability, j.confidence):
        changed.update(probability=[j.probability, p], confidence=[j.confidence, c])
        j.probability, j.confidence = p, c
        j.revisions = [*(j.revisions or []), _stamp(user, p, c, _text(reason, "Reason", 500))]
    if clear_resolve_by:
        j.resolve_by = None
        changed["resolve_by"] = None
    elif resolve_by is not None:
        j.resolve_by = resolve_by
        changed["resolve_by"] = resolve_by.isoformat()
    if not changed:
        raise invalid("Nothing to change.")
    _audit(db, inv, user.id, "judgment_revise", request_id, judgment_id=j.id, **{k: v for k, v in changed.items() if k != "statement"})
    return j


def resolve(db: Session, inv: Investigation, user: AuthenticatedUser, jid: str, *, outcome: bool, note: str,
            request_id: Optional[str]) -> KeyJudgment:
    assert_mutable(inv)
    j = _get(db, inv, jid)
    if j.status != "open":
        raise conflict("This judgment is already settled.")
    j.status, j.outcome, j.outcome_note = "resolved", bool(outcome), _text(note, "Note", 2000)
    j.resolved_at, j.resolved_by_user_id = datetime.now(timezone.utc), user.id
    _audit(db, inv, user.id, "judgment_resolve", request_id, judgment_id=j.id, outcome=j.outcome, probability=j.probability)
    return j


def withdraw(db: Session, inv: Investigation, user: AuthenticatedUser, jid: str, *, reason: str, request_id: Optional[str]) -> KeyJudgment:
    assert_mutable(inv)
    j = _get(db, inv, jid)
    if j.status != "open":
        raise conflict("This judgment is already settled.")
    j.status, j.outcome_note = "withdrawn", _text(reason, "Reason", 2000, True)
    j.resolved_at, j.resolved_by_user_id = datetime.now(timezone.utc), user.id
    _audit(db, inv, user.id, "judgment_withdraw", request_id, judgment_id=j.id)
    return j


# ---- calibration -------------------------------------------------------------------------------

def score(pairs: list[tuple[int, bool]]) -> dict:
    """Brier, skill, overconfidence and reliability bins for (probability %, outcome) pairs."""
    n = len(pairs)
    bins = []
    for k in range(10):
        lo, hi = k * 10 + 1, (k + 1) * 10
        inside = [(p, o) for p, o in pairs if (lo <= p <= hi)]
        bins.append({"from": lo, "to": min(hi, 99), "n": len(inside),
                     "mean_probability": round(sum(p for p, _ in inside) / len(inside), 1) if inside else None,
                     "observed": round(100 * sum(1 for _, o in inside if o) / len(inside), 1) if inside else None})
    if n == 0:
        return {"n": 0, "brier": None, "skill": None, "base_rate": None, "overconfidence": None, "bins": bins, "reliable": False}
    brier = sum((p / 100 - (1 if o else 0)) ** 2 for p, o in pairs) / n
    base = sum(1 for _, o in pairs if o) / n
    ref = base * (1 - base)
    leaning = [(max(p, 100 - p), (o if p > 50 else not o)) for p, o in pairs if p != 50]
    over = (sum(q for q, _ in leaning) / len(leaning) - 100 * sum(1 for _, h in leaning if h) / len(leaning)) if leaning else None
    return {"n": n, "brier": round(brier, 4), "skill": round(1 - brier / ref, 3) if ref > 0 else None,
            "base_rate": round(100 * base, 1), "overconfidence": round(over, 1) if over is not None else None,
            "bins": bins, "reliable": n >= MIN_RELIABLE}


def calibration(db: Session, user: AuthenticatedUser) -> dict:
    rows = list(db.scalars(select(KeyJudgment).where(KeyJudgment.organization_id == user.organization_id,
                                                     KeyJudgment.status == "resolved")))
    by_author: dict[str, list[tuple[int, bool]]] = {}
    by_conf: dict[str, list[tuple[int, bool]]] = {c: [] for c in JUDGMENT_CONFIDENCE}
    for j in rows:
        pair = (j.probability, bool(j.outcome))
        by_author.setdefault(j.author_user_id or "", []).append(pair)
        by_conf.setdefault(j.confidence, []).append(pair)
    names = _names(db, by_author)
    people = []
    for uid, pairs in by_author.items():
        s = score(pairs)
        s.pop("bins")
        people.append({"user_id": uid or None, "name": names.get(uid, "Former member"), **s})
    people.sort(key=lambda x: (x["brier"] if x["brier"] is not None else 1, x["name"]))
    confidence = []
    for c in JUDGMENT_CONFIDENCE:
        s = score(by_conf[c])
        confidence.append({"confidence": c, "n": s["n"], "brier": s["brier"]})
    open_count = len(list(db.scalars(select(KeyJudgment.id).where(KeyJudgment.organization_id == user.organization_id,
                                                                  KeyJudgment.status == "open"))))
    return {"organization": score([(j.probability, bool(j.outcome)) for j in rows]),
            "mine": score(by_author.get(user.id, [])), "people": people, "by_confidence": confidence,
            "open": open_count, "min_reliable": MIN_RELIABLE}


def awaiting(db: Session, user: AuthenticatedUser, *, limit: int = 100) -> list[dict]:
    """Open judgments on cases the caller can see whose resolve-by date has come, oldest first."""
    today = datetime.now(timezone.utc).date()
    visible = investigation_service.list_investigations_query(user.organization_id, user=user).order_by(None).with_only_columns(Investigation.id)
    rows = list(db.scalars(select(KeyJudgment).where(KeyJudgment.organization_id == user.organization_id, KeyJudgment.status == "open",
                                                     KeyJudgment.resolve_by.is_not(None), KeyJudgment.resolve_by <= today,
                                                     KeyJudgment.investigation_id.in_(visible))
                           .order_by(KeyJudgment.resolve_by).limit(limit)))
    titles = {i.id: i.title for i in db.scalars(select(Investigation).where(Investigation.id.in_({j.investigation_id for j in rows})))} if rows else {}
    out = serialize(db, rows)
    for o in out:
        o["investigation_title"] = titles.get(o["investigation_id"], "")
    return out
