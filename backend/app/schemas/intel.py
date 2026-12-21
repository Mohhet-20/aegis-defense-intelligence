from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


# ---- indicators & warnings ----
class ProblemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class ProblemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)


class IndicatorCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=2000)
    weight: int = 2
    status: str = "not_observed"
    investigation_id: Optional[str] = Field(default=None, max_length=36)


class IndicatorUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=300)
    description: Optional[str] = Field(default=None, max_length=2000)
    weight: Optional[int] = None
    investigation_id: Optional[str] = Field(default=None, max_length=36)


class IndicatorStatus(BaseModel):
    status: str
    note: str = Field(default="", max_length=1000)


class ProblemSummary(BaseModel):
    id: str
    title: str
    description: str
    indicator_count: int
    counts: dict[str, int]
    percent: int
    level: str  # low | elevated | high | critical
    trend: int  # percentage points over 7 days
    last_change_at: Optional[datetime]
    created_at: datetime


class IndicatorOut(BaseModel):
    id: str
    title: str
    description: str
    weight: int
    status: str
    investigation_id: Optional[str]
    investigation_title: Optional[str]
    investigation_hidden: bool
    changed_at: Optional[datetime]
    changed_by: Optional[str]


class IndicatorEvent(BaseModel):
    id: str
    indicator_id: str
    indicator_title: str
    from_status: str
    to_status: str
    note: str
    user_name: Optional[str]
    created_at: datetime


class ProblemDetail(ProblemSummary):
    indicators: list[IndicatorOut]
    events: list[IndicatorEvent]


# ---- requirements ----
class RequirementCreate(BaseModel):
    code: Optional[str] = Field(default=None, max_length=20)
    question: str = Field(min_length=1, max_length=1000)
    priority: int = 2
    ltiov: Optional[date] = None
    owner_user_id: Optional[str] = Field(default=None, max_length=36)


class RequirementUpdate(BaseModel):
    question: Optional[str] = Field(default=None, max_length=1000)
    priority: Optional[int] = None
    ltiov: Optional[date] = None
    owner_user_id: Optional[str] = Field(default=None, max_length=36)
    status: Optional[str] = None
    answer: Optional[str] = Field(default=None, max_length=4000)


class RequirementLinkCreate(BaseModel):
    investigation_id: str = Field(min_length=1, max_length=36)


class RequirementCase(BaseModel):
    id: str
    title: str
    status: str
    priority: str


class RequirementOut(BaseModel):
    id: str
    code: str
    question: str
    priority: int
    status: str
    ltiov: Optional[date]
    owner_user_id: Optional[str]
    owner_name: Optional[str]
    answer: str
    overdue: bool
    created_at: datetime
    updated_at: datetime
    cases: list[RequirementCase]
    hidden_cases: int
    collection: "CollectionSummary"


class CollectionSummary(BaseModel):
    total: int
    active: int
    reported: int


class CaseRequirement(BaseModel):
    id: str
    code: str
    question: str
    priority: int
    status: str
    ltiov: Optional[date]
    overdue: bool


# ---- briefing, redaction, comparison ----
class BriefingSection(BaseModel):
    key: str
    heading: str
    lines: list[str]


class Briefing(BaseModel):
    investigation_id: str
    title: str
    generated_at: datetime
    sections: list[BriefingSection]
    markdown: str


class RedactRequest(BaseModel):
    categories: list[str] = Field(default_factory=list, max_length=10)
    terms: list[str] = Field(default_factory=list, max_length=50)
    export: bool = False  # true: the caller is downloading it; audited, needs investigation:export


class RedactPiece(BaseModel):
    text: str
    category: Optional[str]


class RedactCount(BaseModel):
    category: str
    label: str
    count: int


class RedactResult(BaseModel):
    pieces: list[RedactPiece]
    counts: list[RedactCount]
    redacted_text: str


class ComparedEvidence(BaseModel):
    id: str
    title: str
    grade: Optional[str] = None


class ComparedPerson(BaseModel):
    id: str
    name: str


class ComparedRequirement(BaseModel):
    id: str
    code: str


class ComparedCase(BaseModel):
    id: str
    title: str
    status: str
    priority: str
    due_date: Optional[date]
    created_at: datetime
    assigned_user_id: Optional[str]
    assignee_name: Optional[str]
    tags: list[str]
    health_score: Optional[int]
    health_grade: Optional[str]
    idle_days: Optional[int]
    evidence: list[ComparedEvidence]
    record_count: int
    hypotheses: int
    leading_hypothesis: Optional[str]
    requirements: list[ComparedRequirement]
    people: list[ComparedPerson]


class SharedRecord(BaseModel):
    record_type: str
    record_id: str


class Shared(BaseModel):
    tags: list[str]
    evidence: list[ComparedEvidence]
    records: list[SharedRecord]
    people: list[ComparedPerson]
    requirements: list[ComparedRequirement]


class Comparison(BaseModel):
    cases: list[ComparedCase]
    shared: Shared
