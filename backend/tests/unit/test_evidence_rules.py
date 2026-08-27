"""Unit tests for evidence sufficiency rules."""

from __future__ import annotations

from app.core.authority import SOURCE_GUIDELINES_AU, SOURCE_WIKIMED
from app.schemas.evidence import EvidenceItem, EvidencePackage
from app.safety.evidence_rules import assess_evidence_sufficiency


def _item(
    *,
    citation_id: str,
    source_id: str,
    document_type: str = "clinical_guideline",
    source_tier: int = 1,
    evidence_type: str = "clinical_guideline",
) -> EvidenceItem:
    return EvidenceItem(
        citation_id=citation_id,
        document_id=f"{source_id}:doc-1",
        chunk_id=f"{source_id}:doc-1:section:0000",
        source_id=source_id,
        source_name=source_id,
        title="Sample document",
        passage="Sample passage text.",
        source_tier=source_tier,
        document_type=document_type,
        evidence_type=evidence_type,
        lane="test_lane",
    )


def _package(mode: str, items: list[EvidenceItem]) -> EvidencePackage:
    return EvidencePackage(
        query="test query",
        mode=mode,
        jurisdiction="AU",
        lanes={"test_lane": items},
    )


def test_treatment_with_only_wikimed_is_insufficient() -> None:
    package = _package(
        "treatment",
        [_item(citation_id="S1", source_id=SOURCE_WIKIMED, document_type="encyclopedia", source_tier=5)],
    )
    result = assess_evidence_sufficiency(package)
    assert result.sufficient is False
    assert result.status == "insufficient"
    assert "background_only" in result.reasons


def test_dosing_without_official_medicine_is_insufficient() -> None:
    package = _package(
        "dosing",
        [
            _item(
                citation_id="S1",
                source_id=SOURCE_WIKIMED,
                document_type="encyclopedia",
                source_tier=5,
                evidence_type="background_reference",
            )
        ],
    )
    result = assess_evidence_sufficiency(package)
    assert result.sufficient is False
    assert "missing_official_medicine_or_guideline" in result.reasons


def test_treatment_with_guideline_is_sufficient() -> None:
    package = _package(
        "treatment",
        [_item(citation_id="S1", source_id=SOURCE_GUIDELINES_AU, document_type="clinical_guideline")],
    )
    result = assess_evidence_sufficiency(package)
    assert result.sufficient is True
    assert result.status == "sufficient"
