from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class SourceOut(BaseModel):
    id: str
    name: str
    organisation: str = ""
    source_type: str
    jurisdiction: str
    authority_tier: int
    base_url: str | None = None
    licence: str | None = None
    enabled: bool = True


class DocumentOut(BaseModel):
    id: str
    source_id: str
    external_id: str
    title: str
    document_type: str
    jurisdiction: str
    evidence_type: str
    publication_date: date | None = None
    updated_date: date | None = None
    version: str | None = None
    source_url: str | None = None
    licence: str | None = None
    status: str
    retracted: bool = False
    superseded_by: str | None = None
    pmid: str | None = None
    pmcid: str | None = None
    doi: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChunkOut(BaseModel):
    id: str
    document_id: str
    chunk_index: int
    section_path: list[Any] | None = None
    heading: str | None = None
    text: str
    token_count: int = 0
    character_count: int = 0
    embedding_status: str = "pending"
    metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentListResponse(BaseModel):
    total: int
    documents: list[DocumentOut] = Field(default_factory=list)
    offset: int = 0
    limit: int = 50


class IngestionJobOut(BaseModel):
    id: str
    source_id: str | None = None
    job_type: str
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    records_scanned: int = 0
    documents_created: int = 0
    documents_updated: int = 0
    chunks_created: int = 0
    records_skipped: int = 0
    errors_count: int = 0


class FeedbackRequest(BaseModel):
    query_id: str | None = None
    helpful: bool | None = None
    comment: str | None = Field(default=None, max_length=4000)
    citation_id: str | None = None
    issue_type: str | None = None


class LocalIngestRequest(BaseModel):
    path: str
    source_id: str
    document_type: str = "local_upload"
    jurisdiction: str = "international"
    title: str | None = None
