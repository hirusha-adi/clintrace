from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import defusedxml.ElementTree as ET
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.chunking import chunk_pmc_by_jats_sections
from app.ingestion.ids import stable_document_id
from app.services.indexing import build_opensearch_client

SOURCE_ID = "pmc"
PERMITTED_LICENSES = {"cc by", "cc0", "public domain", "cc by-sa", "cc by-nc"}


class LicenceRequiredError(PermissionError):
    pass


def check_pmc_licence(licence: str | None) -> None:
    if licence is None:
        raise LicenceRequiredError("PMC article licence unknown; full text ingestion refused")
    normalized = licence.strip().lower()
    if not any(permitted in normalized for permitted in PERMITTED_LICENSES):
        raise LicenceRequiredError(f"PMC licence not permitted for local copy: {licence}")


def parse_pmc_jats(xml_text: str) -> dict[str, Any]:
    root = ET.fromstring(xml_text)
    title_node = root.find(".//article-title")
    title = "".join(title_node.itertext()).strip() if title_node is not None else "PMC Article"
    pmcid_node = root.find(".//article-id[@pub-id-type='pmcid']")
    pmcid = pmcid_node.text if pmcid_node is not None else None
    licence_node = root.find(".//license/license-p")
    licence = "".join(licence_node.itertext()).strip() if licence_node is not None else None
    sections: list[dict[str, Any]] = []
    for sec in root.findall(".//body//sec"):
        heading_node = sec.find("title")
        heading = "".join(heading_node.itertext()).strip() if heading_node is not None else "Section"
        paragraphs = [" ".join(p.itertext()).strip() for p in sec.findall("p") if p.text or len(p)]
        text = "\n\n".join(p for p in paragraphs if p)
        if text:
            sections.append({"heading": heading, "section_path": [title, heading], "text": text})
    return {"title": title, "pmcid": pmcid, "licence": licence, "sections": sections}


def ingest_pmc_fixture(
    path: Path,
    *,
    session: Session,
    dry_run: bool = False,
    force_licence: str | None = None,
) -> IngestionReport:
    settings = get_settings()
    cache_dir = settings.cache_dir / "pmc"
    cache_dir.mkdir(parents=True, exist_ok=True)
    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "PubMed Central",
            "organisation": "NLM",
            "source_type": "literature",
            "jurisdiction": "international",
            "authority_tier": 3,
            "licence": "Varies per article",
            "enabled": True,
        },
    )
    report = IngestionReport(source_id=SOURCE_ID, job_type="pmc")
    client = None if dry_run else build_opensearch_client()
    xml_text = path.read_text(encoding="utf-8")
    parsed = parse_pmc_jats(xml_text)
    licence = force_licence or parsed.get("licence")
    check_pmc_licence(licence)
    pmcid = parsed.get("pmcid") or path.stem
    doc_id = stable_document_id(SOURCE_ID, pmcid)
    chunks = chunk_pmc_by_jats_sections(parsed["sections"], doc_id=doc_id, title=parsed["title"])
    if not dry_run:
        document_payload = {
            "id": doc_id,
            "external_id": pmcid,
            "title": parsed["title"],
            "document_type": "pmc_article",
            "jurisdiction": "international",
            "evidence_type": "research_article",
            "pmcid": pmcid,
            "licence": licence,
            "status": "active",
            "source_url": f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmcid}/",
            "metadata_json": {"licence_checked": True},
        }
        persist_document_and_chunks(
            session,
            source=source,
            document_payload=document_payload,
            chunk_payloads=chunks,
            opensearch=client,
        )
        cache_path = cache_dir / f"{pmcid}.json"
        cache_path.write_text(json.dumps({"pmcid": pmcid, "licence": licence}), encoding="utf-8")
        session.commit()
    report.documents_created += 1
    report.chunks_created += len(chunks)
    report.records_scanned += 1
    report.finish()
    return report


def ingest_pmc(
    directory: str | Path,
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    root = Path(directory)
    report = IngestionReport(source_id=SOURCE_ID, job_type="pmc")
    for path in sorted(root.rglob("*.xml")):
        try:
            sub = ingest_pmc_fixture(path, session=session, dry_run=dry_run)
            report.records_scanned += sub.records_scanned
            report.documents_created += sub.documents_created
            report.chunks_created += sub.chunks_created
            report.errors_count += sub.errors_count
            report.errors.extend(sub.errors)
        except LicenceRequiredError as exc:
            report.records_skipped += 1
            report.errors.append(str(exc))
    report.finish()
    return report
