from __future__ import annotations

from pydantic import BaseModel, Field


class RuntimeSettingsOut(BaseModel):
    app_name: str
    app_version: str
    default_jurisdiction: str
    llm_provider: str
    llm_model: str
    llm_enabled: bool
    generation_available: bool
    embedding_model: str
    reranker_enabled: bool
    use_hash_embeddings: bool
    vector_dimension: int
    bm25_top_k: int
    vector_top_k: int
    fusion_top_k: int
    rerank_top_k: int
    final_results_per_lane: int
    max_evidence_chunks: int
    redact_pii: bool
    query_logging_enabled: bool
    debug_mode: bool
    pubmed_enabled: bool
    pmc_enabled: bool
    clinicaltrials_enabled: bool
    emergency_number: str
    permitted_ingest_dirs: list[str] = Field(default_factory=list)
