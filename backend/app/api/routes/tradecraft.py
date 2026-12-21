"""Key judgments and calibration, the case chronology, and collection plans.
See app/services/judgment_service.py, chronology_service.py and collection_service.py.

`case_router` serves paths under /investigations/{id}; it is registered before the investigations router
like the other case feature routers."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.schemas.tradecraft import (
    AwaitingJudgment, CalibrationReport, ChronologyCreate, ChronologyOut, ChronologyUpdate, CollectionCreate, CollectionMatrix,
    CollectionTaskOut, CollectionUpdate, JudgmentCreate, JudgmentOut, JudgmentResolve, JudgmentRevise, JudgmentWithdraw,
)
from app.services import chronology_service as chrono, collection_service as coll, investigation_service, judgment_service as judg

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)

case_router = APIRouter(prefix="/investigations", tags=["tradecraft"])
judgments_router = APIRouter(prefix="/judgments", tags=["tradecraft"])
collection_router = APIRouter(prefix="/collection", tags=["tradecraft"])


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


def _inv(db, user, investigation_id):
    return investigation_service.get_accessible(db, user, investigation_id)


def _one(db, inv, jid) -> dict:
    return next(j for j in judg.list_for_case(db, inv) if j["id"] == jid)


# ---- key judgments ----

@case_router.get("/{investigation_id}/judgments", response_model=list[JudgmentOut])
def list_judgments(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return judg.list_for_case(db, _inv(db, user, investigation_id))


@case_router.post("/{investigation_id}/judgments", response_model=JudgmentOut, status_code=status.HTTP_201_CREATED)
def create_judgment(investigation_id: str, payload: JudgmentCreate, request: Request,
                    user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    j = judg.create(db, inv, user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return _one(db, inv, j.id)


@case_router.patch("/{investigation_id}/judgments/{judgment_id}", response_model=JudgmentOut)
def revise_judgment(investigation_id: str, judgment_id: str, payload: JudgmentRevise, request: Request,
                    user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    judg.revise(db, inv, user, judgment_id, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return _one(db, inv, judgment_id)


@case_router.post("/{investigation_id}/judgments/{judgment_id}/resolve", response_model=JudgmentOut)
def resolve_judgment(investigation_id: str, judgment_id: str, payload: JudgmentResolve, request: Request,
                     user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    judg.resolve(db, inv, user, judgment_id, outcome=payload.outcome, note=payload.note, request_id=_rid(request))
    db.commit()
    return _one(db, inv, judgment_id)


@case_router.post("/{investigation_id}/judgments/{judgment_id}/withdraw", response_model=JudgmentOut)
def withdraw_judgment(investigation_id: str, judgment_id: str, payload: JudgmentWithdraw, request: Request,
                      user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    judg.withdraw(db, inv, user, judgment_id, reason=payload.reason, request_id=_rid(request))
    db.commit()
    return _one(db, inv, judgment_id)


@judgments_router.get("/calibration", response_model=CalibrationReport)
def calibration(user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    """Brier score, skill, overconfidence and reliability bins over resolved judgments: the organization,
    the caller, each author and each confidence level."""
    return judg.calibration(db, user)


@judgments_router.get("/awaiting", response_model=list[AwaitingJudgment])
def awaiting(user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Open judgments past their resolve-by date on cases the caller can open."""
    return judg.awaiting(db, user)


# ---- chronology ----

@case_router.get("/{investigation_id}/chronology", response_model=ChronologyOut)
def get_chronology(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return chrono.chronology(db, user, _inv(db, user, investigation_id))


@case_router.post("/{investigation_id}/chronology", response_model=ChronologyOut, status_code=status.HTTP_201_CREATED)
def add_entry(investigation_id: str, payload: ChronologyCreate, request: Request,
              user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    chrono.create(db, inv, user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return chrono.chronology(db, user, inv)


@case_router.patch("/{investigation_id}/chronology/{entry_id}", response_model=ChronologyOut)
def update_entry(investigation_id: str, entry_id: str, payload: ChronologyUpdate, request: Request,
                 user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    chrono.update(db, inv, user, entry_id, payload.model_dump(exclude_unset=True), _rid(request))
    db.commit()
    return chrono.chronology(db, user, inv)


@case_router.delete("/{investigation_id}/chronology/{entry_id}", response_model=ChronologyOut)
def delete_entry(investigation_id: str, entry_id: str, request: Request,
                 user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = _inv(db, user, investigation_id)
    chrono.delete(db, inv, user, entry_id, _rid(request))
    db.commit()
    return chrono.chronology(db, user, inv)


# ---- collection plan ----

@collection_router.get("", response_model=CollectionMatrix)
def collection_matrix(user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Open requirements by source type, the uncovered ones, and the caller's open collection tasks."""
    return coll.matrix(db, user)


@collection_router.get("/requirements/{requirement_id}", response_model=list[CollectionTaskOut])
def requirement_tasks(requirement_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return coll.for_requirement(db, user, requirement_id)


@collection_router.post("", response_model=CollectionTaskOut, status_code=status.HTTP_201_CREATED)
def add_task(payload: CollectionCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    t = coll.create(db, user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return coll.serialize(db, user, [t])[0]


@collection_router.patch("/{task_id}", response_model=CollectionTaskOut)
def update_task(task_id: str, payload: CollectionUpdate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                db: Session = Depends(get_db)):
    t = coll.update(db, user, task_id, payload.model_dump(exclude_unset=True), _rid(request))
    db.commit()
    return coll.serialize(db, user, [t])[0]


@collection_router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    coll.delete(db, user, task_id, _rid(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
