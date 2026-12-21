"""Links between investigations ("related", "duplicate", "follow_up"); see InvestigationRelation.

A relation is listed on both cases, phrased from the case being viewed ("Duplicate of", "Has
duplicate"), and only when the viewer can open the other case: a hidden link is counted, never named.
Adding or removing one is audited on the case it was made from, naming both cases.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.investigation import Investigation
from app.models.investigation_workspace import RELATION_KINDS, InvestigationRelation
from app.services import audit_service, investigation_service
from app.services.workspace_errors import conflict, invalid, not_found

MAX_RELATIONS = 50
LABELS = {
    ("related", "outgoing"): "Related to", ("related", "incoming"): "Related to",
    ("duplicate", "outgoing"): "Duplicate of", ("duplicate", "incoming"): "Has duplicate",
    ("follow_up", "outgoing"): "Follow-up of", ("follow_up", "incoming"): "Followed up by",
}


def _pair(db: Session, a: str, b: str) -> Optional[InvestigationRelation]:
    return db.scalar(select(InvestigationRelation).where(or_(
        (InvestigationRelation.from_investigation_id == a) & (InvestigationRelation.to_investigation_id == b),
        (InvestigationRelation.from_investigation_id == b) & (InvestigationRelation.to_investigation_id == a))))


def list_for(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict:
    rows = list(db.scalars(select(InvestigationRelation).where(or_(
        InvestigationRelation.from_investigation_id == inv.id, InvestigationRelation.to_investigation_id == inv.id))
        .order_by(InvestigationRelation.created_at)))
    items, hidden = [], 0
    for r in rows:
        outgoing = r.from_investigation_id == inv.id
        other = db.get(Investigation, r.to_investigation_id if outgoing else r.from_investigation_id)
        if other is None or not investigation_service.user_can_access(db, user, other):
            hidden += 1
            continue
        direction = "outgoing" if outgoing else "incoming"
        items.append({
            "id": r.id, "kind": r.kind, "direction": direction, "label": LABELS[(r.kind, direction)], "note": r.note,
            "created_at": r.created_at,
            "other": {"id": other.id, "title": other.title, "status": other.status, "priority": other.priority},
        })
    return {"items": items, "hidden_count": hidden}


def add(db: Session, user: AuthenticatedUser, inv: Investigation, *, to_investigation_id: str, kind: str, note: str,
        request_id: Optional[str]) -> InvestigationRelation:
    investigation_service.assert_mutable(inv)
    if kind not in RELATION_KINDS:
        raise invalid(f"kind must be one of {RELATION_KINDS}")
    if to_investigation_id == inv.id:
        raise invalid("An investigation cannot be linked to itself")
    other = investigation_service.get_accessible(db, user, to_investigation_id)  # 404 if not visible
    if _pair(db, inv.id, other.id) is not None:
        raise conflict("These investigations are already linked")
    count = db.scalar(select(InvestigationRelation.id).where(or_(
        InvestigationRelation.from_investigation_id == inv.id, InvestigationRelation.to_investigation_id == inv.id))
        .offset(MAX_RELATIONS - 1).limit(1))
    if count is not None:
        raise conflict(f"An investigation can have at most {MAX_RELATIONS} links")
    r = InvestigationRelation(organization_id=inv.organization_id, from_investigation_id=inv.id, to_investigation_id=other.id,
                              kind=kind, note=note.strip(), created_by_user_id=user.id)
    db.add(r)
    db.flush()
    audit_service.record(db, action="investigation.relation_add", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id,
                         context_metadata={"relation_id": r.id, "kind": kind, "other_investigation_id": other.id})
    return r


def remove(db: Session, user: AuthenticatedUser, inv: Investigation, relation_id: str, *, request_id: Optional[str]) -> None:
    investigation_service.assert_mutable(inv)
    r = db.get(InvestigationRelation, relation_id)
    if r is None or inv.id not in (r.from_investigation_id, r.to_investigation_id):
        raise not_found("Relation")
    other_id = r.to_investigation_id if r.from_investigation_id == inv.id else r.from_investigation_id
    other = db.get(Investigation, other_id)
    if other is None or not investigation_service.user_can_access(db, user, other):
        raise not_found("Relation")
    audit_service.record(db, action="investigation.relation_remove", actor_user_id=user.id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id,
                         context_metadata={"relation_id": r.id, "kind": r.kind, "other_investigation_id": other_id})
    db.delete(r)
    db.flush()


def create_follow_up(db: Session, user: AuthenticatedUser, original: Investigation, *, title: Optional[str],
                     copy_open_tasks: bool, request_id: Optional[str]) -> Investigation:
    """A new case that continues ``original``: copies its description, priority, purpose, scope, tags,
    restriction and members, assigns it to the caller, optionally copies its open tasks (title,
    assignee, due date), and links it as a follow-up. Evidence, notes and links are not copied: they
    stay on the original, which the link points to. Works on closed and archived cases too."""
    from app.models.investigation_workspace import InvestigationMember, InvestigationTask
    from app.services import case_policy_service

    new = investigation_service.create_investigation(
        db, organization_id=original.organization_id, actor_user_id=user.id,
        title=(title or f"Follow-up: {original.title}")[:300], description=original.description,
        priority=original.priority, purpose=original.purpose, scope=original.scope, tags=list(original.tags or []),
        is_restricted=original.is_restricted, assigned_user_id=user.id,
        due_date=case_policy_service.default_due_date(db, original.organization_id, original.priority),
    )
    audit_service.record(db, action="investigation.create", actor_user_id=user.id, organization_id=new.organization_id,
                         target_type="investigation", target_id=new.id, request_id=request_id,
                         context_metadata={"follow_up_of": original.id})
    copied = set()
    for m in db.scalars(select(InvestigationMember).where(InvestigationMember.investigation_id == original.id)):
        if m.user_id != user.id:
            investigation_service.add_member(db, new, user_id=m.user_id, role=m.role, actor_user_id=user.id, request_id=request_id)
            copied.add(m.user_id)
    if original.assigned_user_id and original.assigned_user_id not in copied | {user.id}:
        # The original owner keeps access to the continuation of their case, even when it is restricted.
        investigation_service.add_member(db, new, user_id=original.assigned_user_id, role="member",
                                         actor_user_id=user.id, request_id=request_id)
    if copy_open_tasks:
        open_tasks = list(db.scalars(select(InvestigationTask).where(
            InvestigationTask.investigation_id == original.id, InvestigationTask.done_at.is_(None))
            .order_by(InvestigationTask.created_at)))
        copies = [InvestigationTask(organization_id=new.organization_id, investigation_id=new.id, title=t.title,
                                    assignee_user_id=t.assignee_user_id, due_date=t.due_date, created_by_user_id=user.id)
                  for t in open_tasks]
        db.add_all(copies)
        if copies:
            audit_service.record(db, action="investigation.tasks_copied", actor_user_id=user.id,
                                 organization_id=new.organization_id, target_type="investigation", target_id=new.id,
                                 request_id=request_id, context_metadata={"from": original.id, "titles": [t.title for t in copies]})
    r = InvestigationRelation(organization_id=new.organization_id, from_investigation_id=new.id,
                              to_investigation_id=original.id, kind="follow_up", note="", created_by_user_id=user.id)
    db.add(r)
    db.flush()
    audit_service.record(db, action="investigation.relation_add", actor_user_id=user.id, organization_id=new.organization_id,
                         target_type="investigation", target_id=new.id, request_id=request_id,
                         context_metadata={"relation_id": r.id, "kind": "follow_up", "other_investigation_id": original.id})
    return new
