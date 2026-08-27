from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class RetrievalScores(BaseModel):
    bm25: float | None = None
    vector: float | None = None
    rrf: float | None = None
    rerank: float | None = None
    final: float | None = None


class EvidenceItem(BaseModel):
    citation_id: str
    document_id: str
    chunk_id: str
    source_id: str
    source_name: str
    organisation: str = ""
    title: str
    section: str | None = None
    passage: str
    source_tier: int = Field(ge=1, le=5)
    jurisdiction: str = "international"
    document_type: str = "unknown"
    evidence_type: str = "background_reference"
    publication_date: date | None = None
    updated_date: date | None = None
    retrieved_date: datetime | None = None
    version: str | None = None
    source_url: str | None = None
    pmid: str | None = None
    pmcid: str | None = None
    doi: str | None = None
    licence: str | None = None
    retracted: bool = False
    superseded: bool = False
    lane: str
    retrieval_scores: RetrievalScores = Field(default_factory=RetrievalScores)
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceLane(BaseModel):
    name: str
    alias: str
    items: list[EvidenceItem] = Field(default_factory=list)


class QueryEntities(BaseModel):
    conditions: list[str] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    medicines: list[str] = Field(default_factory=list)
    population: dict[str, Any] = Field(default_factory=dict)
    interventions: list[str] = Field(default_factory=list)
    comparators: list[str] = Field(default_factory=list)
    outcomes: list[str] = Field(default_factory=list)
    study_types: list[str] = Field(default_factory=list)
    age_group: str | None = None
    sex: str | None = None
    pregnancy_lactation: str | None = None
    time_restriction: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class Freshness(BaseModel):
    oldest_source_date: date | None = None
    newest_source_date: date | None = None


class ConflictItem(BaseModel):
    topic: str
    description: str = ""
    citation_ids: list[str] = Field(default_factory=list)
    severity: Literal["low", "medium", "high"] = "medium"

    @property
    def summary(self) -> str:
        return self.description


class EvidencePackage(BaseModel):
    query: str
    mode: str
    jurisdiction: str
    entities: QueryEntities = Field(default_factory=QueryEntities)
    clarification_required: bool = False
    clarification_questions: list[str] = Field(default_factory=list)
    evidence_sufficiency: Literal[
        "sufficient", "insufficient", "not_evaluated", "borderline", "clarification_needed"
    ] = "not_evaluated"
    sufficiency_detail: str | None = None
    retrieval_warnings: list[str] = Field(default_factory=list)
    lanes: dict[str, list[EvidenceItem]] = Field(default_factory=dict)
    conflicts: list[ConflictItem] = Field(default_factory=list)
    freshness: Freshness = Field(default_factory=Freshness)
    redaction_types: list[str] = Field(default_factory=list)
    retrieval_trace: dict[str, Any] = Field(default_factory=dict)
    red_flags: list[str] = Field(default_factory=list)
    escalate_emergency: bool = False
    timings_ms: dict[str, float] = Field(default_factory=dict)
