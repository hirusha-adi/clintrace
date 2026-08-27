"""Unit tests for query routing and classification."""

from __future__ import annotations

from app.retrieval.router import (
    MODE_DOSING,
    MODE_MEDICINE,
    MODE_TREATMENT,
    classify_mode,
    classify_query,
    route_query,
)


def test_classify_treatment_query() -> None:
    query = "What is first-line management for hypertension in adults?"
    assert classify_mode(query) == MODE_TREATMENT


def test_classify_dosing_query() -> None:
    query = "What dose of metformin 500 mg tablets should an adult take?"
    assert classify_mode(query) == MODE_DOSING


def test_classify_medicine_query() -> None:
    query = "What are the common side effects of the medicine ibuprofen?"
    assert classify_mode(query) == MODE_MEDICINE


def test_route_query_treatment_includes_guideline_lanes() -> None:
    result = route_query("Guideline recommends therapy for asthma", jurisdiction="AU")
    assert result.mode == MODE_TREATMENT
    assert "australian_guidelines" in result.lanes
    assert result.jurisdiction == "AU"


def test_route_query_dosing_may_require_clarification() -> None:
    result = classify_query("What is the correct dosing regimen?", jurisdiction="AU")
    assert result.mode == MODE_DOSING
    assert result.clarification_required is True
    assert any("medicine" in q.lower() for q in result.clarification_questions)


def test_route_query_extracts_medicine_entities() -> None:
    result = route_query("Can I take paracetamol with warfarin?", jurisdiction="AU")
    assert "paracetamol" in result.entities.medicines
    assert "warfarin" in result.entities.medicines
