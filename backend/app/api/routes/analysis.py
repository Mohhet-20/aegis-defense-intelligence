"""Structured analysis on an investigation (ACH, key assumptions, devil's-advocate challenges), source
grading of evidence, and the estimative-language check. See app/services/analysis_service.py."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.models.evidence import Evidence
from app.schemas.analysis import (
    AchMatrix, AssumptionCreate, AssumptionOut, AssumptionUpdate, ChallengeCreate, ChallengeOut, ChallengeRespond,
    GradeOut, GradeRequest, HypothesisCreate, HypothesisUpdate, ItemCreate, ItemUpdate, RatingSet, WordingRequest, WordingResult,
)
from app.services import analysis_service as svc, estimative_language, evidence_service, investigation_service
from app.services.workspace_errors import not_found

router = APIRouter(prefix="/investigations", tags=["analysis"])
evidence_router = APIRouter(prefix="/evidence", tags=["analysis"])
tools_router = APIRouter(prefix="/analysis", tags=["analysis"])

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


def _inv(db, user, investigation_id):
    return investigation_service.get_accessible(db, user, investigation_id)


def _matrix(db, inv) -> AchMatrix:
    return AchMatrix.model_validate(svc.matrix(db, inv))


# ---- ACH ----

@router.get("/{investigation_id}/ach", response_model=AchMatrix)
def get_matrix(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """The ACH matrix with computed scores: weighted inconsistency per hypothesis (lower argues against it
    less), whether each item is diagnostic, and the least-inconsistent live hypothesis (null on a tie)."""
    return _matrix(db, _inv(db, user, investigation_id))


@router.post("/{investigation_id}/ach/hypotheses", response_model=AchMatrix, status_code=status.HTTP_201_CREATED)
def add_hypothesis(investigation_id: str, payload: HypothesisCreate, request: Request,
                   user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    svc.add_hypothesis(db, inv, user, title=payload.title, description=payload.description, request_id=_rid(request))
    db.commit()
    return _matrix(db, inv)


@router.patch("/{investigation_id}/ach/hypotheses/{hypothesis_id}", response_model=AchMatrix)
def update_hypothesis(investigation_id: str, hypothesis_id: str, payload: HypothesisUpdate, request: Request,
                      user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    svc.update_hypothesis(db, inv, user, hypothesis_id, fields=payload.model_dump(exclude_unset=True), request_id=_rid(request))
    db.commit()
    return _matrix(db, inv)


@router.delete("/{investigation_id}/ach/hypotheses/{hypothesis_id}", response_model=AchMatrix)
def delete_hypothesis(investigation_id: str, hypothesis_id: str, request: Request,
                      user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    svc.delete_hypothesis(db, inv, user, hypothesis_id, request_id=_rid(request))
    db.commit()
    return _matrix(db, inv)


@router.post("/{investigation_id}/ach/items", response_model=AchMatrix, status_code=status.HTTP_201_CREATED)
def add_item(investigation_id: str, payload: ItemCreate, request: Request,
             user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    svc.add_item(db, inv, user, label=payload.label, evidence_id=payload.evidence_id, weight=payload.weight, request_id=_rid(request))
    db.commit()
    return _matrix(db, inv)


@router.patch("/{investigation_id}/ach/items/{item_id}", response_model=AchMatrix)
def update_item(investigation_id: str, item_id: str, payload: ItemUpdate, request: Request,
                user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    svc.update_item(db, inv, user, item_id, fields=payload.model_dump(exclude_unset=True), request_id=_rid(request))
    db.commit()
    return _matrix(db, inv)


@router.delete("/{investigation_id}/ach/items/{item_id}", response_model=AchMatrix)
def delete_item(investigation_id: str, item_id: str, request: Request,
                user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    svc.delete_item(db, inv, user, item_id, request_id=_rid(request))
    db.commit()
    return _matrix(db, inv)


@router.put("/{investigation_id}/ach/ratings", response_model=AchMatrix)
def set_rating(investigation_id: str, payload: RatingSet, request: Request,
               user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    svc.set_rating(db, inv, user, item_id=payload.item_id, hypothesis_id=payload.hypothesis_id, rating=payload.rating,
                   request_id=_rid(request))
    db.commit()
    return _matrix(db, inv)


# ---- key assumptions ----

@router.get("/{investigation_id}/assumptions", response_model=list[AssumptionOut])
def list_assumptions(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Weakest first: unsupported, untested, caveated, supported."""
    return svc.list_assumptions(db, _inv(db, user, investigation_id))


