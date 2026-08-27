from __future__ import annotations

import hashlib

import numpy as np

from app.core.config import Settings, get_settings


def hash_embed(text: str, dim: int) -> list[float]:
    """Deterministic pseudo-embedding for tests / offline mode."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    seed = int.from_bytes(digest[:8], "big")
    rng = np.random.default_rng(seed)
    vec = rng.standard_normal(dim).astype(np.float32)
    norm = float(np.linalg.norm(vec)) or 1.0
    return (vec / norm).tolist()


class EmbeddingService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._model = None
        self._failed = False

    @property
    def dimension(self) -> int:
        return self.settings.vector_dimension

    def _resolve_device(self) -> str:
        if self.settings.embedding_device != "auto":
            return self.settings.embedding_device
        try:
            import torch

            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def _load(self) -> None:
        if self._model is not None or self._failed:
            return
        if self.settings.use_hash_embeddings or self.settings.skip_embeddings:
            self._failed = True
            return
        try:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(
                self.settings.embedding_model,
                device=self._resolve_device(),
            )
        except Exception:
            self._failed = True
            self._model = None

    def available(self) -> bool:
        if self.settings.use_hash_embeddings or self.settings.skip_embeddings:
            return False
        self._load()
        return self._model is not None

    def health(self) -> dict:
        using_hash = self.settings.use_hash_embeddings or self.settings.skip_embeddings
        available = self.available() or using_hash
        return {
            "available": available,
            "model": self.settings.embedding_model,
            "device": self._resolve_device(),
            "hash_fallback": using_hash or self._failed or self._model is None,
            "dimension": self.dimension,
        }

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self.settings.use_hash_embeddings or self.settings.skip_embeddings:
            return [hash_embed(t, self.dimension) for t in texts]
        self._load()
        if self._model is None:
            return [hash_embed(t, self.dimension) for t in texts]
        vectors = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [v.tolist() for v in vectors]


class RerankerService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._model = None

    @property
    def enabled(self) -> bool:
        return bool(self.settings.reranker_enabled)

    def available(self) -> bool:
        return self.enabled

    def rerank(self, query: str, passages: list[str], top_k: int) -> list[tuple[int, float]]:
        if not self.available() or not passages:
            return [(i, 0.0) for i in range(min(top_k, len(passages)))]
        try:
            from sentence_transformers import CrossEncoder

            if self._model is None:
                self._model = CrossEncoder(self.settings.reranker_model)
            pairs = [(query, p) for p in passages]
            scores = self._model.predict(pairs)
            ranked = sorted(enumerate(scores), key=lambda x: float(x[1]), reverse=True)
            return [(i, float(s)) for i, s in ranked[:top_k]]
        except Exception:
            return [(i, 0.0) for i in range(min(top_k, len(passages)))]
