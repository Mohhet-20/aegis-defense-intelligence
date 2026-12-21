from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

Kind = Literal["human", "technical", "open_source", "partner", "document"]
Status = Literal["active", "under_review", "suspended", "retired"]
Reliability = Literal["A", "B", "C", "D", "E", "F"]
Rating = Literal["meets", "partially", "not_met", "na"]


# ---- source registry ----
class SourceCreate(BaseModel):
    codename: str = Field(min_length=1, max_length=60)
    kind: Kind
    description: str = Field(default="", max_length=2000)
    stated_reliability: Optional[Reliability] = None
    handler_user_id: Optional[str] = None


class SourceUpdate(BaseModel):
    codename: Optional[str] = Field(default=None, max_length=60)
    kind: Optional[Kind] = None
    status: Optional[Status] = None
    description: Optional[str] = Field(default=None, max_length=2000)
    stated_reliability: Optional[Reliability] = None
    handler_user_id: Optional[str] = None


class TrendPoint(BaseModel):
    month: str
    graded: int
    corroborated: int
    rate: int


class TrackRecord(BaseModel):
    graded: int
    judged: int
    corroborated: int
    refuted: int
    corroboration_rate: Optional[int]
    credibility: dict[str, int]
    trend: list[TrendPoint]
    flag: Optional[Literal["below_stated", "above_stated"]]
    min_graded: int


class SourceEvidence(BaseModel):
    id: str
    title: str
    evidence_type: str
    grade: Optional[str]
    graded_at: Optional[datetime]
    created_at: datetime


class SourceOut(BaseModel):
    id: str
    codename: str
    kind: str
    description: str
    status: str
    stated_reliability: Optional[str]
    handler_user_id: Optional[str]
    handler_name: Optional[str]
    evidence_count: int
    hidden_evidence: int
    record: TrackRecord
    created_at: datetime
    updated_at: datetime


class SourceDetail(SourceOut):
    evidence: list[SourceEvidence]


class SourceRef(BaseModel):
    id: str
    codename: str
    kind: str
    status: str
    stated_reliability: Optional[str]


class EvidenceSource(BaseModel):
    source: Optional[SourceRef]


class AttributeRequest(BaseModel):
    source_id: Optional[str] = None


# ---- tradecraft review ----
class RatingIn(BaseModel):
    rating: Rating
    comment: str = Field(default="", max_length=1000)


class ReviewCreate(BaseModel):
    ratings: dict[str, RatingIn]
    summary: str = Field(default="", max_length=4000)


class Standard(BaseModel):
    key: str
    title: str
    description: str


class Signal(BaseModel):
    ok: Optional[bool]
    text: str


class ReviewOut(BaseModel):
    id: str
    reviewer_name: str
    reviewer_user_id: Optional[str]
    ratings: dict[str, RatingIn]
    summary: str
    score: Optional[int]
    self_review: bool
    created_at: datetime


class TradecraftOverview(BaseModel):
    standards: list[Standard]
    signals: dict[str, Signal]
    reviews: list[ReviewOut]
    latest_score: Optional[int]


# ---- actor index ----
class ActorCase(BaseModel):
    id: str
    title: str


class Actor(BaseModel):
    key: str
    name: str
    entries: int
    cases: list[ActorCase]
    first_seen: datetime
    last_seen: datetime
    places: list[str]
    with_: list[str] = Field(alias="with")

    model_config = {"populate_by_name": True}


class ActorIndex(BaseModel):
    actors: list[Actor]
    total: int
    multi_case: int


class ActorEntry(BaseModel):
    id: str
    investigation_id: str
    investigation_title: str
    title: str
    starts_at: datetime
    ends_at: Optional[datetime]
    certainty: str
    location: str
    actors: list[str]


class ActorConflict(BaseModel):
    a_id: str
    b_id: str
    actors: list[str]
    locations: list[str]
    kind: str
    message: str
    cross_case: bool


class ActorTimeline(BaseModel):
    name: str
    entries: list[ActorEntry]
    conflicts: list[ActorConflict]
