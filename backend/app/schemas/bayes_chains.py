from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class BayesEntryCreate(BaseModel):
    label: str = Field(default="", max_length=300)
    evidence_id: Optional[str] = None
    p_if_true: int = Field(ge=1, le=99)
    p_if_false: int = Field(ge=1, le=99)
    note: str = Field(default="", max_length=1000)


class BayesEntryOut(BaseModel):
    id: str
    label: str
    evidence_id: Optional[str]
    evidence_title: Optional[str]
    p_if_true: int
    p_if_false: int
    note: str
    author_name: Optional[str]
    created_at: datetime
    lr: float
    diagnosticity: float
    before: float
    after: float
    direction: str
    non_diagnostic: bool


class BayesLedger(BaseModel):
    judgment_id: str
    statement: str
    status: str
    prior: int
    stated: int
    stated_term: str
    implied: float
    implied_term: str
    gap: float
    gap_flag: bool
    entries: list[BayesEntryOut]
    most_diagnostic: Optional[str]
    non_diagnostic: int


class ReportingLinkCreate(BaseModel):
    source_evidence_id: str
    relation: Literal["repeats", "cites", "same_origin"] = "repeats"
    note: str = Field(default="", max_length=500)


class ReportingLinkOut(BaseModel):
    id: str
    evidence_id: str
    source_evidence_id: str
    relation: str
    note: str


class EvidenceRef(BaseModel):
    id: str
    title: str


class ReportingLinkWithOther(ReportingLinkOut):
    other: EvidenceRef


class EvidenceReportingLinks(BaseModel):
    sources: list[ReportingLinkWithOther]
    repeated_by: list[ReportingLinkWithOther]


class ChainNode(BaseModel):
    id: str
    title: str
    in_case: bool
    credibility: Optional[str]


class ChainCluster(BaseModel):
    origin: list[ChainNode]
    circular: bool
    items: list[ChainNode]
    shared: bool


class ReportingChains(BaseModel):
    apparent: int
    independent: int
    shared_clusters: int
    clusters: list[ChainCluster]
    cycles: list[list[ChainNode]]
    false_confirmations: list[ChainNode]
    links: list[ReportingLinkOut]
    nodes: list[ChainNode]
