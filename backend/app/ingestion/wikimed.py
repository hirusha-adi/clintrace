from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.progress import Progress
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.chunking import chunk_wikimed_by_headings
from app.ingestion.html_clean import clean_html, sections_to_dicts
from app.ingestion.ids import sha256_file, stable_document_id
from app.models.entities import IngestionJob

console = Console()
SOURCE_ID = "wikimed"


class WikiMedUnavailableError(RuntimeError):
    pass


def _require_libzim():
    try:
        import libzim  # noqa: F401

        return True
    except ImportError as exc:
        raise WikiMedUnavailableError(
            "libzim is not installed. Install with: uv sync --extra zim"
        ) from exc


def ingest_wikimed(
    path: str | Path,
    *,
    session: Session,
    batch_size: int = 50,
    resume: bool = False,
    force: bool = False,
    dry_run: bool = False,
    limit: int | None = None,
    skip_embeddings: bool = False,
) -> IngestionReport:
    _require_libzim()
    from libzim.reader import Archive

    zim_path = Path(path).resolve()
    if not zim_path.exists():
        raise FileNotFoundError(f"ZIM file not found: {zim_path}")

    settings = get_settings()
    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "MDWiki",
            "organisation": "Wiki Project Med Foundation",
            "source_type": "encyclopedia",
            "jurisdiction": "international",
            "authority_tier": 5,
            "base_url": "https://mdwiki.org",
            "licence": "CC BY-SA",
            "enabled": True,
        },
    )

    job_id = f"wikimed-{uuid.uuid4().hex[:12]}"
    job = IngestionJob(
        id=job_id,
        source_id=SOURCE_ID,
        job_type="wikimed",
        status="running",
        started_at=datetime.utcnow(),
        configuration_json={
            "path": str(zim_path),
            "batch_size": batch_size,
            "resume": resume,
            "force": force,
            "dry_run": dry_run,
            "limit": limit,
            "skip_embeddings": skip_embeddings,
        },
    )
    session.add(job)
    session.commit()

    report = IngestionReport(source_id=SOURCE_ID, job_type="wikimed")
    archive = Archive(str(zim_path))
    checksum = sha256_file(zim_path)
    checkpoint = job.last_checkpoint if resume else None
    processed = 0
    client = None if dry_run else __import__("app.services.indexing", fromlist=["build_opensearch_client"]).build_opensearch_client()
    entry_count = int(getattr(archive, "all_entry_count", None) or archive.entry_count)

    with Progress() as progress:
        task = progress.add_task("Scanning ZIM entries", total=entry_count)
        for entry_id in range(entry_count):
            report.records_scanned += 1
            progress.advance(task)
            try:
                entry = archive._get_entry_by_id(entry_id)
            except Exception:
                report.records_skipped += 1
                continue
            if entry.is_redirect:
                report.records_skipped += 1
                continue
            try:
                item = entry.get_item()
            except Exception:
                report.records_skipped += 1
                continue
            mimetype = item.mimetype or ""
            if "html" not in mimetype.lower():
                report.records_skipped += 1
                continue
            title = entry.title
            if not title or title.startswith(":"):
                report.records_skipped += 1
                continue
            external_id = (entry.path or title).replace(" ", "_")
            doc_id = stable_document_id(SOURCE_ID, external_id)
            if checkpoint and doc_id < checkpoint:
                continue
            if limit is not None and processed >= limit:
                break
            try:
                html = bytes(item.content).decode("utf-8", errors="ignore")
                flat, sections = clean_html(html, title=title)
                if len(flat.split()) < 40:
                    report.records_skipped += 1
                    continue
                section_dicts = sections_to_dicts(sections, title)
                chunks = chunk_wikimed_by_headings(title, section_dicts, doc_id=doc_id)
                if dry_run:
                    processed += 1
                    report.documents_created += 1
                    report.chunks_created += len(chunks)
                    continue
                document_payload = {
                    "id": doc_id,
                    "external_id": external_id,
                    "title": title,
                    "document_type": "encyclopedia",
                    "jurisdiction": "international",
                    "evidence_type": "background_reference",
                    "source_url": f"https://mdwiki.org/wiki/{external_id}",
                    "version": zim_path.stem,
                    "checksum": checksum,
                    "status": "active",
                    "licence": "CC BY-SA",
                    "metadata_json": {"zim_path": str(zim_path), "test_data": False},
                }
                if skip_embeddings:
                    for chunk in chunks:
                        chunk["embedding_status"] = "skipped"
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
                processed += 1
                job.last_checkpoint = doc_id
                if processed % batch_size == 0:
                    session.commit()
            except Exception as exc:
                report.errors_count += 1
                report.errors.append(f"{title}: {exc}")

    session.commit()
    report.finish()
    job.status = "completed"
    job.finished_at = datetime.utcnow()
    job.records_scanned = report.records_scanned
    job.documents_created = report.documents_created
    job.documents_updated = report.documents_updated
    job.chunks_created = report.chunks_created
    job.records_skipped = report.records_skipped
    job.errors_count = report.errors_count
    job.report_json = report.to_dict()
    session.commit()
    return report
