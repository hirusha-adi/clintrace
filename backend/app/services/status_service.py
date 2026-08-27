from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.llm.providers import llm_health
from app.retrieval.embeddings import EmbeddingService
from app.retrieval.opensearch_client import all_aliases, create_client, ping
from app.schemas.common import ComponentStatus, StatusResponse


class StatusService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.embedding_service = EmbeddingService(self.settings)

    def _check_postgres(self, db: Session | None) -> ComponentStatus:
        start = time.perf_counter()
        if db is None:
            return ComponentStatus(name="postgres", status="unknown", detail="No DB session provided")
        try:
            db.execute(text("SELECT 1"))
            latency = (time.perf_counter() - start) * 1000
            return ComponentStatus(name="postgres", status="ok", latency_ms=latency)
        except Exception as exc:
            return ComponentStatus(name="postgres", status="error", detail=str(exc))

    def _check_opensearch(self) -> ComponentStatus:
        start = time.perf_counter()
        try:
            client = create_client(self.settings)
            if not ping(client, self.settings):
                return ComponentStatus(name="opensearch", status="error", detail="Ping failed")
            latency = (time.perf_counter() - start) * 1000
            alias_status: list[str] = []
            for alias in all_aliases():
                exists = client.indices.exists_alias(name=alias)
                alias_status.append(f"{alias}:{'ok' if exists else 'missing'}")
            return ComponentStatus(
                name="opensearch",
                status="ok",
                latency_ms=latency,
                detail="; ".join(alias_status[:8]),
            )
        except Exception as exc:
            return ComponentStatus(name="opensearch", status="error", detail=str(exc))

    def _check_llm(self) -> ComponentStatus:
        health = llm_health(self.settings)
        status = "ok" if health.get("available") else "degraded"
        if self.settings.llm_provider == "disabled" or not self.settings.llm_enabled:
            status = "disabled"
        return ComponentStatus(
            name="llm",
            status=status,
            detail=str(health.get("detail", "")),
        )

    def _check_embeddings(self) -> ComponentStatus:
        health = self.embedding_service.health()
        status = "ok" if health.get("available") else "error"
        if health.get("hash_fallback"):
            status = "degraded"
        return ComponentStatus(
            name="embeddings",
            status=status,
            detail=f"model={health.get('model')} device={health.get('device')} hash_fallback={health.get('hash_fallback')}",
        )

    def _check_data_dirs(self) -> ComponentStatus:
        required = [
            self.settings.data_dir,
            self.settings.raw_dir,
            self.settings.normalized_dir,
            self.settings.cache_dir,
            self.settings.fixtures_dir,
            self.settings.manifests_dir,
        ]
        missing = [str(path) for path in required if not Path(path).exists()]
        if missing:
            return ComponentStatus(
                name="data_dirs",
                status="degraded",
                detail=f"Missing directories: {', '.join(missing)}",
            )
        return ComponentStatus(name="data_dirs", status="ok")

    def health(self) -> dict[str, str]:
        return {
            "status": "ok",
            "version": self.settings.app_version,
            "app_name": self.settings.app_name,
        }

    def status(self, db: Session | None = None) -> StatusResponse:
        components = [
            self._check_postgres(db),
            self._check_opensearch(),
            self._check_llm(),
            self._check_embeddings(),
            self._check_data_dirs(),
        ]
        overall = "ok"
        if any(c.status == "error" for c in components):
            overall = "error"
        elif any(c.status in {"degraded", "unknown"} for c in components):
            overall = "degraded"

        return StatusResponse(
            status=overall,
            components=components,
            details={
                "default_jurisdiction": self.settings.default_jurisdiction,
                "generation_available": self.settings.generation_available,
                "permitted_ingest_dirs": [str(p) for p in self.settings.permitted_ingest_path_list],
            },
        )
