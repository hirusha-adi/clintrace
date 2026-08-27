from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session
from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.chunking import chunk_drug_label_by_sections
from app.ingestion.guidelines import _extract_text, _load_sidecar
from app.ingestion.ids import sha256_file, stable_document_id
from app.services.indexing import build_opensearch_client

SOURCE_ID = "tga_au"


def ingest_tga(
    directory: str | Path,
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    settings = get_settings()
    root = Path(directory).resolve()
    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "TGA Product Information (local)",
            "organisation": "Therapeutic Goods Administration",
            "source_type": "medicine_label",
            "jurisdiction": "AU",
            "authority_tier": 1,
            "licence": "Crown copyright (check conditions)",
            "enabled": True,
        },
    )
    report = IngestionReport(source_id=SOURCE_ID, job_type="tga")
    client = None if dry_run else build_opensearch_client()

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        report.records_scanned += 1
        meta = _load_sidecar(path)
        if not meta and path.suffix.lower() not in {".pdf", ".html", ".htm", ".txt", ".md", ".docx"}:
            report.records_skipped += 1
            continue
        title = meta.get("title") or path.stem
        external_id = meta.get("external_id") or path.stem
        doc_id = stable_document_id(SOURCE_ID, external_id)
        try:
            _, sections = _extract_text(path)
            section_payloads = [
                {
                    "heading": section.get("heading") or title,
                    "section_path": section.get("section_path") or [title, section.get("heading", "Section")],
                    "text": section.get("text", ""),
                }
                for section in sections
            ]
            chunks = chunk_drug_label_by_sections(section_payloads, doc_id=doc_id, title=title)
            if dry_run:
                report.documents_created += 1
                report.chunks_created += len(chunks)
                continue
            document_payload = {
                "id": doc_id,
                "external_id": external_id,
                "title": title,
                "document_type": meta.get("document_type", "medicine_pi"),
                "jurisdiction": "AU",
                "evidence_type": "medicine_information",
                "publication_date": meta.get("published_at"),
                "updated_date": meta.get("updated_at"),
                "version": meta.get("version"),
                "source_url": meta.get("source_url"),
                "licence": meta.get("licence"),
                "status": meta.get("status", "active"),
                "checksum": sha256_file(path),
                "raw_path": str(path),
                "metadata_json": {**meta, "medicine_lane": "AU"},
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
