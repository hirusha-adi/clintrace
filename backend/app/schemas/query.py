from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.evidence import EvidencePackage


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=8000)
    mode: Literal[
        "auto",
        "general_explanation",
        "symptoms",
        "diagnostic",
        "treatment",
        "medicine",
        "contraindication",
        "dosing",
        "evidence_review",
        "clinical_trial",
        "terminology",
    ] = "auto"
    jurisdiction: str | None = None
    synthesize: bool = True
    # Frontend aliases
    generate_answer: bool | None = None
    retrieval_only: bool | None = None
    max_results: int | None = Field(default=None, ge=1, le=50)
    include_background: bool = True
    patient_context: dict[str, Any] | None = None

    def effective_synthesize(self) -> bool:
        if self.retrieval_only:
            return False
        if self.generate_answer is not None:
            return bool(self.generate_answer)
        return self.synthesize


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1, max_length=8000)
    mode: Literal[
        "auto",
        "general_explanation",
        "symptoms",
        "diagnostic",
        "treatment",
        "medicine",
        "contraindication",
        "dosing",
        "evidence_review",
        "clinical_trial",
        "terminology",
    ] = "auto"
    jurisdiction: str | None = None
    max_results: int | None = Field(default=None, ge=1, le=50)
    include_background: bool = True


class Citation(BaseModel):
    citation_id: str
    document_id: str = ""
    chunk_id: str = ""
    title: str = ""
    source_url: str | None = None
    source_name: str | None = None


class SynthesisResult(BaseModel):
    summary: str = ""
    evidence_based_explanation: str = ""
    key_points: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    suggested_questions_for_a_clinician: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    abstained: bool = False
    abstention_reason: str | None = None
    validation_errors: list[str] = Field(default_factory=list)
    emergency_escalation: bool = False
    emergency_number: str | None = None


class QueryResponse(BaseModel):
    query_id: str | None = None
    evidence: EvidencePackage
    synthesis: SynthesisResult | None = None
    latency_ms: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
