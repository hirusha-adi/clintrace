from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ClinTrace"
    app_version: str = "0.1.0"
    bind_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    require_api_key: bool = False
    api_key: str = ""

    database_url: str = (
        "postgresql+psycopg://clintrace:clintrace_dev@127.0.0.1:5432/clintrace"
    )

    opensearch_url: str = "http://127.0.0.1:9200"
    opensearch_user: str = ""
    opensearch_password: str = ""
    opensearch_use_ssl: bool = False
    opensearch_verify_certs: bool = False
    vector_dimension: int = 1024

    embedding_model: str = "BAAI/bge-m3"
    embedding_device: str = "auto"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    reranker_enabled: bool = False
    skip_embeddings: bool = False
    use_hash_embeddings: bool = False

    llm_provider: Literal["ollama", "openai_compatible", "disabled"] = "ollama"
    llm_model: str = "qwen3:8b"
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_timeout_seconds: int = 120
    llm_enabled: bool = True

    default_jurisdiction: str = "AU"
    bm25_top_k: int = 20
    vector_top_k: int = 20
    fusion_top_k: int = 30
    rerank_top_k: int = 20
    final_results_per_lane: int = 5
    max_evidence_chunks: int = 12

    query_logging_enabled: bool = False
    debug_mode: bool = False
    redact_pii: bool = True

    ncbi_api_key: str = ""
    ncbi_email: str = ""
    pubmed_enabled: bool = False
    pmc_enabled: bool = False
    clinicaltrials_enabled: bool = False

    data_dir: Path = REPO_ROOT / "data"
    raw_dir: Path = REPO_ROOT / "data" / "raw"
    normalized_dir: Path = REPO_ROOT / "data" / "normalized"
    cache_dir: Path = REPO_ROOT / "data" / "cache"
    fixtures_dir: Path = REPO_ROOT / "data" / "fixtures"
    manifests_dir: Path = REPO_ROOT / "data" / "manifests"
    permitted_ingest_dirs: str = ""

    emergency_number: str = "000"
    mdwiki_zim_path: Path | None = REPO_ROOT / "mdwiki_en_all_maxi_2025-11.zim"

    @field_validator(
        "data_dir",
        "raw_dir",
        "normalized_dir",
        "cache_dir",
        "fixtures_dir",
        "manifests_dir",
        "mdwiki_zim_path",
        mode="before",
    )
    @classmethod
    def _path(cls, v: str | Path | None) -> Path | None:
        if v is None or v == "":
            return None
        path = Path(v)
        if not path.is_absolute():
            path = (REPO_ROOT / path).resolve()
        return path

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def permitted_ingest_path_list(self) -> list[Path]:
        if self.permitted_ingest_dirs.strip():
            return [Path(p.strip()).resolve() for p in self.permitted_ingest_dirs.split(",") if p.strip()]
        return [self.raw_dir.resolve(), self.fixtures_dir.resolve()]

    @property
    def generation_available(self) -> bool:
        return self.llm_enabled and self.llm_provider != "disabled" and bool(self.llm_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
