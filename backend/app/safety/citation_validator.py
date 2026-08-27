from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.schemas.evidence import EvidencePackage
from app.schemas.query import Citation, SynthesisResult


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sanitized: SynthesisResult | None = None

    @property
    def ok(self) -> bool:
        return self.valid


_CITATION_RE = re.compile(r"\[(S\d+)\]")


def _strip_unknown_citations(text: str, allowed: set[str]) -> tuple[str, list[str]]:
    removed: list[str] = []

    def repl(match: re.Match[str]) -> str:
        cite = match.group(1)
        if cite in allowed:
            return match.group(0)
        removed.append(cite)
        return ""

    cleaned = _CITATION_RE.sub(repl, text or "")
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r" +\n", "\n", cleaned).strip()
    return cleaned, removed


def validate_synthesis(
    synthesis: SynthesisResult,
    package: EvidencePackage,
) -> ValidationResult:
    """Validate and auto-repair citation mappings against the evidence package.

    Models often invent wrong document_id/chunk_id for a valid [S#]. Those are
    repaired from the package instead of rejecting the whole answer.
    """
    allowed: dict[str, tuple[str, str, str | None, str, str | None, bool, bool]] = {}
    for lane_items in package.lanes.values():
        for item in lane_items:
            allowed[item.citation_id] = (
                item.document_id,
                item.chunk_id,
                item.source_url,
                item.title,
                item.source_name,
                item.retracted,
                item.superseded,
            )

    allowed_ids = set(allowed.keys())
    errors: list[str] = []
    warnings: list[str] = []

    summary, removed = _strip_unknown_citations(synthesis.summary, allowed_ids)
    explanation, removed2 = _strip_unknown_citations(
        synthesis.evidence_based_explanation, allowed_ids
    )
    key_points: list[str] = []
    for point in synthesis.key_points:
        cleaned, rem = _strip_unknown_citations(point, allowed_ids)
        if cleaned:
            key_points.append(cleaned)
        removed.extend(rem)
    removed.extend(removed2)
    if removed:
        warnings.append(
            "Removed unknown citation id(s): " + ", ".join(sorted(set(removed)))
        )

    texts = [summary, explanation, *key_points]
    used: set[str] = set()
    for text in texts:
        used.update(_CITATION_RE.findall(text or ""))

    clean_citations: list[Citation] = []
    seen: set[str] = set()

    # Prefer model-submitted cite list order, then any used-in-text ids.
    ordered_ids: list[str] = []
    for cite in synthesis.citations:
        if cite.citation_id not in ordered_ids:
            ordered_ids.append(cite.citation_id)
    for cite_id in sorted(used, key=lambda c: int(c[1:]) if c[1:].isdigit() else 0):
        if cite_id not in ordered_ids:
            ordered_ids.append(cite_id)

    submitted = {c.citation_id: c for c in synthesis.citations}
    for cite_id in ordered_ids:
        meta = allowed.get(cite_id)
        if meta is None:
            warnings.append(f"Dropped citation not in evidence package: {cite_id}")
            continue
        doc_id, chunk_id, url, title, source_name, retracted, superseded = meta
        if retracted:
            errors.append(f"Citation {cite_id} references a retracted source")
            summary, _ = _strip_unknown_citations(summary, allowed_ids - {cite_id})
            explanation, _ = _strip_unknown_citations(explanation, allowed_ids - {cite_id})
            key_points = [
                _strip_unknown_citations(p, allowed_ids - {cite_id})[0] for p in key_points
            ]
            key_points = [p for p in key_points if p]
            continue
        if superseded:
            warnings.append(f"Citation {cite_id} references a superseded source")
        submitted_cite = submitted.get(cite_id)
        if submitted_cite and (
            submitted_cite.document_id != doc_id or submitted_cite.chunk_id != chunk_id
        ):
            warnings.append(f"Repaired citation mapping for {cite_id}")
        if cite_id in seen:
            continue
        seen.add(cite_id)
        clean_citations.append(
            Citation(
                citation_id=cite_id,
                document_id=doc_id,
                chunk_id=chunk_id,
                title=title,
                source_url=url,
                source_name=source_name,
            )
        )

    # Re-collect used after possible retracted strips
    used_final: set[str] = set()
    for text in [summary, explanation, *key_points]:
        used_final.update(_CITATION_RE.findall(text or ""))
    clean_citations = [c for c in clean_citations if c.citation_id in used_final] or clean_citations

    sanitized = synthesis.model_copy(
        update={
            "summary": summary,
            "evidence_based_explanation": explanation,
            "key_points": key_points,
            "citations": clean_citations,
            "validation_errors": [*errors, *warnings],
        }
    )
    # Hard-fail only on retracted citations still present (already stripped above).
    valid = not errors
    return ValidationResult(
        valid=valid,
        errors=errors,
        warnings=warnings,
        sanitized=sanitized if valid else None,
    )
