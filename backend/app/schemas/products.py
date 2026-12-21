from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

Answer = Literal["yes", "partly", "no", "unknown"]
Marking = Literal["unclassified", "internal", "restricted"]
Position = Literal["concur", "concur_with_comment", "non_concur"]


# ---- deception check ----
class DeceptionAnswer(BaseModel):
    answer: Answer
    note: str = Field(default="", max_length=1000)


class DeceptionCreate(BaseModel):
    answers: dict[str, DeceptionAnswer]
    summary: str = Field(default="", max_length=2000)


class DeceptionQuestion(BaseModel):
    key: str
    text: str


class DeceptionGroup(BaseModel):
    key: str
    title: str
    questions: list[DeceptionQuestion]


class DeceptionCheckOut(BaseModel):
    id: str
    answers: dict[str, DeceptionAnswer]
    summary: str
    risk: int
    level: str
    groups: dict[str, int]
    assessed_by_name: str
    created_at: datetime


class DeceptionOverview(BaseModel):
    groups: list[DeceptionGroup]
    hints: dict[str, str]
    checks: list[DeceptionCheckOut]


# ---- products ----
class ProductCreate(BaseModel):
    investigation_id: str
    title: str = Field(min_length=1, max_length=300)
    bluf: str = Field(default="", max_length=2000)
    body: str = Field(default="", max_length=20000)
    marking: Marking = "internal"
    judgment_ids: list[str] = Field(default_factory=list, max_length=30)


class ProductUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=300)
    bluf: Optional[str] = Field(default=None, max_length=2000)
    body: Optional[str] = Field(default=None, max_length=20000)
    marking: Optional[Marking] = None
    judgment_ids: Optional[list[str]] = Field(default=None, max_length=30)


class CoordinateRequest(BaseModel):
    user_ids: list[str] = Field(max_length=10)


class RespondRequest(BaseModel):
    position: Position
    comment: str = Field(default="", max_length=4000)


class WithdrawRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


class ProductJudgment(BaseModel):
    id: str
    statement: str
    probability: int
    term: str
    confidence: str
    status: str
    outcome: Optional[bool]


class Coordinator(BaseModel):
    user_id: str
    name: str
    position: Optional[str]
    comment: str
    answered_at: Optional[datetime]


class AlternativeView(BaseModel):
    name: str
    comment: str


class ProductOut(BaseModel):
    id: str
    investigation_id: str
    investigation_title: str
    title: str
    bluf: str
    body: str
    marking: str
    status: str
    version: int
    author_user_id: Optional[str]
    author_name: Optional[str]
    published_at: Optional[datetime]
    published_by_name: Optional[str]
    judgments: list[ProductJudgment]
    coordination: list[Coordinator]
    alternative_views: list[AlternativeView]
    ready_to_publish: bool
    earlier_answers: int
    awaiting_me: bool
    created_at: datetime
    updated_at: datetime
