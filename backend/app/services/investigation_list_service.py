"""List-level views of investigations: task progress per case, CSV export, and the due-date calendar.

All of them start from the same access-filtered query as the list (restricted cases appear only for
their owner, members and administrators), so nothing here shows more than the list would.
"""
from __future__ import annotations

import csv
import io
from datetime import date
from typing import Iterable, Optional

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.investigation import Investigation
from app.models.investigation_workspace import InvestigationTask
from app.models.user import User
from app.services import investigation_service

MAX_EXPORT_ROWS = 5000
MAX_CALENDAR_DAYS = 62
CSV_COLUMNS = ("id", "title", "status", "priority", "assignee", "due_date", "tags", "restricted", "open_tasks",
               "done_tasks", "created_at", "updated_at")


def visible_ids(db: Session, user: AuthenticatedUser, ids: Iterable[str]) -> list[str]:
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    stmt = investigation_service.list_investigations_query(user.organization_id, user=user, include_archived=True)
    return list(db.scalars(stmt.with_only_columns(Investigation.id).where(Investigation.id.in_(ids)).order_by(None)))


def task_progress(db: Session, ids: list[str]) -> dict[str, dict]:
    """{investigation_id: {"open": n, "done": n}} for the given (already access-checked) ids."""
    out = {i: {"open": 0, "done": 0} for i in ids}
    if not ids:
        return out
    rows = db.execute(select(
        InvestigationTask.investigation_id,
        func.sum(case((InvestigationTask.done_at.is_(None), 1), else_=0)),
        func.sum(case((InvestigationTask.done_at.is_not(None), 1), else_=0)),
    ).where(InvestigationTask.investigation_id.in_(ids)).group_by(InvestigationTask.investigation_id))
    for inv_id, open_n, done_n in rows:
        out[inv_id] = {"open": int(open_n or 0), "done": int(done_n or 0)}
    return out


def _safe(value: str) -> str:
    """Spreadsheet formula injection: a cell starting with = + - @ (or a tab/CR) is prefixed with '."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def export_csv(db: Session, stmt) -> tuple[str, int, bool]:
    """CSV of the list query's rows (at most MAX_EXPORT_ROWS). Returns (text, rows, truncated)."""
    rows = list(db.scalars(stmt.limit(MAX_EXPORT_ROWS + 1)))
    truncated = len(rows) > MAX_EXPORT_ROWS
    rows = rows[:MAX_EXPORT_ROWS]
    users = {u.id: u.username for u in db.scalars(select(User).where(User.id.in_({r.assigned_user_id for r in rows if r.assigned_user_id})))}
    progress = task_progress(db, [r.id for r in rows])
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow([_safe(str(v)) for v in (
            r.id, r.title, r.status, r.priority, users.get(r.assigned_user_id, ""), r.due_date.isoformat() if r.due_date else "",
            ";".join(r.tags or []), "yes" if r.is_restricted else "no", progress[r.id]["open"], progress[r.id]["done"],
            r.created_at.isoformat(), r.updated_at.isoformat())])
    return buf.getvalue(), len(rows), truncated


def calendar(db: Session, user: AuthenticatedUser, *, start: date, end: date, mine: bool) -> list[dict]:
    """Due dates between start and end (inclusive) of cases the caller can open that are not closed or
    archived, and of open tasks in those cases. ``mine``: only cases assigned to the caller and tasks
    given to them."""
    base = investigation_service.list_investigations_query(user.organization_id, user=user).order_by(None)
    live = base.where(Investigation.status.not_in(("closed", "archived")))
    items: list[dict] = []
    cases_stmt = live.where(Investigation.due_date.is_not(None), Investigation.due_date >= start, Investigation.due_date <= end)
    if mine:
        cases_stmt = cases_stmt.where(Investigation.assigned_user_id == user.id)
    for inv in db.scalars(cases_stmt):
        items.append({"type": "investigation", "id": inv.id, "investigation_id": inv.id, "title": inv.title,
                      "investigation_title": inv.title, "due_date": inv.due_date, "priority": inv.priority, "status": inv.status})
    visible = live.with_only_columns(Investigation.id).subquery()
    task_stmt = (select(InvestigationTask, Investigation.title, Investigation.priority)
                 .join(Investigation, Investigation.id == InvestigationTask.investigation_id)
                 .where(InvestigationTask.investigation_id.in_(select(visible.c.id)), InvestigationTask.done_at.is_(None),
                        InvestigationTask.due_date.is_not(None), InvestigationTask.due_date >= start, InvestigationTask.due_date <= end))
    if mine:
        task_stmt = task_stmt.where(InvestigationTask.assignee_user_id == user.id)
    for task, inv_title, priority in db.execute(task_stmt):
        items.append({"type": "task", "id": task.id, "investigation_id": task.investigation_id, "title": task.title,
                      "investigation_title": inv_title, "due_date": task.due_date, "priority": priority, "status": "open"})
    rank = {"urgent": 0, "high": 1, "normal": 2, "low": 3}
    items.sort(key=lambda i: (i["due_date"], i["type"] != "investigation", rank.get(i["priority"], 9), i["title"].lower()))
    return items


def parse_ids(raw: Optional[str], limit: int = 100) -> list[str]:
    return [x for x in (raw or "").split(",") if x][:limit]
