"""Unit tests for reciprocal rank fusion."""

from __future__ import annotations

from app.retrieval.rrf import fuse_rankings, rrf_score


def test_rrf_score_first_rank_default_k() -> None:
    assert rrf_score(1) == 1.0 / 61


def test_rrf_score_custom_k() -> None:
    assert rrf_score(2, k=10) == 1.0 / 12


def test_rrf_score_zero_based_rank_normalised() -> None:
    assert rrf_score(0) == rrf_score(1)


def test_fuse_rankings_combines_overlapping_lists() -> None:
    list_a = ["doc-a", "doc-b", "doc-c"]
    list_b = ["doc-b", "doc-d", "doc-a"]
    fused = fuse_rankings([list_a, list_b], k=60)

    scores = dict(fused)
    assert scores["doc-b"] > scores["doc-d"]
    assert scores["doc-a"] > scores["doc-c"]
    assert fused[0][0] in {"doc-b", "doc-a"}


def test_fuse_rankings_single_list_preserves_order() -> None:
    ranking = ["alpha", "beta", "gamma"]
    fused = fuse_rankings([ranking])
    assert [doc_id for doc_id, _ in fused] == ranking
