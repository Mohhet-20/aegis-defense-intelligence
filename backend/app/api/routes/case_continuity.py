"""Decision log, handover briefs, case health, the stale-case radar and the workload view.
See app/services/case_continuity_service.py and app/services/case_health_service.py.

Registered before the investigations router, so /investigations/stale and /investigations/workload are
not read as an investigation id."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, get_current_user, require_permission
from app.db.session import get_db
from app.models.user import User
from app.schemas.case_continuity import (
    CaseHealth, DecisionCreate, DecisionOut, DecisionReverse, HandoverAcknowledge, HandoverCreate, HandoverOut,
    PendingHandover, StaleReport, WorkloadReport,
)
from app.services import case_continuity_service as svc, case_health_service as health, investigation_service

router = APIRouter(prefix="/investigations", tags=["case continuity"])
handovers_router = APIRouter(prefix="/handovers", tags=["case continuity"])

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


def _inv(db, user, investigation_id):
    return investigation_service.get_accessible(db, user, investigation_id)


# ---- oversight (fixed paths first) ----

@router.get("/stale", response_model=StaleReport)
def stale(days: int = Query(default=14, ge=1, le=365), mine: bool = False,
          user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """In-progress cases the caller can see with no activity for `days` or more, longest idle first."""
    return health.stale(db, user, days=days, mine=mine)


@router.get("/workload", response_model=WorkloadReport)
def workload(user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    """Open cases, tasks, deadlines and risk per person, over the cases the caller can see."""
    return health.workload(db, user)


@router.get("/{investigation_id}/health", response_model=CaseHealth)
def case_health(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return health.compute(db, _inv(db, user, investigation_id))


# ---- decision log ----

@router.get("/{investigation_id}/decisions", response_model=list[DecisionOut])
def list_decisions(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return svc.list_decisions(db, _inv(db, user, investigation_id))


@router.post("/{investigation_id}/decisions", response_model=DecisionOut, status_code=status.HTTP_201_CREATED)
def record_decision(investigation_id: str, payload: DecisionCreate, request: Request,
                    user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    """Append a decision; `supersedes_id` marks an earlier active decision superseded by this one."""
    d = svc.record_decision(db, _inv(db, user, investigation_id), user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    db.refresh(d)
    return d


@router.post("/{investigation_id}/decisions/{decision_id}/reverse", response_model=DecisionOut)
def reverse_decision(investigation_id: str, decision_id: str, payload: DecisionReverse, request: Request,
                     user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    d = svc.reverse_decision(db, _inv(db, user, investigation_id), user, decision_id, reason=payload.reason, request_id=_rid(request))
    db.commit()
    db.refresh(d)
    return d


# ---- handovers ----

@router.get("/{investigation_id}/handovers", response_model=list[HandoverOut])
def list_handovers(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return svc.list_handovers(db, _inv(db, user, investigation_id))


@router.post("/{investigation_id}/handovers", response_model=HandoverOut, status_code=status.HTTP_201_CREATED)
def create_handover(investigation_id: str, payload: HandoverCreate, request: Request,
                    user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    """Hand the case to someone who can open it, with a brief and a snapshot of its state; `reassign`
    (default true) also makes them the owner. The recipient is notified."""
    h = svc.create_handover(db, _inv(db, user, investigation_id), user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    db.refresh(h)
    return h


@router.post("/{investigation_id}/handovers/{handover_id}/acknowledge", response_model=HandoverOut)
def acknowledge(investigation_id: str, handover_id: str, payload: HandoverAcknowledge, request: Request,
                user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    h = svc.acknowledge(db, _inv(db, user, investigation_id), user, handover_id, note=payload.note, request_id=_rid(request))
    db.commit()
    db.refresh(h)
    return h


@router.post("/{investigation_id}/handovers/{handover_id}/cancel", response_model=HandoverOut)
def cancel(investigation_id: str, handover_id: str, request: Request,
           user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    h = svc.cancel(db, _inv(db, user, investigation_id), user, handover_id, request_id=_rid(request))
    db.commit()
    db.refresh(h)
    return h


@handovers_router.get("/pending", response_model=list[PendingHandover])
def pending(user: AuthenticatedUser = Depends(get_current_user), db: Session = Depends(get_db)):
    """Handovers waiting for the caller's acknowledgement."""
    rows = svc.pending_for(db, user)
    names = {u.id: (u.display_name or u.username) for u in db.scalars(
        select(User).where(User.id.in_({h.from_user_id for h, _ in rows if h.from_user_id})))} if rows else {}
    return [PendingHandover(id=h.id, investigation_id=inv.id, investigation_title=inv.title, from_name=names.get(h.from_user_id or ""),
                            summary=h.summary[:300], created_at=h.created_at) for h, inv in rows]
