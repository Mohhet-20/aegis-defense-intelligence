from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class HypothesisCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class HypothesisUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[str] = None


class ItemCreate(BaseModel):
    label: str = Field(min_length=1, max_length=300)
    evidence_id: Optional[str] = Field(default=None, max_length=36)
    weight: str = "medium"


class ItemUpdate(BaseModel):
    label: Optional[str] = Field(default=None, max_length=300)
    weight: Optional[str] = None


class RatingSet(BaseModel):
    item_id: str = Field(max_length=36)
    hypothesis_id: str = Field(max_length=36)
    rating: Optional[str] = None  # CC C N I II NA; null clears the cell


class HypothesisScore(BaseModel):
    inconsistency: float
    consistency: float
    inconsistent_items: int
    rated: int


class HypothesisOut(BaseModel):
    id: str
    title: str
    description: str
    status: str
    score: HypothesisScore


class ItemOut(BaseModel):
    id: str
    label: str
    evidence_id: Optional[str]
    evidence_title: Optional[str]
    evidence_grade: Optional[str]
    weight: str
    ratings: dict[str, str]
    diagnostic: Optional[bool]  # null: fewer than two hypotheses rated


class MatrixSummary(BaseModel):
    least_inconsistent: Optional[str]
    non_diagnostic_items: int
    unrated_cells: int
    cells: int


class AchMatrix(BaseModel):
    hypotheses: list[HypothesisOut]
    items: list[ItemOut]
    ranking: list[str]
    summary: MatrixSummary


class AssumptionCreate(BaseModel):
    statement: str = Field(min_length=1, max_length=500)
    status: str = "untested"
    basis: str = Field(default="", max_length=1000)
    wrong_if: str = Field(default="", max_length=1000)
    hypothesis_id: Optional[str] = Field(default=None, max_length=36)


class AssumptionUpdate(BaseModel):
    statement: Optional[str] = Field(default=None, max_length=500)
    status: Optional[str] = None
    basis: Optional[str] = Field(default=None, max_length=1000)
    wrong_if: Optional[str] = Field(default=None, max_length=1000)
    hypothesis_id: Optional[str] = Field(default=None, max_length=36)


class AssumptionOut(BaseModel):
    id: str
    statement: str
    status: str
    basis: str
    wrong_if: str
    hypothesis_id: Optional[str]
    created_by_user_id: Optional[str]
    reviewed_by_user_id: Optional[str]
    reviewed_at: Optional[datetime]
    created_at: datetime
    model_config = {"from_attributes": True}


class ChallengeCreate(BaseModel):
    target_type: str = "case"
    target_id: Optional[str] = Field(default=None, max_length=36)
    body: str = Field(min_length=1, max_length=2000)


class ChallengeRespond(BaseModel):
    response: str = Field(min_length=1, max_length=2000)
    outcome: str  # accepted | rebutted


class ChallengeOut(BaseModel):
    id: str
    target_type: str
    target_id: Optional[str]
    body: str
    status: str
    raised_by_user_id: Optional[str]
    response: str
    outcome: Optional[str]
    responded_by_user_id: Optional[str]
    responded_at: Optional[datetime]
    created_at: datetime
    model_config = {"from_attributes": True}


class GradeRequest(BaseModel):
    source_reliability: Optional[str] = None  # A-F
    info_credibility: Optional[str] = None  # 1-6


class GradeOut(BaseModel):
    evidence_id: str
    source_reliability: Optional[str]
    info_credibility: Optional[str]
    grade: Optional[str]
    reliability_label: Optional[str]
    credibility_label: Optional[str]
    graded_by_user_id: Optional[str]
    graded_at: Optional[datetime]


class WordingRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    stated_confidence: Optional[str] = Field(default=None, pattern="^(low|moderate|high)$")


class WordingSpan(BaseModel):
    text: str
    start: int
    end: int


class WordingBand(BaseModel):
    label: str
    min: int
    max: int


class WordingTerm(WordingSpan):
    band: WordingBand


class WordingFinding(BaseModel):
    kind: str  # vague | stacked | mixed | confidence
    sentence: str
    message: str


class WordingSummary(BaseModel):
    probability_terms: int
    vague_hedges: int
    implied_range: Optional[list[int]]
    scale: list[WordingBand]


class WordingResult(BaseModel):
    terms: list[WordingTerm]
    hedges: list[WordingSpan]
    findings: list[WordingFinding]
    summary: WordingSummary
