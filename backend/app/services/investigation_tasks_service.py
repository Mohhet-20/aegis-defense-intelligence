"""Investigation tasks: a checklist inside a case.

Anyone who can manage investigations and open the case can add, edit, tick off or delete its tasks;
everyone who can open it can read them. An assignee must be an active person of the same
organization who can open the case (otherwise the task would point at someone who cannot see it),
and is notified (`investigation_task`, a personal notice that cannot be muted). An archived case's
tasks are read-only. Every change is audited on the investigation.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models.investigation import Investigation
from app.models.investigation_workspace import InvestigationTask
from app.models.user import User
from app.services import audit_service, collaboration_notice_service, investigation_service
from app.services.workspace_errors import invalid, not_found

MAX_TASKS_PER_INVESTIGATION = 200
_UNSET = object()


def list_tasks(db: Session, investigation: Investigation) -> list[InvestigationTask]:
    """Open tasks first (earliest due date first, undated last), then done ones, most recent first."""
    return list(db.execute(
        select(InvestigationTask).where(InvestigationTask.investigation_id == investigation.id)
        .order_by(InvestigationTask.done_at.is_not(None), InvestigationTask.done_at.desc(),
                  case((InvestigationTask.due_date.is_(None), 1), else_=0), InvestigationTask.due_date.asc(),
                  InvestigationTask.created_at.asc(), InvestigationTask.id.asc())
    ).scalars())


def get_task(db: Session, investigation: Investigation, task_id: str) -> InvestigationTask:
    task = db.get(InvestigationTask, task_id)
    if task is None or task.investigation_id != investigation.id:
        raise not_found("Task")
    return task


def _check_assignee(db: Session, investigation: Investigation, user_id: Optional[str]) -> None:
    if not user_id:
        return
    user = db.get(User, user_id)
    if user is None or user.organization_id != investigation.organization_id or not user.is_active:
        raise invalid("The assignee must be an active person in this organization")
    if not collaboration_notice_service.can_see(db, user, investigation):
        raise invalid("The assignee cannot open this investigation; add them as a member first")


def _clean_title(title: str) -> str:
    title = " ".join((title or "").split())
    if not title:
        raise invalid("A task needs a title")
    return title[:300]


def _audit(db: Session, investigation: Investigation, action: str, actor_user_id: str, task: InvestigationTask,
           request_id: Optional[str], **extra) -> None:
    audit_service.record(
        db, action=f"investigation.task_{action}", actor_user_id=actor_user_id, organization_id=investigation.organization_id,
        target_type="investigation", target_id=investigation.id, request_id=request_id,
        context_metadata={"task_id": task.id, "title": task.title, **extra},
    )


def create_task(db: Session, investigation: Investigation, *, title: str, actor_user_id: str,
                assignee_user_id: Optional[str] = None, due_date: Optional[date] = None,
                request_id: Optional[str] = None) -> InvestigationTask:
    investigation_service.assert_mutable(investigation)
    count = db.query(InvestigationTask).filter(InvestigationTask.investigation_id == investigation.id).count()
    if count >= MAX_TASKS_PER_INVESTIGATION:
        raise invalid(f"An investigation can have at most {MAX_TASKS_PER_INVESTIGATION} tasks")
    _check_assignee(db, investigation, assignee_user_id)
    task = InvestigationTask(organization_id=investigation.organization_id, investigation_id=investigation.id,
                             title=_clean_title(title), assignee_user_id=assignee_user_id or None, due_date=due_date,
                             created_by_user_id=actor_user_id)
    db.add(task)
    db.flush()
    _audit(db, investigation, "create", actor_user_id, task, request_id,
           assignee_user_id=task.assignee_user_id, due_date=str(due_date) if due_date else None)
    if task.assignee_user_id:
        collaboration_notice_service.task_assigned(db, investigation, actor_user_id=actor_user_id, task=task)
    db.flush()
    return task


def add_starter_tasks(db: Session, investigation: Investigation, *, titles, template_key: str, actor_user_id: str,
                      request_id: Optional[str] = None) -> list[InvestigationTask]:
    """Unassigned, undated tasks from a template; one audit record lists them all."""
    tasks = [InvestigationTask(organization_id=investigation.organization_id, investigation_id=investigation.id,
                               title=_clean_title(t), created_by_user_id=actor_user_id) for t in titles]
    db.add_all(tasks)
    db.flush()
    audit_service.record(
        db, action="investigation.tasks_from_template", actor_user_id=actor_user_id,
        organization_id=investigation.organization_id, target_type="investigation", target_id=investigation.id,
        request_id=request_id, context_metadata={"template": template_key, "titles": [t.title for t in tasks]},
    )
    return tasks


def update_task(db: Session, investigation: Investigation, task: InvestigationTask, *, actor_user_id: str,
                title: Optional[str] = None, assignee_user_id=_UNSET, due_date=_UNSET, done: Optional[bool] = None,
                request_id: Optional[str] = None) -> InvestigationTask:
    investigation_service.assert_mutable(investigation)
    changes: dict = {}
    if title is not None and _clean_title(title) != task.title:
        changes["title"] = {"from": task.title, "to": _clean_title(title)}
        task.title = _clean_title(title)
    previous_assignee = task.assignee_user_id
    if assignee_user_id is not _UNSET and (assignee_user_id or None) != task.assignee_user_id:
        _check_assignee(db, investigation, assignee_user_id)
        changes["assignee_user_id"] = {"from": task.assignee_user_id, "to": assignee_user_id or None}
        task.assignee_user_id = assignee_user_id or None
    if due_date is not _UNSET and due_date != task.due_date:
        changes["due_date"] = {"from": str(task.due_date) if task.due_date else None, "to": str(due_date) if due_date else None}
        task.due_date = due_date
    if done is not None and done != (task.done_at is not None):
        changes["done"] = done
        task.done_at = datetime.now(timezone.utc) if done else None
        task.done_by_user_id = actor_user_id if done else None
    if not changes:
        return task
    db.add(task)
    db.flush()
    _audit(db, investigation, "update", actor_user_id, task, request_id, changes=changes)
    if task.assignee_user_id and task.assignee_user_id != previous_assignee:
        collaboration_notice_service.task_assigned(db, investigation, actor_user_id=actor_user_id, task=task)
    db.flush()
    return task


def delete_task(db: Session, investigation: Investigation, task: InvestigationTask, *, actor_user_id: str,
                request_id: Optional[str] = None) -> None:
    investigation_service.assert_mutable(investigation)
    _audit(db, investigation, "delete", actor_user_id, task, request_id)
    db.delete(task)
    db.flush()
