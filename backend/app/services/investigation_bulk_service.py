"""One change applied to many investigations at once (the list's bulk actions).

Every investigation is checked on its own: one the caller cannot open is reported as ``not_found``
(the same answer as a missing id, so nothing leaks about restricted cases), an archived one as
``archived``, and one whose tags would exceed the limit as ``too_many_tags``. The others are changed,
each with its own ``investigation.update`` audit record marked ``bulk``, and a new assignee is told
about each case as if it had been assigned on its own. Nothing is half-applied to a single case.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.workspace_errors import invalid
from app.core.security import AuthenticatedUser
from app.models.investigation import Investigation
from app.models.user import User
from app.schemas.investigation import InvestigationBulkUpdate
from app.services import audit_service, collaboration_notice_service, investigation_service

MAX_TAGS = 20


def bulk_update(db: Session, user: AuthenticatedUser, payload: InvestigationBulkUpdate, *,
                request_id: Optional[str]) -> dict:
    given = payload.model_fields_set
    if "assigned_user_id" in given and payload.assigned_user_id is not None:
        assignee = db.get(User, payload.assigned_user_id)
        if assignee is None or assignee.organization_id != user.organization_id or not assignee.is_active:
            raise invalid("assigned_user_id must be an active user in your organization")

    found = {i.id: i for i in db.scalars(select(Investigation).where(
        Investigation.id.in_(payload.investigation_ids), Investigation.organization_id == user.organization_id))}
    updated: list[str] = []
    unchanged: list[str] = []
    skipped: list[dict] = []
    for inv_id in payload.investigation_ids:
        inv = found.get(inv_id)
        if inv is None or not investigation_service.user_can_access(db, user, inv):
            skipped.append({"id": inv_id, "reason": "not_found"})
            continue
        if inv.status == "archived":
            skipped.append({"id": inv_id, "reason": "archived"})
            continue
        changes: dict = {}
        if "priority" in given and inv.priority != payload.priority:
            changes["priority"] = {"before": inv.priority, "after": payload.priority}
        if "assigned_user_id" in given and inv.assigned_user_id != payload.assigned_user_id:
            changes["assigned_user_id"] = {"before": inv.assigned_user_id, "after": payload.assigned_user_id}
        if "due_date" in given and inv.due_date != payload.due_date:
            changes["due_date"] = {"before": inv.due_date.isoformat() if inv.due_date else None,
                                   "after": payload.due_date.isoformat() if payload.due_date else None}
        tags = list(inv.tags or [])
        new_tags = [t for t in tags if t not in payload.remove_tags]
        new_tags += [t for t in payload.add_tags if t not in new_tags]
        if len(new_tags) > MAX_TAGS:
            skipped.append({"id": inv_id, "reason": "too_many_tags"})
            continue
        if new_tags != tags:
            changes["tags"] = {"before": tags, "after": new_tags}
        if not changes:
            unchanged.append(inv_id)
            continue
        previous_assignee = inv.assigned_user_id
        if "priority" in changes:
            inv.priority = payload.priority
        if "assigned_user_id" in changes:
            inv.assigned_user_id = payload.assigned_user_id
        if "due_date" in changes:
            inv.due_date = payload.due_date
        if "tags" in changes:
            inv.tags = new_tags
        db.add(inv)
        audit_service.record(
            db, action="investigation.update", actor_user_id=user.id, organization_id=user.organization_id,
            target_type="investigation", target_id=inv.id, request_id=request_id,
            context_metadata={"bulk": True, "changes": changes})
        if inv.assigned_user_id and inv.assigned_user_id != previous_assignee:
            collaboration_notice_service.investigation_assigned(
                db, inv, actor_user_id=user.id, assignee_user_id=inv.assigned_user_id)
        updated.append(inv_id)
    db.flush()
    return {"updated": updated, "unchanged": unchanged, "skipped": skipped}
