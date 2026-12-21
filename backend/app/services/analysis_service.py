"""Structured analytic techniques for an investigation: ACH, key assumptions, devil's-advocate
challenges, and source grading of evidence. See app/models/analysis.py.

ACH scoring follows Heuer's method: what matters is the evidence *against* a hypothesis. Each
inconsistent rating counts 1 and each very inconsistent rating 2, multiplied by the item's weight
(low 0.5, medium 1, high 2). The hypothesis with the least weighted inconsistency is the one the
evidence argues against least -- a prompt for judgment, never a verdict. An item rated the same way
against every hypothesis is not diagnostic: it does not help choose between them.

Every change is audited on the investigation (``investigation.ach_*``, ``investigation.assumption_*``,
``investigation.challenge_*``) and refused on an archived case.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Role
from app.models.analysis import (
    ACH_RATINGS, ASSUMPTION_STATUSES, CHALLENGE_OUTCOMES, CHALLENGE_TARGETS, HYPOTHESIS_STATUSES, ITEM_WEIGHTS,
    AchHypothesis, AchItem, AchRating, AnalyticChallenge, KeyAssumption,
)
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.models.user import User
from app.services import audit_service, collaboration_notice_service
from app.services.investigation_service import assert_mutable
from app.services.workspace_errors import conflict, forbidden, invalid, not_found

MAX_HYPOTHESES = 12
MAX_ITEMS = 60
MAX_ASSUMPTIONS = 40
WEIGHT_VALUE = {"low": 0.5, "medium": 1.0, "high": 2.0}
INCONSISTENCY = {"I": 1, "II": 2}
CONSISTENCY = {"C": 1, "CC": 2}
RELIABILITY = ("A", "B", "C", "D", "E", "F")
CREDIBILITY = ("1", "2", "3", "4", "5", "6")
RELIABILITY_LABEL = {"A": "Completely reliable", "B": "Usually reliable", "C": "Fairly reliable", "D": "Not usually reliable",
                     "E": "Unreliable", "F": "Reliability cannot be judged"}
CREDIBILITY_LABEL = {"1": "Confirmed by other sources", "2": "Probably true", "3": "Possibly true", "4": "Doubtful",
                     "5": "Improbable", "6": "Truth cannot be judged"}


def _audit(db: Session, inv: Investigation, user_id: str, action: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"investigation.{action}", actor_user_id=user_id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id, context_metadata=meta)


def _get(db: Session, model, inv: Investigation, obj_id: str, what: str):
    obj = db.get(model, obj_id)
    if obj is None or obj.investigation_id != inv.id:
        raise not_found(what)
    return obj


def _count(db: Session, model, inv: Investigation) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.investigation_id == inv.id)) or 0


def _choice(value: str, allowed: tuple, field: str) -> str:
    if value not in allowed:
        raise invalid(f"{field} must be one of {allowed}")
    return value


def _text(value: str, field: str, limit: int, required: bool = False) -> str:
    value = (value or "").strip()
    if required and not value:
        raise invalid(f"{field} must not be blank")
    if len(value) > limit:
        raise invalid(f"{field} must be at most {limit} characters")
    return value


# ---- ACH ---------------------------------------------------------------------------------------

def grade_of(ev: Optional[Evidence]) -> Optional[str]:
    if ev is None or not (ev.source_reliability or ev.info_credibility):
        return None
    return f"{ev.source_reliability or '?'}{ev.info_credibility or '?'}"


def matrix(db: Session, inv: Investigation) -> dict:
    hyps = list(db.scalars(select(AchHypothesis).where(AchHypothesis.investigation_id == inv.id)
                           .order_by(AchHypothesis.position, AchHypothesis.created_at)))
    items = list(db.scalars(select(AchItem).where(AchItem.investigation_id == inv.id).order_by(AchItem.position, AchItem.created_at)))
    ratings = list(db.scalars(select(AchRating).where(AchRating.investigation_id == inv.id)))
    by_item: dict[str, dict[str, str]] = {}
    for r in ratings:
        by_item.setdefault(r.item_id, {})[r.hypothesis_id] = r.rating
    evidence = {e.id: e for e in db.scalars(select(Evidence).where(Evidence.id.in_({i.evidence_id for i in items if i.evidence_id})))}

    scores = {h.id: {"inconsistency": 0.0, "consistency": 0.0, "inconsistent_items": 0, "rated": 0} for h in hyps}
    out_items, non_diagnostic, unrated = [], 0, 0
    for it in items:
        row = by_item.get(it.id, {})
        w = WEIGHT_VALUE.get(it.weight, 1.0)
        for h in hyps:
            rating = row.get(h.id)
            if rating is None:
                unrated += 1
                continue
            s = scores[h.id]
            s["rated"] += 1
            if rating in INCONSISTENCY:
                s["inconsistency"] += w * INCONSISTENCY[rating]
                s["inconsistent_items"] += 1
            s["consistency"] += w * CONSISTENCY.get(rating, 0)
        meaningful = [row[h.id] for h in hyps if row.get(h.id) not in (None, "NA")]
        diagnostic: Optional[bool] = None if len(meaningful) < 2 else len(set(meaningful)) > 1
        if diagnostic is False:
            non_diagnostic += 1
        ev = evidence.get(it.evidence_id) if it.evidence_id else None
        out_items.append({
            "id": it.id, "label": it.label, "evidence_id": it.evidence_id, "evidence_title": ev.title if ev else None,
            "evidence_grade": grade_of(ev), "weight": it.weight, "ratings": {h.id: row[h.id] for h in hyps if h.id in row},
            "diagnostic": diagnostic,
        })
    live = [h for h in hyps if h.status != "rejected"]
    ranked = sorted(live, key=lambda h: (scores[h.id]["inconsistency"], -scores[h.id]["consistency"], h.position))
    least = ranked[0].id if ranked and any(scores[h.id]["rated"] for h in ranked) else None
    if least and len(ranked) > 1 and scores[ranked[0].id]["inconsistency"] == scores[ranked[1].id]["inconsistency"]:
        least = None  # a tie: the matrix does not separate them
    return {
        "hypotheses": [{"id": h.id, "title": h.title, "description": h.description, "status": h.status,
                        "score": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in scores[h.id].items()}}
                       for h in hyps],
        "items": out_items,
        "ranking": [h.id for h in ranked],
        "summary": {"least_inconsistent": least, "non_diagnostic_items": non_diagnostic, "unrated_cells": unrated,
                    "cells": len(hyps) * len(items)},
    }


def add_hypothesis(db, inv, user, *, title, description, request_id):
    assert_mutable(inv)
    if _count(db, AchHypothesis, inv) >= MAX_HYPOTHESES:
        raise conflict(f"At most {MAX_HYPOTHESES} hypotheses; reject or delete one first.")
    h = AchHypothesis(organization_id=inv.organization_id, investigation_id=inv.id, title=_text(title, "title", 200, True),
                      description=_text(description, "description", 2000), position=_count(db, AchHypothesis, inv),
                      created_by_user_id=user.id)
    db.add(h)
    db.flush()
    _audit(db, inv, user.id, "ach_hypothesis_add", request_id, hypothesis_id=h.id, title=h.title)
    return h


def update_hypothesis(db, inv, user, hyp_id, *, fields: dict, request_id):
    assert_mutable(inv)
    h = _get(db, AchHypothesis, inv, hyp_id, "Hypothesis")
    changes = {}
    if fields.get("title") is not None:
        changes["title"] = _text(fields["title"], "title", 200, True)
    if fields.get("description") is not None:
        changes["description"] = _text(fields["description"], "description", 2000)
    if fields.get("status") is not None:
        changes["status"] = _choice(fields["status"], HYPOTHESIS_STATUSES, "status")
    diff = {k: {"before": getattr(h, k), "after": v} for k, v in changes.items() if getattr(h, k) != v}
    for k, v in changes.items():
        setattr(h, k, v)
    if diff:
        _audit(db, inv, user.id, "ach_hypothesis_update", request_id, hypothesis_id=h.id, changes=diff)
    db.flush()
    return h


def delete_hypothesis(db, inv, user, hyp_id, *, request_id):
    assert_mutable(inv)
    h = _get(db, AchHypothesis, inv, hyp_id, "Hypothesis")
    _audit(db, inv, user.id, "ach_hypothesis_delete", request_id, hypothesis_id=h.id, title=h.title)
    for r in db.scalars(select(AchRating).where(AchRating.hypothesis_id == h.id)):
        db.delete(r)
    for a in db.scalars(select(KeyAssumption).where(KeyAssumption.hypothesis_id == h.id)):
        a.hypothesis_id = None
    db.delete(h)
    db.flush()


def _evidence_on_case(db: Session, inv: Investigation, evidence_id: Optional[str]) -> Optional[str]:
    if not evidence_id:
        return None
    from app.models.investigation_workspace import InvestigationLink

    linked = db.scalar(select(InvestigationLink.id).where(
        InvestigationLink.investigation_id == inv.id, InvestigationLink.record_type == "evidence",
        InvestigationLink.record_id == evidence_id))
    if linked is None:
        raise invalid("evidence_id must be evidence registered on this investigation")
    return evidence_id


def add_item(db, inv, user, *, label, evidence_id, weight, request_id):
    assert_mutable(inv)
    if _count(db, AchItem, inv) >= MAX_ITEMS:
        raise conflict(f"At most {MAX_ITEMS} items of evidence in the matrix.")
    it = AchItem(organization_id=inv.organization_id, investigation_id=inv.id, label=_text(label, "label", 300, True),
                 evidence_id=_evidence_on_case(db, inv, evidence_id), weight=_choice(weight, ITEM_WEIGHTS, "weight"),
                 position=_count(db, AchItem, inv), created_by_user_id=user.id)
    db.add(it)
    db.flush()
    _audit(db, inv, user.id, "ach_item_add", request_id, item_id=it.id, label=it.label, weight=it.weight)
    return it


def update_item(db, inv, user, item_id, *, fields: dict, request_id):
    assert_mutable(inv)
    it = _get(db, AchItem, inv, item_id, "Item")
    changes = {}
    if fields.get("label") is not None:
        changes["label"] = _text(fields["label"], "label", 300, True)
    if fields.get("weight") is not None:
        changes["weight"] = _choice(fields["weight"], ITEM_WEIGHTS, "weight")
    diff = {k: {"before": getattr(it, k), "after": v} for k, v in changes.items() if getattr(it, k) != v}
    for k, v in changes.items():
        setattr(it, k, v)
    if diff:
        _audit(db, inv, user.id, "ach_item_update", request_id, item_id=it.id, changes=diff)
    db.flush()
    return it


def delete_item(db, inv, user, item_id, *, request_id):
    assert_mutable(inv)
    it = _get(db, AchItem, inv, item_id, "Item")
    _audit(db, inv, user.id, "ach_item_delete", request_id, item_id=it.id, label=it.label)
    for r in db.scalars(select(AchRating).where(AchRating.item_id == it.id)):
        db.delete(r)
    db.delete(it)
    db.flush()


def set_rating(db, inv, user, *, item_id, hypothesis_id, rating: Optional[str], request_id):
    assert_mutable(inv)
    _get(db, AchItem, inv, item_id, "Item")
    _get(db, AchHypothesis, inv, hypothesis_id, "Hypothesis")
    if rating is not None:
        _choice(rating, ACH_RATINGS, "rating")
    r = db.scalar(select(AchRating).where(AchRating.item_id == item_id, AchRating.hypothesis_id == hypothesis_id))
    before = r.rating if r else None
    if before == rating:
        return
    if rating is None:
        db.delete(r)
    elif r is None:
        db.add(AchRating(organization_id=inv.organization_id, investigation_id=inv.id, item_id=item_id,
                         hypothesis_id=hypothesis_id, rating=rating, rated_by_user_id=user.id))
    else:
        r.rating = rating
        r.rated_by_user_id = user.id
    _audit(db, inv, user.id, "ach_rating", request_id, item_id=item_id, hypothesis_id=hypothesis_id, before=before, after=rating)
    db.flush()


# ---- key assumptions ---------------------------------------------------------------------------

def list_assumptions(db: Session, inv: Investigation) -> list[KeyAssumption]:
    order = {s: i for i, s in enumerate(("unsupported", "untested", "caveated", "supported"))}
    rows = list(db.scalars(select(KeyAssumption).where(KeyAssumption.investigation_id == inv.id).order_by(KeyAssumption.created_at)))
    return sorted(rows, key=lambda a: order.get(a.status, 9))  # weakest first: what needs attention


def _hyp_on_case(db, inv, hyp_id):
    if not hyp_id:
        return None
    return _get(db, AchHypothesis, inv, hyp_id, "Hypothesis").id


def add_assumption(db, inv, user, *, statement, status, basis, wrong_if, hypothesis_id, request_id):
    assert_mutable(inv)
    if _count(db, KeyAssumption, inv) >= MAX_ASSUMPTIONS:
        raise conflict(f"At most {MAX_ASSUMPTIONS} assumptions per investigation.")
    a = KeyAssumption(organization_id=inv.organization_id, investigation_id=inv.id,
                      statement=_text(statement, "statement", 500, True), status=_choice(status, ASSUMPTION_STATUSES, "status"),
                      basis=_text(basis, "basis", 1000), wrong_if=_text(wrong_if, "wrong_if", 1000),
                      hypothesis_id=_hyp_on_case(db, inv, hypothesis_id), created_by_user_id=user.id)
    if a.status != "untested":
        a.reviewed_by_user_id, a.reviewed_at = user.id, datetime.now(timezone.utc)
    db.add(a)
    db.flush()
    _audit(db, inv, user.id, "assumption_add", request_id, assumption_id=a.id, status=a.status)
    return a


def update_assumption(db, inv, user, assumption_id, *, fields: dict, request_id):
    assert_mutable(inv)
    a = _get(db, KeyAssumption, inv, assumption_id, "Assumption")
    changes = {}
    for f, limit, req in (("statement", 500, True), ("basis", 1000, False), ("wrong_if", 1000, False)):
        if fields.get(f) is not None:
            changes[f] = _text(fields[f], f, limit, req)
    if fields.get("status") is not None:
        changes["status"] = _choice(fields["status"], ASSUMPTION_STATUSES, "status")
    if "hypothesis_id" in fields:
        changes["hypothesis_id"] = _hyp_on_case(db, inv, fields["hypothesis_id"])
    diff = {k: {"before": getattr(a, k), "after": v} for k, v in changes.items() if getattr(a, k) != v}
    for k, v in changes.items():
        setattr(a, k, v)
    if "status" in diff:
        a.reviewed_by_user_id, a.reviewed_at = user.id, datetime.now(timezone.utc)
    if diff:
        _audit(db, inv, user.id, "assumption_update", request_id, assumption_id=a.id,
               changes={k: (v if k in ("status", "hypothesis_id") else "changed") for k, v in diff.items()})
    db.flush()
    return a


def delete_assumption(db, inv, user, assumption_id, *, request_id):
    assert_mutable(inv)
    a = _get(db, KeyAssumption, inv, assumption_id, "Assumption")
    _audit(db, inv, user.id, "assumption_delete", request_id, assumption_id=a.id, statement=a.statement[:200])
    db.delete(a)
    db.flush()


# ---- devil's-advocate challenges ---------------------------------------------------------------

def list_challenges(db: Session, inv: Investigation) -> list[AnalyticChallenge]:
    rows = list(db.scalars(select(AnalyticChallenge).where(AnalyticChallenge.investigation_id == inv.id)
                           .order_by(AnalyticChallenge.created_at.desc())))
    return sorted(rows, key=lambda c: c.status != "open")  # open first, newest first within


def open_challenge_count(db: Session, investigation_id: str) -> int:
    return db.scalar(select(func.count()).select_from(AnalyticChallenge).where(
        AnalyticChallenge.investigation_id == investigation_id, AnalyticChallenge.status == "open")) or 0


def raise_challenge(db, inv, user, *, target_type, target_id, body, request_id):
    assert_mutable(inv)
    _choice(target_type, CHALLENGE_TARGETS, "target_type")
    if target_type == "case":
        target_id = None
    elif not target_id:
        raise invalid(f"Choose the {target_type} this challenge is about.")
    elif target_type == "hypothesis":
        target_id = _get(db, AchHypothesis, inv, target_id or "", "Hypothesis").id
    else:
        target_id = _get(db, KeyAssumption, inv, target_id or "", "Assumption").id
    c = AnalyticChallenge(organization_id=inv.organization_id, investigation_id=inv.id, target_type=target_type,
                          target_id=target_id, body=_text(body, "body", 2000, True), raised_by_user_id=user.id)
    db.add(c)
    db.flush()
    _audit(db, inv, user.id, "challenge_raise", request_id, challenge_id=c.id, target_type=target_type, target_id=target_id)
    owner = db.get(User, inv.assigned_user_id) if inv.assigned_user_id else None
    if owner is not None:
        collaboration_notice_service._notify(
            db, inv, [owner], actor_user_id=user.id, kind="investigation_challenge",
            title=f"{collaboration_notice_service._actor_name(db, user.id)} challenged the analysis in “{inv.title}”",
            body=collaboration_notice_service._excerpt(c.body), link=collaboration_notice_service._link(inv, "analysis"))
    return c


def _can_answer(inv: Investigation, user: AuthenticatedUser, c: AnalyticChallenge) -> bool:
    if c.raised_by_user_id == user.id:
        return False  # nobody answers their own challenge
    if user.role == Role.ADMINISTRATOR or inv.assigned_user_id == user.id:
        return True
    return inv.assigned_user_id is None  # an unowned case: any manager


def respond(db, inv, user, challenge_id, *, response, outcome, request_id):
    assert_mutable(inv)
    c = _get(db, AnalyticChallenge, inv, challenge_id, "Challenge")
    if c.status != "open":
        raise conflict("This challenge is no longer open.")
    if not _can_answer(inv, user, c):
        raise forbidden("The case owner (or an administrator) answers a challenge, and not the person who raised it.")
    c.response = _text(response, "response", 2000, True)
    c.outcome = _choice(outcome, CHALLENGE_OUTCOMES, "outcome")
    c.status, c.responded_by_user_id, c.responded_at = "answered", user.id, datetime.now(timezone.utc)
    _audit(db, inv, user.id, "challenge_answer", request_id, challenge_id=c.id, outcome=c.outcome)
    raiser = db.get(User, c.raised_by_user_id) if c.raised_by_user_id else None
    if raiser is not None:
        verdict = "accepted your challenge" if c.outcome == "accepted" else "answered your challenge"
        collaboration_notice_service._notify(
            db, inv, [raiser], actor_user_id=user.id, kind="investigation_challenge",
            title=f"{collaboration_notice_service._actor_name(db, user.id)} {verdict} in “{inv.title}”",
            body=collaboration_notice_service._excerpt(c.response), link=collaboration_notice_service._link(inv, "analysis"))
    db.flush()
    return c


def withdraw(db, inv, user, challenge_id, *, request_id):
    assert_mutable(inv)
    c = _get(db, AnalyticChallenge, inv, challenge_id, "Challenge")
    if c.status != "open":
        raise conflict("This challenge is no longer open.")
    if c.raised_by_user_id != user.id and user.role != Role.ADMINISTRATOR:
        raise forbidden("Only the person who raised a challenge, or an administrator, can withdraw it.")
    c.status = "withdrawn"
    _audit(db, inv, user.id, "challenge_withdraw", request_id, challenge_id=c.id)
    db.flush()
    return c


# ---- source grading ----------------------------------------------------------------------------

def grade_evidence(db: Session, user: AuthenticatedUser, ev: Evidence, *, reliability: Optional[str],
                   credibility: Optional[str], request_id: Optional[str]) -> Evidence:
    if reliability is not None:
        _choice(reliability, RELIABILITY, "source_reliability")
    if credibility is not None:
        _choice(credibility, CREDIBILITY, "info_credibility")
    before = grade_of(ev)
    if (ev.source_reliability, ev.info_credibility) == (reliability, credibility):
        return ev
    ev.source_reliability, ev.info_credibility = reliability, credibility
    ev.graded_by_user_id, ev.graded_at = user.id, datetime.now(timezone.utc)
    audit_service.record(db, action="evidence.graded", actor_user_id=user.id, organization_id=ev.organization_id,
                         target_type="evidence", target_id=ev.id, request_id=request_id,
                         context_metadata={"before": before, "after": grade_of(ev)})
    db.flush()
    return ev
