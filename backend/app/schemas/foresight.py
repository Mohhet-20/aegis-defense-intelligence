from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

Category = Literal["evidence", "source", "assumption", "deception", "bias", "events", "other"]
CauseStatus = Literal["open", "mitigated", "dismissed"]
Quadrant = Literal["high_high", "low_high", "low_low", "high_low"]


class CauseCreate(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    category: Category = "other"
    likelihood: int = Field(default=2, ge=1, le=3)
    impact: int = Field(default=2, ge=1, le=3)
    mitigation: str = Field(default="", max_length=1000)
    signpost: str = Field(default="", max_length=500)


class CauseUpdate(BaseModel):
    text: Optional[str] = Field(default=None, max_length=1000)
    category: Optional[Category] = None
    likelihood: Optional[int] = Field(default=None, ge=1, le=3)
    impact: Optional[int] = Field(default=None, ge=1, le=3)
    mitigation: Optional[str] = Field(default=None, max_length=1000)
    signpost: Optional[str] = Field(default=None, max_length=500)
    status: Optional[CauseStatus] = None


class WatchRequest(BaseModel):
    problem_id: str
    weight: int = Field(default=2, ge=1, le=3)


class CauseIndicator(BaseModel):
    id: str
    problem_id: str
    status: str


class CauseOut(BaseModel):
    id: str
    text: str
    category: str
    likelihood: int
    impact: int
    risk: int
    mitigation: str
    signpost: str
    status: str
    indicator_id: Optional[str]
    indicator: Optional[CauseIndicator]
    author_name: Optional[str]
    created_at: datetime
    updated_at: datetime


class CategoryCount(BaseModel):
    category: str
    count: int


class PremortemSummary(BaseModel):
    grid: list[list[int]]
    open: int
    mitigated: int
    dismissed: int
    high: int
    unmitigated_high: int
    watched: int
    categories: list[CategoryCount]


class PremortemOut(BaseModel):
    causes: list[CauseOut]
    summary: PremortemSummary
    categories: list[str]


class Axis(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    low: str = Field(min_length=1, max_length=120)
    high: str = Field(min_length=1, max_length=120)


class Future(BaseModel):
    title: str = Field(default="", max_length=120)
    narrative: str = Field(default="", max_length=3000)
    signposts: list[str] = Field(default_factory=list, max_length=8)


class MatrixCreate(BaseModel):
    focal_question: str = Field(min_length=1, max_length=500)
    x: Axis
    y: Axis
    quadrants: Optional[dict[Quadrant, Future]] = None


class MatrixUpdate(BaseModel):
    focal_question: Optional[str] = Field(default=None, max_length=500)
    x: Optional[Axis] = None
    y: Optional[Axis] = None
    quadrants: Optional[dict[Quadrant, Future]] = None


class PositionCreate(BaseModel):
    x: int = Field(ge=-100, le=100)
    y: int = Field(ge=-100, le=100)
    note: str = Field(min_length=1, max_length=500)


class Position(BaseModel):
    x: int
    y: int
    note: str
    at: str
    by: Optional[str] = None
    by_name: str
    quadrant: str


class Drift(BaseModel):
    distance: int
    from_quadrant: str
    to_quadrant: str
    crossed: bool


class MatrixOut(BaseModel):
    id: str
    investigation_id: str
    focal_question: str
    x: Axis
    y: Axis
    quadrants: dict[str, Future]
    trajectory: list[Position]
    current: Optional[str]
    drift: Optional[Drift]
    author_name: Optional[str]
    created_at: datetime
    updated_at: datetime
