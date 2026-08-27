from __future__ import annotations

import hashlib
import logging
import time
import uuid

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import (
    clear_pipeline_listener,
    clear_query_id,
    pipeline_log,
    pipeline_stage,
    set_pipeline_listener,
    set_query_id,
)
from app.llm.synthesis import SynthesisService
from app.models.entities import QueryRecord
from app.retrieval.service import RetrievalService, RetrievalUnavailableError
from app.schemas.evidence import EvidencePackage
from app.schemas.query import QueryRequest, QueryResponse, RetrieveRequest, SynthesisResult

logger = logging.getLogger(__name__)


class QueryService:
    def __init__(
        self,
        settings: Settings | None = None,
        retrieval_service: RetrievalService | None = None,
        synthesis_service: SynthesisService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.retrieval_service = retrieval_service or RetrievalService(self.settings)
        self.synthesis_service = synthesis_service or SynthesisService(self.settings)

    def _hash_query(self, query: str, mode: str, jurisdiction: str) -> str:
        payload = f"{query}|{mode}|{jurisdiction}".encode()
        return hashlib.sha256(payload).hexdigest()

    def _preview(self, text: str, limit: int = 120) -> str:
        compact = " ".join((text or "").split())
        if len(compact) <= limit:
            return compact
        return compact[: limit - 1] + "…"

    def _lane_summary(self, package: EvidencePackage) -> dict[str, int]:
        return {lane: len(items) for lane, items in package.lanes.items()}

    def _maybe_log_query(
        self,
        db: Session | None,
        package: EvidencePackage,
        query_id: str,
        latency_ms: float,
        answer_generated: bool,
    ) -> None:
        if not self.settings.query_logging_enabled or db is None:
            return
        chunk_ids: list[str] = []
        for items in package.lanes.values():
            chunk_ids.extend(item.chunk_id for item in items)
        record = QueryRecord(
            id=query_id,
            query_hash=self._hash_query(package.query, package.mode, package.jurisdiction),
            redacted_query=package.query,
            query_mode=package.mode,
            jurisdiction=package.jurisdiction,
            retrieval_configuration={"lanes": list(package.lanes.keys())},
            retrieved_chunk_ids=chunk_ids,
            answer_generated=answer_generated,
            latency_ms=latency_ms,
        )
        db.add(record)
        db.commit()

    def retrieve(self, request: RetrieveRequest, db: Session | None = None) -> QueryResponse:
        start = time.perf_counter()
        query_id = str(uuid.uuid4())
        set_query_id(query_id)
        try:
            pipeline_log(
                logger,
                "query.receive",
                "Received retrieve request",
                event="start",
                operation="retrieve",
                mode=request.mode,
                jurisdiction=request.jurisdiction or self.settings.default_jurisdiction,
                query_hash=self._hash_query(
                    request.query,
                    request.mode,
                    request.jurisdiction or self.settings.default_jurisdiction,
                ),
                query_preview=self._preview(request.query),
                max_results=request.max_results,
                include_background=request.include_background,
            )
            with pipeline_stage(logger, "query.retrieve", "Retrieval pipeline"):
                evidence = self.retrieval_service.retrieve(
                    query=request.query,
                    jurisdiction=request.jurisdiction,
                    mode=request.mode,
                    include_background=request.include_background,
                    max_results=request.max_results,
                )
            latency_ms = (time.perf_counter() - start) * 1000
            self._maybe_log_query(db, evidence, query_id, latency_ms, answer_generated=False)
            pipeline_log(
                logger,
                "query.complete",
                "Retrieve request completed",
                event="complete",
                operation="retrieve",
                latency_ms=latency_ms,
                mode=evidence.mode,
                jurisdiction=evidence.jurisdiction,
                evidence_sufficiency=evidence.evidence_sufficiency,
                lane_counts=self._lane_summary(evidence),
                warnings=len(evidence.retrieval_warnings),
                synthesize=False,
            )
            return QueryResponse(
                query_id=query_id,
                evidence=evidence,
                synthesis=None,
                latency_ms=latency_ms,
            )
        except RetrievalUnavailableError:
            pipeline_log(
                logger,
                "query.failed",
                "Retrieve failed: OpenSearch unavailable",
                level=logging.ERROR,
                event="failed",
                operation="retrieve",
                latency_ms=(time.perf_counter() - start) * 1000,
            )
            raise
        finally:
            clear_query_id()

    def query(self, request: QueryRequest, db: Session | None = None) -> QueryResponse:
        start = time.perf_counter()
        query_id = str(uuid.uuid4())
        set_query_id(query_id)
        synthesize = request.effective_synthesize()
        try:
            pipeline_log(
                logger,
                "query.receive",
                "Received query request",
                event="start",
                operation="query",
                mode=request.mode,
                jurisdiction=request.jurisdiction or self.settings.default_jurisdiction,
                query_hash=self._hash_query(
                    request.query,
                    request.mode,
                    request.jurisdiction or self.settings.default_jurisdiction,
                ),
                query_preview=self._preview(request.query),
                synthesize=synthesize,
                retrieval_only=bool(request.retrieval_only),
                max_results=request.max_results,
            )

            with pipeline_stage(logger, "query.retrieve", "Retrieval pipeline") as retrieve_ctx:
                evidence = self.retrieval_service.retrieve(
                    query=request.query,
                    jurisdiction=request.jurisdiction,
                    mode=request.mode,
                    include_background=request.include_background,
                    max_results=request.max_results,
                )
                retrieve_ctx.update(
                    {
                        "mode": evidence.mode,
                        "jurisdiction": evidence.jurisdiction,
                        "evidence_sufficiency": evidence.evidence_sufficiency,
                        "lane_counts": self._lane_summary(evidence),
                        "evidence_chunks": sum(len(v) for v in evidence.lanes.values()),
                    }
                )

            synthesis: SynthesisResult | None = None
            if synthesize:
                with pipeline_stage(logger, "query.synthesize", "Answer synthesis") as synth_ctx:
                    synthesis = self.synthesis_service.synthesize(evidence)
                    synth_ctx.update(
                        {
                            "abstained": synthesis.abstained,
                            "abstention_reason": synthesis.abstention_reason,
                            "citation_count": len(synthesis.citations),
                            "emergency_escalation": synthesis.emergency_escalation,
                            "summary_preview": self._preview(synthesis.summary),
                        }
                    )
            else:
                pipeline_log(
                    logger,
                    "query.synthesize",
                    "Synthesis skipped (retrieval-only)",
                    event="skipped",
                    reason="retrieval_only_or_disabled",
                )

            latency_ms = (time.perf_counter() - start) * 1000
            self._maybe_log_query(
                db,
                evidence,
                query_id,
                latency_ms,
                answer_generated=synthesis is not None and not synthesis.abstained,
            )
            pipeline_log(
                logger,
                "query.complete",
                "Query request completed",
                event="complete",
                operation="query",
                latency_ms=latency_ms,
                mode=evidence.mode,
                jurisdiction=evidence.jurisdiction,
                evidence_sufficiency=evidence.evidence_sufficiency,
                lane_counts=self._lane_summary(evidence),
                synthesize=synthesize,
                answer_generated=bool(synthesis and not synthesis.abstained),
                abstained=bool(synthesis.abstained) if synthesis else None,
                abstention_reason=synthesis.abstention_reason if synthesis else None,
            )
            return QueryResponse(
                query_id=query_id,
                evidence=evidence,
                synthesis=synthesis,
                latency_ms=latency_ms,
            )
        except RetrievalUnavailableError:
            pipeline_log(
                logger,
                "query.failed",
                "Query failed: OpenSearch unavailable",
                level=logging.ERROR,
                event="failed",
                operation="query",
                latency_ms=(time.perf_counter() - start) * 1000,
            )
            raise
        finally:
            clear_query_id()

    def iter_query(self, request: QueryRequest, db: Session | None = None):
        """Yield SSE-ready event dicts for a streaming query."""
        import json
        from collections.abc import Iterator
        from typing import Any

        start = time.perf_counter()
        query_id = str(uuid.uuid4())
        set_query_id(query_id)
        synthesize = request.effective_synthesize()
        pending_logs: list[dict[str, Any]] = []

        def _listen(payload: dict[str, Any]) -> None:
            pending_logs.append(payload)

        set_pipeline_listener(_listen)

        def _drain_logs() -> Iterator[dict[str, Any]]:
            while pending_logs:
                yield pending_logs.pop(0)

        try:
            yield {"type": "meta", "query_id": query_id}
            yield from _drain_logs()

            pipeline_log(
                logger,
                "query.receive",
                "Received streaming query request",
                event="start",
                operation="query_stream",
                mode=request.mode,
                jurisdiction=request.jurisdiction or self.settings.default_jurisdiction,
                query_preview=self._preview(request.query),
                synthesize=synthesize,
            )
            yield from _drain_logs()

            evidence = self.retrieval_service.retrieve(
                query=request.query,
                jurisdiction=request.jurisdiction,
                mode=request.mode,
                include_background=request.include_background,
                max_results=request.max_results,
            )
            yield from _drain_logs()

            yield {
                "type": "evidence",
                "evidence": json.loads(evidence.model_dump_json()),
            }
            yield from _drain_logs()

            synthesis: SynthesisResult | None = None
            if synthesize:
                for event in self.synthesis_service.synthesize_stream(evidence):
                    yield from _drain_logs()
                    if event.get("type") == "synthesis":
                        synthesis = SynthesisResult.model_validate(event["synthesis"])
                    yield event
                yield from _drain_logs()
            else:
                pipeline_log(
                    logger,
                    "query.synthesize",
                    "Synthesis skipped (retrieval-only)",
                    event="skipped",
                    reason="retrieval_only_or_disabled",
                )
                yield from _drain_logs()

            latency_ms = (time.perf_counter() - start) * 1000
            self._maybe_log_query(
                db,
                evidence,
                query_id,
                latency_ms,
                answer_generated=synthesis is not None and not synthesis.abstained,
            )
            pipeline_log(
                logger,
                "query.complete",
                "Streaming query completed",
                event="complete",
                operation="query_stream",
                latency_ms=latency_ms,
                mode=evidence.mode,
                lane_counts=self._lane_summary(evidence),
                answer_generated=bool(synthesis and not synthesis.abstained),
                abstained=bool(synthesis.abstained) if synthesis else None,
            )
            yield from _drain_logs()

            response = QueryResponse(
                query_id=query_id,
                evidence=evidence,
                synthesis=synthesis,
                latency_ms=latency_ms,
            )
            yield {
                "type": "done",
                "latency_ms": latency_ms,
                "response": json.loads(response.model_dump_json()),
            }
        except RetrievalUnavailableError as exc:
            pipeline_log(
                logger,
                "query.failed",
                "Streaming query failed: OpenSearch unavailable",
                level=logging.ERROR,
                event="failed",
                operation="query_stream",
            )
            yield from _drain_logs()
            yield {"type": "error", "detail": str(exc)}
        except Exception as exc:
            logger.exception("Streaming query failed")
            yield from _drain_logs()
            yield {"type": "error", "detail": str(exc)}
        finally:
            clear_pipeline_listener()
            clear_query_id()

    def store_feedback(
        self,
        db: Session | None,
        query_id: str | None,
        helpful: bool | None,
        comment: str | None,
        issue_type: str | None = None,
    ) -> dict[str, str | bool | None]:
        """Feedback storage stub — persisted logging hook for future analytics tables."""
        pipeline_log(
            logger,
            "feedback.receive",
            "Feedback received",
            query_id_override=query_id,
            helpful=helpful,
            issue_type=issue_type,
            has_comment=bool(comment),
        )
        return {
            "accepted": True,
            "query_id": query_id,
            "stored": False,
            "detail": "Feedback acknowledged; persistent storage not yet implemented.",
        }
