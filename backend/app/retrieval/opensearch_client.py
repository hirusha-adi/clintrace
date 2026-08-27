from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from opensearchpy import OpenSearch, RequestsHttpConnection
from opensearchpy.exceptions import OpenSearchException

from app.core.authority import ALIAS_CLINICAL_TRIALS, LANE_TO_ALIASES
from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

INDEX_PREFIX = "clintrace"


def lane_aliases() -> dict[str, list[str]]:
    return dict(LANE_TO_ALIASES)


def all_aliases() -> list[str]:
    seen: set[str] = set()
    aliases: list[str] = []
    for lane_alias_list in LANE_TO_ALIASES.values():
        for alias in lane_alias_list:
            if alias not in seen:
                seen.add(alias)
                aliases.append(alias)
    if ALIAS_CLINICAL_TRIALS not in seen:
        aliases.append(ALIAS_CLINICAL_TRIALS)
    return aliases


def chunk_index_mapping(vector_dimension: int) -> dict[str, Any]:
    return {
        "settings": {
            "index": {
                "number_of_shards": 1,
                "number_of_replicas": 0,
                "knn": True,
            },
            "analysis": {
                "analyzer": {
                    "medical_text": {
                        "type": "standard",
                        "stopwords": "_english_",
                    }
                }
            },
        },
        "mappings": {
            "properties": {
                "chunk_id": {"type": "keyword"},
                "document_id": {"type": "keyword"},
                "source_id": {"type": "keyword"},
                "source_name": {"type": "keyword"},
                "organisation": {"type": "keyword"},
                "title": {
                    "type": "text",
                    "analyzer": "medical_text",
                    "fields": {"keyword": {"type": "keyword", "ignore_above": 512}},
                },
                "heading": {"type": "text", "analyzer": "medical_text"},
                "text": {"type": "text", "analyzer": "medical_text"},
                "section_path": {"type": "keyword"},
                "jurisdiction": {"type": "keyword"},
                "document_type": {"type": "keyword"},
                "evidence_type": {"type": "keyword"},
                "source_tier": {"type": "integer"},
                "status": {"type": "keyword"},
                "retracted": {"type": "boolean"},
                "superseded": {"type": "boolean"},
                "publication_date": {"type": "date", "format": "yyyy-MM-dd||strict_date_optional_time||epoch_millis"},
                "updated_date": {"type": "date", "format": "yyyy-MM-dd||strict_date_optional_time||epoch_millis"},
                "retrieved_date": {"type": "date", "format": "strict_date_optional_time||epoch_millis"},
                "version": {"type": "keyword"},
                "source_url": {"type": "keyword", "ignore_above": 2048},
                "pmid": {"type": "keyword"},
                "pmcid": {"type": "keyword"},
                "doi": {"type": "keyword"},
                "licence": {"type": "keyword"},
                "embedding_model": {"type": "keyword"},
                "content_checksum": {"type": "keyword"},
                "embedding": {
                    "type": "knn_vector",
                    "dimension": vector_dimension,
                    "method": {
                        "name": "hnsw",
                        "space_type": "cosinesimil",
                        "engine": "nmslib",
                        "parameters": {"ef_construction": 128, "m": 16},
                    },
                },
            }
        },
    }


def create_client(settings: Settings | None = None) -> OpenSearch:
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
        max_retries=2,
        retry_on_timeout=True,
    )


