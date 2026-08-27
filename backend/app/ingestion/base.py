from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.ids import sha256_text
from app.ingestion.normalize import build_normalized_record, reset_normalized_document, write_normalized_chunk
from app.models.entities import Chunk, Document, Source


@dataclass
class IngestionReport:
    source_id: str
    job_type: str
    records_scanned: int = 0
    documents_created: int = 0
    documents_updated: int = 0
    chunks_created: int = 0
    records_skipped: int = 0
    errors_count: int = 0
    errors: list[str] = field(default_factory=list)
    started_at: datetime = field(default_factory=datetime.utcnow)
    finished_at: datetime | None = None

    def finish(self) -> None:
        self.finished_at = datetime.utcnow()

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["started_at"] = self.started_at.isoformat()
        payload["finished_at"] = self.finished_at.isoformat() if self.finished_at else None
        return payload


class BaseAdapter(ABC):
    source_id: str

    @abstractmethod
    def ingest(self, session: Session, **options: Any) -> IngestionReport:
        raise NotImplementedError


def _parse_date(value: date | str | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def persist_document_and_chunks(
    session: Session,
    *,
    source: Source,
    document_payload: dict[str, Any],
    chunk_payloads: list[dict[str, Any]],
    opensearch: Any | None = None,
    write_normalized: bool = True,
) -> tuple[Document, list[Chunk], bool]:
    """Upsert a document and its chunks. Returns (document, chunks, created)."""
    doc_id = document_payload["id"]
    existing = session.get(Document, doc_id)
    created = existing is None

    document_fields = {
        "source_id": source.id,
        "source_release_id": document_payload.get("source_release_id"),
        "external_id": document_payload["external_id"],
        "title": document_payload["title"],
        "document_type": document_payload.get("document_type", "unknown"),
        "jurisdiction": document_payload.get("jurisdiction", source.jurisdiction),
        "evidence_type": document_payload.get("evidence_type", "background_reference"),
        "publication_date": _parse_date(document_payload.get("publication_date")),
        "updated_date": _parse_date(document_payload.get("updated_date")),
        "version": document_payload.get("version"),
        "source_url": document_payload.get("source_url"),
        "licence": document_payload.get("licence") or source.licence,
        "status": document_payload.get("status", "active"),
        "retracted": bool(document_payload.get("retracted", False)),
        "superseded_by": document_payload.get("superseded_by"),
        "checksum": document_payload.get("checksum"),
        "raw_path": document_payload.get("raw_path"),
        "normalized_path": document_payload.get("normalized_path"),
        "pmid": document_payload.get("pmid"),
        "pmcid": document_payload.get("pmcid"),
        "doi": document_payload.get("doi"),
        "metadata_json": document_payload.get("metadata_json"),
    }

    if existing is None:
        document = Document(id=doc_id, **document_fields)
        session.add(document)
    else:
        document = existing
        for key, value in document_fields.items():
            setattr(document, key, value)

    session.flush()

    if write_normalized:
        reset_normalized_document(doc_id)

    chunks: list[Chunk] = []
    for payload in chunk_payloads:
        chunk_id = payload["id"]
        text = payload["text"]
        checksum = payload.get("content_checksum") or sha256_text(text)
        chunk_fields = {
            "document_id": doc_id,
            "chunk_index": payload["chunk_index"],
            "section_path": payload.get("section_path"),
            "heading": payload.get("heading"),
            "text": text,
            "token_count": payload.get("token_count", 0),
            "character_count": len(text),
            "embedding_model": payload.get("embedding_model"),
            "embedding_status": payload.get("embedding_status", "pending"),
            "content_checksum": checksum,
            "metadata_json": payload.get("metadata_json"),
        }
        existing_chunk = session.get(Chunk, chunk_id)
        if existing_chunk is None:
            chunk = Chunk(id=chunk_id, **chunk_fields)
            session.add(chunk)
        else:
            chunk = existing_chunk
            for key, value in chunk_fields.items():
                setattr(chunk, key, value)
        chunks.append(chunk)

        if write_normalized:
            record = build_normalized_record(
                document_id=doc_id,
                chunk_id=chunk_id,
                source_name=source.name,
                organisation=source.organisation,
                source_tier=source.authority_tier,
                jurisdiction=document.jurisdiction,
                document_type=document.document_type,
                evidence_type=document.evidence_type,
                title=document.title,
                section_path=payload.get("section_path"),
                text=text,
                source_url=document.source_url,
                published_at=document.publication_date,
                updated_at=document.updated_date,
                retrieved_at=datetime.utcnow(),
                version=document.version,
                license=document.licence,
                retracted=document.retracted,
                superseded=document.status == "superseded",
                content_checksum=checksum,
                extra={
                    "pmid": document.pmid,
                    "pmcid": document.pmcid,
                    "doi": document.doi,
                    "heading": payload.get("heading"),
                },
            )
            write_normalized_chunk(record, append=True)

    session.flush()

    if opensearch is not None:
        from app.services.indexing import index_document_chunks

        index_document_chunks(opensearch, document, chunks, source)

    normalized_path = None
    if write_normalized:
        from app.ingestion.normalize import normalized_path_for_document

        normalized_path = str(normalized_path_for_document(doc_id))
        document.normalized_path = normalized_path

    return document, chunks, created


def ensure_source(session: Session, source_payload: dict[str, Any]) -> Source:
    source = session.get(Source, source_payload["id"])
    if source is None:
        source = Source(**source_payload)
        session.add(source)
        session.flush()
    return source


def get_source_or_raise(session: Session, source_id: str) -> Source:
    source = session.get(Source, source_id)
    if source is None:
        raise ValueError(f"Unknown source_id: {source_id}")
    return source


def count_documents_for_source(session: Session, source_id: str) -> int:
    stmt = select(Document).where(Document.source_id == source_id)
    return len(session.scalars(stmt).all())
