"""Tradecraft review against the nine ICD 203 analytic standards.

A reviewer rates each standard *meets*, *partially*, *not met* or *not applicable*, with an optional comment,
and may add a summary. The score is the share of available points over the applicable standards (meets 2,
partially 1, not met 0), as a percentage; it is None when every standard is not applicable. A review by the
case owner is accepted but marked as a self-review. Reviews are kept as written (no editing).

Next to the ratings the platform shows *signals*: facts from the case that bear on each standard (graded
evidence, probabilistic judgments, recorded assumptions, competing hypotheses, linked requirements, open
challenges, revised judgments and decisions, resolved judgments, a chronology). Signals inform the reviewer;
they never set a rating.
"""
from __future__ import annotations

from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.analysis import AchHypothesis, AnalyticChallenge, KeyAssumption
from app.models.case_continuity import InvestigationDecision
from app.models.investigation import Investigation
from app.models.sources_review import TradecraftReview
from app.models.tradecraft import ChronologyEntry, KeyJudgment
from app.models.user import User
from app.services import (
    analysis_service, audit_service, evidence_registry_service as registry, investigation_links_service as links,
    requirements_service,
)
from app.services.investigation_service import assert_mutable
from app.services.workspace_errors import conflict, invalid

STANDARDS = (
    ("sources", "Describes the quality and credibility of sources", "Sources, data and methods are characterized so the reader can weigh them."),
    ("uncertainty", "Expresses and explains uncertainty", "Major judgments carry a likelihood and a confidence level, with the basis for both."),
    ("distinguishes", "Separates information from assumptions and judgments", "The reader can tell what was reported, what is assumed and what is judged."),
    ("alternatives", "Analyses alternatives", "Competing explanations or outcomes were considered and weighed."),
    ("relevance", "Is relevant to the customer and addresses implications", "It answers a stated requirement and says what follows from it."),
    ("argumentation", "Uses clear and logical argumentation", "The reasoning holds together; objections have been answered."),
    ("change", "Explains change or consistency of judgments", "Where an estimate moved (or held), the product says why."),
    ("accuracy", "Makes accurate judgments", "Judgments are borne out when outcomes become known."),
    ("visuals", "Uses effective visual information", "Timelines, matrices or maps are used where they help."),
)
KEYS = tuple(k for k, _, _ in STANDARDS)
RATINGS = {"meets": 2, "partially": 1, "not_met": 0, "na": None}
MAX_REVIEWS = 50


def standards() -> list[dict]:
    return [{"key": k, "title": t, "description": d} for k, t, d in STANDARDS]


def score_of(ratings: dict) -> Optional[int]:
    pts = [RATINGS[r["rating"]] for r in ratings.values() if RATINGS.get(r["rating"]) is not None]
    return round(100 * sum(pts) / (2 * len(pts))) if pts else None


def _count(db: Session, stmt) -> int:
    return int(db.scalar(stmt) or 0)


