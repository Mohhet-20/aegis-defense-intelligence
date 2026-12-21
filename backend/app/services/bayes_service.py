"""Bayesian evidence ledger on a key judgment. See app/models/bayes_chains.py.

Start from the judgment's first estimate (its prior), then for each piece of evidence multiply the odds by the
likelihood ratio p_if_true / p_if_false. Probabilities are 1-99, so no ratio is zero or infinite.

- Diagnosticity: |log10 LR|. Under 0.1 (LR within about 0.8-1.25) the item barely separates true from false:
  it is flagged non-diagnostic, however much it feels relevant.
- Gap: the probability the weighed evidence implies, minus the judgment's current stated probability. A gap of
  15 points or more is flagged: either the weights or the estimate deserve another look.
"""
from __future__ import annotations

import math
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.bayes_chains import BayesEntry
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.tradecraft import KeyJudgment
from app.models.user import User
from app.services import audit_service, evidence_registry_service as registry
from app.services.investigation_service import assert_mutable
from app.services.judgment_service import term_for
from app.services.workspace_errors import conflict, invalid, not_found

MAX_ENTRIES = 40
NON_DIAGNOSTIC = 0.1
GAP_FLAG = 15


def _judgment(db: Session, inv: Investigation, jid: str) -> KeyJudgment:
    j = db.get(KeyJudgment, jid)
    if j is None or j.investigation_id != inv.id:
        raise not_found("Judgment")
    return j


def prior_of(j: KeyJudgment) -> int:
    revs = list(j.revisions or [])
    return int(revs[0]["probability"]) if revs and revs[0].get("probability") else j.probability


def chain(prior: int, ratios: list[tuple[int, int]]) -> list[dict]:
    """Posterior after each (p_if_true, p_if_false) step, from a prior in percent."""
    odds = prior / (100 - prior)
    out = []
    for pt, pf in ratios:
        lr = pt / pf
        before = 100 * odds / (1 + odds)
        odds *= lr
        after = 100 * odds / (1 + odds)
        d = math.log10(lr)
        out.append({"lr": round(lr, 2), "diagnosticity": round(abs(d), 2), "before": round(before, 1), "after": round(after, 1),
                    "direction": "neutral" if abs(d) < NON_DIAGNOSTIC else "supports" if d > 0 else "undermines",
                    "non_diagnostic": abs(d) < NON_DIAGNOSTIC})
    return out


def ledger(db: Session, user: AuthenticatedUser, inv: Investigation, jid: str) -> dict:
    j = _judgment(db, inv, jid)
    rows = list(db.scalars(select(BayesEntry).where(BayesEntry.judgment_id == j.id).order_by(BayesEntry.created_at)))
    prior = prior_of(j)
    steps = chain(prior, [(r.p_if_true, r.p_if_false) for r in rows])
    ev_ids = [r.evidence_id for r in rows if r.evidence_id]
    evs = {e.id: e for e in db.scalars(select(Evidence).where(Evidence.id.in_(ev_ids)))} if ev_ids else {}
    uids = {r.author_user_id for r in rows if r.author_user_id}
    names = {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(uids)))} if uids else {}
    entries = []
    for r, s in zip(rows, steps):
        e = evs.get(r.evidence_id or "")
        seen = e is not None and registry.evidence_visible(user, e)
        entries.append({"id": r.id, "label": r.label, "evidence_id": r.evidence_id if seen else None, "evidence_title": e.title if seen else None,
                        "p_if_true": r.p_if_true, "p_if_false": r.p_if_false, "note": r.note, "author_name": names.get(r.author_user_id or ""),
                        "created_at": r.created_at, **s})
    implied = steps[-1]["after"] if steps else float(prior)
    gap = round(implied - j.probability, 1)
    top = max(entries, key=lambda e: e["diagnosticity"]) if entries else None
    return {"judgment_id": j.id, "statement": j.statement, "status": j.status, "prior": prior, "stated": j.probability,
            "stated_term": term_for(j.probability), "implied": implied, "implied_term": term_for(min(99, max(1, round(implied)))),
            "gap": gap, "gap_flag": bool(entries) and abs(gap) >= GAP_FLAG, "entries": entries,
            "most_diagnostic": top["id"] if top and not top["non_diagnostic"] else None,
            "non_diagnostic": sum(1 for e in entries if e["non_diagnostic"])}


def _pct(v, field: str) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 99:
        raise invalid(f"{field} is a whole percentage from 1 to 99.")
    return v


def add(db: Session, user: AuthenticatedUser, inv: Investigation, jid: str, *, label: str, evidence_id: Optional[str], p_if_true: int,
        p_if_false: int, note: str, request_id: Optional[str]) -> BayesEntry:
    assert_mutable(inv)
    j = _judgment(db, inv, jid)
    if j.status != "open":
        raise conflict("Only an open judgment can be weighed.")
    if len(list(db.scalars(select(BayesEntry.id).where(BayesEntry.judgment_id == j.id)))) >= MAX_ENTRIES:
        raise conflict(f"A judgment holds at most {MAX_ENTRIES} ledger entries.")
    ev = registry.get_evidence_for_user(db, user, evidence_id) if evidence_id else None
    label = (label or "").strip() or (ev.title if ev else "")
    if not label:
        raise invalid("Name the evidence, or choose an evidence item.")
    if len(label) > 300 or len((note or "").strip()) > 1000:
        raise invalid("Label or note is too long.")
    r = BayesEntry(organization_id=inv.organization_id, judgment_id=j.id, evidence_id=ev.id if ev else None, label=label,
                   p_if_true=_pct(p_if_true, "If true"), p_if_false=_pct(p_if_false, "If false"), note=(note or "").strip(),
                   author_user_id=user.id)
    db.add(r)
    db.flush()
    audit_service.record(db, action="judgment.bayes_add", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type="key_judgment", target_id=j.id, request_id=request_id,
                         context_metadata={"investigation_id": inv.id, "entry_id": r.id, "lr": round(r.p_if_true / r.p_if_false, 2)})
    return r


def delete(db: Session, user: AuthenticatedUser, inv: Investigation, jid: str, entry_id: str, request_id: Optional[str]) -> None:
    assert_mutable(inv)
    j = _judgment(db, inv, jid)
    r = db.get(BayesEntry, entry_id)
    if r is None or r.judgment_id != j.id:
        raise not_found("Ledger entry")
    if j.status != "open":
        raise conflict("Only an open judgment's ledger can change.")
    audit_service.record(db, action="judgment.bayes_delete", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type="key_judgment", target_id=j.id, request_id=request_id,
                         context_metadata={"investigation_id": inv.id, "entry_id": r.id})
    db.delete(r)
    db.flush()
