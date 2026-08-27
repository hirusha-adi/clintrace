from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import resolve_permitted_path, verify_api_key_if_required
from app.db.session import get_db
from app.models import Chunk, Document, IngestionJob, Source
from app.retrieval.service import RetrievalUnavailableError
from app.schemas.common import HealthResponse, StatusResponse
from app.schemas.documents import (
    ChunkOut,
    DocumentListResponse,
    DocumentOut,
    FeedbackRequest,
    IngestionJobOut,
    LocalIngestRequest,
    SourceOut,
)
from app.schemas.query import QueryRequest, QueryResponse, RetrieveRequest
from app.schemas.settings_schema import RuntimeSettingsOut
from app.services.query_service import QueryService
from app.services.status_service import StatusService

router = APIRouter(prefix="/api/v1")


def _doc_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        source_id=doc.source_id,
        external_id=doc.external_id,
        title=doc.title,
        document_type=doc.document_type,
        jurisdiction=doc.jurisdiction,
        evidence_type=doc.evidence_type,
        publication_date=doc.publication_date,
        updated_date=doc.updated_date,
        version=doc.version,
        source_url=doc.source_url,
        licence=doc.licence,
        status=doc.status,
        retracted=doc.retracted,
        superseded_by=doc.superseded_by,
        pmid=doc.pmid,
        pmcid=doc.pmcid,
        doi=doc.doi,
        metadata=doc.metadata_json or {},
    )


def _chunk_out(chunk: Chunk) -> ChunkOut:
    return ChunkOut(
        id=chunk.id,
        document_id=chunk.document_id,
        chunk_index=chunk.chunk_index,
        section_path=chunk.section_path,
        heading=chunk.heading,
        text=chunk.text,
        token_count=chunk.token_count,
        character_count=chunk.character_count,
        embedding_status=chunk.embedding_status,
        metadata=chunk.metadata_json or {},
    )


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        app_name=settings.app_name,
    )


@router.get("/status", response_model=StatusResponse)
def status(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_api_key_if_required),
) -> StatusResponse:
    return StatusService(settings=settings).status(db=db)


@router.post("/retrieve", response_model=QueryResponse)
def retrieve(
    body: RetrieveRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_api_key_if_required),
) -> QueryResponse:
    try:
        return QueryService(settings=settings).retrieve(body, db=db)
    except RetrievalUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/query", response_model=QueryResponse)
def query(
    body: QueryRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_api_key_if_required),
) -> QueryResponse:
    try:
        return QueryService(settings=settings).query(body, db=db)
    except RetrievalUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/query/stream")
def query_stream(
    body: QueryRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_api_key_if_required),
) -> StreamingResponse:
    """Server-Sent Events stream: log / thinking / token / evidence / synthesis / done."""
    import json

    service = QueryService(settings=settings)

    def event_gen():
        try:
            for event in service.iter_query(body, db=db):
                yield f"data: {json.dumps(event, default=str)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/documents", response_model=DocumentListResponse)
def list_documents(
    db: Session = Depends(get_db),
    _: None = Depends(verify_api_key_if_required),
    source_id: str | None = None,
    jurisdiction: str | None = None,
    document_type: str | None = None,
    evidence_type: str | None = None,
    status: str | None = None,
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> DocumentListResponse:
    stmt = select(Document)
    if source_id:
        stmt = stmt.where(Document.source_id == source_id)
    if jurisdiction:
        stmt = stmt.where(Document.jurisdiction == jurisdiction)
    if document_type:
        stmt = stmt.where(Document.document_type == document_type)
    if evidence_type:
        stmt = stmt.where(Document.evidence_type == evidence_type)
    if status:
        stmt = stmt.where(Document.status == status)
    if q:
        stmt = stmt.where(Document.title.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Document.title).offset(offset).limit(limit)).all()
    return DocumentListResponse(
        total=int(total),
        documents=[_doc_out(r) for r in rows],
        offset=offset,
        limit=limit,
    )


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(verify_api_key_if_required),
) -> DocumentOut:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return _doc_out(doc)


@router.get("/documents/{document_id}/chunks", response_model=list[ChunkOut])
def get_chunks(
    document_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(verify_api_key_if_required),
) -> list[ChunkOut]:
    if not db.get(Document, document_id):
        raise HTTPException(status_code=404, detail="Document not found")
    rows = db.scalars(
        select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_index)
    ).all()
    return [_chunk_out(r) for r in rows]


