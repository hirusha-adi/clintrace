from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings


def _iso(value: date | datetime | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def build_normalized_record(
    *,
    document_id: str,
    chunk_id: str,
    source_name: str,
    organisation: str,
    source_tier: int,
    jurisdiction: str,
    document_type: str,
    evidence_type: str,
    title: str,
    section_path: list[str] | None,
    text: str,
    source_url: str | None,
    published_at: date | str | None,
    updated_at: date | str | None,
    retrieved_at: date | datetime | str | None,
    version: str | None,
    license: str | None,
    retracted: bool,
    superseded: bool,
    content_checksum: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "document_id": document_id,
        "chunk_id": chunk_id,
        "source": source_name,
        "organisation": organisation,
        "source_tier": source_tier,
        "jurisdiction": jurisdiction,
        "document_type": document_type,
        "evidence_type": evidence_type,
        "title": title,
        "section_path": section_path or [],
        "text": text,
        "source_url": source_url,
        "published_at": _iso(published_at),
        "updated_at": _iso(updated_at),
        "retrieved_at": _iso(retrieved_at or datetime.utcnow()),
        "version": version,
        "license": license,
        "retracted": retracted,
        "superseded": superseded,
        "content_checksum": content_checksum,
    }
    if extra:
        record.update(extra)
    return record


def normalized_path_for_document(document_id: str) -> Path:
    settings = get_settings()
    safe_name = document_id.replace(":", "_").replace("/", "_")
    return settings.normalized_dir / f"{safe_name}.jsonl"


def write_normalized_chunk(record: dict[str, Any], *, append: bool = True) -> Path:
    """Append one normalized JSONL record for a document chunk."""
    settings = get_settings()
    settings.normalized_dir.mkdir(parents=True, exist_ok=True)
    path = normalized_path_for_document(str(record["document_id"]))
    mode = "a" if append and path.exists() else "w"
    with path.open(mode, encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def reset_normalized_document(document_id: str) -> None:
    path = normalized_path_for_document(document_id)
    if path.exists():
        path.unlink()
