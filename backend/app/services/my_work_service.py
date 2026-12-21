""""My work": what is waiting for the signed-in person across investigations.

* Investigations assigned to them that are still in progress (draft, open, active, pending review).
* Investigations waiting for their review: they are a `reviewer` member and the case is pending review.
* Open review questions assigned to them.
* Open tasks assigned to them (earliest due date first).
* Investigations they follow that are not archived (not counted as waiting; listed for convenience).

Everything is re-checked against the person's current access (`investigation_service.user_can_access`),
because being asked a question in a restricted case does not by itself let someone open it: such a
question is left out rather than shown with a link that would answer 404. Lists are capped; the
totals count everything that is visible.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.investigation import Investigation
from app.models.investigation_workspace import InvestigationFollower, InvestigationMember, InvestigationNote, InvestigationTask
from app.models.user import User
from app.services import investigation_service

IN_PROGRESS = ("draft", "open", "active", "pending_review")
LIST_LIMIT = 50
EXCERPT_CHARS = 300

_PRIORITY_RANK = case(
    {"urgent": 0, "high": 1, "normal": 2, "low": 3}, value=Investigation.priority, else_=4,
)


def _visible(db: Session, user: AuthenticatedUser, investigations) -> list[Investigation]:
    return [inv for inv in investigations if investigation_service.user_can_access(db, user, inv)]


def _excerpt(text: str) -> str:
    flat = " ".join((text or "").split())
    return flat if len(flat) <= EXCERPT_CHARS else flat[: EXCERPT_CHARS - 1].rstrip() + "…"


def my_work(db: Session, user: AuthenticatedUser) -> dict:
    org = user.organization_id
    assigned = _visible(db, user, db.execute(
        select(Investigation)
        .where(Investigation.organization_id == org, Investigation.assigned_user_id == user.id,
               Investigation.status.in_(IN_PROGRESS))
        .order_by(_PRIORITY_RANK, Investigation.due_date.is_(None), Investigation.due_date.asc(),
                  Investigation.updated_at.desc())
    ).scalars())

    to_review = _visible(db, user, db.execute(
        select(Investigation)
        .where(Investigation.organization_id == org, Investigation.status == "pending_review",
               Investigation.id.in_(select(InvestigationMember.investigation_id).where(
                   InvestigationMember.user_id == user.id, InvestigationMember.role == "reviewer")))
        .order_by(_PRIORITY_RANK, Investigation.updated_at.asc())
    ).scalars())

    following = _visible(db, user, db.execute(
        select(Investigation)
        .where(Investigation.organization_id == org, Investigation.status != "archived",
               Investigation.id.in_(select(InvestigationFollower.investigation_id).where(
                   InvestigationFollower.user_id == user.id)))
        .order_by(Investigation.updated_at.desc())
    ).scalars())

    rows = db.execute(
        select(InvestigationNote, Investigation)
        .join(Investigation, Investigation.id == InvestigationNote.investigation_id)
        .where(InvestigationNote.organization_id == org, InvestigationNote.assignee_user_id == user.id,
               InvestigationNote.note_kind == "review_question", InvestigationNote.resolution_status == "open",
               Investigation.status != "archived")
        .order_by(InvestigationNote.created_at.asc())
    ).all()
    access: dict[str, bool] = {}
    questions = []
    for note, inv in rows:
        if inv.id not in access:
            access[inv.id] = investigation_service.user_can_access(db, user, inv)
        if access[inv.id]:
            questions.append((note, inv))

    task_rows = db.execute(
        select(InvestigationTask, Investigation)
        .join(Investigation, Investigation.id == InvestigationTask.investigation_id)
        .where(InvestigationTask.organization_id == org, InvestigationTask.assignee_user_id == user.id,
               InvestigationTask.done_at.is_(None), Investigation.status != "archived")
        .order_by(case((InvestigationTask.due_date.is_(None), 1), else_=0), InvestigationTask.due_date.asc(),
                  InvestigationTask.created_at.asc())
    ).all()
    tasks = []
    for task, inv in task_rows:
        if inv.id not in access:
            access[inv.id] = investigation_service.user_can_access(db, user, inv)
        if access[inv.id]:
            tasks.append((task, inv))

    authors = {u.id: (u.display_name or u.username) for u in db.execute(
        select(User).where(User.id.in_({n.author_user_id for n, _ in questions if n.author_user_id}))
    ).scalars()} if questions else {}

    def summary(inv: Investigation) -> dict:
        return {"id": inv.id, "title": inv.title, "status": inv.status, "priority": inv.priority,
                "is_restricted": inv.is_restricted, "updated_at": inv.updated_at, "due_date": inv.due_date}

    today = datetime.now(timezone.utc).date()

    return {
        "assigned": [summary(i) for i in assigned[:LIST_LIMIT]],
        "assigned_total": len(assigned),
        "to_review": [summary(i) for i in to_review[:LIST_LIMIT]],
        "to_review_total": len(to_review),
        "questions": [{
            "note_id": n.id, "investigation_id": inv.id, "investigation_title": inv.title,
            "body": _excerpt(n.body), "author_name": authors.get(n.author_user_id), "created_at": n.created_at,
        } for n, inv in questions[:LIST_LIMIT]],
        "questions_total": len(questions),
        "following": [summary(i) for i in following[:LIST_LIMIT]],
        "following_total": len(following),
        "tasks": [{
            "task_id": t.id, "investigation_id": inv.id, "investigation_title": inv.title, "title": t.title,
            "due_date": t.due_date, "created_at": t.created_at,
        } for t, inv in tasks[:LIST_LIMIT]],
        "tasks_total": len(tasks),
        "overdue_total": sum(1 for i in assigned if i.due_date is not None and i.due_date < today),
    }