@router.get("/sources", response_model=list[SourceOut])
def list_sources(
    db: Session = Depends(get_db),
    _: None = Depends(verify_api_key_if_required),
) -> list[SourceOut]:
    sources = db.scalars(select(Source).order_by(Source.authority_tier, Source.name)).all()
    return [
        SourceOut(
            id=s.id,
            name=s.name,
            organisation=s.organisation,
            source_type=s.source_type,
            jurisdiction=s.jurisdiction,
            authority_tier=s.authority_tier,
            base_url=s.base_url,
            licence=s.licence,
            enabled=s.enabled,
        )
        for s in sources
    ]


@router.get("/sources/{source_id}", response_model=SourceOut)
def get_source(
    source_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(verify_api_key_if_required),
) -> SourceOut:
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(status_code=404, detail="Source not found")
    return SourceOut(
        id=s.id,
        name=s.name,
        organisation=s.organisation,
        source_type=s.source_type,
        jurisdiction=s.jurisdiction,
        authority_tier=s.authority_tier,
        base_url=s.base_url,
        licence=s.licence,
        enabled=s.enabled,
    )


@router.get("/ingestion/jobs", response_model=list[IngestionJobOut])
def list_jobs(
    db: Session = Depends(get_db),
    _: None = Depends(verify_api_key_if_required),
    limit: int = Query(50, ge=1, le=200),
) -> list[IngestionJobOut]:
    rows = db.scalars(
        select(IngestionJob).order_by(IngestionJob.started_at.desc().nullslast()).limit(limit)
    ).all()
    return [
        IngestionJobOut(
            id=r.id,
            source_id=r.source_id,
            job_type=r.job_type,
            status=r.status,
            started_at=r.started_at,
            finished_at=r.finished_at,
            records_scanned=r.records_scanned,
            documents_created=r.documents_created,
            documents_updated=r.documents_updated,
            chunks_created=r.chunks_created,
            records_skipped=r.records_skipped,
            errors_count=r.errors_count,
        )
        for r in rows
    ]


@router.get("/ingestion/jobs/{job_id}", response_model=IngestionJobOut)
def get_job(
    job_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(verify_api_key_if_required),
) -> IngestionJobOut:
    job = db.get(IngestionJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return IngestionJobOut(
        id=job.id,
        source_id=job.source_id,
        job_type=job.job_type,
        status=job.status,
        started_at=job.started_at,
        finished_at=job.finished_at,
        records_scanned=job.records_scanned,
        documents_created=job.documents_created,
        documents_updated=job.documents_updated,
        chunks_created=job.chunks_created,
        records_skipped=job.records_skipped,
        errors_count=job.errors_count,
    )


@router.post("/ingestion/local")
def local_ingest(
    body: LocalIngestRequest,
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_api_key_if_required),
) -> dict[str, str]:
    path = resolve_permitted_path(body.path, settings)
    return {
        "status": "accepted",
        "path": str(path),
        "source_id": body.source_id,
        "detail": "Use CLI ingest commands for full processing; path validated.",
        "timestamp": datetime.now(UTC).isoformat(),
    }


@router.post("/feedback")
def feedback(
    body: FeedbackRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_api_key_if_required),
) -> dict[str, object]:
    return QueryService(settings=settings).store_feedback(
        db,
        query_id=body.query_id,
        helpful=body.helpful,
        comment=body.comment,
        issue_type=body.issue_type,
    )


@router.get("/settings", response_model=RuntimeSettingsOut)
def runtime_settings(
    settings: Settings = Depends(get_settings),
    _: None = Depends(verify_api_key_if_required),
) -> RuntimeSettingsOut:
    return RuntimeSettingsOut(
        app_name=settings.app_name,
        app_version=settings.app_version,
        default_jurisdiction=settings.default_jurisdiction,
        llm_provider=settings.llm_provider,
        llm_model=settings.llm_model,
        llm_enabled=settings.llm_enabled,
        generation_available=settings.generation_available,
        embedding_model=settings.embedding_model,
        reranker_enabled=settings.reranker_enabled,
        use_hash_embeddings=settings.use_hash_embeddings,
        vector_dimension=settings.vector_dimension,
        bm25_top_k=settings.bm25_top_k,
        vector_top_k=settings.vector_top_k,
        fusion_top_k=settings.fusion_top_k,
        rerank_top_k=settings.rerank_top_k,
        final_results_per_lane=settings.final_results_per_lane,
        max_evidence_chunks=settings.max_evidence_chunks,
        redact_pii=settings.redact_pii,
        query_logging_enabled=settings.query_logging_enabled,
        debug_mode=settings.debug_mode,
        pubmed_enabled=settings.pubmed_enabled,
        pmc_enabled=settings.pmc_enabled,
        clinicaltrials_enabled=settings.clinicaltrials_enabled,
        emergency_number=settings.emergency_number,
        permitted_ingest_dirs=[str(p) for p in settings.permitted_ingest_path_list],
    )
