"""Pre-mortem and alternative futures on a case. See app/services/foresight_service.py."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.schemas.foresight import (
    CauseCreate, CauseUpdate, MatrixCreate, MatrixOut, MatrixUpdate, PositionCreate, PremortemOut, WatchRequest,
)
from app.services import foresight_service as fs, investigation_service

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)

router = APIRouter(prefix="/investigations", tags=["foresight"])


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


@router.get("/{investigation_id}/premortem", response_model=PremortemOut)
def premortem(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Why the case's assessment might prove wrong: causes by risk (likelihood x impact), with a 3x3 grid."""
    return fs.premortem(db, investigation_service.get_accessible(db, user, investigation_id))


@router.post("/{investigation_id}/premortem", response_model=PremortemOut, status_code=status.HTTP_201_CREATED)
def add_cause(investigation_id: str, payload: CauseCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
              db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    fs.add_cause(db, user, inv, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return fs.premortem(db, inv)


@router.patch("/{investigation_id}/premortem/{cause_id}", response_model=PremortemOut)
def update_cause(investigation_id: str, cause_id: str, payload: CauseUpdate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                 db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    fs.update_cause(db, user, inv, cause_id, payload.model_dump(exclude_unset=True), _rid(request))
    db.commit()
    return fs.premortem(db, inv)


@router.delete("/{investigation_id}/premortem/{cause_id}", response_model=PremortemOut)
def delete_cause(investigation_id: str, cause_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                 db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    fs.delete_cause(db, user, inv, cause_id, _rid(request))
    db.commit()
    return fs.premortem(db, inv)


@router.post("/{investigation_id}/premortem/{cause_id}/watch", response_model=PremortemOut)
def watch_cause(investigation_id: str, cause_id: str, payload: WatchRequest, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                db: Session = Depends(get_db)):
    """Put the cause's signpost on an indicators & warnings board, linked to this case."""
    inv = investigation_service.get_accessible(db, user, investigation_id)
    fs.watch_cause(db, user, inv, cause_id, problem_id=payload.problem_id, weight=payload.weight, request_id=_rid(request))
    db.commit()
    return fs.premortem(db, inv)


@router.get("/{investigation_id}/scenarios", response_model=list[MatrixOut])
def matrices(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Alternative futures matrices: two uncertainties, four named futures, and where things stand over time."""
    return fs.matrices(db, investigation_service.get_accessible(db, user, investigation_id))


@router.post("/{investigation_id}/scenarios", response_model=MatrixOut, status_code=status.HTTP_201_CREATED)
def create_matrix(investigation_id: str, payload: MatrixCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                  db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    d = payload.model_dump()
    m = fs.create_matrix(db, user, inv, focal_question=d["focal_question"], x=d["x"], y=d["y"], quadrants=d["quadrants"], request_id=_rid(request))
    db.commit()
    return fs.one_matrix(db, inv, m.id)


@router.patch("/{investigation_id}/scenarios/{matrix_id}", response_model=MatrixOut)
def update_matrix(investigation_id: str, matrix_id: str, payload: MatrixUpdate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                  db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    fs.update_matrix(db, user, inv, matrix_id, payload.model_dump(exclude_unset=True), _rid(request))
    db.commit()
    return fs.one_matrix(db, inv, matrix_id)


@router.post("/{investigation_id}/scenarios/{matrix_id}/position", response_model=MatrixOut)
def add_position(investigation_id: str, matrix_id: str, payload: PositionCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                 db: Session = Depends(get_db)):
    """Plot where things stand now, with the reason; every position is kept."""
    inv = investigation_service.get_accessible(db, user, investigation_id)
    fs.add_position(db, user, inv, matrix_id, x=payload.x, y=payload.y, note=payload.note, request_id=_rid(request))
    db.commit()
    return fs.one_matrix(db, inv, matrix_id)


@router.delete("/{investigation_id}/scenarios/{matrix_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_matrix(investigation_id: str, matrix_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                  db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    fs.delete_matrix(db, user, inv, matrix_id, _rid(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
