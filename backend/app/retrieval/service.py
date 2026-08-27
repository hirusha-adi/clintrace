from __future__ import annotations

import logging
import time
from datetime import date, datetime
from typing import Any

from opensearchpy.exceptions import OpenSearchException

from app.core.authority import jurisdiction_priority
from app.core.config import Settings, get_settings
from app.core.logging import pipeline_log, pipeline_stage
from app.retrieval.embeddings import EmbeddingService, RerankerService
from app.retrieval.opensearch_client import (
    bm25_search,
    create_client,
    lane_aliases,
    ping,
    vector_search,
)
from app.retrieval.wikimed_zim import search_mdwiki_zim, zim_available
from app.retrieval.router import route_query
from app.retrieval.rrf import fuse_rankings
from app.safety.evidence_rules import check_evidence_sufficiency
from app.safety.redaction import redact_pii
from app.schemas.evidence import (
    ConflictItem,
    EvidenceItem,
    EvidencePackage,
    Freshness,
    RetrievalScores,
)

logger = logging.getLogger(__name__)


class RetrievalUnavailableError(RuntimeError):
    pass


class RetrievalService:
    def __init__(
        self,
        settings: Settings | None = None,
        embedding_service: EmbeddingService | None = None,
        reranker_service: RerankerService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedding_service = embedding_service or EmbeddingService(self.settings)
        self.reranker_service = reranker_service or RerankerService(self.settings)
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = create_client(self.settings)
        return self._client

    def _ensure_opensearch(self) -> None:
        if not ping(self.client, self.settings):
            raise RetrievalUnavailableError(
                "OpenSearch is unavailable. Evidence retrieval cannot proceed safely."
            )

    def normalize_terms(self, query: str) -> str:
        """Lightweight term normalization stub."""
        normalized = " ".join(query.split())
        replacements = {
            "paracetamol": "paracetamol acetaminophen",
            "acetaminophen": "acetaminophen paracetamol",
        }
        lower = normalized.lower()
        for term, expansion in replacements.items():
            if term in lower:
                normalized = f"{normalized} {expansion}"
                break
        return normalized.strip()

    def _dedupe_hits(self, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[str] = set()
        deduped: list[dict[str, Any]] = []
        for hit in hits:
            chunk_id = str(hit.get("chunk_id") or hit.get("_id"))
            text_prefix = (hit.get("text") or "")[:200]
            key = f"{chunk_id}:{text_prefix}"
            if key in seen:
                continue
            seen.add(key)
            deduped.append(hit)
        return deduped

    def _expand_neighbors(self, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Neighbor expansion stub — returns hits unchanged until chunk graph is indexed."""
        return hits

    def _hit_to_evidence_item(
        self,
        hit: dict[str, Any],
        lane: str,
        citation_id: str,
        bm25_score: float | None = None,
        vector_score: float | None = None,
        rrf_score: float | None = None,
        rerank_score: float | None = None,
    ) -> EvidenceItem:
        source_id = str(hit.get("source_id", "unknown"))
        publication_date = hit.get("publication_date")
        updated_date = hit.get("updated_date")
        retrieved_raw = hit.get("retrieved_date")

        def _parse_date(value: Any) -> date | None:
            if value is None:
                return None
            if isinstance(value, date):
                return value
            try:
                return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
            except ValueError:
                return None

        def _parse_datetime(value: Any) -> datetime | None:
            if value is None:
                return None
            if isinstance(value, datetime):
                return value
            try:
                return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            except ValueError:
                return None

        return EvidenceItem(
            citation_id=citation_id,
            document_id=str(hit.get("document_id", "")),
            chunk_id=str(hit.get("chunk_id") or hit.get("_id", "")),
            source_id=source_id,
            source_name=str(hit.get("source_name", source_id)),
            organisation=str(hit.get("organisation", "")),
            title=str(hit.get("title", "Untitled")),
            section=str(hit.get("heading") or (hit.get("section_path") or [None])[0]),
            passage=str(hit.get("text", "")),
            source_tier=int(hit.get("source_tier", 5)),
            jurisdiction=str(hit.get("jurisdiction", "international")),
            document_type=str(hit.get("document_type", "unknown")),
            evidence_type=str(hit.get("evidence_type", "background_reference")),
            publication_date=_parse_date(publication_date),
            updated_date=_parse_date(updated_date),
            retrieved_date=_parse_datetime(retrieved_raw),
            version=hit.get("version"),
            source_url=hit.get("source_url"),
            pmid=hit.get("pmid"),
            pmcid=hit.get("pmcid"),
            doi=hit.get("doi"),
            licence=hit.get("licence"),
            retracted=bool(hit.get("retracted", False)),
            superseded=bool(hit.get("superseded", False)),
            lane=lane,
            retrieval_scores=RetrievalScores(
                bm25=bm25_score,
                vector=vector_score,
                rrf=rrf_score,
                rerank=rerank_score,
                final=rerank_score or rrf_score or bm25_score or vector_score,
            ),
            metadata={
                "content_checksum": hit.get("content_checksum"),
                "embedding_model": hit.get("embedding_model"),
            },
        )

    def _search_lane(
        self,
        lane: str,
        query: str,
        jurisdiction: str,
        per_lane: int,
    ) -> tuple[list[EvidenceItem], list[str]]:
        lane_start = time.perf_counter()
        warnings: list[str] = []
        aliases = lane_aliases().get(lane, [])
        if not aliases:
            pipeline_log(
                logger,
                "retrieve.lane",
                "Lane has no aliases",
                event="skipped",
                lane=lane,
                reason="no_aliases",
            )
            return [], [f"No aliases configured for lane {lane}"]

        pipeline_log(
            logger,
            "retrieve.lane",
            "Lane search started",
            event="start",
            lane=lane,
            aliases=aliases,
            jurisdiction=jurisdiction,
        )

        all_bm25: dict[str, dict[str, Any]] = {}
        all_vector: dict[str, dict[str, Any]] = {}
        bm25_rankings: list[list[str]] = []
        vector_rankings: list[list[str]] = []

        query_vector: list[float] | None = None
        vector_failed = False
        embed_start = time.perf_counter()
        try:
            query_vector = self.embedding_service.embed_texts([query])[0]
            pipeline_log(
                logger,
                "retrieve.embed",
                "Query embedding ready",
                event="complete",
                lane=lane,
                latency_ms=(time.perf_counter() - embed_start) * 1000,
                vector_dim=len(query_vector) if query_vector else 0,
                hash_fallback=not self.embedding_service.available(),
            )
        except Exception as exc:
            vector_failed = True
            warnings.append(f"Vector embedding failed, using BM25 only: {exc}")
            pipeline_log(
                logger,
                "retrieve.embed",
                "Query embedding failed; BM25 only",
                level=logging.WARNING,
                event="failed",
                lane=lane,
                latency_ms=(time.perf_counter() - embed_start) * 1000,
                error=str(exc),
            )

        for alias in aliases:
            bm25_start = time.perf_counter()
            try:
                bm25_hits = bm25_search(
                    self.client,
                    alias,
                    query,
                    size=self.settings.bm25_top_k,
                    jurisdiction=jurisdiction,
                )
                bm25_ids = []
                for hit in bm25_hits:
                    chunk_id = str(hit.get("chunk_id") or hit.get("_id"))
                    hit["_lane_alias"] = alias
                    all_bm25[chunk_id] = hit
                    bm25_ids.append(chunk_id)
                if bm25_ids:
                    bm25_rankings.append(bm25_ids)
                pipeline_log(
                    logger,
                    "retrieve.bm25",
                    "BM25 search complete",
                    event="complete",
                    lane=lane,
                    alias=alias,
                    hits=len(bm25_ids),
                    latency_ms=(time.perf_counter() - bm25_start) * 1000,
                )
            except OpenSearchException as exc:
                warnings.append(f"BM25 search failed for {alias}: {exc}")
                pipeline_log(
                    logger,
                    "retrieve.bm25",
                    "BM25 search failed",
                    level=logging.WARNING,
                    event="failed",
                    lane=lane,
                    alias=alias,
                    latency_ms=(time.perf_counter() - bm25_start) * 1000,
                    error=str(exc),
                )

            if query_vector is not None and not vector_failed:
                vector_start = time.perf_counter()
                try:
                    vector_hits = vector_search(
                        self.client,
                        alias,
                        query_vector,
                        size=self.settings.vector_top_k,
                        jurisdiction=jurisdiction,
                    )
                    vector_ids = []
                    for hit in vector_hits:
                        chunk_id = str(hit.get("chunk_id") or hit.get("_id"))
                        hit["_lane_alias"] = alias
                        all_vector[chunk_id] = hit
                        vector_ids.append(chunk_id)
                    if vector_ids:
                        vector_rankings.append(vector_ids)
                    pipeline_log(
                        logger,
                        "retrieve.vector",
                        "Vector search complete",
                        event="complete",
                        lane=lane,
                        alias=alias,
                        hits=len(vector_ids),
                        latency_ms=(time.perf_counter() - vector_start) * 1000,
                    )
                except OpenSearchException as exc:
                    vector_failed = True
                    warnings.append(f"Vector search failed for {alias}, falling back to BM25: {exc}")
                    pipeline_log(
                        logger,
                        "retrieve.vector",
                        "Vector search failed; continuing with BM25",
                        level=logging.WARNING,
                        event="failed",
                        lane=lane,
                        alias=alias,
                        latency_ms=(time.perf_counter() - vector_start) * 1000,
                        error=str(exc),
                    )

        if not bm25_rankings and not vector_rankings:
            pipeline_log(
                logger,
                "retrieve.lane",
                "Lane returned no candidates",
                event="complete",
                lane=lane,
                hits=0,
                latency_ms=(time.perf_counter() - lane_start) * 1000,
            )
            return [], warnings

        fuse_start = time.perf_counter()
        fused = fuse_rankings(bm25_rankings + vector_rankings)[: self.settings.fusion_top_k]
        pipeline_log(
            logger,
            "retrieve.rrf",
            "Reciprocal-rank fusion complete",
            event="complete",
            lane=lane,
            fused_candidates=len(fused),
            bm25_lists=len(bm25_rankings),
            vector_lists=len(vector_rankings),
            latency_ms=(time.perf_counter() - fuse_start) * 1000,
        )

        candidate_hits: list[dict[str, Any]] = []
        score_map: dict[str, RetrievalScores] = {}
        for chunk_id, rrf in fused:
            hit = all_vector.get(chunk_id) or all_bm25.get(chunk_id)
            if not hit:
                continue
            bm25_score = all_bm25.get(chunk_id, {}).get("_score")
            vector_score = all_vector.get(chunk_id, {}).get("_score")
            score_map[chunk_id] = RetrievalScores(
                bm25=float(bm25_score) if bm25_score is not None else None,
                vector=float(vector_score) if vector_score is not None else None,
                rrf=rrf,
            )
            candidate_hits.append(hit)

        before_dedupe = len(candidate_hits)
        candidate_hits = self._dedupe_hits(candidate_hits)
        pipeline_log(
            logger,
            "retrieve.dedupe",
            "Deduplicated overlapping chunks",
            event="complete",
            lane=lane,
            before=before_dedupe,
            after=len(candidate_hits),
        )

        if self.reranker_service.enabled and candidate_hits:
            rerank_start = time.perf_counter()
            passages = [str(h.get("text", "")) for h in candidate_hits]
            reranked = self.reranker_service.rerank(query, passages)[
                : self.settings.rerank_top_k
            ]
            reranked_hits: list[dict[str, Any]] = []
            for idx, rerank_score in reranked:
                hit = candidate_hits[idx]
                chunk_id = str(hit.get("chunk_id") or hit.get("_id"))
                scores = score_map.get(chunk_id, RetrievalScores())
                scores.rerank = rerank_score
                scores.final = rerank_score
                score_map[chunk_id] = scores
                reranked_hits.append(hit)
            candidate_hits = reranked_hits
            pipeline_log(
                logger,
                "retrieve.rerank",
                "Reranking complete",
                event="complete",
                lane=lane,
                kept=len(candidate_hits),
                latency_ms=(time.perf_counter() - rerank_start) * 1000,
            )
        else:
            pipeline_log(
                logger,
                "retrieve.rerank",
                "Reranking skipped",
                event="skipped",
                lane=lane,
                reason="disabled_or_empty",
            )

        candidate_hits = self._expand_neighbors(candidate_hits)

        candidate_hits.sort(
            key=lambda h: (
                jurisdiction_priority(str(h.get("jurisdiction", "international")), jurisdiction),
                int(h.get("source_tier", 5)),
                -(score_map.get(str(h.get("chunk_id") or h.get("_id")), RetrievalScores()).final or 0),
            ),
        )

        items: list[EvidenceItem] = []
        for hit in candidate_hits[:per_lane]:
            chunk_id = str(hit.get("chunk_id") or hit.get("_id"))
            citation_id = f"S{len(items) + 1}"
            scores = score_map.get(chunk_id, RetrievalScores())
            items.append(
                self._hit_to_evidence_item(
                    hit,
                    lane=lane,
                    citation_id=citation_id,
                    bm25_score=scores.bm25,
                    vector_score=scores.vector,
                    rrf_score=scores.rrf,
                    rerank_score=scores.rerank,
                )
            )
        pipeline_log(
            logger,
            "retrieve.lane",
            "Lane search complete",
            event="complete",
            lane=lane,
            selected=len(items),
            top_sources=[item.source_name for item in items[:3]],
            top_tiers=[item.source_tier for item in items[:3]],
            latency_ms=(time.perf_counter() - lane_start) * 1000,
            warnings=len(warnings),
        )
        return items, warnings

    def _compute_freshness(self, items: list[EvidenceItem]) -> Freshness:
        dates: list[date] = []
        for item in items:
            for candidate in (item.updated_date, item.publication_date):
                if candidate is not None:
                    dates.append(candidate)
        if not dates:
            return Freshness()
        return Freshness(oldest_source_date=min(dates), newest_source_date=max(dates))

    def _detect_conflicts(self, lanes: dict[str, list[EvidenceItem]]) -> list[ConflictItem]:
        conflicts: list[ConflictItem] = []
        au_guidelines = lanes.get("australian_guidelines", [])
        intl_guidelines = lanes.get("international_guidelines", [])
        if au_guidelines and intl_guidelines:
            conflicts.append(
                ConflictItem(
                    topic="jurisdiction",
                    description=(
                        "Both Australian and international guideline evidence were retrieved. "
                        "Review jurisdiction-specific recommendations separately."
                    ),
                    citation_ids=[i.citation_id for i in (au_guidelines[:1] + intl_guidelines[:1])],
                    severity="medium",
                )
            )
        return conflicts

    def retrieve(
        self,
        query: str,
        jurisdiction: str | None = None,
        mode: str = "auto",
        include_background: bool = True,
        max_results: int | None = None,
    ) -> EvidencePackage:
        retrieve_start = time.perf_counter()
        with pipeline_stage(logger, "retrieve.opensearch", "OpenSearch health check"):
            self._ensure_opensearch()

        with pipeline_stage(logger, "retrieve.redact", "PII redaction") as redact_ctx:
            redaction = redact_pii(query) if self.settings.redact_pii else None
            redacted_query = redaction.text if redaction else query
            redaction_types = redaction.redaction_types if redaction else []
            redact_ctx["redaction_types"] = redaction_types
            redact_ctx["redacted"] = bool(redaction_types)

        with pipeline_stage(logger, "retrieve.route", "Query classification and lane routing") as route_ctx:
            route = route_query(
                redacted_query,
                mode=mode,
                jurisdiction=jurisdiction,
                include_background=include_background,
                settings=self.settings,
            )
            route_ctx.update(
                {
                    "requested_mode": mode,
                    "resolved_mode": route.mode,
                    "jurisdiction": route.jurisdiction,
                    "lanes": route.lanes,
                    "clarification_required": route.clarification_required,
                    "conditions": route.entities.conditions,
                    "medicines": route.entities.medicines,
                }
            )

        if route.clarification_required:
            pipeline_log(
                logger,
                "retrieve.complete",
                "Retrieval stopped for clarification",
                event="complete",
                mode=route.mode,
                clarification_questions=route.clarification_questions,
                latency_ms=(time.perf_counter() - retrieve_start) * 1000,
            )
            return EvidencePackage(
                query=redacted_query,
                mode=route.mode,
                jurisdiction=route.jurisdiction,
                entities=route.entities,
                clarification_required=True,
                clarification_questions=route.clarification_questions,
                evidence_sufficiency="not_evaluated",
                retrieval_warnings=[],
                lanes={},
                redaction_types=redaction_types,
            )

        with pipeline_stage(logger, "retrieve.normalize", "Term normalization") as norm_ctx:
            normalized_query = self.normalize_terms(redacted_query)
            norm_ctx["changed"] = normalized_query != redacted_query

        per_lane = max_results or self.settings.final_results_per_lane
        warnings: list[str] = []
        lane_items: dict[str, list[EvidenceItem]] = {}
        citation_counter = 1

        for lane in route.lanes:
            items, lane_warnings = self._search_lane(
                lane,
                normalized_query,
                route.jurisdiction,
                per_lane=per_lane,
            )
            warnings.extend(lane_warnings)

            # Always augment the background lane with live MDWiki ZIM fulltext hits.
            if lane == "background" and zim_available(self.settings):
                zim_hits = search_mdwiki_zim(
                    normalized_query,
                    max_results=max(per_lane, 5),
                    settings=self.settings,
                )
                existing_docs = {item.document_id for item in items}
                for hit in zim_hits:
                    if hit["document_id"] in existing_docs:
                        continue
                    items.append(
                        self._hit_to_evidence_item(
                            hit,
                            lane="background",
                            citation_id="S0",
                            bm25_score=float(hit.get("_score") or 0.0),
                        )
                    )
                    existing_docs.add(hit["document_id"])
                pipeline_log(
                    logger,
                    "retrieve.mdwiki_merge",
                    "Merged live MDWiki ZIM hits into background lane",
                    event="complete",
                    zim_hits=len(zim_hits),
                    background_total=len(items),
                )

            renumbered: list[EvidenceItem] = []
            for item in items:
                renumbered.append(item.model_copy(update={"citation_id": f"S{citation_counter}"}))
                citation_counter += 1
            if renumbered:
                lane_items[lane] = renumbered

        # If background was not selected somehow, still force MDWiki ZIM search.
        if "background" not in lane_items and zim_available(self.settings):
            zim_hits = search_mdwiki_zim(
                normalized_query,
                max_results=max(per_lane, 5),
                settings=self.settings,
            )
            renumbered = []
            for hit in zim_hits:
                renumbered.append(
                    self._hit_to_evidence_item(
                        hit,
                        lane="background",
                        citation_id=f"S{citation_counter}",
                        bm25_score=float(hit.get("_score") or 0.0),
                    )
                )
                citation_counter += 1
            if renumbered:
                lane_items["background"] = renumbered

        all_items = [item for sub in lane_items.values() for item in sub]
        total_cap = self.settings.max_evidence_chunks
        if len(all_items) > total_cap:
            warnings.append(f"Truncated evidence to {total_cap} chunks")
            trimmed: dict[str, list[EvidenceItem]] = {}
            remaining = total_cap
            for lane in route.lanes:
                if lane not in lane_items:
                    continue
                take = min(len(lane_items[lane]), remaining)
                trimmed[lane] = lane_items[lane][:take]
                remaining -= take
                if remaining <= 0:
                    break
            lane_items = trimmed
            all_items = [item for sub in lane_items.values() for item in sub]
            pipeline_log(
                logger,
                "retrieve.truncate",
                "Evidence truncated to max chunk budget",
                event="complete",
                max_evidence_chunks=total_cap,
                retained=len(all_items),
            )

        conflicts = self._detect_conflicts(lane_items)
        package = EvidencePackage(
            query=redacted_query,
            mode=route.mode,
            jurisdiction=route.jurisdiction,
            entities=route.entities,
            clarification_required=False,
            clarification_questions=[],
            retrieval_warnings=warnings,
            lanes=lane_items,
            conflicts=conflicts,
            freshness=self._compute_freshness(all_items),
            redaction_types=redaction_types,
            retrieval_trace={
                "lanes_requested": route.lanes,
                "normalized_query": normalized_query,
                "total_items": len(all_items),
            },
            timings_ms={
                "retrieve_total": round((time.perf_counter() - retrieve_start) * 1000, 2),
            },
        )

        with pipeline_stage(logger, "retrieve.sufficiency", "Evidence sufficiency check") as suf_ctx:
            sufficiency = check_evidence_sufficiency(package)
            package.evidence_sufficiency = "sufficient" if sufficiency.sufficient else "insufficient"
            package.sufficiency_detail = sufficiency.detail
            suf_ctx.update(
                {
                    "sufficient": sufficiency.sufficient,
                    "status": sufficiency.status,
                    "reasons": sufficiency.reasons,
                }
            )

        pipeline_log(
            logger,
            "retrieve.complete",
            "Evidence package ready",
            event="complete",
            mode=package.mode,
            jurisdiction=package.jurisdiction,
            evidence_sufficiency=package.evidence_sufficiency,
            lane_counts={lane: len(items) for lane, items in lane_items.items()},
            total_chunks=len(all_items),
            conflicts=len(conflicts),
            warnings=len(warnings),
            citation_ids=[item.citation_id for item in all_items],
            latency_ms=(time.perf_counter() - retrieve_start) * 1000,
        )
        return package
