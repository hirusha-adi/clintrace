from __future__ import annotations

import csv
import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.ids import stable_document_id
from app.services.indexing import build_opensearch_client

SOURCE_ID = "rxnorm"


def parse_rxnorm_fixture(path: Path) -> list[dict]:
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload.get("terms", payload if isinstance(payload, list) else [])
    rows = []
    with path.open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t" if path.suffix.lower() == ".tsv" else ",")
        for row in reader:
            rows.append(row)
    return rows


def ingest_rxnorm(
    directory: str | Path,
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "RxNorm",
            "organisation": "NLM",
            "source_type": "terminology",
            "jurisdiction": "US",
            "authority_tier": 5,
            "licence": "UMLS terms",
            "enabled": True,
        },
    )
    report = IngestionReport(source_id=SOURCE_ID, job_type="rxnorm")
    client = None if dry_run else build_opensearch_client()
    root = Path(directory)

    for path in sorted(root.glob("*")):
        if path.suffix.lower() not in {".json", ".tsv", ".csv", ".rrf"}:
            continue
        report.records_scanned += 1
        terms = parse_rxnorm_fixture(path)
        for term in terms:
            rxcui = str(term.get("rxcui") or term.get("RXCUI") or term.get("id"))
            name = term.get("name") or term.get("STR") or term.get("term") or rxcui
            synonyms = term.get("synonyms") or term.get("synonym") or []
            if isinstance(synonyms, str):
                synonyms = [synonyms]
            doc_id = stable_document_id(SOURCE_ID, rxcui)
            text = f"{name}\nSynonyms: {', '.join(synonyms)}" if synonyms else name
            chunks = [
                {
                    "id": f"{doc_id}:term:0000",
                    "chunk_index": 0,
                    "heading": name,
                    "section_path": ["RxNorm", name],
                    "text": text,
                    "metadata_json": {"rxcui": rxcui, "synonyms": synonyms},
                }
            ]
            if dry_run:
                report.documents_created += 1
                report.chunks_created += 1
                continue
            document_payload = {
                "id": doc_id,
                "external_id": rxcui,
                "title": name,
                "document_type": "terminology",
                "jurisdiction": "US",
                "evidence_type": "terminology",
                "status": "active",
                "metadata_json": {"rxcui": rxcui, "synonyms": synonyms},
            }
            persist_document_and_chunks(
                session,
                source=source,
                document_payload=document_payload,
                chunk_payloads=chunks,
                opensearch=client,
                write_normalized=False,
            )
            report.documents_created += 1
            report.chunks_created += 1
    session.commit()
    report.finish()
    return report
