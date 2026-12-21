from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class NodeCreate(BaseModel):
    kind: Literal["claim", "reason", "objection", "rebuttal", "evidence"]
    parent_id: Optional[str] = None
    text: str = Field(default="", max_length=1000)
    evidence_id: Optional[str] = None
    strength: int = Field(default=2, ge=1, le=3)


class NodeUpdate(BaseModel):
    text: Optional[str] = Field(default=None, max_length=1000)
    strength: Optional[int] = Field(default=None, ge=1, le=3)


class NodeOut(BaseModel):
    id: str
    parent_id: Optional[str]
    kind: str
    text: str
    strength: int
    evidence_id: Optional[str]
    evidence_title: Optional[str]
    evidence_grade: Optional[str]
    standing: bool
    author_name: Optional[str]
    created_at: datetime


class ClaimVerdict(BaseModel):
    id: str
    verdict: str
    standing_reasons: int
    standing_objections: int
    unanswered_objections: list[str]
    ungrounded_reasons: list[str]


class ArgumentMap(BaseModel):
    nodes: list[NodeOut]
    claims: list[ClaimVerdict]


class Peak(BaseModel):
    day: str
    hour: int
    count: int
    busiest_day: str
    busiest_hour: int


class Quiet(BaseModel):
    from_hour: int
    to_hour: int
    hours: int


class OffPattern(BaseModel):
    id: str
    title: str
    investigation_id: str
    investigation_title: str
    day: str
    hour: int
    at: datetime


class PatternOfLife(BaseModel):
    grid: list[list[int]]
    by_day: list[int]
    by_hour: list[int]
    total: int
    peak: Optional[Peak]
    quiet: Optional[Quiet]
    off_pattern: list[OffPattern]
    days: list[str]
    scope: str
    actor: Optional[str]
    actors: list[str]
    cases: Optional[int] = None
