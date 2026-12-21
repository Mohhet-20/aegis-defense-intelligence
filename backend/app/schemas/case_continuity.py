from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class DecisionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    decision: str = Field(min_length=1, max_length=2000)
    rationale: str = Field(default="", max_length=4000)
    alternatives: str = Field(default="", max_length=2000)
    supersedes_id: Optional[str] = Field(default=None, max_length=36)


class DecisionReverse(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class DecisionOut(BaseModel):
    id: str
    title: str
    decision: str
    rationale: str
    alternatives: str
    status: str
    decided_by_user_id: Optional[str]
    supersedes_id: Optional[str]
    superseded_by_id: Optional[str]
    reversed_reason: str
    reversed_by_user_id: Optional[str]
    reversed_at: Optional[datetime]
    created_at: datetime
    model_config = {"from_attributes": True}


class HandoverCreate(BaseModel):
    to_user_id: str = Field(min_length=1, max_length=36)
    summary: str = Field(min_length=1, max_length=4000)
    next_steps: str = Field(default="", max_length=2000)
    open_questions: str = Field(default="", max_length=2000)
    risks: str = Field(default="", max_length=2000)
    reassign: bool = True


class HandoverAcknowledge(BaseModel):
    note: str = Field(default="", max_length=1000)


class HandoverOut(BaseModel):
    id: str
    investigation_id: str
    from_user_id: Optional[str]
    to_user_id: Optional[str]
    summary: str
    next_steps: str
    open_questions: str
    risks: str
    snapshot: dict
    reassigned: bool
    status: str
    acknowledged_at: Optional[datetime]
    ack_note: str
    created_at: datetime
    model_config = {"from_attributes": True}


class PendingHandover(BaseModel):
    id: str
    investigation_id: str
    investigation_title: str
    from_name: Optional[str]
    summary: str
    created_at: datetime


class HealthFactor(BaseModel):
    key: str
    impact: int
    label: str
    detail: str
    tab: str


class CaseHealth(BaseModel):
    score: Optional[int]  # null: closed or archived, not scored
    grade: Optional[str]  # healthy | watch | at_risk
    factors: list[HealthFactor]
    last_activity_at: Optional[datetime]
    idle_days: Optional[int]


class StaleItem(BaseModel):
    id: str
    title: str
    status: str
    priority: str
    due_date: Optional[date]
    assigned_user_id: Optional[str]
    assignee_name: Optional[str]
    last_activity_at: Optional[datetime]
    idle_days: int
    health_score: Optional[int]
    health_grade: Optional[str]


class StaleReport(BaseModel):
    days: int
    total: int
    in_progress: int
    buckets: dict[str, int]
    items: list[StaleItem]


class WorkloadRow(BaseModel):
    open_cases: int
    by_priority: dict[str, int]
    overdue_cases: int
    due_this_week: int
    at_risk_cases: int
    stale_cases: int
    open_tasks: int
    overdue_tasks: int
    pending_handovers: int


class WorkloadPerson(WorkloadRow):
    user_id: str
    name: str
    role: str


class WorkloadReport(BaseModel):
    people: list[WorkloadPerson]
    unassigned: WorkloadRow
    stale_days: int
    totals: dict[str, int]
