from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

Confidence = Literal["low", "moderate", "high"]


# ---- key judgments ----
class JudgmentCreate(BaseModel):
    statement: str = Field(min_length=1, max_length=1000)
    probability: int = Field(ge=1, le=99)
    confidence: Confidence = "moderate"
    resolve_by: Optional[date] = None


class JudgmentRevise(BaseModel):
    statement: Optional[str] = Field(default=None, max_length=1000)
    probability: Optional[int] = Field(default=None, ge=1, le=99)
    confidence: Optional[Confidence] = None
    resolve_by: Optional[date] = None
    clear_resolve_by: bool = False
    reason: str = Field(default="", max_length=500)


class JudgmentResolve(BaseModel):
    outcome: bool
    note: str = Field(default="", max_length=2000)


class JudgmentWithdraw(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class JudgmentRevision(BaseModel):
    probability: int
    confidence: str
    at: str
    by: Optional[str] = None
    reason: str = ""


class JudgmentOut(BaseModel):
    id: str
    investigation_id: str
    statement: str
    probability: int
    term: str
    confidence: str
    resolve_by: Optional[date]
    status: str
    outcome: Optional[bool]
    outcome_note: str
    resolved_at: Optional[datetime]
    resolved_by_name: Optional[str]
    author_user_id: Optional[str]
    author_name: Optional[str]
    revisions: list[JudgmentRevision]
    overdue: bool
    brier: Optional[float]
    created_at: datetime


class AwaitingJudgment(JudgmentOut):
    investigation_title: str


class CalibrationBin(BaseModel):
    from_: int = Field(alias="from")
    to: int
    n: int
    mean_probability: Optional[float]
    observed: Optional[float]

    model_config = {"populate_by_name": True}


class CalibrationScore(BaseModel):
    n: int
    brier: Optional[float]
    skill: Optional[float]
    base_rate: Optional[float]
    overconfidence: Optional[float]
    reliable: bool
    bins: list[CalibrationBin]


class CalibrationPerson(BaseModel):
    user_id: Optional[str]
    name: str
    n: int
    brier: Optional[float]
    skill: Optional[float]
    base_rate: Optional[float]
    overconfidence: Optional[float]
    reliable: bool


class CalibrationByConfidence(BaseModel):
    confidence: str
    n: int
    brier: Optional[float]


class CalibrationReport(BaseModel):
    organization: CalibrationScore
    mine: CalibrationScore
    people: list[CalibrationPerson]
    by_confidence: list[CalibrationByConfidence]
    open: int
    min_reliable: int


# ---- chronology ----
class ChronologyCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    detail: str = Field(default="", max_length=2000)
    starts_at: datetime
    ends_at: Optional[datetime] = None
    certainty: Literal["confirmed", "reported", "inferred"] = "reported"
    actors: list[str] = Field(default_factory=list, max_length=12)
    location: str = Field(default="", max_length=200)
    evidence_id: Optional[str] = None


class ChronologyUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=300)
    detail: Optional[str] = Field(default=None, max_length=2000)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    certainty: Optional[Literal["confirmed", "reported", "inferred"]] = None
    actors: Optional[list[str]] = Field(default=None, max_length=12)
    location: Optional[str] = Field(default=None, max_length=200)
    evidence_id: Optional[str] = None


class ChronologyEntryOut(BaseModel):
    id: str
    title: str
    detail: str
    starts_at: datetime
    ends_at: Optional[datetime]
    certainty: str
    actors: list[str]
    location: str
    evidence_id: Optional[str]
    evidence_title: Optional[str]
    evidence_hidden: bool
    created_at: datetime


class ChronologyConflict(BaseModel):
    a_id: str
    b_id: str
    actors: list[str]
    locations: list[str]
    kind: Literal["contradiction", "tension"]
    message: str


class ChronologyGap(BaseModel):
    after_id: str
    before_id: str
    from_: datetime = Field(alias="from")
    to: datetime
    hours: float

    model_config = {"populate_by_name": True}


class ChronologySpan(BaseModel):
    from_: datetime = Field(alias="from")
    to: datetime

    model_config = {"populate_by_name": True}


class ChronologyOut(BaseModel):
    entries: list[ChronologyEntryOut]
    conflicts: list[ChronologyConflict]
    gaps: list[ChronologyGap]
    unsupported: list[str]
    span: Optional[ChronologySpan]


# ---- collection plan ----
SourceType = Literal["human", "signals", "imagery", "open_source", "sensor", "records", "partner", "other"]
TaskStatus = Literal["planned", "tasked", "collecting", "reported", "cancelled"]


class CollectionCreate(BaseModel):
    requirement_id: str
    title: str = Field(min_length=1, max_length=300)
    source_type: SourceType
    assigned_user_id: Optional[str] = None
    due_date: Optional[date] = None
    investigation_id: Optional[str] = None


class CollectionUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=300)
    source_type: Optional[SourceType] = None
    status: Optional[TaskStatus] = None
    assigned_user_id: Optional[str] = None
    due_date: Optional[date] = None
    investigation_id: Optional[str] = None
    result: Optional[str] = Field(default=None, max_length=2000)


class CollectionTaskOut(BaseModel):
    id: str
    requirement_id: str
    requirement_code: str
    title: str
    source_type: str
    status: str
    assigned_user_id: Optional[str]
    assignee_name: Optional[str]
    due_date: Optional[date]
    overdue: bool
    result: str
    investigation_id: Optional[str]
    investigation_title: Optional[str]
    investigation_hidden: bool
    created_at: datetime
    updated_at: datetime


class MatrixCell(BaseModel):
    active: int
    reported: int


class MatrixRow(BaseModel):
    id: str
    code: str
    question: str
    priority: int
    ltiov: Optional[date]
    cells: dict[str, MatrixCell]
    active: int
    reported: int
    overdue: int
    uncovered: bool


class CollectionMatrix(BaseModel):
    sources: list[str]
    used_sources: list[str]
    rows: list[MatrixRow]
    uncovered: int
    overdue: int
    mine: list[CollectionTaskOut]
