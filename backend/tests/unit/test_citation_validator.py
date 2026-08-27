"""Unit tests for synthesis citation validation."""

from __future__ import annotations

from app.core.authority import SOURCE_GUIDELINES_AU
from app.schemas.evidence import EvidenceItem, EvidencePackage
from app.schemas.query import Citation, SynthesisResult
from app.safety.citation_validator import validate_synthesis


def _evidence_item(citation_id: str = "S1") -> EvidenceItem:
    return EvidenceItem(
        citation_id=citation_id,
        document_id="guidelines_au:hypertension-2026",
        chunk_id="guidelines_au:hypertension-2026:overview:0000",
        source_id=SOURCE_GUIDELINES_AU,
        source_name="Australian Clinical Guidelines",
        title="Hypertension guideline",
        passage="First-line therapy includes ACE inhibitors.",
        source_tier=1,
        document_type="clinical_guideline",
        evidence_type="clinical_guideline",
        source_url="https://example.org/guideline",
        lane="australian_guidelines",
    )


def _package() -> EvidencePackage:
    return EvidencePackage(
        query="Hypertension treatment",
        mode="treatment",
        jurisdiction="AU",
        lanes={"australian_guidelines": [_evidence_item()]},
    )


def test_invented_citation_is_stripped_not_hard_fail() -> None:
    synthesis = SynthesisResult(
        summary="ACE inhibitors are recommended [S99].",
        evidence_based_explanation="See [S99] for details.",
        citations=[
            Citation(
                citation_id="S99",
                document_id="guidelines_au:hypertension-2026",
                chunk_id="guidelines_au:hypertension-2026:overview:0000",
                title="Hypertension guideline",
            )
        ],
    )
    result = validate_synthesis(synthesis, _package())
    assert result.valid is True
    assert result.sanitized is not None
    assert "[S99]" not in result.sanitized.summary
    assert any("unknown citation" in w.lower() for w in result.warnings)


def test_valid_citation_passes_validation() -> None:
    synthesis = SynthesisResult(
        summary="ACE inhibitors are recommended [S1].",
        evidence_based_explanation="Australian guidance supports ACE inhibitors [S1].",
        citations=[
            Citation(
                citation_id="S1",
                document_id="guidelines_au:hypertension-2026",
                chunk_id="guidelines_au:hypertension-2026:overview:0000",
                title="Hypertension guideline",
            )
        ],
    )
    result = validate_synthesis(synthesis, _package())
    assert result.valid is True
    assert result.errors == []
    assert result.sanitized is not None
    assert result.sanitized.citations[0].source_url == "https://example.org/guideline"


def test_mismatched_mapping_is_repaired() -> None:
    synthesis = SynthesisResult(
        summary="ACE inhibitors are recommended [S1].",
        evidence_based_explanation="See guideline [S1].",
        citations=[
            Citation(
                citation_id="S1",
                document_id="wrong-doc",
                chunk_id="wrong-chunk",
                title="Wrong",
            )
        ],
    )
    result = validate_synthesis(synthesis, _package())
    assert result.valid is True
    assert result.sanitized is not None
    cite = result.sanitized.citations[0]
    assert cite.document_id == "guidelines_au:hypertension-2026"
    assert cite.chunk_id == "guidelines_au:hypertension-2026:overview:0000"
    assert any("Repaired" in w for w in result.warnings)
