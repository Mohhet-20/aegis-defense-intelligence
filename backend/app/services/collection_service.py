"""Collection plans: what will be collected to answer each intelligence requirement, from which kind of
source, by whom and by when, and what came back.

A task belongs to a requirement; it has a source type (human, signals, imagery, open source, sensor,
records, partner, other), a status (planned, tasked, collecting, reported, cancelled), an assignee who can
manage investigations, a due date, the result (needed to mark it reported) and optionally the case it feeds
(one the caller can open). The matrix shows, for every requirement still open, how many tasks each source
type carries, and flags the requirements nobody is collecting against. Changes are audited on the
requirement (`requirement.collection_*`).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Role
from app.models.investigation import Investigation
from app.models.tradecraft import COLLECTION_SOURCES, COLLECTION_STATUSES, CollectionTask
from app.models.user import User
from app.models.warning_intel import IntelligenceRequirement
from app.services import audit_service, investigation_service
from app.services.workspace_errors import conflict, invalid, not_found

MAX_PER_REQUIREMENT = 100
ACTIVE = ("planned", "tasked", "collecting")
OPEN_REQ = ("open", "partially_answered")


def _audit(db: Session, user: AuthenticatedUser, action: str, rid: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"requirement.collection_{action}", actor_user_id=user.id, organization_id=user.organization_id,
                         target_type="intelligence_requirement", target_id=rid, request_id=request_id, context_metadata=meta)


def _text(value: Optional[str], field: str, limit: int, required: bool = False) -> str:
    v = (value or "").strip()
    if required and not v:
        raise invalid(f"{field} is required.")
    if len(v) > limit:
        raise invalid(f"{field} is longer than {limit} characters.")
    return v


def _requirement(db: Session, user: AuthenticatedUser, rid: str) -> IntelligenceRequirement:
    r = db.get(IntelligenceRequirement, rid)
    if r is None or r.organization_id != user.organization_id:
        raise not_found("Requirement")
    return r


def _task(db: Session, user: AuthenticatedUser, tid: str) -> CollectionTask:
    t = db.get(CollectionTask, tid)
    if t is None or t.organization_id != user.organization_id:
        raise not_found("Collection task")
    return t


def _assignee(db: Session, user: AuthenticatedUser, uid: Optional[str]) -> Optional[str]:
    if not uid:
        return None
    u = db.get(User, uid)
    if u is None or u.organization_id != user.organization_id or not u.is_active or u.role == Role.VIEWER.value:
        raise invalid("The assignee must be an active member of the organization who can manage investigations.")
    return u.id


def _case(db: Session, user: AuthenticatedUser, investigation_id: Optional[str]) -> Optional[str]:
    if not investigation_id:
        return None
    return investigation_service.get_accessible(db, user, investigation_id).id


def _source(s: str) -> str:
    if s not in COLLECTION_SOURCES:
        raise invalid(f"Source type must be one of: {', '.join(COLLECTION_SOURCES)}.")
    return s


def is_overdue(t: CollectionTask, today: Optional[date] = None) -> bool:
    today = today or datetime.now(timezone.utc).date()
    return bool(t.due_date and t.due_date < today and t.status in ACTIVE)


def serialize(db: Session, user: AuthenticatedUser, tasks: list[CollectionTask]) -> list[dict]:
    uids = {t.assigned_user_id for t in tasks if t.assigned_user_id}
    names = {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(uids)))} if uids else {}
    inv_ids = {t.investigation_id for t in tasks if t.investigation_id}
    cases = {i.id: i for i in db.scalars(select(Investigation).where(Investigation.id.in_(inv_ids)))
             if investigation_service.user_can_access(db, user, i)} if inv_ids else {}
    reqs = {r.id: r for r in db.scalars(select(IntelligenceRequirement).where(
        IntelligenceRequirement.id.in_({t.requirement_id for t in tasks})))} if tasks else {}
    return [{
        "id": t.id, "requirement_id": t.requirement_id, "requirement_code": reqs[t.requirement_id].code if t.requirement_id in reqs else "",
        "title": t.title, "source_type": t.source_type, "status": t.status, "assigned_user_id": t.assigned_user_id,
        "assignee_name": names.get(t.assigned_user_id or ""), "due_date": t.due_date, "overdue": is_overdue(t), "result": t.result,
        "investigation_id": t.investigation_id if t.investigation_id in cases else None,
        "investigation_title": cases[t.investigation_id].title if t.investigation_id in cases else None,
        "investigation_hidden": bool(t.investigation_id and t.investigation_id not in cases),
        "created_at": t.created_at, "updated_at": t.updated_at,
    } for t in tasks]


def for_requirement(db: Session, user: AuthenticatedUser, rid: str) -> list[dict]:
    r = _requirement(db, user, rid)
    tasks = list(db.scalars(select(CollectionTask).where(CollectionTask.requirement_id == r.id).order_by(CollectionTask.created_at)))
    return serialize(db, user, tasks)


def summaries(db: Session, rids: list[str]) -> dict[str, dict]:
    """Per requirement: total tasks, active ones and reported ones (cancelled are left out of the total)."""
    out = {rid: {"total": 0, "active": 0, "reported": 0} for rid in rids}
    if not rids:
        return out
    for t in db.scalars(select(CollectionTask).where(CollectionTask.requirement_id.in_(rids))):
        if t.status == "cancelled":
            continue
        s = out[t.requirement_id]
        s["total"] += 1
        s["active" if t.status in ACTIVE else "reported"] += 1
    return out


def create(db: Session, user: AuthenticatedUser, *, requirement_id: str, title: str, source_type: str,
           assigned_user_id: Optional[str], due_date: Optional[date], investigation_id: Optional[str],
           request_id: Optional[str]) -> CollectionTask:
    r = _requirement(db, user, requirement_id)
    if r.status not in OPEN_REQ:
        raise conflict("Collection is planned only for open or partially answered requirements.")
    if len(list(db.scalars(select(CollectionTask.id).where(CollectionTask.requirement_id == r.id)))) >= MAX_PER_REQUIREMENT:
        raise conflict(f"At most {MAX_PER_REQUIREMENT} collection tasks per requirement.")
    t = CollectionTask(organization_id=r.organization_id, requirement_id=r.id, title=_text(title, "Title", 300, True),
                       source_type=_source(source_type), status="planned" if not assigned_user_id else "tasked",
                       assigned_user_id=_assignee(db, user, assigned_user_id), due_date=due_date, result="",
                       investigation_id=_case(db, user, investigation_id), created_by_user_id=user.id)
    db.add(t)
    db.flush()
    _audit(db, user, "add", r.id, request_id, task_id=t.id, source_type=t.source_type)
    return t


def update(db: Session, user: AuthenticatedUser, tid: str, fields: dict, request_id: Optional[str]) -> CollectionTask:
    t = _task(db, user, tid)
    before = t.status
    if fields.get("title") is not None:
        t.title = _text(fields["title"], "Title", 300, True)
    if fields.get("source_type") is not None:
        t.source_type = _source(fields["source_type"])
    if "assigned_user_id" in fields:
        t.assigned_user_id = _assignee(db, user, fields["assigned_user_id"])
    if "due_date" in fields:
        t.due_date = fields["due_date"]
    if "investigation_id" in fields:
        t.investigation_id = _case(db, user, fields["investigation_id"])
    if fields.get("result") is not None:
        t.result = _text(fields["result"], "Result", 2000)
    if fields.get("status") is not None:
        if fields["status"] not in COLLECTION_STATUSES:
            raise invalid(f"Status must be one of: {', '.join(COLLECTION_STATUSES)}.")
        t.status = fields["status"]
    if t.status == "reported" and not t.result:
        raise invalid("Write what came back before marking the task reported.")
    _audit(db, user, "update", t.requirement_id, request_id, task_id=t.id, fields=sorted(fields), before=before, after=t.status)
    db.flush()
    return t


def delete(db: Session, user: AuthenticatedUser, tid: str, request_id: Optional[str]) -> None:
    t = _task(db, user, tid)
    _audit(db, user, "delete", t.requirement_id, request_id, task_id=t.id, title=t.title[:100])
    db.delete(t)
    db.flush()


def matrix(db: Session, user: AuthenticatedUser) -> dict:
    """Open requirements × source types, the requirements with nothing being collected, and the caller's tasks."""
    reqs = list(db.scalars(select(IntelligenceRequirement).where(IntelligenceRequirement.organization_id == user.organization_id,
                                                                 IntelligenceRequirement.status.in_(OPEN_REQ))))
    reqs.sort(key=lambda r: (r.priority, r.ltiov or date.max, r.code))
    tasks = list(db.scalars(select(CollectionTask).where(CollectionTask.organization_id == user.organization_id)))
    by_req: dict[str, list[CollectionTask]] = {}
    for t in tasks:
        by_req.setdefault(t.requirement_id, []).append(t)
    rows = []
    for r in reqs:
        live = [t for t in by_req.get(r.id, []) if t.status != "cancelled"]
        cells = {s: {"active": 0, "reported": 0} for s in COLLECTION_SOURCES}
        for t in live:
            cells[t.source_type]["active" if t.status in ACTIVE else "reported"] += 1
        rows.append({"id": r.id, "code": r.code, "question": r.question, "priority": r.priority, "ltiov": r.ltiov,
                     "cells": cells, "active": sum(1 for t in live if t.status in ACTIVE),
                     "reported": sum(1 for t in live if t.status == "reported"),
                     "overdue": sum(1 for t in live if is_overdue(t)), "uncovered": not any(t.status in ACTIVE for t in live)})
    mine = sorted((t for t in tasks if t.assigned_user_id == user.id and t.status in ACTIVE),
                  key=lambda t: (t.due_date or date.max, t.created_at))
    used = [s for s in COLLECTION_SOURCES if any(row["cells"][s]["active"] + row["cells"][s]["reported"] for row in rows)]
    return {"sources": list(COLLECTION_SOURCES), "used_sources": used, "rows": rows,
            "uncovered": sum(1 for row in rows if row["uncovered"]),
            "overdue": sum(row["overdue"] for row in rows), "mine": serialize(db, user, mine)}
