from __future__ import annotations


def rrf_score(rank: int, k: int = 60) -> float:
    """Reciprocal rank fusion score (1-based rank)."""
    r = rank if rank >= 1 else rank + 1
    return 1.0 / (k + r)


def fuse_rankings(
    ranked_id_lists: list[list[str]],
    k: int = 60,
) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranking in ranked_id_lists:
        for i, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + rrf_score(i, k=k)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)
