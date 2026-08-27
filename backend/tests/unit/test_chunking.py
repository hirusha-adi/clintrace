"""Unit tests for document chunking."""

from __future__ import annotations

from app.ingestion.chunking import chunk_wikimed_by_headings


def test_heading_chunking_basic() -> None:
    sections = [
        {
            "heading": "Overview",
            "section_path": ["Hypertension", "Overview"],
            "text": "Hypertension is elevated blood pressure requiring clinical assessment.",
        },
        {
            "heading": "Management",
            "section_path": ["Hypertension", "Management"],
            "text": "Lifestyle modification and pharmacotherapy are common approaches.",
        },
    ]
    doc_id = "wikimed:hypertension"
    chunks = chunk_wikimed_by_headings("Hypertension", sections, doc_id=doc_id)

    assert len(chunks) == 2
    assert chunks[0]["heading"] == "Overview"
    assert chunks[1]["heading"] == "Management"
    assert chunks[0]["id"].startswith(doc_id)
    assert chunks[0]["chunk_index"] == 0
    assert chunks[1]["chunk_index"] == 1
    assert chunks[0]["token_count"] >= 1
