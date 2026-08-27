from __future__ import annotations

from pathlib import Path
from typing import Any

import defusedxml.ElementTree as ET
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.chunking import chunk_drug_label_by_sections
from app.ingestion.ids import sha256_file, stable_document_id
from app.services.indexing import build_opensearch_client

SOURCE_ID = "dailymed_us"
NS = {"hl7": "urn:hl7-org:v3"}


def parse_spl_sections(xml_text: str) -> tuple[str, list[dict[str, Any]]]:
    root = ET.fromstring(xml_text)
    title_node = root.find(".//hl7:title", NS) or root.find(".//{*}title")
    title = (title_node.text or "DailyMed Label").strip() if title_node is not None else "DailyMed Label"
    sections: list[dict[str, Any]] = []
    for section in root.findall(".//hl7:section", NS):
        code = section.find("hl7:code", NS)
        display = code.get("displayName") if code is not None else None
        heading_node = section.find("hl7:title", NS)
        heading = (heading_node.text or display or "Section").strip()
        paragraphs = []
        for text_node in section.findall(".//hl7:paragraph", NS):
            if text_node.text:
                paragraphs.append(text_node.text.strip())
        text = "\n\n".join(paragraphs).strip()
        if text:
            sections.append(
                {
                    "heading": heading,
                    "section_path": [title, heading],
                    "text": text,
                    "section_code": code.get("code") if code is not None else None,
                }
            )
    return title, sections


def parse_spl_file(path: Path) -> tuple[str, list[dict[str, Any]]]:
    return parse_spl_sections(path.read_text(encoding="utf-8", errors="ignore"))


def ingest_dailymed(
    directory: str | Path,
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    root = Path(directory).resolve()
    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "DailyMed",
            "organisation": "NLM",
            "source_type": "medicine_label",
            "jurisdiction": "US",
            "authority_tier": 2,
            "base_url": "https://dailymed.nlm.nih.gov",
            "licence": "Public domain / NLM terms",
            "enabled": True,
        },
    )
    report = IngestionReport(source_id=SOURCE_ID, job_type="dailymed")
    client = None if dry_run else build_opensearch_client()

    for path in sorted(root.rglob("*.xml")):
        report.records_scanned += 1
        external_id = path.stem
        doc_id = stable_document_id(SOURCE_ID, external_id)
        try:
            title, sections = parse_spl_file(path)
            chunks = chunk_drug_label_by_sections(sections, doc_id=doc_id, title=title)
            if dry_run:
                report.documents_created += 1
                report.chunks_created += len(chunks)
                continue
            document_payload = {
                "id": doc_id,
                "external_id": external_id,
                "title": title,
                "document_type": "medicine_label",
                "jurisdiction": "US",
                "evidence_type": "medicine_information",
                "checksum": sha256_file(path),
                "raw_path": str(path),
                "status": "active",
                "metadata_json": {"medicine_lane": "US", "format": "spl_xml"},
            }
            _, _, created = persist_document_and_chunks(
                session,
                source=source,
                document_payload=document_payload,
                chunk_payloads=chunks,
                opensearch=client,
            )
            if created:
                report.documents_created += 1
            else:
                report.documents_updated += 1
            report.chunks_created += len(chunks)
        except Exception as exc:
            report.errors_count += 1
            report.errors.append(f"{path.name}: {exc}")

    session.commit()
    report.finish()
    return report