def signals(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict[str, dict]:
    ev = [r["row"] for r in links.effective_records(db, inv)
          if r["record_type"] == "evidence" and r["row"] is not None and registry.evidence_visible(user, r["row"])]
    graded = sum(1 for e in ev if analysis_service.grade_of(e))
    judgments = list(db.scalars(select(KeyJudgment).where(KeyJudgment.investigation_id == inv.id, KeyJudgment.status != "withdrawn")))
    assumptions = _count(db, select(func.count()).select_from(KeyAssumption).where(KeyAssumption.investigation_id == inv.id))
    hyps = _count(db, select(func.count()).select_from(AchHypothesis).where(AchHypothesis.investigation_id == inv.id))
    reqs = requirements_service.for_investigation(db, user, inv)
    open_ch = _count(db, select(func.count()).select_from(AnalyticChallenge).where(AnalyticChallenge.investigation_id == inv.id,
                                                                                     AnalyticChallenge.status == "open"))
    all_ch = _count(db, select(func.count()).select_from(AnalyticChallenge).where(AnalyticChallenge.investigation_id == inv.id))
    revised = sum(1 for j in judgments if len(j.revisions or []) > 1)
    decisions = _count(db, select(func.count()).select_from(InvestigationDecision).where(InvestigationDecision.investigation_id == inv.id))
    resolved = [j for j in judgments if j.status == "resolved"]
    brier = round(sum((j.probability / 100 - (1 if j.outcome else 0)) ** 2 for j in resolved) / len(resolved), 3) if resolved else None
    chron = _count(db, select(func.count()).select_from(ChronologyEntry).where(ChronologyEntry.investigation_id == inv.id))

    def s(ok: Optional[bool], text: str) -> dict:
        return {"ok": ok, "text": text}

    return {
        "sources": s(bool(ev) and graded / len(ev) >= 0.8, f"{graded} of {len(ev)} evidence item(s) graded for source reliability and credibility."
                     if ev else "No evidence on the case yet."),
        "uncertainty": s(bool(judgments), f"{len(judgments)} key judgment(s) with a stated probability and confidence."
                         if judgments else "No key judgments with a probability."),
        "distinguishes": s(assumptions > 0, f"{assumptions} key assumption(s) written down." if assumptions else "No assumptions recorded."),
        "alternatives": s(hyps >= 2, f"{hyps} competing hypothes{'is' if hyps == 1 else 'es'} in the ACH matrix."),
        "relevance": s(bool(reqs), f"Serves {', '.join(r['code'] for r in reqs)}." if reqs else "Not linked to any intelligence requirement."),
        "argumentation": s(open_ch == 0 if all_ch else None,
                           f"{open_ch} of {all_ch} devil's-advocate challenge(s) still unanswered." if all_ch else "No challenges raised."),
        "change": s(bool(revised or decisions) if judgments or decisions else None,
                    f"{revised} judgment(s) revised with a recorded history; {decisions} decision(s) logged."),
        "accuracy": s(brier <= 0.25 if brier is not None else None,
                      f"Brier {brier} over {len(resolved)} resolved judgment(s)." if resolved else "No judgment outcomes known yet."),
        "visuals": s(chron >= 3 or hyps >= 2 or None,
                     f"Chronology with {chron} entr{'y' if chron == 1 else 'ies'}; ACH matrix with {hyps} hypothes{'is' if hyps == 1 else 'es'}."),
    }


def _names(db: Session, ids: Iterable[Optional[str]]) -> dict[str, str]:
    ids = {i for i in ids if i}
    return {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}


def overview(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict:
    reviews = list(db.scalars(select(TradecraftReview).where(TradecraftReview.investigation_id == inv.id)
                              .order_by(TradecraftReview.created_at.desc())))
    names = _names(db, [r.reviewer_user_id for r in reviews])
    return {
        "standards": standards(), "signals": signals(db, user, inv),
        "reviews": [{"id": r.id, "reviewer_name": names.get(r.reviewer_user_id or "", "Former member"), "reviewer_user_id": r.reviewer_user_id,
                     "ratings": r.ratings, "summary": r.summary, "score": r.score, "self_review": r.self_review, "created_at": r.created_at}
                    for r in reviews],
        "latest_score": reviews[0].score if reviews else None,
    }


def record(db: Session, inv: Investigation, user: AuthenticatedUser, *, ratings: dict, summary: str,
           request_id: Optional[str]) -> TradecraftReview:
    assert_mutable(inv)
    if _count(db, select(func.count()).select_from(TradecraftReview).where(TradecraftReview.investigation_id == inv.id)) >= MAX_REVIEWS:
        raise conflict(f"A case holds at most {MAX_REVIEWS} reviews.")
    missing = [k for k in KEYS if k not in ratings]
    unknown = [k for k in ratings if k not in KEYS]
    if missing or unknown:
        raise invalid("Rate every one of the nine standards." if missing else f"Unknown standard(s): {', '.join(unknown)}.")
    clean = {}
    for k in KEYS:
        r = ratings[k] or {}
        if r.get("rating") not in RATINGS:
            raise invalid("Each rating is meets, partially, not_met or na.")
        comment = (r.get("comment") or "").strip()
        if len(comment) > 1000:
            raise invalid("A comment is longer than 1000 characters.")
        if r["rating"] in ("partially", "not_met") and not comment:
            raise invalid("Say what is missing for every standard rated partially or not met.")
        clean[k] = {"rating": r["rating"], "comment": comment}
    summary = (summary or "").strip()
    if len(summary) > 4000:
        raise invalid("The summary is longer than 4000 characters.")
    review = TradecraftReview(organization_id=inv.organization_id, investigation_id=inv.id, reviewer_user_id=user.id, ratings=clean,
                              summary=summary, score=score_of(clean), self_review=inv.assigned_user_id == user.id)
    db.add(review)
    db.flush()
    audit_service.record(db, action="investigation.tradecraft_review", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id,
                         context_metadata={"review_id": review.id, "score": review.score, "self_review": review.self_review})
    return review