@router.post("/{investigation_id}/assumptions", response_model=AssumptionOut, status_code=status.HTTP_201_CREATED)
def add_assumption(investigation_id: str, payload: AssumptionCreate, request: Request,
                   user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    a = svc.add_assumption(db, inv, user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    db.refresh(a)
    return a


@router.patch("/{investigation_id}/assumptions/{assumption_id}", response_model=AssumptionOut)
def update_assumption(investigation_id: str, assumption_id: str, payload: AssumptionUpdate, request: Request,
                      user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    a = svc.update_assumption(db, inv, user, assumption_id, fields=payload.model_dump(exclude_unset=True), request_id=_rid(request))
    db.commit()
    db.refresh(a)
    return a


@router.delete("/{investigation_id}/assumptions/{assumption_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assumption(investigation_id: str, assumption_id: str, request: Request,
                      user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    svc.delete_assumption(db, _inv(db, user, investigation_id), user, assumption_id, request_id=_rid(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- challenges ----

@router.get("/{investigation_id}/challenges", response_model=list[ChallengeOut])
def list_challenges(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return svc.list_challenges(db, _inv(db, user, investigation_id))


@router.post("/{investigation_id}/challenges", response_model=ChallengeOut, status_code=status.HTTP_201_CREATED)
def raise_challenge(investigation_id: str, payload: ChallengeCreate, request: Request,
                    user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    """A formal objection to the case's conclusion, a hypothesis or an assumption; the owner is notified."""
    inv = _inv(db, user, investigation_id)
    c = svc.raise_challenge(db, inv, user, target_type=payload.target_type, target_id=payload.target_id, body=payload.body,
                            request_id=_rid(request))
    db.commit()
    db.refresh(c)
    return c


@router.post("/{investigation_id}/challenges/{challenge_id}/respond", response_model=ChallengeOut)
def respond(investigation_id: str, challenge_id: str, payload: ChallengeRespond, request: Request,
            user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    """The case owner (or an administrator; anyone who may edit if the case has no owner) answers:
    ``accepted`` or ``rebutted``. Not the person who raised it."""
    inv = _inv(db, user, investigation_id)
    c = svc.respond(db, inv, user, challenge_id, response=payload.response, outcome=payload.outcome, request_id=_rid(request))
    db.commit()
    db.refresh(c)
    return c


@router.post("/{investigation_id}/challenges/{challenge_id}/withdraw", response_model=ChallengeOut)
def withdraw(investigation_id: str, challenge_id: str, request: Request,
             user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    c = svc.withdraw(db, inv, user, challenge_id, request_id=_rid(request))
    db.commit()
    db.refresh(c)
    return c


# ---- source grading ----

def _grade_out(ev: Evidence) -> GradeOut:
    return GradeOut(evidence_id=ev.id, source_reliability=ev.source_reliability, info_credibility=ev.info_credibility,
                    grade=svc.grade_of(ev), reliability_label=svc.RELIABILITY_LABEL.get(ev.source_reliability or ""),
                    credibility_label=svc.CREDIBILITY_LABEL.get(ev.info_credibility or ""),
                    graded_by_user_id=ev.graded_by_user_id, graded_at=ev.graded_at)


def _evidence(db: Session, user: AuthenticatedUser, evidence_id: str) -> Evidence:
    ev = evidence_service.get_evidence(db, user.organization_id, evidence_id)
    if ev is None:
        raise not_found("Evidence")
    return ev


@evidence_router.get("/{evidence_id}/grade", response_model=GradeOut)
def get_grade(evidence_id: str, user: AuthenticatedUser = Depends(require_permission(Permission.EVIDENCE_READ)),
              db: Session = Depends(get_db)):
    return _grade_out(_evidence(db, user, evidence_id))


@evidence_router.put("/{evidence_id}/grade", response_model=GradeOut)
def set_grade(evidence_id: str, payload: GradeRequest, request: Request,
              user: AuthenticatedUser = Depends(require_permission(Permission.EVIDENCE_MANAGE)), db: Session = Depends(get_db)):
    """NATO / Admiralty grading: source reliability A-F and information credibility 1-6 (null clears).
    Audited ``evidence.graded`` with before and after (e.g. "B2")."""
    ev = _evidence(db, user, evidence_id)
    svc.grade_evidence(db, user, ev, reliability=payload.source_reliability, credibility=payload.info_credibility,
                       request_id=_rid(request))
    db.commit()
    return _grade_out(ev)


# ---- wording check ----

@tools_router.post("/estimative-language", response_model=WordingResult)
def wording(payload: WordingRequest, user: AuthenticatedUser = Depends(READ)):
    """Checks analytic text against the ICD 203 probability scale. Stores nothing."""
    return estimative_language.check(payload.text, payload.stated_confidence)
