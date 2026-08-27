"""Unit tests for stable identifier helpers."""

from __future__ import annotations

from app.ingestion.ids import (
    sha256_text,
    slugify_section,
    stable_chunk_id,
    stable_document_id,
)


def test_stable_document_id_is_deterministic() -> None:
    first = stable_document_id("wikimed", "Hypertension")
    second = stable_document_id("wikimed", "Hypertension")
    assert first == second == "wikimed:Hypertension"


def test_stable_chunk_id_is_deterministic() -> None:
    doc_id = "wikimed:hypertension"
    first = stable_chunk_id(doc_id, "overview", 0)
    second = stable_chunk_id(doc_id, "overview", 0)
    assert first == second == "wikimed:hypertension:overview:0000"


def test_slugify_section_normalises_heading() -> None:
    assert slugify_section("First-Line Management") == "first-line-management"


def test_sha256_text_is_deterministic() -> None:
    text = "canonical passage text"
    assert sha256_text(text) == sha256_text(text)
    assert len(sha256_text(text)) == 64
