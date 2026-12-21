"""Argument maps on a case, and pattern-of-life grids for a case or an actor.
See app/services/argument_map_service.py and pattern_of_life_service.py."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.schemas.argument_map import ArgumentMap, NodeCreate, NodeUpdate, PatternOfLife
from app.services import argument_map_service as amap, investigation_service, pattern_of_life_service as pol

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)

case_router = APIRouter(prefix="/investigations", tags=["argument map", "pattern of life"])
actors_router = APIRouter(prefix="/actors", tags=["pattern of life"])


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


@case_router.get("/{investigation_id}/argument-map", response_model=ArgumentMap)
def argument_map(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Claims, reasons, objections, rebuttals and evidence, with what still stands and a verdict per claim."""
    return amap.overview(db, user, investigation_service.get_accessible(db, user, investigation_id))


@case_router.post("/{investigation_id}/argument-map", response_model=ArgumentMap, status_code=status.HTTP_201_CREATED)
def add_node(investigation_id: str, payload: NodeCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    amap.add(db, user, inv, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return amap.overview(db, user, inv)


@case_router.patch("/{investigation_id}/argument-map/{node_id}", response_model=ArgumentMap)
def update_node(investigation_id: str, node_id: str, payload: NodeUpdate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    amap.update(db, user, inv, node_id, text=payload.text, strength=payload.strength, request_id=_rid(request))
    db.commit()
    return amap.overview(db, user, inv)


@case_router.delete("/{investigation_id}/argument-map/{node_id}", response_model=ArgumentMap)
def delete_node(investigation_id: str, node_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    """Delete a node and everything under it."""
    inv = investigation_service.get_accessible(db, user, investigation_id)
    amap.delete(db, user, inv, node_id, _rid(request))
    db.commit()
    return amap.overview(db, user, inv)


@case_router.get("/{investigation_id}/pattern-of-life", response_model=PatternOfLife)
def case_pattern(investigation_id: str, tz_offset: int = Query(default=0, description="Minutes east of UTC"), actor: Optional[str] = None,
                 user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Chronology entries by day of week and hour, optionally for one actor on this case."""
    return pol.for_case(db, investigation_service.get_accessible(db, user, investigation_id), tz_offset, actor)


@actors_router.get("/pattern-of-life", response_model=PatternOfLife)
def actor_pattern(name: str, tz_offset: int = Query(default=0), user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """One actor's entries across every case the caller can open, by day of week and hour."""
    return pol.for_actor(db, user, name, tz_offset)
