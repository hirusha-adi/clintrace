from __future__ import annotations

from dataclasses import dataclass, field

from app.core.authority import (
    is_background_only_source,
    is_guideline_source,
    is_official_medicine_source,
)
from app.schemas.evidence import EvidenceItem, EvidencePackage

OFFICIAL_MEDICINE_TYPES = {"medicine_label", "product_information", "cmi"}
GUIDELINE_TYPES = {"clinical_guideline", "guideline"}
HIGH_QUALITY_EVIDENCE = {"systematic_review", "meta_analysis", "evidence_synthesis"}


@dataclass
class EvidenceSufficiencyResult:
    sufficient: bool
    status: str
    detail: str | None = None
    reasons: list[str] = field(default_factory=list)
    blocking: bool = False


def _flat_items(package: EvidencePackage) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    for lane_items in package.lanes.values():
        items.extend(lane_items)
    return items


def _active_items(items: list[EvidenceItem]) -> list[EvidenceItem]:
    return [i for i in items if not i.retracted and not i.superseded]


def _has_official_medicine(items: list[EvidenceItem]) -> bool:
    return any(
        is_official_medicine_source(i.source_id) or i.document_type in OFFICIAL_MEDICINE_TYPES
        for i in items
    )


def _has_guideline(items: list[EvidenceItem]) -> bool:
    return any(
        is_guideline_source(i.source_id) or i.document_type in GUIDELINE_TYPES for i in items
    )


def _has_high_quality_evidence(items: list[EvidenceItem]) -> bool:
    return any(
        i.source_tier <= 3
        or i.document_type in HIGH_QUALITY_EVIDENCE
        or i.evidence_type in HIGH_QUALITY_EVIDENCE
        for i in items
        if not is_background_only_source(i.source_id)
    )


def _only_background(items: list[EvidenceItem]) -> bool:
    active = _active_items(items)
    if not active:
        return False
    return all(
        is_background_only_source(i.source_id)
        or i.document_type in {"encyclopedia", "background"}
        or i.source_tier >= 5
        for i in active
    )


def assess_evidence_sufficiency(package: EvidencePackage) -> EvidenceSufficiencyResult:
    mode = package.mode
    items = _active_items(_flat_items(package))

    if package.clarification_required:
        detail = "; ".join(package.clarification_questions) or "Clarification required before answering."
        return EvidenceSufficiencyResult(
            sufficient=False,
            status="clarification_needed",
            detail=detail,
            reasons=package.clarification_questions,
            blocking=True,
        )

    if not items:
        return EvidenceSufficiencyResult(
            sufficient=False,
            status="insufficient",
            detail="No eligible evidence chunks were retrieved.",
            reasons=["no_evidence"],
            blocking=True,
        )

    if mode == "dosing":
        if _has_official_medicine(items) or _has_guideline(items):
            return EvidenceSufficiencyResult(sufficient=True, status="sufficient")
        return EvidenceSufficiencyResult(
            sufficient=False,
            status="insufficient",
            detail="Dosing requires an official medicine source or applicable current guideline.",
            reasons=["missing_official_medicine_or_guideline"],
            blocking=True,
        )

    if mode == "contraindication":
        if _has_official_medicine(items):
            return EvidenceSufficiencyResult(sufficient=True, status="sufficient")
        return EvidenceSufficiencyResult(
            sufficient=False,
            status="insufficient",
            detail="Contraindications require official medicine information.",
            reasons=["missing_official_medicine"],
            blocking=True,
        )

    if _only_background(items):
        return EvidenceSufficiencyResult(
            sufficient=False,
            status="insufficient",
            detail="Only general background reference material (e.g. MDWiki) was found.",
            reasons=["background_only"],
            blocking=True,
        )

    if mode == "treatment":
        if all(i.evidence_type == "trial_registry" for i in items):
            return EvidenceSufficiencyResult(
                sufficient=False,
                status="insufficient",
                detail="Clinical trial registrations alone are insufficient for treatment recommendations.",
                reasons=["trial_registration_only"],
                blocking=True,
            )
        if _has_guideline(items) or _has_high_quality_evidence(items):
            return EvidenceSufficiencyResult(sufficient=True, status="sufficient")
        return EvidenceSufficiencyResult(
            sufficient=False,
            status="insufficient",
            detail="Treatment requires an active guideline or high-quality evidence (tier ≤ 3).",
            reasons=["missing_guideline_or_high_quality_evidence"],
            blocking=True,
        )

    if mode in {"diagnostic", "diagnosis"}:
        if _has_guideline(items):
            return EvidenceSufficiencyResult(sufficient=True, status="sufficient")
        return EvidenceSufficiencyResult(
            sufficient=False,
            status="insufficient",
            detail="Diagnostic guidance requires at least one active clinical guideline.",
            reasons=["missing_guideline"],
            blocking=True,
        )

    return EvidenceSufficiencyResult(sufficient=True, status="sufficient")


def check_evidence_sufficiency(package: EvidencePackage) -> EvidenceSufficiencyResult:
    return assess_evidence_sufficiency(package)
