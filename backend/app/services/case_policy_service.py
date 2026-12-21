"""The organization's case policy: default due dates by priority, and whether open tasks block closing.

Both are off until an administrator sets them (GET/PUT /organization/case-policy). A default due date
applies only when the creator gives none; it is copied onto the case, so changing the policy later
never moves existing due dates.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.investigation import INVESTIGATION_PRIORITIES, Investigation
from app.models.investigation_workspace import InvestigationTask
from app.models.organization import Organization
from app.services.workspace_errors import conflict

MAX_DAYS = 365


def _org(db: Session, organization_id: str) -> Organization:
    return db.get(Organization, organization_id)


def get(db: Session, organization_id: str) -> dict:
    org = _org(db, organization_id)
    return {
        "due_days": {p: getattr(org, f"due_days_{p}") for p in INVESTIGATION_PRIORITIES},
        "close_requires_tasks_done": bool(org.close_requires_tasks_done),
        "close_requires_challenges_answered": bool(org.close_requires_challenges_answered),
    }


def set_policy(db: Session, organization_id: str, *, due_days: dict[str, Optional[int]], close_requires_tasks_done: bool,
               close_requires_challenges_answered: bool = False) -> dict:
    org = _org(db, organization_id)
    for p in INVESTIGATION_PRIORITIES:
        if p in due_days:
            setattr(org, f"due_days_{p}", due_days[p])
    org.close_requires_tasks_done = close_requires_tasks_done
    org.close_requires_challenges_answered = close_requires_challenges_answered
    db.flush()
    return get(db, organization_id)


def default_due_date(db: Session, organization_id: str, priority: str, today: Optional[date] = None) -> Optional[date]:
    days = getattr(_org(db, organization_id), f"due_days_{priority}", None)
    return (today or date.today()) + timedelta(days=days) if days is not None else None


def open_task_count(db: Session, investigation_id: str) -> int:
    return db.scalar(select(func.count()).select_from(InvestigationTask).where(
        InvestigationTask.investigation_id == investigation_id, InvestigationTask.done_at.is_(None))) or 0


def assert_can_close(db: Session, investigation: Investigation) -> None:
    org = _org(db, investigation.organization_id)
    if org is None:
        return
    if org.close_requires_challenges_answered:
        from app.services.analysis_service import open_challenge_count

        c = open_challenge_count(db, investigation.id)
        if c:
            raise conflict(f"This investigation has {c} open {'challenge' if c == 1 else 'challenges'}. Your organization "
                           "requires every devil's-advocate challenge to be answered before a case is closed.")
    if not org.close_requires_tasks_done:
        return
    n = open_task_count(db, investigation.id)
    if n:
        raise conflict(f"This investigation has {n} open {'task' if n == 1 else 'tasks'}. Your organization requires "
                       "every task to be done (or deleted) before a case is closed.")
