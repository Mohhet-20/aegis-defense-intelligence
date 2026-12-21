"""Deception detection check (MOM, POP, MOSES, EVE) for a case.

Twelve questions in four groups, each answered *yes*, *partly*, *no* or *unknown*. "Yes" points toward
deception (2 points), "partly" and "unknown" count 1 (not knowing is itself a risk), "no" 0. The risk is the
share of the maximum, as a percentage: under 25 low, under 50 moderate, otherwise high. Each group gets its
own subtotal so the reader sees where the exposure lies.

Hints from the case accompany the questions where the platform knows something: evidence attributed to a
source whose track record is flagged or that has no credited reliability (manipulability), evidence graded as
not corroborated (single-source reporting), and graded 4–5 (doubtful or improbable). Hints never answer a
question. Each check is kept; the latest is the current view and the earlier ones show the trend.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.products import DeceptionCheck
from app.models.sources_review import IntelSource, SourceAttribution
from app.models.user import User
from app.services import audit_service, evidence_registry_service as registry, investigation_links_service as links
from app.services.investigation_service import assert_mutable
from app.services.source_registry_service import track_record
from app.services.workspace_errors import conflict, invalid

GROUPS = (
    ("mom", "Motive, opportunity and means", (
        ("motive", "Does an adversary have a reason to mislead us about this?"),
        ("opportunity", "Do they know, or could they learn, how we collect on this?"),
        ("means", "Could they plant, stage or alter what we collect?"),
    )),
    ("pop", "Past opposition practices", (
        ("history", "Have they used deception like this before?"),
        ("pattern", "Does what we see resemble their past deception?"),
    )),
    ("moses", "Manipulability of sources", (
        ("single_source", "Do the key points rest on a single source or channel?"),
        ("access", "Could a source be controlled, tasked or fed by the adversary?"),
        ("source_record", "Is a key source's track record weak or unknown?"),
    )),
    ("eve", "Evaluation of evidence", (
        ("too_good", "Is the information unusually convenient, complete or timely?"),
        ("inconsistent", "Does it conflict with other reporting?"),
        ("unverifiable", "Are key details impossible to check independently?"),
        ("missing", "Is something we would expect to see absent?"),
    )),
)
KEYS = tuple(q for _, _, qs in GROUPS for q, _ in qs)
POINTS = {"yes": 2, "partly": 1, "unknown": 1, "no": 0}
MAX_CHECKS = 50


def questions() -> list[dict]:
    return [{"key": g, "title": t, "questions": [{"key": k, "text": x} for k, x in qs]} for g, t, qs in GROUPS]


def level(risk: int) -> str:
    return "low" if risk < 25 else "moderate" if risk < 50 else "high"


def score(answers: dict) -> dict:
    groups = {}
    for g, _, qs in GROUPS:
        pts = sum(POINTS[answers[k]["answer"]] for k, _ in qs)
        groups[g] = round(100 * pts / (2 * len(qs)))
    total = round(100 * sum(POINTS[answers[k]["answer"]] for k in KEYS) / (2 * len(KEYS)))
    return {"risk": total, "level": level(total), "groups": groups}


def hints(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict[str, str]:
    ev = [r["row"] for r in links.effective_records(db, inv)
          if r["record_type"] == "evidence" and r["row"] is not None and registry.evidence_visible(user, r["row"])]
    out: dict[str, str] = {}
    if not ev:
        return out
    graded = [e for e in ev if e.info_credibility]
    uncorroborated = [e for e in graded if e.info_credibility not in ("1",)]
    doubtful = [e for e in graded if e.info_credibility in ("4", "5")]
    if graded:
        out["single_source"] = f"{len(uncorroborated)} of {len(graded)} graded evidence item(s) are not confirmed by another source (graded 2–6)."
    if doubtful:
        out["inconsistent"] = f"{len(doubtful)} evidence item(s) graded doubtful or improbable."
    atts = list(db.scalars(select(SourceAttribution).where(SourceAttribution.evidence_id.in_([e.id for e in ev]))))
    if atts:
        sources = {s.id: s for s in db.scalars(select(IntelSource).where(IntelSource.id.in_({a.source_id for a in atts})))}
        risky = []
        for s in sources.values():
            items = [a.evidence_id for a in db.scalars(select(SourceAttribution).where(SourceAttribution.source_id == s.id))]
            rec = track_record(s.stated_reliability, db.scalars(select(Evidence).where(Evidence.id.in_(items))))
            if rec["flag"] == "below_stated" or s.stated_reliability is None or s.status in ("under_review", "suspended"):
                risky.append(s.codename)
        if risky:
            out["source_record"] = f"Evidence comes from source(s) with a weak, unrated or questioned record: {', '.join(sorted(risky))}."
        if len(sources) == 1 and len(atts) == len(ev):
            only = f"Every evidence item comes from one source ({next(iter(sources.values())).codename})."
            out["single_source"] = f"{out['single_source']} {only}" if out.get("single_source") else only
    from app.services.reporting_chain_service import analyse  # local: avoids an import cycle at start-up
    chains = analyse(db, user, inv)
    if chains["apparent"] > 1 and chains["independent"] < chains["apparent"]:
        echo = f"Reporting chains: only {chains['independent']} independent origin(s) behind {chains['apparent']} evidence item(s)."
        out["single_source"] = f"{out['single_source']} {echo}" if out.get("single_source") else echo
    if chains["cycles"]:
        out["unverifiable"] = f"{len(chains['cycles'])} loop(s) of reports citing each other (circular reporting)."
    return out


def _names(db: Session, ids) -> dict[str, str]:
    ids = {i for i in ids if i}
    return {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def overview(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict:
    checks = list(db.scalars(select(DeceptionCheck).where(DeceptionCheck.investigation_id == inv.id).order_by(DeceptionCheck.created_at.desc())))
    names = _names(db, [c.assessed_by_user_id for c in checks])
    return {
        "groups": questions(), "hints": hints(db, user, inv),
        "checks": [{"id": c.id, "answers": c.answers, "summary": c.summary, "risk": c.risk, "level": level(c.risk),
                    "groups": score(c.answers)["groups"], "assessed_by_name": names.get(c.assessed_by_user_id or "", "Former member"),
                    "created_at": c.created_at} for c in checks],
    }


def record(db: Session, inv: Investigation, user: AuthenticatedUser, *, answers: dict, summary: str,
           request_id: Optional[str]) -> DeceptionCheck:
    assert_mutable(inv)
    if len(list(db.scalars(select(DeceptionCheck.id).where(DeceptionCheck.investigation_id == inv.id)))) >= MAX_CHECKS:
        raise conflict(f"A case holds at most {MAX_CHECKS} deception checks.")
    if set(answers) != set(KEYS):
        raise invalid("Answer every one of the twelve questions.")
    clean = {}
    for k in KEYS:
        a = answers[k] or {}
        if a.get("answer") not in POINTS:
            raise invalid("Each answer is yes, partly, no or unknown.")
        note = (a.get("note") or "").strip()
        if len(note) > 1000:
            raise invalid("A note is longer than 1000 characters.")
        clean[k] = {"answer": a["answer"], "note": note}
    summary = (summary or "").strip()
    if len(summary) > 2000:
        raise invalid("The summary is longer than 2000 characters.")
    s = score(clean)
    c = DeceptionCheck(organization_id=inv.organization_id, investigation_id=inv.id, answers=clean, summary=summary, risk=s["risk"],
                       assessed_by_user_id=user.id)
    db.add(c)
    db.flush()
    audit_service.record(db, action="investigation.deception_check", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id,
                         context_metadata={"check_id": c.id, "risk": s["risk"], "level": s["level"]})
    return c
