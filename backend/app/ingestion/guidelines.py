from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from rich.console import Console
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.chunking import chunk_guideline_semantic
from app.ingestion.html_clean import clean_html, sections_to_dicts
from app.ingestion.ids import sha256_file, stable_document_id
from app.services.indexing import build_opensearch_client

console = Console()
SOURCE_ID = "au_guidelines"
SUPPORTED_SUFFIXES = {".pdf", ".html", ".htm", ".txt", ".md", ".docx"}


def _load_sidecar(path: Path) -> dict[str, Any]:
    sidecar = path.with_suffix(path.suffix + ".yaml")
    yaml_sidecar = path.with_suffix(".yaml")
    meta_path = sidecar if sidecar.exists() else yaml_sidecar if yaml_sidecar.exists() else None
    if meta_path is None:
        return {}
    with meta_path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _extract_text(path: Path) -> tuple[str, list[dict[str, Any]]]:
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm"}:
        html = path.read_text(encoding="utf-8", errors="ignore")
        flat, sections = clean_html(html)
        return flat, sections_to_dicts(sections, path.stem)
    if suffix in {".txt", ".md"}:
        text = path.read_text(encoding="utf-8", errors="ignore")
        return text, [{"heading": path.stem, "section_path": [path.stem], "text": text}]
    if suffix == ".docx":
        from docx import Document as DocxDocument

        doc = DocxDocument(str(path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        text = "\n\n".join(paragraphs)
        return text, [{"heading": path.stem, "section_path": [path.stem], "text": text}]
    if suffix == ".pdf":
        import fitz

        doc = fitz.open(str(path))
        parts = [page.get_text() for page in doc]
        text = "\n\n".join(parts)
        return text, [{"heading": path.stem, "section_path": [path.stem], "text": text}]
    raise ValueError(f"Unsupported file type: {suffix}")


def ingest_guidelines(
    directory: str | Path,
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    settings = get_settings()
    root = Path(directory).resolve()
    if root not in settings.permitted_ingest_path_list and not any(
        str(root).startswith(str(p)) for p in settings.permitted_ingest_path_list
    ):
        raise PermissionError(f"Directory not permitted for ingestion: {root}")

    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "Australian Clinical Guidelines (local)",
            "organisation": "Example Health Authority",
            "source_type": "clinical_guideline",
            "jurisdiction": "AU",
            "authority_tier": 1,
            "licence": "CC-BY-4.0",
            "enabled": True,
        },
    )
    report = IngestionReport(source_id=SOURCE_ID, job_type="guidelines")
    client = None if dry_run else build_opensearch_client()

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        report.records_scanned += 1
        meta = _load_sidecar(path)
        title = meta.get("title") or path.stem.replace("_", " ").title()
        external_id = meta.get("external_id") or path.stem
        doc_id = stable_document_id(SOURCE_ID, external_id)
        try:
            _, sections = _extract_text(path)
            chunks = chunk_guideline_semantic(sections, doc_id=doc_id, title=title)
            if dry_run:
                report.documents_created += 1
                report.chunks_created += len(chunks)
                continue
            document_payload = {
                "id": doc_id,
                "external_id": external_id,
                "title": title,
                "document_type": meta.get("document_type", "clinical_guideline"),
                "jurisdiction": meta.get("jurisdiction", "AU"),
                "evidence_type": meta.get("evidence_type", "clinical_guideline"),
                "publication_date": meta.get("published_at"),
                "updated_date": meta.get("updated_at"),
                "version": meta.get("version"),
                "source_url": meta.get("source_url"),
                "licence": meta.get("license") or meta.get("licence"),
                "status": meta.get("status", "active"),
                "checksum": sha256_file(path),
                "raw_path": str(path),
                "metadata_json": meta,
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
