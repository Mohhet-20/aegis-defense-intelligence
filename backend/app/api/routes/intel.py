"""Indicators & warnings, intelligence requirements, case briefing/redaction and case comparison.
`case_router` is registered before the investigations router so /investigations/compare is not read as an id."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Permission, Role, has_permission, require_permission
from app.db.session import get_db
from app.schemas.intel import (
    Briefing, CaseRequirement, Comparison, IndicatorCreate, IndicatorStatus, IndicatorUpdate, ProblemCreate, ProblemDetail,
    ProblemSummary, ProblemUpdate, RedactRequest, RedactResult, RequirementCreate, RequirementLinkCreate, RequirementOut,
    RequirementUpdate,
)
from app.services import case_briefing_service as briefing, investigation_list_service, investigation_service
from app.services import requirements_service as reqs, warning_service as warn

READ = require_permission(Permission.INVESTIGATION_READ)
MANAGE = require_permission(Permission.INVESTIGATION_MANAGE)

warnings_router = APIRouter(prefix="/warnings", tags=["indicators and warnings"])
requirements_router = APIRouter(prefix="/requirements", tags=["intelligence requirements"])
case_router = APIRouter(prefix="/investigations", tags=["case briefing"])


def _rid(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None)


# ---- indicators & warnings ----

@warnings_router.get("", response_model=list[ProblemSummary])
def list_problems(user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Warning problems, most severe first, each with its computed level and 7-day trend."""
    return warn.list_problems(db, user)


