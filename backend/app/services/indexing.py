from __future__ import annotations

from typing import Any

from opensearchpy import OpenSearch, RequestsHttpConnection

from app.core.config import Settings, get_settings


def build_opensearch_client(settings: Settings | None = None) -> OpenSearch:
    settings = settings or get_settings()
    auth = None
    if settings.opensearch_user:
        auth = (settings.opensearch_user, settings.opensearch_password)
    return OpenSearch(
        hosts=[settings.opensearch_url],
        http_auth=auth,
        use_ssl=settings.opensearch_use_ssl,
        verify_certs=settings.opensearch_verify_certs,
        connection_class=RequestsHttpConnection,
        timeout=30,
    )


def ping_opensearch(client: OpenSearch | None = None) -> bool:
    client = client or build_opensearch_client()
    try:
        return bool(client.ping())
    except Exception:
        return False


INDEX_ALIASES = {
    "clinical_guidelines_au_current": {"document_types": ["clinical_guideline"], "jurisdiction": "AU"},
    "clinical_guidelines_international_current": {
        "document_types": ["clinical_guideline"],
        "jurisdiction": "international",
    },
    "medicine_au_current": {"document_types": ["medicine_label", "medicine_pi", "medicine_cmi"], "jurisdiction": "AU"},
    "medicine_international_current": {
        "document_types": ["medicine_label", "medicine_pi", "medicine_cmi"],
        "jurisdiction": "US",
    },
    "pubmed_current": {"document_types": ["pubmed_article", "systematic_review", "rct"]},
    "pmc_current": {"document_types": ["pmc_article"]},
    "wikimed_current": {"document_types": ["encyclopedia"]},
    "terminology_current": {"document_types": ["terminology"]},
}

CHUNKS_INDEX_PREFIX = "clintrace_chunks"


def index_mapping(vector_dimension: int) -> dict[str, Any]:
    return {
        "settings": {
            "index": {
                "number_of_shards": 1,
                "number_of_replicas": 0,
                "knn": True,
            }
        },
        "mappings": {
            "properties": {
                "chunk_id": {"type": "keyword"},
                "document_id": {"type": "keyword"},
                "source_id": {"type": "keyword"},
                "source_name": {"type": "keyword"},
                "organisation": {"type": "keyword"},
                "title": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
                "heading": {"type": "text"},
                "text": {"type": "text"},
                "jurisdiction": {"type": "keyword"},
                "document_type": {"type": "keyword"},
                "evidence_type": {"type": "keyword"},
                "authority_tier": {"type": "integer"},
                "source_tier": {"type": "integer"},
                "status": {"type": "keyword"},
                "retracted": {"type": "boolean"},
                "superseded": {"type": "boolean"},
                "section_path": {"type": "keyword"},
                "pmid": {"type": "keyword"},
                "pmcid": {"type": "keyword"},
                "doi": {"type": "keyword"},
                "embedding_model": {"type": "keyword"},
                "content_checksum": {"type": "keyword"},
                "published_at": {"type": "date", "format": "yyyy-MM-dd||strict_date_optional_time||epoch_millis"},
                "updated_at": {"type": "date", "format": "yyyy-MM-dd||strict_date_optional_time||epoch_millis"},
                "publication_date": {"type": "date", "format": "yyyy-MM-dd||strict_date_optional_time||epoch_millis"},
                "updated_date": {"type": "date", "format": "yyyy-MM-dd||strict_date_optional_time||epoch_millis"},
                "retrieved_date": {"type": "date", "format": "strict_date_optional_time||epoch_millis"},
                "version": {"type": "keyword"},
                "source_url": {"type": "keyword", "ignore_above": 2048},
                "licence": {"type": "keyword"},
                "embedding": {
                    "type": "knn_vector",
                    "dimension": vector_dimension,
                    "method": {
                        "name": "hnsw",
                        "space_type": "cosinesimil",
                        "engine": "nmslib",
                    },
                },
            }
        },
    }


def current_index_name(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return f"{CHUNKS_INDEX_PREFIX}_v1"


def chunk_to_index_doc(chunk: Any, document: Any, source: Any) -> dict[str, Any]:
    return {
        "chunk_id": chunk.id,
        "document_id": document.id,
        "source_id": source.id,
        "source_name": source.name,
        "organisation": source.organisation,
        "title": document.title,
        "heading": chunk.heading,
        "text": chunk.text,
        "jurisdiction": document.jurisdiction,
        "document_type": document.document_type,
        "evidence_type": document.evidence_type,
        "authority_tier": source.authority_tier,
        "source_tier": source.authority_tier,
        "status": document.status,
        "retracted": document.retracted,
        "superseded": document.status == "superseded" or bool(document.superseded_by),
        "section_path": chunk.section_path or [],
        "pmid": document.pmid,
        "pmcid": document.pmcid,
        "doi": document.doi,
        "licence": document.licence,
        "version": document.version,
        "source_url": document.source_url,
        "embedding_model": chunk.embedding_model,
        "content_checksum": chunk.content_checksum,
        "published_at": document.publication_date.isoformat() if document.publication_date else None,
        "updated_at": document.updated_date.isoformat() if document.updated_date else None,
        "publication_date": document.publication_date.isoformat() if document.publication_date else None,
        "updated_date": document.updated_date.isoformat() if document.updated_date else None,
        "embedding": chunk.metadata_json.get("embedding") if chunk.metadata_json else None,
    }


def index_document_chunks(client: OpenSearch, document: Any, chunks: list[Any], source: Any) -> None:
    settings = get_settings()
    index_name = current_index_name(settings)
    if not client.indices.exists(index=index_name):
        client.indices.create(index=index_name, body=index_mapping(settings.vector_dimension))
    for chunk in chunks:
        body = chunk_to_index_doc(chunk, document, source)
        client.index(index=index_name, id=chunk.id, body=body, refresh=False)
    client.indices.refresh(index=index_name)


def rebuild_index(session: Any, client: OpenSearch | None = None) -> dict[str, Any]:
    from app.models.entities import Chunk, Document, Source

    client = client or build_opensearch_client()
    settings = get_settings()
    index_name = current_index_name(settings)
    if client.indices.exists(index=index_name):
        client.indices.delete(index=index_name)
    client.indices.create(index=index_name, body=index_mapping(settings.vector_dimension))

    documents = session.query(Document).all()
    indexed = 0
    for document in documents:
        source = session.get(Source, document.source_id)
        if source is None:
            continue
        chunks = session.query(Chunk).filter(Chunk.document_id == document.id).all()
        index_document_chunks(client, document, chunks, source)
        indexed += len(chunks)

    for alias in INDEX_ALIASES:
        actions = {"actions": [{"add": {"index": index_name, "alias": alias}}]}
        if client.indices.exists_alias(name=alias):
            existing = list(client.indices.get_alias(name=alias).keys())
            for old in existing:
                actions["actions"].insert(0, {"remove": {"index": old, "alias": alias}})
        client.indices.update_aliases(body=actions)

    return {"index": index_name, "chunks_indexed": indexed, "aliases": list(INDEX_ALIASES.keys())}


def validate_index(client: OpenSearch | None = None) -> dict[str, Any]:
    client = client or build_opensearch_client()
    index_name = current_index_name()
    if not client.indices.exists(index=index_name):
        return {"ok": False, "error": f"Index {index_name} does not exist"}
    count = client.count(index=index_name)["count"]
    sample = client.search(index=index_name, body={"size": 1, "query": {"match_all": {}}})
    return {"ok": True, "index": index_name, "document_count": count, "sample_hits": len(sample["hits"]["hits"])}
