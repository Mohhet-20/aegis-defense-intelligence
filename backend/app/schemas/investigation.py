from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.investigation import (
    INVESTIGATION_PRIORITIES,
    INVESTIGATION_REVIEW_STATUSES,
    INVESTIGATION_STATUSES,
)


def _plausible_due_date(v: Optional[date]) -> Optional[date]:
    if v is not None and not (date(2000, 1, 1) <= v <= date(2100, 12, 31)):
        raise ValueError("due_date must be between 2000-01-01 and 2100-12-31")
    return v


class InvestigationCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: Optional[str] = Field(default=None, max_length=4000)
    priority: str = Field(default="normal")
    assigned_user_id: Optional[str] = None
    linked_event_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    purpose: Optional[str] = Field(default=None, max_length=2000)
    scope: Optional[str] = Field(default=None, max_length=2000)
    collaborator_user_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list, max_length=20)
    is_restricted: bool = False
    initial_status: str = "open"
    due_date: Optional[date] = None
    # A template key from GET /investigations/templates (built-in, or ``org:<id>`` for one of the
    # organization's own): fills priority, tags and purpose where not given, and adds its starter tasks.
    template: Optional[str] = Field(default=None, max_length=50)

    @field_validator("template")
    @classmethod
    def _check_template(cls, v: Optional[str]) -> Optional[str]:
        from app.services import investigation_templates

        if v is not None and not investigation_templates.is_plausible_key(v):
            raise ValueError(f"Unknown template; one of {sorted(investigation_templates.BY_KEY)} or org:<id>")
        return v

    @field_validator("due_date")
    @classmethod
    def _check_due(cls, v: Optional[date]) -> Optional[date]:
        return _plausible_due_date(v)

    @field_validator("initial_status")
    @classmethod
    def _check_initial(cls, v: str) -> str:
        if v not in ("draft", "open"):
            raise ValueError("initial_status must be 'draft' or 'open'")
        return v

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(t.strip().lower() for t in v if t.strip() and len(t) <= 50))

    @field_validator("priority")
    @classmethod
    def _check_priority(cls, v: str) -> str:
        if v not in INVESTIGATION_PRIORITIES:
            raise ValueError(f"priority must be one of {INVESTIGATION_PRIORITIES}")
        return v


class InvestigationUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=300)
    description: Optional[str] = Field(default=None, max_length=4000)
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_user_id: Optional[str] = None
    linked_event_ids: Optional[list[str]] = None
    evidence_refs: Optional[list[str]] = None
    review_status: Optional[str] = None
    resolution_notes: Optional[str] = Field(default=None, max_length=4000)
    purpose: Optional[str] = Field(default=None, max_length=2000)
    scope: Optional[str] = Field(default=None, max_length=2000)
    collaborator_user_ids: Optional[list[str]] = None
    tags: Optional[list[str]] = Field(default=None, max_length=20)
    is_restricted: Optional[bool] = None
    closure_reason: Optional[str] = Field(default=None, max_length=2000)
    # Send null to clear the due date; leave it out to keep it.
    due_date: Optional[date] = None

    @field_validator("due_date")
    @classmethod
    def _check_due(cls, v: Optional[date]) -> Optional[date]:
        return _plausible_due_date(v)

    @field_validator("status")
    @classmethod
    def _check_status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in INVESTIGATION_STATUSES:
            raise ValueError(f"status must be one of {INVESTIGATION_STATUSES}")
        return v

    @field_validator("priority")
    @classmethod
    def _check_priority(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in INVESTIGATION_PRIORITIES:
            raise ValueError(f"priority must be one of {INVESTIGATION_PRIORITIES}")
        return v

    @field_validator("review_status")
    @classmethod
    def _check_review_status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in INVESTIGATION_REVIEW_STATUSES:
            raise ValueError(f"review_status must be one of {INVESTIGATION_REVIEW_STATUSES}")
        return v


class InvestigationResponse(BaseModel):
    id: str
    organization_id: str
    title: str
    description: Optional[str]
    status: str
    priority: str
    assigned_user_id: Optional[str]
    linked_event_ids: list
    evidence_refs: list
    review_status: str
    resolution_notes: Optional[str]
    purpose: Optional[str]
    scope: Optional[str]
    collaborator_user_ids: list
    tags: list = []
    closure_reason: Optional[str] = None
    closed_at: Optional[datetime] = None
    archived_at: Optional[datetime] = None
    is_restricted: bool = False
    due_date: Optional[date] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WorkInvestigation(BaseModel):
    id: str
    title: str
    status: str
    priority: str
    is_restricted: bool
    updated_at: datetime
    due_date: Optional[date] = None


class WorkQuestion(BaseModel):
    note_id: str
    investigation_id: str
    investigation_title: str
    body: str
    author_name: Optional[str] = None
    created_at: datetime


class InvestigationTemplateResponse(BaseModel):
    key: str
    name: str
    description: str
    priority: str
    tags: list[str]
    purpose: str
    tasks: list[str]
    source: str = "built_in"  # built_in | organization
    id: Optional[str] = None  # set for organization templates (used to edit or delete them)


class InvestigationTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    priority: str = "normal"
    tags: list[str] = Field(default_factory=list, max_length=20)
    purpose: str = Field(default="", max_length=2000)
    tasks: list[str] = Field(default_factory=list, max_length=40)


class InvestigationTemplateUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    priority: Optional[str] = None
    tags: Optional[list[str]] = Field(default=None, max_length=20)
    purpose: Optional[str] = Field(default=None, max_length=2000)
    tasks: Optional[list[str]] = Field(default=None, max_length=40)


class WorkTask(BaseModel):
    task_id: str
    investigation_id: str
    investigation_title: str
    title: str
    due_date: Optional[date] = None
    created_at: datetime


class MyWorkResponse(BaseModel):
    """What is waiting for the caller: see app/services/my_work_service.py."""
    assigned: list[WorkInvestigation]
    assigned_total: int
    to_review: list[WorkInvestigation]
    to_review_total: int
    questions: list[WorkQuestion]
    questions_total: int
    following: list[WorkInvestigation] = []
    following_total: int = 0
    overdue_total: int = 0  # assigned cases past their due date
    tasks: list[WorkTask] = []
    tasks_total: int = 0


class InvestigationBulkUpdate(BaseModel):
    """One change applied to many investigations (POST /investigations/bulk-update). Fields left out
    are not touched; ``assigned_user_id`` or ``due_date`` sent as null clears them."""
    investigation_ids: list[str] = Field(min_length=1, max_length=100)
    priority: Optional[str] = None
    assigned_user_id: Optional[str] = Field(default=None, max_length=36)
    due_date: Optional[date] = None
    add_tags: list[str] = Field(default_factory=list, max_length=10)
    remove_tags: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("investigation_ids")
    @classmethod
    def _unique_ids(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    @field_validator("priority")
    @classmethod
    def _check_priority(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in INVESTIGATION_PRIORITIES:
            raise ValueError(f"priority must be one of {INVESTIGATION_PRIORITIES}")
        return v

    @field_validator("due_date")
    @classmethod
    def _check_due(cls, v: Optional[date]) -> Optional[date]:
        return _plausible_due_date(v)

    @field_validator("add_tags", "remove_tags")
    @classmethod
    def _clean_tags(cls, v: list[str]) -> list[str]:
        if any(len(t.strip()) > 50 for t in v):
            raise ValueError("each tag must be at most 50 characters")
        return list(dict.fromkeys(t.strip().lower() for t in v if t.strip()))

    @model_validator(mode="after")
    def _something_to_do(self):
        changes = {"priority", "assigned_user_id", "due_date"} & self.model_fields_set
        if not changes and not self.add_tags and not self.remove_tags:
            raise ValueError("nothing to change: give priority, assigned_user_id, due_date, add_tags or remove_tags")
        if set(self.add_tags) & set(self.remove_tags):
            raise ValueError("a tag cannot be both added and removed")
        if "priority" in self.model_fields_set and self.priority is None:
            raise ValueError("priority cannot be cleared")
        return self


class BulkSkipped(BaseModel):
    id: str
    reason: str  # not_found (missing or not visible to you) | archived


class InvestigationBulkResult(BaseModel):
    updated: list[str]
    unchanged: list[str]
    skipped: list[BulkSkipped]


class TaskProgress(BaseModel):
    open: int
    done: int


class CalendarItem(BaseModel):
    type: str  # investigation | task
    id: str
    investigation_id: str
    title: str
    investigation_title: str
    due_date: date
    priority: str
    status: str
