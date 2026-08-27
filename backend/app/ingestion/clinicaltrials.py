from __future__ import annotations

import json
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.ids import stable_document_id
from app.services.indexing import build_opensearch_client

SOURCE_ID = "clinicaltrials"
API_BASE = "https://clinicaltrials.gov/api/v2/studies"


class ClinicalTrialsClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    def fetch_study(self, nct_id: str) -> dict[str, Any]:
        if not self.settings.clinicaltrials_enabled:
            raise RuntimeError("ClinicalTrials.gov API disabled. Set CLINICALTRIALS_ENABLED=true.")
        url = f"{API_BASE}/{nct_id}"
        with httpx.Client(timeout=30) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.json()


def ingest_clinicaltrials_fixtures(
    fixtures: list[dict[str, Any]],
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "ClinicalTrials.gov",
            "organisation": "NIH",
            "source_type": "trial_registry",
            "jurisdiction": "international",
            "authority_tier": 4,
            "licence": "Public domain",
            "enabled": True,
        },
    )
    report = IngestionReport(source_id=SOURCE_ID, job_type="clinicaltrials")
    client = None if dry_run else build_opensearch_client()

    for fixture in fixtures:
        report.records_scanned += 1
        nct_id = fixture["nct_id"]
        title = fixture.get("title") or nct_id
        doc_id = stable_document_id(SOURCE_ID, nct_id)
        text = json.dumps(fixture, indent=2)
        chunks = [
            {
                "id": f"{doc_id}:registry:0000",
                "chunk_index": 0,
                "heading": "Trial registry record",
                "section_path": [title, "Registry"],
                "text": text,
                "metadata_json": {
                    "nct_id": nct_id,
                    "is_trial_registry": True,
                    "not_proven_evidence": True,
                },
            }
        ]
        if dry_run:
            report.documents_created += 1
            report.chunks_created += 1
            continue
        document_payload = {
            "id": doc_id,
            "external_id": nct_id,
            "title": title,
            "document_type": "trial_registry",
            "jurisdiction": "international",
            "evidence_type": "trial_registry",
            "status": "active",
            "metadata_json": {
                "nct_id": nct_id,
                "is_trial_registry": True,
                "not_proven_evidence": True,
            },
        }
        persist_document_and_chunks(
            session,
            source=source,
            document_payload=document_payload,
            chunk_payloads=chunks,
            opensearch=client,
        )
        report.documents_created += 1
        report.chunks_created += 1
    session.commit()
    report.finish()
    return report
