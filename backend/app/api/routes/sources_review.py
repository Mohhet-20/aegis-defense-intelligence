"""Source registry, evidence attribution, tradecraft reviews and the actor index.
See app/services/source_registry_service.py, tradecraft_review_service.py and actor_index_service.py."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.schemas.sources_review import (
    ActorIndex, ActorTimeline, AttributeRequest, EvidenceSource, ReviewCreate, SourceCreate, SourceDetail, SourceOut, SourceUpdate,
    TradecraftOverview,
)
from app.services import actor_index_service as actors, investigation_service, source_registry_service as reg
from app.services import tradecraft_review_service as review

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)

sources_router = APIRouter(prefix="/intel-sources", tags=["source registry"])
evidence_router = APIRouter(prefix="/evidence", tags=["source registry"])
case_router = APIRouter(prefix="/investigations", tags=["tradecraft review"])
actors_router = APIRouter(prefix="/actors", tags=["actor index"])


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


@sources_router.get("", response_model=list[SourceOut])
def list_sources(user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Every source with its track record: active first, then by code name."""
    return reg.list_sources(db, user)


@sources_router.post("", response_model=SourceDetail, status_code=status.HTTP_201_CREATED)
def create_source(payload: SourceCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    s = reg.create(db, user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return reg.one(db, user, s.id)


@sources_router.get("/{source_id}", response_model=SourceDetail)
def get_source(source_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return reg.one(db, user, source_id)


@sources_router.patch("/{source_id}", response_model=SourceDetail)
def update_source(source_id: str, payload: SourceUpdate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                  db: Session = Depends(get_db)):
    reg.update(db, user, source_id, payload.model_dump(exclude_unset=True), _rid(request))
    db.commit()
    return reg.one(db, user, source_id)


@sources_router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    reg.delete(db, user, source_id, _rid(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@evidence_router.get("/{evidence_id}/intel-source", response_model=EvidenceSource)
def evidence_source(evidence_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return {"source": reg.source_of(db, user, evidence_id)}


@evidence_router.put("/{evidence_id}/intel-source", response_model=EvidenceSource)
def attribute(evidence_id: str, payload: AttributeRequest, request: Request, user: AuthenticatedUser = Depends(MANAGE),
              db: Session = Depends(get_db)):
    """Attribute the evidence to a source (`source_id`), or clear it (`null`)."""
    result = reg.attribute(db, user, evidence_id, payload.source_id, _rid(request))
    db.commit()
    return {"source": result}


@case_router.get("/{investigation_id}/tradecraft-review", response_model=TradecraftOverview)
def tradecraft(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """The nine ICD 203 standards, the case's signals for each, and every review, newest first."""
    inv = investigation_service.get_accessible(db, user, investigation_id)
    return review.overview(db, user, inv)


@case_router.post("/{investigation_id}/tradecraft-review", response_model=TradecraftOverview, status_code=status.HTTP_201_CREATED)
def record_review(investigation_id: str, payload: ReviewCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                  db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    review.record(db, inv, user, ratings={k: v.model_dump() for k, v in payload.ratings.items()}, summary=payload.summary,
                  request_id=_rid(request))
    db.commit()
    return review.overview(db, user, inv)


@actors_router.get("", response_model=ActorIndex)
def actor_index(q: str = Query(default="", max_length=100), user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Actors named in chronologies across the caller's cases, those in the most cases first."""
    return actors.index(db, user, q)


@actors_router.get("/timeline", response_model=ActorTimeline)
def actor_timeline(name: str = Query(min_length=1, max_length=100), user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """One actor's entries across cases, with conflicts (including across cases)."""
    return actors.timeline(db, user, name)
