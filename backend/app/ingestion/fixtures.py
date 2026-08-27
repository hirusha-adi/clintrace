from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rich.console import Console
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.ids import stable_document_id
from app.ingestion.sources import DEFAULT_SOURCES
from app.services.indexing import build_opensearch_client, rebuild_index

console = Console()


def _load_fixture_file(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _fixture_document_payload(fixture: dict[str, Any], source_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    document = fixture["document"]
    external_id = document["external_id"]
    doc_id = document.get("id") or stable_document_id(source_id, external_id)
    document_payload = {
        "id": doc_id,
        "external_id": external_id,
        "title": document["title"],
        "document_type": document.get("document_type", "unknown"),
        "jurisdiction": document.get("jurisdiction", "international"),
        "evidence_type": document.get("evidence_type", "background_reference"),
        "publication_date": document.get("publication_date"),
        "updated_date": document.get("updated_date"),
        "version": document.get("version"),
        "source_url": document.get("source_url"),
        "licence": document.get("licence"),
        "status": document.get("status", "active"),
        "retracted": document.get("retracted", False),
        "superseded_by": document.get("superseded_by"),
        "checksum": document.get("checksum"),
        "pmid": document.get("pmid"),
        "pmcid": document.get("pmcid"),
        "doi": document.get("doi"),
        "metadata_json": document.get("metadata_json"),
    }
    chunk_payloads = []
    for chunk in fixture.get("chunks", []):
        chunk_payloads.append(
            {
                "id": chunk["id"],
                "chunk_index": chunk["chunk_index"],
                "section_path": chunk.get("section_path"),
                "heading": chunk.get("heading"),
                "text": chunk["text"],
                "token_count": chunk.get("token_count", 0),
                "content_checksum": chunk.get("content_checksum"),
                "metadata_json": chunk.get("metadata_json"),
            }
        )
    return document_payload, chunk_payloads


def seed_fixtures(
    session: Session,
    *,
    fixtures_dir: Path | None = None,
    manifest_name: str = "manifest.json",
    rebuild_search_index: bool = True,
) -> IngestionReport:
    settings = get_settings()
    fixtures_dir = fixtures_dir or settings.fixtures_dir
    manifest_path = fixtures_dir / manifest_name
    report = IngestionReport(source_id="fixtures", job_type="seed_fixtures")

    for source_payload in DEFAULT_SOURCES:
        ensure_source(session, source_payload)

    if not manifest_path.exists():
        report.errors.append(f"Missing manifest: {manifest_path}")
        report.errors_count += 1
        report.finish()
        return report

    manifest = _load_fixture_file(manifest_path)
    files = manifest.get("fixtures", [])
    client = build_opensearch_client()

    for entry in files:
        filename = entry["file"]
        source_id = entry["source_id"]
        path = fixtures_dir / filename
        report.records_scanned += 1
        if not path.exists():
            report.errors.append(f"Missing fixture file: {path}")
            report.errors_count += 1
            continue
        try:
            fixture = _load_fixture_file(path)
            source_payload = next((s for s in DEFAULT_SOURCES if s["id"] == source_id), None)
            if source_payload is None:
                report.errors.append(f"Unknown source_id in manifest: {source_id}")
                report.errors_count += 1
                continue
            source = ensure_source(session, source_payload)
            document_payload, chunk_payloads = _fixture_document_payload(fixture, source_id)
            _, _, created = persist_document_and_chunks(
                session,
                source=source,
                document_payload=document_payload,
                chunk_payloads=chunk_payloads,
                opensearch=client,
            )
            if created:
                report.documents_created += 1
            else:
                report.documents_updated += 1
            report.chunks_created += len(chunk_payloads)
            console.print(f"[green]Loaded[/green] {filename} ({len(chunk_payloads)} chunks)")
        except Exception as exc:
            report.errors.append(f"{filename}: {exc}")
            report.errors_count += 1

    session.commit()

    if rebuild_search_index:
        rebuild_index(session, client)

    report.finish()
    return report
