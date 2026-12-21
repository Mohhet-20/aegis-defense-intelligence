"""Investigation templates: a starting point for common kinds of case.

A template fills in what the creator did not: priority, tags and purpose, and adds a starter
checklist of tasks (unassigned, undated). Everything stays editable afterwards; nothing about the
case remembers which template it came from beyond an audit note.

Two sources:
- built-in templates (TEMPLATES below), part of the application and the same for every organization;
- organization templates (InvestigationTemplateRecord), defined by an administrator. Their key is
  ``org:<id>``. Cases copy the values at creation, so editing or deleting a template later never
  changes existing cases.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.investigation import INVESTIGATION_PRIORITIES
from app.models.investigation_workspace import InvestigationTemplateRecord
from app.services import audit_service

ORG_PREFIX = "org:"
ORG_KEY_RE = re.compile(r"^org:[0-9a-f-]{36}$")
MAX_ORG_TEMPLATES = 50
MAX_TASKS = 20
MAX_TAGS = 10


@dataclass(frozen=True)
class Template:
    key: str
    name: str
    description: str
    priority: str
    tags: tuple[str, ...]
    purpose: str
    tasks: tuple[str, ...]
    source: str = "built_in"
    id: Optional[str] = None


TEMPLATES: tuple[Template, ...] = (
    Template(
        key="perimeter_intrusion",
        name="Perimeter intrusion",
        description="Someone or something crossed, or tried to cross, a protected boundary.",
        priority="high",
        tags=("perimeter", "intrusion"),
        purpose="Establish whether the boundary was crossed, by whom, and whether anything was taken or left.",
        tasks=(
            "Link the alerting events and sensor readings",
            "Pull camera footage for the window around the alert",
            "Check access-control logs for the same period",
            "Inspect the boundary on site and photograph any damage",
            "Record the conclusion and any follow-up for security staff",
        ),
    ),
    Template(
        key="sensor_fault",
        name="Sensor fault or data gap",
        description="A sensor stopped reporting, reported implausible values, or drifted.",
        priority="normal",
        tags=("sensor", "data-quality"),
        purpose="Find out what went wrong with the sensor, how much data is affected, and whether it is fixed.",
        tasks=(
            "Identify the affected sensor and the time range of bad or missing data",
            "Compare with neighbouring sensors for the same period",
            "Check the device's health and maintenance history",
            "Mark affected observations or note why they are kept",
            "Confirm readings are normal after the fix",
        ),
    ),
    Template(
        key="suspicious_vessel",
        name="Suspicious vessel or vehicle",
        description="A vessel or vehicle behaved unusually near a site of interest.",
        priority="high",
        tags=("vessel", "tracking"),
        purpose="Identify the vessel or vehicle, reconstruct its movements and assess whether it poses a concern.",
        tasks=(
            "Link the tracks and detections that show it",
            "Reconstruct its route on the timeline",
            "Cross-check identity against other sources",
            "Note what is observed fact and what is interpretation",
            "Send for review with a recommendation",
        ),
    ),
    Template(
        key="equipment_failure",
        name="Equipment or power failure",
        description="Site equipment or power failed and may have affected monitoring.",
        priority="normal",
        tags=("equipment", "outage"),
        purpose="Establish the cause and duration of the failure and what monitoring was lost.",
        tasks=(
            "Record when the failure started and ended",
            "List the sensors and cameras that were affected",
            "Collect maintenance or utility reports",
            "Check whether anything happened during the gap",
        ),
    ),
)

BY_KEY = {t.key: t for t in TEMPLATES}


def get(key: str) -> Template | None:
    """A built-in template by key."""
    return BY_KEY.get(key)


def is_plausible_key(key: str) -> bool:
    """Shape check usable without a database: a built-in key or an ``org:<id>`` key."""
    return key in BY_KEY or bool(ORG_KEY_RE.match(key))


def _from_record(r: InvestigationTemplateRecord) -> Template:
    return Template(key=f"{ORG_PREFIX}{r.id}", name=r.name, description=r.description, priority=r.priority,
                    tags=tuple(r.tags or ()), purpose=r.purpose, tasks=tuple(r.tasks or ()),
                    source="organization", id=r.id)


def organization_records(db: Session, organization_id: str) -> list[InvestigationTemplateRecord]:
    return list(db.scalars(select(InvestigationTemplateRecord)
                           .where(InvestigationTemplateRecord.organization_id == organization_id)
                           .order_by(func.lower(InvestigationTemplateRecord.name))))


def available(db: Session, organization_id: str) -> list[Template]:
    """Built-in templates first, then the organization's own, by name."""
    return [*TEMPLATES, *(_from_record(r) for r in organization_records(db, organization_id))]


def resolve(db: Session, organization_id: str, key: str) -> Template | None:
    """A built-in template, or one of this organization's (never another organization's)."""
    if key in BY_KEY:
        return BY_KEY[key]
    if not ORG_KEY_RE.match(key):
        return None
    r = db.get(InvestigationTemplateRecord, key[len(ORG_PREFIX):])
    return _from_record(r) if r is not None and r.organization_id == organization_id else None