@warnings_router.post("", response_model=ProblemDetail, status_code=status.HTTP_201_CREATED)
def create_problem(payload: ProblemCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    p = warn.create_problem(db, user, title=payload.title, description=payload.description, request_id=_rid(request))
    db.commit()
    return warn.detail(db, user, p.id)


@warnings_router.get("/{problem_id}", response_model=ProblemDetail)
def get_problem(problem_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return warn.detail(db, user, problem_id)


@warnings_router.patch("/{problem_id}", response_model=ProblemDetail)
def update_problem(problem_id: str, payload: ProblemUpdate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                   db: Session = Depends(get_db)):
    warn.update_problem(db, user, problem_id, fields=payload.model_dump(exclude_unset=True), request_id=_rid(request))
    db.commit()
    return warn.detail(db, user, problem_id)


@warnings_router.delete("/{problem_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_problem(problem_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    warn.delete_problem(db, user, problem_id, request_id=_rid(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@warnings_router.post("/{problem_id}/indicators", response_model=ProblemDetail, status_code=status.HTTP_201_CREATED)
def add_indicator(problem_id: str, payload: IndicatorCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                  db: Session = Depends(get_db)):
    warn.add_indicator(db, user, problem_id, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return warn.detail(db, user, problem_id)


@warnings_router.patch("/{problem_id}/indicators/{indicator_id}", response_model=ProblemDetail)
def update_indicator(problem_id: str, indicator_id: str, payload: IndicatorUpdate, request: Request,
                     user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    warn.update_indicator(db, user, problem_id, indicator_id, fields=payload.model_dump(exclude_unset=True), request_id=_rid(request))
    db.commit()
    return warn.detail(db, user, problem_id)


@warnings_router.put("/{problem_id}/indicators/{indicator_id}/status", response_model=ProblemDetail)
def set_indicator_status(problem_id: str, indicator_id: str, payload: IndicatorStatus, request: Request,
                         user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    """Record a change: not_observed, possible, observed or confirmed, with an optional note."""
    warn.set_status(db, user, problem_id, indicator_id, status=payload.status, note=payload.note, request_id=_rid(request))
    db.commit()
    return warn.detail(db, user, problem_id)


@warnings_router.delete("/{problem_id}/indicators/{indicator_id}", response_model=ProblemDetail)
def delete_indicator(problem_id: str, indicator_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                     db: Session = Depends(get_db)):
    warn.delete_indicator(db, user, problem_id, indicator_id, request_id=_rid(request))
    db.commit()
    return warn.detail(db, user, problem_id)


# ---- intelligence requirements ----

@requirements_router.get("", response_model=list[RequirementOut])
def list_requirements(status_filter: Optional[str] = Query(default=None, alias="status"), user: AuthenticatedUser = Depends(READ),
                      db: Session = Depends(get_db)):
    """Open ones first, then by priority and LTIOV."""
    return reqs.list_requirements(db, user, status=status_filter)


@requirements_router.post("", response_model=RequirementOut, status_code=status.HTTP_201_CREATED)
def create_requirement(payload: RequirementCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    r = reqs.create(db, user, request_id=_rid(request), **payload.model_dump())
    db.commit()
    return reqs.one(db, user, r.id)


@requirements_router.patch("/{requirement_id}", response_model=RequirementOut)
def update_requirement(requirement_id: str, payload: RequirementUpdate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                       db: Session = Depends(get_db)):
    reqs.update(db, user, requirement_id, fields=payload.model_dump(exclude_unset=True), request_id=_rid(request))
    db.commit()
    return reqs.one(db, user, requirement_id)


@requirements_router.delete("/{requirement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_requirement(requirement_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE), db: Session = Depends(get_db)):
    reqs.delete(db, user, requirement_id, request_id=_rid(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@requirements_router.post("/{requirement_id}/links", response_model=RequirementOut, status_code=status.HTTP_201_CREATED)
def link_case(requirement_id: str, payload: RequirementLinkCreate, request: Request, user: AuthenticatedUser = Depends(MANAGE),
              db: Session = Depends(get_db)):
    reqs.link(db, user, requirement_id, payload.investigation_id, request_id=_rid(request))
    db.commit()
    return reqs.one(db, user, requirement_id)


@requirements_router.delete("/{requirement_id}/links/{investigation_id}", response_model=RequirementOut)
def unlink_case(requirement_id: str, investigation_id: str, request: Request, user: AuthenticatedUser = Depends(MANAGE),
                db: Session = Depends(get_db)):
    reqs.unlink(db, user, requirement_id, investigation_id, request_id=_rid(request))
    db.commit()
    return reqs.one(db, user, requirement_id)


# ---- per case: comparison (fixed path first), requirements, briefing ----

@case_router.get("/compare", response_model=Comparison)
def compare(ids: str = Query(..., max_length=200), user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    """Two or three cases side by side (`ids=a,b[,c]`), with what they share."""
    return briefing.compare(db, user, list(dict.fromkeys(investigation_list_service.parse_ids(ids, limit=4))))


@case_router.get("/{investigation_id}/requirements", response_model=list[CaseRequirement])
def case_requirements(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return reqs.for_investigation(db, user, investigation_service.get_accessible(db, user, investigation_id))


@case_router.get("/{investigation_id}/briefing", response_model=Briefing)
def get_briefing(investigation_id: str, user: AuthenticatedUser = Depends(READ), db: Session = Depends(get_db)):
    return briefing.briefing(db, user, investigation_service.get_accessible(db, user, investigation_id))


@case_router.post("/{investigation_id}/briefing/redact", response_model=RedactResult)
def redact_briefing(investigation_id: str, payload: RedactRequest, request: Request, user: AuthenticatedUser = Depends(READ),
                    db: Session = Depends(get_db)):
    """Preview the briefing with the chosen categories and terms blacked out. With `export: true` the caller is
    downloading it: needs `investigation:export` and is audited (`investigation.briefing_export`, counts only)."""
    inv = investigation_service.get_accessible(db, user, investigation_id)
    if payload.export and not has_permission(Role(user.role), Permission.INVESTIGATION_EXPORT):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Exporting a briefing needs the export permission.")
    text = briefing.briefing(db, user, inv)["markdown"]
    result = briefing.redact(db, user, text, categories=payload.categories, terms=payload.terms)
    if payload.export:
        briefing.record_export(db, user, inv, result["counts"], _rid(request))
        db.commit()
    return result
