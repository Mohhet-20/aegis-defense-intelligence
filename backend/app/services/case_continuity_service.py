"""Decision log and handover briefs for an investigation (see app/models/case_continuity.py).

Decisions are append-only: recording one that supersedes another marks the old one superseded and links
the two; reversing needs a reason. Nothing is ever edited in place.

A handover passes the case to someone who can open it, with a written brief and a snapshot of the case's
state (health factors, open tasks, open challenges, untested assumptions, leading hypothesis). Optionally it
also reassigns the case. Only one handover per case can wait for acknowledgement at a time; the recipient
acknowledges it (with an optional note) and the sender may cancel it until then. Both sides are notified.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Role
from app.models.case_continuity import InvestigationDecision, InvestigationHandover
from app.models.investigation import Investigation
from app.models.user import User
from app.services import audit_service, collaboration_notice_service as notices, investigation_service
from app.services.investigation_service import assert_mutable
from app.services.workspace_errors import conflict, forbidden, invalid, not_found

MAX_DECISIONS = 200
MAX_HANDOVERS = 100


def _audit(db: Session, inv: Investigation, user_id: str, action: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"investigation.{action}", actor_user_id=user_id, organization_id=inv.organization_id,
                         target_type="investigation", target_id=inv.id, request_id=request_id, context_metadata=meta)


def _text(value: Optional[str], field: str, limit: int, required: bool = False) -> str:
    v = (value or "").strip()
    if required and not v:
        raise invalid(f"{field} is required.")
    if len(v) > limit:
        raise invalid(f"{field} is longer than {limit} characters.")
    return v


# ---- decision log ------------------------------------------------------------------------------

def list_decisions(db: Session, inv: Investigation) -> list[InvestigationDecision]:
    return list(db.scalars(select(InvestigationDecision).where(InvestigationDecision.investigation_id == inv.id)
                           .order_by(InvestigationDecision.created_at.desc(), InvestigationDecision.id)))


def _decision(db: Session, inv: Investigation, decision_id: str) -> InvestigationDecision:
    d = db.get(InvestigationDecision, decision_id)
    if d is None or d.investigation_id != inv.id:
        raise not_found("Decision")
    return d


def record_decision(db: Session, inv: Investigation, user: AuthenticatedUser, *, title: str, decision: str, rationale: str,
                    alternatives: str, supersedes_id: Optional[str], request_id: Optional[str]) -> InvestigationDecision:
    assert_mutable(inv)
    if len(list_decisions(db, inv)) >= MAX_DECISIONS:
        raise conflict(f"A case can hold at most {MAX_DECISIONS} decisions.")
    old = None
    if supersedes_id:
        old = _decision(db, inv, supersedes_id)
        if old.status != "active":
            raise conflict("Only an active decision can be superseded.")
    d = InvestigationDecision(
        organization_id=inv.organization_id, investigation_id=inv.id, title=_text(title, "Title", 200, True),
        decision=_text(decision, "Decision", 2000, True), rationale=_text(rationale, "Rationale", 4000),
        alternatives=_text(alternatives, "Alternatives", 2000), decided_by_user_id=user.id,
        supersedes_id=old.id if old else None, status="active", reversed_reason="")
    db.add(d)
    db.flush()
    if old is not None:
        old.status, old.superseded_by_id = "superseded", d.id
    _audit(db, inv, user.id, "decision_record", request_id, decision_id=d.id, supersedes_id=d.supersedes_id)
    return d


def reverse_decision(db: Session, inv: Investigation, user: AuthenticatedUser, decision_id: str, *, reason: str,
                     request_id: Optional[str]) -> InvestigationDecision:
    assert_mutable(inv)
    d = _decision(db, inv, decision_id)
    if d.status != "active":
        raise conflict("Only an active decision can be reversed.")
    d.reversed_reason = _text(reason, "Reason", 2000, True)
    d.status, d.reversed_by_user_id, d.reversed_at = "reversed", user.id, datetime.now(timezone.utc)
    _audit(db, inv, user.id, "decision_reverse", request_id, decision_id=d.id)
    db.flush()
    return d


# ---- handovers ---------------------------------------------------------------------------------

def list_handovers(db: Session, inv: Investigation) -> list[InvestigationHandover]:
    return list(db.scalars(select(InvestigationHandover).where(InvestigationHandover.investigation_id == inv.id)
                           .order_by(InvestigationHandover.created_at.desc(), InvestigationHandover.id)))


def pending_for(db: Session, user: AuthenticatedUser) -> list[tuple[InvestigationHandover, Investigation]]:
    """Handovers waiting for the caller to acknowledge, on cases they can still open."""
    rows = db.execute(select(InvestigationHandover, Investigation)
                      .join(Investigation, Investigation.id == InvestigationHandover.investigation_id)
                      .where(InvestigationHandover.organization_id == user.organization_id,
                             InvestigationHandover.to_user_id == user.id, InvestigationHandover.status == "pending",
                             Investigation.status != "archived")
                      .order_by(InvestigationHandover.created_at.asc())).all()
    return [(h, inv) for h, inv in rows if investigation_service.user_can_access(db, user, inv)]


def _handover(db: Session, inv: Investigation, handover_id: str) -> InvestigationHandover:
    h = db.get(InvestigationHandover, handover_id)
    if h is None or h.investigation_id != inv.id:
        raise not_found("Handover")
    return h


def create_handover(db: Session, inv: Investigation, user: AuthenticatedUser, *, to_user_id: str, summary: str,
                    next_steps: str, open_questions: str, risks: str, reassign: bool,
                    request_id: Optional[str]) -> InvestigationHandover:
    from app.services import case_health_service  # health imports this module's model only; avoid a cycle

    assert_mutable(inv)
    if to_user_id == user.id:
        raise invalid("Hand the case to someone else.")
    recipient = db.get(User, to_user_id)
    if recipient is None or recipient.organization_id != inv.organization_id or not notices.can_see(db, recipient, inv):
        raise invalid("That person cannot open this case. Add them as a member first.")
    if recipient.role == Role.VIEWER.value:
        raise invalid("A viewer cannot take over a case.")
    if db.scalar(select(InvestigationHandover.id).where(InvestigationHandover.investigation_id == inv.id,
                                                        InvestigationHandover.status == "pending")):
        raise conflict("A handover is already waiting for acknowledgement. It must be acknowledged or cancelled first.")
    if len(list_handovers(db, inv)) >= MAX_HANDOVERS:
        raise conflict(f"A case can hold at most {MAX_HANDOVERS} handovers.")
    snapshot = case_health_service.snapshot(db, inv)
    h = InvestigationHandover(
        organization_id=inv.organization_id, investigation_id=inv.id, from_user_id=user.id, to_user_id=recipient.id,
        summary=_text(summary, "Summary", 4000, True), next_steps=_text(next_steps, "Next steps", 2000),
        open_questions=_text(open_questions, "Open questions", 2000), risks=_text(risks, "Risks", 2000),
        snapshot=snapshot, reassigned=bool(reassign), status="pending", ack_note="")
    db.add(h)
    db.flush()
    previous_owner = inv.assigned_user_id
    if reassign and inv.assigned_user_id != recipient.id:
        inv.assigned_user_id = recipient.id
    _audit(db, inv, user.id, "handover_create", request_id, handover_id=h.id, to_user_id=recipient.id,
           reassigned=bool(reassign), previous_assignee=previous_owner)
    notices._notify(db, inv, [recipient], actor_user_id=user.id, kind="investigation_handover",
                    title=f"{notices._actor_name(db, user.id)} handed “{inv.title}” over to you",
                    body=notices._excerpt(h.summary), link=notices._link(inv, None))
    return h


def acknowledge(db: Session, inv: Investigation, user: AuthenticatedUser, handover_id: str, *, note: str,
                request_id: Optional[str]) -> InvestigationHandover:
    assert_mutable(inv)
    h = _handover(db, inv, handover_id)
    if h.status != "pending":
        raise conflict("This handover is no longer waiting for acknowledgement.")
    if h.to_user_id != user.id:
        raise forbidden("Only the person the case was handed to can acknowledge the handover.")
    h.status, h.acknowledged_at, h.ack_note = "acknowledged", datetime.now(timezone.utc), _text(note, "Note", 1000)
    _audit(db, inv, user.id, "handover_acknowledge", request_id, handover_id=h.id)
    sender = db.get(User, h.from_user_id) if h.from_user_id else None
    if sender is not None:
        notices._notify(db, inv, [sender], actor_user_id=user.id, kind="investigation_handover",
                        title=f"{notices._actor_name(db, user.id)} acknowledged your handover of “{inv.title}”",
                        body=notices._excerpt(h.ack_note or "Acknowledged."), link=notices._link(inv, None))
    db.flush()
    return h


def cancel(db: Session, inv: Investigation, user: AuthenticatedUser, handover_id: str, *, request_id: Optional[str]) -> InvestigationHandover:
    assert_mutable(inv)
    h = _handover(db, inv, handover_id)
    if h.status != "pending":
        raise conflict("This handover is no longer waiting for acknowledgement.")
    if h.from_user_id != user.id and user.role != Role.ADMINISTRATOR:
        raise forbidden("Only the person who wrote the handover, or an administrator, can cancel it.")
    h.status = "cancelled"
    _audit(db, inv, user.id, "handover_cancel", request_id, handover_id=h.id)
    db.flush()
    return h
