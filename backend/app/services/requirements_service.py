"""Intelligence requirements (PIRs): the questions the organization needs answered, and the cases that
answer them.

A requirement has a code (``PIR-1`` ... allocated in order unless given), a question, a priority (1 highest,
3 lowest), an optional LTIOV date (latest time the information is of value), an owner, a status (open,
partially answered, answered, closed) and the answer. Marking one answered needs an answer. It is overdue
when the LTIOV has passed and it is still open or partially answered.

Linked investigations are listed only when the reader can open them; the rest are counted. Reading needs
`investigation:read`; changes `investigation:manage`; every change is audited.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, Role
from app.models.investigation import Investigation
from app.models.user import User
from app.models.tradecraft import CollectionTask
from app.models.warning_intel import REQUIREMENT_STATUSES, IntelligenceRequirement, RequirementLink
from app.services import audit_service, investigation_service
from app.services.workspace_errors import conflict, invalid, not_found

MAX_REQUIREMENTS = 200
MAX_LINKS = 100
CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,19}$")
OPEN = ("open", "partially_answered")


def _audit(db: Session, user: AuthenticatedUser, action: str, rid: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"requirement.{action}", actor_user_id=user.id, organization_id=user.organization_id,
                         target_type="intelligence_requirement", target_id=rid, request_id=request_id, context_metadata=meta)


def _text(value: Optional[str], field: str, limit: int, required: bool = False) -> str:
    v = (value or "").strip()
    if required and not v:
        raise invalid(f"{field} is required.")
    if len(v) > limit:
        raise invalid(f"{field} is longer than {limit} characters.")
    return v


def _get(db: Session, user: AuthenticatedUser, rid: str) -> IntelligenceRequirement:
    r = db.get(IntelligenceRequirement, rid)
    if r is None or r.organization_id != user.organization_id:
        raise not_found("Requirement")
    return r


def _owner(db: Session, user: AuthenticatedUser, owner_id: Optional[str]) -> Optional[str]:
    if not owner_id:
        return None
    u = db.get(User, owner_id)
    if u is None or u.organization_id != user.organization_id or not u.is_active or u.role == Role.VIEWER.value:
        raise invalid("The owner must be an active member of the organization who can manage investigations.")
    return u.id


def _next_code(db: Session, org: str) -> str:
    codes = db.scalars(select(IntelligenceRequirement.code).where(IntelligenceRequirement.organization_id == org))
    nums = [int(m.group(1)) for c in codes if (m := re.fullmatch(r"PIR-(\d+)", c))]
    return f"PIR-{max(nums, default=0) + 1}"


def is_overdue(r: IntelligenceRequirement, today: Optional[date] = None) -> bool:
    today = today or datetime.now(timezone.utc).date()
    return bool(r.ltiov and r.ltiov < today and r.status in OPEN)


def _serialize(db: Session, user: AuthenticatedUser, r: IntelligenceRequirement, links: list[RequirementLink],
               cases: dict[str, Investigation], names: dict[str, str], collection: dict[str, dict]) -> dict:
    visible = [cases[link.investigation_id] for link in links if link.investigation_id in cases]
    return {
        "id": r.id, "code": r.code, "question": r.question, "priority": r.priority, "status": r.status, "ltiov": r.ltiov,
        "owner_user_id": r.owner_user_id, "owner_name": names.get(r.owner_user_id or ""), "answer": r.answer,
        "overdue": is_overdue(r), "created_at": r.created_at, "updated_at": r.updated_at,
        "cases": [{"id": c.id, "title": c.title, "status": c.status, "priority": c.priority} for c in visible],
        "hidden_cases": len(links) - len(visible),
        "collection": collection.get(r.id, {"total": 0, "active": 0, "reported": 0}),
    }


def _bundle(db: Session, user: AuthenticatedUser, reqs: list[IntelligenceRequirement]) -> list[dict]:
    ids = [r.id for r in reqs]
    links = list(db.scalars(select(RequirementLink).where(RequirementLink.requirement_id.in_(ids)))) if ids else []
    inv_ids = {link.investigation_id for link in links}
    cases = {i.id: i for i in db.scalars(select(Investigation).where(Investigation.id.in_(inv_ids)))
             if investigation_service.user_can_access(db, user, i)} if inv_ids else {}
    owners = {r.owner_user_id for r in reqs if r.owner_user_id}
    names = {u.id: (u.display_name or u.username) for u in db.scalars(select(User).where(User.id.in_(owners)))} if owners else {}
    by_req: dict[str, list] = {}
    for link in links:
        by_req.setdefault(link.requirement_id, []).append(link)
    from app.services import collection_service  # late: collection_service imports this module's models only

    collection = collection_service.summaries(db, ids)
    return [_serialize(db, user, r, by_req.get(r.id, []), cases, names, collection) for r in reqs]


def list_requirements(db: Session, user: AuthenticatedUser, *, status: Optional[str] = None) -> list[dict]:
    stmt = select(IntelligenceRequirement).where(IntelligenceRequirement.organization_id == user.organization_id)
    if status:
        if status not in REQUIREMENT_STATUSES:
            raise invalid("Unknown status.")
        stmt = stmt.where(IntelligenceRequirement.status == status)
    reqs = list(db.scalars(stmt))
    reqs.sort(key=lambda r: (r.status not in OPEN, r.priority, r.ltiov or date.max, r.code))
    return _bundle(db, user, reqs)


def one(db: Session, user: AuthenticatedUser, rid: str) -> dict:
    return _bundle(db, user, [_get(db, user, rid)])[0]


def for_investigation(db: Session, user: AuthenticatedUser, inv: Investigation) -> list[dict]:
    rids = db.scalars(select(RequirementLink.requirement_id).where(RequirementLink.investigation_id == inv.id))
    reqs = list(db.scalars(select(IntelligenceRequirement).where(IntelligenceRequirement.id.in_(list(rids)))))
    reqs.sort(key=lambda r: (r.priority, r.code))
    return [{"id": r.id, "code": r.code, "question": r.question, "priority": r.priority, "status": r.status,
             "ltiov": r.ltiov, "overdue": is_overdue(r)} for r in reqs]


def create(db: Session, user: AuthenticatedUser, *, code: Optional[str], question: str, priority: int, ltiov: Optional[date],
           owner_user_id: Optional[str], request_id: Optional[str]) -> IntelligenceRequirement:
    org = user.organization_id
    if len(list(db.scalars(select(IntelligenceRequirement.id).where(IntelligenceRequirement.organization_id == org)))) >= MAX_REQUIREMENTS:
        raise conflict(f"At most {MAX_REQUIREMENTS} requirements per organization.")
    code = (code or "").strip() or _next_code(db, org)
    if not CODE_RE.match(code):
        raise invalid("A code is 1–20 letters, digits, spaces, dots, dashes or underscores.")
    if db.scalar(select(IntelligenceRequirement.id).where(IntelligenceRequirement.organization_id == org,
                                                          IntelligenceRequirement.code == code)):
        raise conflict(f"{code} is already in use.")
    if priority not in (1, 2, 3):
        raise invalid("Priority must be 1, 2 or 3.")
    r = IntelligenceRequirement(organization_id=org, code=code, question=_text(question, "Question", 1000, True), priority=priority,
                                status="open", ltiov=ltiov, owner_user_id=_owner(db, user, owner_user_id), answer="",
                                created_by_user_id=user.id)
    db.add(r)
    db.flush()
    _audit(db, user, "create", r.id, request_id, code=code)
    return r


def update(db: Session, user: AuthenticatedUser, rid: str, *, fields: dict, request_id: Optional[str]) -> IntelligenceRequirement:
    r = _get(db, user, rid)
    before = {"status": r.status, "priority": r.priority}
    if fields.get("question") is not None:
        r.question = _text(fields["question"], "Question", 1000, True)
    if fields.get("priority") is not None:
        if fields["priority"] not in (1, 2, 3):
            raise invalid("Priority must be 1, 2 or 3.")
        r.priority = fields["priority"]
    if "ltiov" in fields:
        r.ltiov = fields["ltiov"]
    if "owner_user_id" in fields:
        r.owner_user_id = _owner(db, user, fields["owner_user_id"])
    if fields.get("answer") is not None:
        r.answer = _text(fields["answer"], "Answer", 4000)
    if fields.get("status") is not None:
        if fields["status"] not in REQUIREMENT_STATUSES:
            raise invalid(f"Status must be one of: {', '.join(REQUIREMENT_STATUSES)}.")
        r.status = fields["status"]
    if r.status == "answered" and not r.answer:
        raise invalid("Write the answer before marking the requirement answered.")
    _audit(db, user, "update", r.id, request_id, fields=sorted(fields), before=before,
           after={"status": r.status, "priority": r.priority})
    db.flush()
    return r


def delete(db: Session, user: AuthenticatedUser, rid: str, *, request_id: Optional[str]) -> None:
    r = _get(db, user, rid)
    for link in db.scalars(select(RequirementLink).where(RequirementLink.requirement_id == r.id)):
        db.delete(link)
    for task in db.scalars(select(CollectionTask).where(CollectionTask.requirement_id == r.id)):
        db.delete(task)
    _audit(db, user, "delete", r.id, request_id, code=r.code)
    db.delete(r)
    db.flush()


def link(db: Session, user: AuthenticatedUser, rid: str, investigation_id: str, *, request_id: Optional[str]) -> None:
    r = _get(db, user, rid)
    inv = investigation_service.get_accessible(db, user, investigation_id)
    if db.scalar(select(RequirementLink.id).where(RequirementLink.requirement_id == r.id, RequirementLink.investigation_id == inv.id)):
        raise conflict("That case is already linked to this requirement.")
    if len(list(db.scalars(select(RequirementLink.id).where(RequirementLink.requirement_id == r.id)))) >= MAX_LINKS:
        raise conflict(f"At most {MAX_LINKS} cases per requirement.")
    db.add(RequirementLink(organization_id=r.organization_id, requirement_id=r.id, investigation_id=inv.id, linked_by_user_id=user.id))
    _audit(db, user, "link", r.id, request_id, investigation_id=inv.id)
    db.flush()


def unlink(db: Session, user: AuthenticatedUser, rid: str, investigation_id: str, *, request_id: Optional[str]) -> None:
    r = _get(db, user, rid)
    inv = investigation_service.get_accessible(db, user, investigation_id)
    row = db.scalar(select(RequirementLink).where(RequirementLink.requirement_id == r.id, RequirementLink.investigation_id == inv.id))
    if row is None:
        raise not_found("Link")
    db.delete(row)
    _audit(db, user, "unlink", r.id, request_id, investigation_id=inv.id)
    db.flush()
