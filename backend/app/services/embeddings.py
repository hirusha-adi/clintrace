from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import Chunk, Document
from app.retrieval.embeddings import hash_embed
from app.services.indexing import build_opensearch_client, index_document_chunks


def embed_pending_chunks(session: Session, *, limit: int | None = None) -> dict[str, int]:
    settings = get_settings()
    query = session.query(Chunk).filter(Chunk.embedding_status == "pending")
    if limit:
        query = query.limit(limit)
    chunks = query.all()
    client = build_opensearch_client()
    updated = 0
    for chunk in chunks:
        if settings.use_hash_embeddings or settings.skip_embeddings:
            vector = hash_embed(chunk.text, settings.vector_dimension)
            chunk.embedding_model = "hash-v1" if settings.use_hash_embeddings else "skipped"
            chunk.embedding_status = "embedded"
            meta = dict(chunk.metadata_json or {})
            meta["embedding"] = vector
            chunk.metadata_json = meta
            updated += 1
            continue
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(settings.embedding_model, device=settings.embedding_device)
            vector = model.encode(chunk.text, normalize_embeddings=True).tolist()
            chunk.embedding_model = settings.embedding_model
            chunk.embedding_status = "embedded"
            meta = dict(chunk.metadata_json or {})
            meta["embedding"] = vector
            chunk.metadata_json = meta
            updated += 1
        except Exception:
            chunk.embedding_status = "failed"
    session.commit()

    for chunk in chunks:
        document = session.get(Document, chunk.document_id)
        if document is None:
            continue
        source = document.source
        index_document_chunks(client, document, [chunk], source)

    return {"embedded": updated, "total_pending": len(chunks)}
