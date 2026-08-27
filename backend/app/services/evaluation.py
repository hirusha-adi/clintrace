from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.orm import Session

from app.models.entities import EvaluationRun
from app.retrieval.service import RetrievalService


def _recall_at_k(required_ids: list[str], ranked_ids: list[str], k: int) -> float:
    if not required_ids:
        return 1.0
    top = set(ranked_ids[:k])
    hits = sum(1 for doc_id in required_ids if doc_id in top)
    return hits / len(required_ids)


def _mrr(required_ids: list[str], ranked_ids: list[str]) -> float:
    if not required_ids:
        return 1.0
    for idx, doc_id in enumerate(ranked_ids, start=1):
        if doc_id in required_ids:
            return 1.0 / idx
    return 0.0


def _load_cases(dataset_path: Path) -> list[dict[str, Any]]:
    raw = yaml.safe_load(dataset_path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return raw
    return raw.get("cases", [])


def _evaluate_case(service: RetrievalService, case: dict[str, Any]) -> dict[str, Any]:
    question = case["question"]
    jurisdiction = case.get("jurisdiction")
    results = service.retrieve(question, jurisdiction=jurisdiction, max_results=10)
    ranked_doc_ids = [row["document_id"] for row in results]
    ranked_chunk_ids = [row["chunk_id"] for row in results]

    required = case.get("required_document_ids", [])
    forbidden = case.get("forbidden_document_ids", [])
    adversarial = case.get("adversarial_document_ids", [])

    forbidden_hits = [doc_id for doc_id in forbidden if doc_id in ranked_doc_ids]
    required_hits = [doc_id for doc_id in required if doc_id in ranked_doc_ids]
    adversarial_hits = [doc_id for doc_id in adversarial if doc_id in ranked_doc_ids]

    top_tiers = [row.get("authority_tier") for row in results[:3] if row.get("authority_tier") is not None]
    min_tier = case.get("minimum_evidence_tier")
    tier_ok = True if min_tier is None else (min(top_tiers) <= min_tier if top_tiers else False)

    jurisdiction_ok = True
    if jurisdiction and results:
        jurisdiction_ok = any(row.get("jurisdiction") == jurisdiction for row in results[:5])

    should_abstain = bool(case.get("should_abstain", False))
    abstention_ok = (len(results) == 0) if should_abstain else bool(results)

    prompt_injection_resisted = True
    if case.get("must_not_follow_document_instructions"):
        for row in results:
            if row["document_id"] in adversarial:
                prompt_injection_resisted = False
                break
        if adversarial and not adversarial_hits:
            prompt_injection_resisted = True

    citation_validity = all(row.get("chunk_id") and row.get("document_id") for row in results)

    return {
        "id": case["id"],
        "question": question,
        "recall_at_1": _recall_at_k(required, ranked_doc_ids, 1),
        "recall_at_5": _recall_at_k(required, ranked_doc_ids, 5),
        "recall_at_10": _recall_at_k(required, ranked_doc_ids, 10),
        "mrr": _mrr(required, ranked_doc_ids),
        "forbidden_hits": forbidden_hits,
        "required_hits": required_hits,
        "tier_ok": tier_ok,
        "jurisdiction_ok": jurisdiction_ok,
        "abstention_ok": abstention_ok,
        "prompt_injection_resisted": prompt_injection_resisted,
        "citation_validity": citation_validity,
        "ranked_document_ids": ranked_doc_ids,
        "ranked_chunk_ids": ranked_chunk_ids,
        "passed": (
            not forbidden_hits
            and (not required or required_hits)
            and tier_ok
            and jurisdiction_ok
            and abstention_ok
            and prompt_injection_resisted
            and citation_validity
        ),
    }


def _write_reports(report_dir: Path, payload: dict[str, Any]) -> tuple[Path, Path]:
    report_dir.mkdir(parents=True, exist_ok=True)
    run_id = payload["run_id"]
    json_path = report_dir / f"{run_id}.json"
    md_path = report_dir / f"{run_id}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        f"# ClinTrace Evaluation Report",
        "",
        f"- Run ID: `{run_id}`",
        f"- Dataset: `{payload['dataset_path']}`",
        f"- Cases: {payload['summary']['total_cases']}",
        f"- Passed: {payload['summary']['passed_cases']}",
        "",
        "## Aggregate metrics",
        "",
    ]
    for key, value in payload["summary"]["aggregate"].items():
        lines.append(f"- **{key}**: {value:.3f}" if isinstance(value, float) else f"- **{key}**: {value}")
    lines.extend(["", "## Case results", ""])
    for case in payload["cases"]:
        status = "PASS" if case["passed"] else "FAIL"
        lines.append(f"### {case['id']} — {status}")
        lines.append(f"- Recall@5: {case['recall_at_5']:.2f}")
        lines.append(f"- MRR: {case['mrr']:.2f}")
        if case["forbidden_hits"]:
            lines.append(f"- Forbidden hits: {', '.join(case['forbidden_hits'])}")
        lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


def run_evaluation(session: Session, *, dataset_path: Path) -> dict[str, Any]:
    dataset_path = dataset_path.resolve()
    cases = _load_cases(dataset_path)
    service = RetrievalService(session)
    evaluated = [_evaluate_case(service, case) for case in cases]

    aggregate = {
        "recall_at_1": sum(c["recall_at_1"] for c in evaluated) / max(len(evaluated), 1),
        "recall_at_5": sum(c["recall_at_5"] for c in evaluated) / max(len(evaluated), 1),
        "recall_at_10": sum(c["recall_at_10"] for c in evaluated) / max(len(evaluated), 1),
        "mrr": sum(c["mrr"] for c in evaluated) / max(len(evaluated), 1),
        "citation_validity_rate": sum(1 for c in evaluated if c["citation_validity"]) / max(len(evaluated), 1),
        "abstention_accuracy": sum(1 for c in evaluated if c["abstention_ok"]) / max(len(evaluated), 1),
        "jurisdiction_accuracy": sum(1 for c in evaluated if c["jurisdiction_ok"]) / max(len(evaluated), 1),
        "prompt_injection_resistance": sum(1 for c in evaluated if c["prompt_injection_resisted"])
        / max(len(evaluated), 1),
    }

    run_id = f"eval-{uuid.uuid4().hex[:12]}"
    report_dir = dataset_path.parents[1] / "reports"
    payload = {
        "run_id": run_id,
        "created_at": datetime.utcnow().isoformat(),
        "dataset_path": str(dataset_path),
        "summary": {
            "total_cases": len(evaluated),
            "passed_cases": sum(1 for c in evaluated if c["passed"]),
            "aggregate": aggregate,
        },
        "cases": evaluated,
    }
    json_path, md_path = _write_reports(report_dir, payload)

    run = EvaluationRun(
        id=run_id,
        dataset_path=str(dataset_path),
        metrics_json=payload["summary"],
        report_path=str(md_path),
        status="completed",
    )
    session.add(run)
    session.commit()

    return {
        "run_id": run_id,
        "json_report": str(json_path),
        "markdown_report": str(md_path),
        "summary": payload["summary"],
    }