def ping(client: OpenSearch | None = None, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    client = client or create_client(settings)
    try:
        return bool(client.ping())
    except OpenSearchException:
        return False


def versioned_index_name(alias: str) -> str:
    ts = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    safe_alias = alias.replace("_current", "")
    return f"{INDEX_PREFIX}_{safe_alias}_{ts}"


def create_index_with_alias(
    client: OpenSearch,
    alias: str,
    vector_dimension: int,
    index_name: str | None = None,
) -> str:
    index_name = index_name or versioned_index_name(alias)
    body = chunk_index_mapping(vector_dimension)
    if not client.indices.exists(index=index_name):
        client.indices.create(index=index_name, body=body)
    if not client.indices.exists_alias(name=alias):
        client.indices.put_alias(index=index_name, name=alias)
    return index_name


def switch_alias(client: OpenSearch, alias: str, new_index: str) -> None:
    actions: list[dict[str, Any]] = [{"add": {"index": new_index, "alias": alias}}]
    if client.indices.exists_alias(name=alias):
        current = client.indices.get_alias(name=alias)
        for old_index in current:
            if old_index != new_index:
                actions.insert(0, {"remove": {"index": old_index, "alias": alias}})
    client.indices.update_aliases(body={"actions": actions})


def index_chunks(
    client: OpenSearch,
    alias: str,
    documents: list[dict[str, Any]],
    refresh: bool = False,
) -> int:
    if not documents:
        return 0
    for doc in documents:
        chunk_id = doc["chunk_id"]
        client.index(index=alias, id=chunk_id, body=doc, refresh=False)
    if refresh:
        client.indices.refresh(index=alias)
    return len(documents)


ALIAS_DOC_FILTERS: dict[str, dict[str, Any]] = {
    "clinical_guidelines_au_current": {
        "document_types": ["clinical_guideline"],
        "jurisdiction": "AU",
    },
    "clinical_guidelines_international_current": {
        "document_types": ["clinical_guideline"],
        "jurisdictions_any": ["international", "UK", "US", "EU"],
    },
    "medicine_au_current": {
        "document_types": ["medicine_label", "medicine_pi", "medicine_cmi", "product_information", "cmi"],
        "jurisdiction": "AU",
    },
    "medicine_international_current": {
        "document_types": ["medicine_label", "medicine_pi", "medicine_cmi", "product_information", "cmi"],
        "jurisdictions_any": ["US", "international"],
    },
    "pubmed_current": {
        "document_types": ["pubmed_article", "systematic_review", "rct", "literature"],
    },
    "pmc_current": {"document_types": ["pmc_article", "full_text"]},
    "wikimed_current": {"document_types": ["encyclopedia"]},
    "terminology_current": {"document_types": ["terminology"]},
    "clinicaltrials_current": {"document_types": ["trial_registry", "clinical_trial"]},
}


def _base_filters(
    jurisdiction: str | None = None,
    exclude_retracted: bool = True,
    exclude_superseded: bool = True,
    alias: str | None = None,
) -> list[dict[str, Any]]:
    filters: list[dict[str, Any]] = [{"term": {"status": "active"}}]
    if exclude_retracted:
        filters.append({"term": {"retracted": False}})
    if exclude_superseded:
        filters.append({"term": {"superseded": False}})
    alias_filter = ALIAS_DOC_FILTERS.get(alias or "")
    if alias_filter:
        doc_types = alias_filter.get("document_types")
        if doc_types:
            filters.append({"terms": {"document_type": list(doc_types)}})
        if "jurisdiction" in alias_filter:
            filters.append({"term": {"jurisdiction": alias_filter["jurisdiction"]}})
        elif "jurisdictions_any" in alias_filter:
            filters.append({"terms": {"jurisdiction": list(alias_filter["jurisdictions_any"])}})
    elif jurisdiction and jurisdiction.upper() != "INTERNATIONAL":
        filters.append(
            {
                "bool": {
                    "should": [
                        {"term": {"jurisdiction": jurisdiction.upper()}},
                        {"term": {"jurisdiction": "international"}},
                    ],
                    "minimum_should_match": 1,
                }
            }
        )
    return filters


def bm25_search(
    client: OpenSearch,
    alias: str,
    query: str,
    size: int = 20,
    jurisdiction: str | None = None,
    exclude_retracted: bool = True,
    exclude_superseded: bool = True,
) -> list[dict[str, Any]]:
    body = {
        "size": size,
        "query": {
            "bool": {
                "must": [
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^3", "heading^2", "text"],
                            "type": "best_fields",
                            "fuzziness": "AUTO",
                        }
                    }
                ],
                "filter": _base_filters(
                    jurisdiction, exclude_retracted, exclude_superseded, alias=alias
                ),
            }
        },
    }
    response = client.search(index=alias, body=body)
    hits = response.get("hits", {}).get("hits", [])
    results: list[dict[str, Any]] = []
    for hit in hits:
        source = hit.get("_source", {})
        source["_score"] = hit.get("_score")
        source["_id"] = hit.get("_id")
        results.append(source)
    return results


def vector_search(
    client: OpenSearch,
    alias: str,
    vector: list[float],
    size: int = 20,
    jurisdiction: str | None = None,
    exclude_retracted: bool = True,
    exclude_superseded: bool = True,
) -> list[dict[str, Any]]:
    body = {
        "size": size,
        "query": {
            "bool": {
                "must": [
                    {
                        "knn": {
                            "embedding": {
                                "vector": vector,
                                "k": size,
                            }
                        }
                    }
                ],
                "filter": _base_filters(
                    jurisdiction, exclude_retracted, exclude_superseded, alias=alias
                ),
            }
        },
    }
    response = client.search(index=alias, body=body)
    hits = response.get("hits", {}).get("hits", [])
    results: list[dict[str, Any]] = []
    for hit in hits:
        source = hit.get("_source", {})
        source["_score"] = hit.get("_score")
        source["_id"] = hit.get("_id")
        results.append(source)
    return results


def delete_by_query(client: OpenSearch, alias: str, query: dict[str, Any]) -> int:
    response = client.delete_by_query(index=alias, body={"query": query}, refresh=True)
    return int(response.get("deleted", 0))


def delete_document_chunks(client: OpenSearch, alias: str, document_id: str) -> int:
    return delete_by_query(client, alias, {"term": {"document_id": document_id}})