# ---- administration -----------------------------------------------------------------------------

def clean_fields(*, name=None, description=None, priority=None, tags=None, purpose=None, tasks=None) -> dict:
    """Normalises the editable fields; raises ValueError with a readable message."""
    out: dict = {}
    if name is not None:
        name = " ".join(name.split())
        if not name or len(name) > 100:
            raise ValueError("name must be 1-100 characters")
        out["name"] = name
    if description is not None:
        if len(description.strip()) > 500:
            raise ValueError("description must be at most 500 characters")
        out["description"] = description.strip()
    if priority is not None:
        if priority not in INVESTIGATION_PRIORITIES:
            raise ValueError(f"priority must be one of {INVESTIGATION_PRIORITIES}")
        out["priority"] = priority
    if tags is not None:
        cleaned = list(dict.fromkeys(t.strip().lower() for t in tags if t.strip()))
        if any(len(t) > 50 for t in cleaned):
            raise ValueError("each tag must be at most 50 characters")
        if len(cleaned) > MAX_TAGS:
            raise ValueError(f"at most {MAX_TAGS} tags")
        out["tags"] = cleaned
    if purpose is not None:
        if len(purpose.strip()) > 2000:
            raise ValueError("purpose must be at most 2000 characters")
        out["purpose"] = purpose.strip()
    if tasks is not None:
        cleaned_tasks = [" ".join(t.split()) for t in tasks if t.strip()]
        if any(len(t) > 300 for t in cleaned_tasks):
            raise ValueError("each task must be at most 300 characters")
        if len(cleaned_tasks) > MAX_TASKS:
            raise ValueError(f"at most {MAX_TASKS} tasks")
        out["tasks"] = list(dict.fromkeys(cleaned_tasks))
    return out


def _name_taken(db: Session, organization_id: str, name: str, *, except_id: Optional[str] = None) -> bool:
    if any(t.name.lower() == name.lower() for t in TEMPLATES):
        return True
    stmt = select(InvestigationTemplateRecord.id).where(
        InvestigationTemplateRecord.organization_id == organization_id,
        func.lower(InvestigationTemplateRecord.name) == name.lower())
    if except_id:
        stmt = stmt.where(InvestigationTemplateRecord.id != except_id)
    return db.scalar(stmt) is not None


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def get_record(db: Session, organization_id: str, template_id: str) -> InvestigationTemplateRecord:
    r = db.get(InvestigationTemplateRecord, template_id)
    if r is None or r.organization_id != organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    return r


def create_record(db: Session, organization_id: str, *, actor_user_id: str, request_id: Optional[str],
                  fields: dict) -> InvestigationTemplateRecord:
    count = db.scalar(select(func.count()).select_from(InvestigationTemplateRecord)
                      .where(InvestigationTemplateRecord.organization_id == organization_id)) or 0
    if count >= MAX_ORG_TEMPLATES:
        raise _conflict(f"An organization can have at most {MAX_ORG_TEMPLATES} templates; delete one first.")
    if _name_taken(db, organization_id, fields["name"]):
        raise _conflict("A template with that name already exists.")
    r = InvestigationTemplateRecord(
        organization_id=organization_id, name=fields["name"], description=fields.get("description", ""),
        priority=fields.get("priority", "normal"), tags=fields.get("tags", []), purpose=fields.get("purpose", ""),
        tasks=fields.get("tasks", []), created_by_user_id=actor_user_id, updated_by_user_id=actor_user_id)
    db.add(r)
    db.flush()
    audit_service.record(db, action="investigation_template.create", actor_user_id=actor_user_id,
                         organization_id=organization_id, target_type="investigation_template", target_id=r.id,
                         request_id=request_id, context_metadata={"name": r.name, "tasks": len(r.tasks)})
    return r


def update_record(db: Session, r: InvestigationTemplateRecord, *, actor_user_id: str, request_id: Optional[str],
                  fields: dict) -> InvestigationTemplateRecord:
    if "name" in fields and _name_taken(db, r.organization_id, fields["name"], except_id=r.id):
        raise _conflict("A template with that name already exists.")
    changed = {k: {"before": getattr(r, k), "after": v} for k, v in fields.items() if getattr(r, k) != v}
    if not changed:
        return r
    for k, v in fields.items():
        setattr(r, k, v)
    r.updated_by_user_id = actor_user_id
    # Long fields are summarised so the audit record stays small.
    summary = {k: (c if k in ("name", "priority", "tags") else "changed") for k, c in changed.items()}
    audit_service.record(db, action="investigation_template.update", actor_user_id=actor_user_id,
                         organization_id=r.organization_id, target_type="investigation_template", target_id=r.id,
                         request_id=request_id, context_metadata={"changes": summary})
    return r


def delete_record(db: Session, r: InvestigationTemplateRecord, *, actor_user_id: str, request_id: Optional[str]) -> None:
    audit_service.record(db, action="investigation_template.delete", actor_user_id=actor_user_id,
                         organization_id=r.organization_id, target_type="investigation_template", target_id=r.id,
                         request_id=request_id, context_metadata={"name": r.name})
    db.delete(r)
