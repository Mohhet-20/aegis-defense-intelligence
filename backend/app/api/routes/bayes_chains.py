"""Bayesian evidence ledgers on key judgments, and reporting chains between evidence.
See app/services/bayes_service.py and reporting_chain_service.py."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, require_permission
from app.db.session import get_db
from app.schemas.bayes_chains import BayesEntryCreate, BayesLedger, EvidenceReportingLinks, ReportingChains, ReportingLinkCreate
from app.services import bayes_service, investigation_service, reporting_chain_service as chains

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)

case_router = APIRouter(prefix="/investigations", tags=["bayesian ledger", "reporting chains"])
evidence_router = APIRouter(prefix="/evidence", tags=["reporting chains"])


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


@case_router.get("/{investigation_id}/judgments/{judgment_id}/bayes", response_model=BayesLedger)
def ledger(investigation_id: str, judgment_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """The evidence weighed against a judgment and the probability it implies, step by step."""
    inv = investigation_service.get_accessible(db, user, investigation_id)
    return bayes_service.ledger(db, user, inv, judgment_id)


@case_router.post("/{investigation_id}/judgments/{judgment_id}/bayes", response_model=BayesLedger, status_code=status.HTTP_201_CREATED)
def add_entry(investigation_id: str, judgment_id: str, payload: BayesEntryCreate, request: Request,
              user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    bayes_service.add(db, user, inv, judgment_id, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return bayes_service.ledger(db, user, inv, judgment_id)


@case_router.delete("/{investigation_id}/judgments/{judgment_id}/bayes/{entry_id}", response_model=BayesLedger)
def delete_entry(investigation_id: str, judgment_id: str, entry_id: str, request: Request,
                 user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    inv = investigation_service.get_accessible(db, user, investigation_id)
    bayes_service.delete(db, user, inv, judgment_id, entry_id, _rid(request))
    db.commit()
    return bayes_service.ledger(db, user, inv, judgment_id)


@case_router.get("/{investigation_id}/reporting-chains", response_model=ReportingChains)
def reporting_chains(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """How many independent origins stand behind the case's evidence; shared origins, loops and false confirmation."""
    inv = investigation_service.get_accessible(db, user, investigation_id)
    return chains.analyse(db, user, inv)


@evidence_router.get("/{evidence_id}/reporting-links", response_model=EvidenceReportingLinks)
def evidence_links(evidence_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return chains.links_of(db, user, evidence_id)


@evidence_router.post("/{evidence_id}/reporting-links", response_model=EvidenceReportingLinks, status_code=status.HTTP_201_CREATED)
def add_link(evidence_id: str, payload: ReportingLinkCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
             db: Session = Depends(get_db)):
    """Record that this report repeats, cites or shares an origin with another."""
    chains.link(db, user, evidence_id, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return chains.links_of(db, user, evidence_id)


@evidence_router.delete("/{evidence_id}/reporting-links/{link_id}", response_model=EvidenceReportingLinks)
def remove_link(evidence_id: str, link_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    chains.unlink(db, user, evidence_id, link_id, _rid(request))
    db.commit()
    return chains.links_of(db, user, evidence_id)
