from __future__ import annotations

from pathlib import Path

import defusedxml.ElementTree as ET
from sqlalchemy.orm import Session

from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.ids import stable_document_id
from app.services.indexing import build_opensearch_client

SOURCE_ID = "mesh"


def parse_mesh_xml(path: Path) -> list[dict]:
    root = ET.parse(str(path)).getroot()
    records = []
    for descriptor in root.findall(".//DescriptorRecord"):
        ui = descriptor.findtext("DescriptorUI")
        name = descriptor.findtext("DescriptorName/String")
        synonyms = [
            node.text
            for node in descriptor.findall(".//Concept/TermList/Term/String")
            if node.text
        ]
        if ui and name:
            records.append({"mesh_id": ui, "name": name, "synonyms": synonyms})
    if records:
        return records
    # fixture-friendly simplified XML
    for term in root.findall(".//Term"):
        mesh_id = term.findtext("id") or term.get("id")
        name = term.findtext("name") or term.findtext("descriptor")
        synonyms = [node.text for node in term.findall("synonym") if node.text]
        if mesh_id and name:
            records.append({"mesh_id": mesh_id, "name": name, "synonyms": synonyms})
    return records


def ingest_mesh(
    directory: str | Path,
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "MeSH",
            "organisation": "NLM",
            "source_type": "terminology",
            "jurisdiction": "international",
            "authority_tier": 5,
            "licence": "Public domain",
            "enabled": True,
        },
    )
    report = IngestionReport(source_id=SOURCE_ID, job_type="mesh")
    client = None if dry_run else build_opensearch_client()
    root = Path(directory)

    for path in sorted(root.rglob("*.xml")):
        report.records_scanned += 1
        for record in parse_mesh_xml(path):
            mesh_id = record["mesh_id"]
            name = record["name"]
            synonyms = record.get("synonyms", [])
            doc_id = stable_document_id(SOURCE_ID, mesh_id)
            text = f"{name}\nSynonyms: {', '.join(synonyms)}" if synonyms else name
            chunks = [
                {
                    "id": f"{doc_id}:descriptor:0000",
                    "chunk_index": 0,
                    "heading": name,
                    "section_path": ["MeSH", name],
                    "text": text,
                    "metadata_json": {"mesh_id": mesh_id, "synonyms": synonyms},
                }
            ]
            if dry_run:
                report.documents_created += 1
                report.chunks_created += 1
                continue
            document_payload = {
                "id": doc_id,
                "external_id": mesh_id,
                "title": name,
                "document_type": "terminology",
                "jurisdiction": "international",
                "evidence_type": "terminology",
                "status": "active",
                "metadata_json": {"mesh_id": mesh_id, "synonyms": synonyms},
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
