from __future__ import annotations

import re
from typing import Any

from app.ingestion.ids import estimate_tokens, slugify_section, stable_chunk_id

TARGET_MIN_TOKENS = 400
TARGET_MAX_TOKENS = 800


def _chunk_record(
    *,
    doc_id: str,
    title: str,
    heading: str,
    section_path: list[str],
    text: str,
    index: int,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    section_slug = slugify_section(heading or "section")
    return {
        "id": stable_chunk_id(doc_id, section_slug, index),
        "chunk_index": index,
        "heading": heading,
        "section_path": section_path,
        "text": text.strip(),
        "token_count": estimate_tokens(text),
        "metadata_json": metadata or {},
    }


def _split_oversized_text(
    *,
    doc_id: str,
    title: str,
    heading: str,
    section_path: list[str],
    text: str,
    start_index: int,
    metadata: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[dict[str, Any]] = []
    buffer: list[str] = []
    buffer_tokens = 0
    index = start_index

    def flush() -> None:
        nonlocal index, buffer, buffer_tokens
        if not buffer:
            return
        body = "\n\n".join(buffer)
        chunks.append(
            _chunk_record(
                doc_id=doc_id,
                title=title,
                heading=heading,
                section_path=section_path,
                text=body,
                index=index,
                metadata=metadata,
            )
        )
        index += 1
        buffer = []
        buffer_tokens = 0

    for paragraph in paragraphs:
        para_tokens = estimate_tokens(paragraph)
        if buffer and buffer_tokens + para_tokens > TARGET_MAX_TOKENS:
            flush()
        buffer.append(paragraph)
        buffer_tokens += para_tokens
        if buffer_tokens >= TARGET_MIN_TOKENS:
            flush()
    flush()
    return chunks, index


def chunk_wikimed_by_headings(
    title: str,
    html_or_sections: str | list[dict[str, Any]],
    *,
    doc_id: str,
) -> list[dict[str, Any]]:
    """Split WikiMed content into ~400-800 token chunks by heading structure."""
    if isinstance(html_or_sections, str):
        from app.ingestion.html_clean import clean_html, sections_to_dicts

        _, sections = clean_html(html_or_sections, title=title)
        section_dicts = sections_to_dicts(sections, title)
    else:
        section_dicts = html_or_sections

    chunks: list[dict[str, Any]] = []
    index = 0
    for section in section_dicts:
        heading = section.get("heading") or title
        section_path = section.get("section_path") or [title, heading]
        text = section.get("text") or ""
        if not text:
            continue
        if estimate_tokens(text) <= TARGET_MAX_TOKENS:
            chunks.append(
                _chunk_record(
                    doc_id=doc_id,
                    title=title,
                    heading=heading,
                    section_path=section_path,
                    text=text,
                    index=index,
                )
            )
            index += 1
        else:
            split_chunks, index = _split_oversized_text(
                doc_id=doc_id,
                title=title,
                heading=heading,
                section_path=section_path,
                text=text,
                start_index=index,
            )
            chunks.extend(split_chunks)
    return chunks


def chunk_guideline_semantic(
    sections: list[dict[str, Any]],
    *,
    doc_id: str,
    title: str,
) -> list[dict[str, Any]]:
    """Keep recommendation blocks and surrounding context together."""
    chunks: list[dict[str, Any]] = []
    index = 0
    for section in sections:
        heading = section.get("heading") or title
        section_path = section.get("section_path") or [title, heading]
        text = section.get("text") or ""
        if not text:
            continue
        metadata = {
            k: v
            for k, v in section.items()
            if k not in {"heading", "section_path", "text"} and v is not None
        }
        if section.get("recommendation") and section.get("context"):
            text = f"{section['context'].strip()}\n\nRecommendation: {section['recommendation'].strip()}"
        chunks.append(
            _chunk_record(
                doc_id=doc_id,
                title=title,
                heading=heading,
                section_path=section_path,
                text=text,
                index=index,
                metadata=metadata,
            )
        )
        index += 1
    return chunks


def chunk_drug_label_by_sections(
    sections: list[dict[str, Any]],
    *,
    doc_id: str,
    title: str,
) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    index = 0
    for section in sections:
        heading = section.get("heading") or section.get("section_name") or title
        section_path = section.get("section_path") or [title, heading]
        text = section.get("text") or ""
        if not text:
            continue
        chunks.append(
            _chunk_record(
                doc_id=doc_id,
                title=title,
                heading=heading,
                section_path=section_path,
                text=text,
                index=index,
                metadata=section.get("metadata_json") or {},
            )
        )
        index += 1
    return chunks


def chunk_pubmed_abstract(title: str, abstract: str, *, doc_id: str) -> list[dict[str, Any]]:
    text = f"{title}\n\n{abstract.strip()}".strip()
    return [
        _chunk_record(
            doc_id=doc_id,
            title=title,
            heading="Abstract",
            section_path=[title, "Abstract"],
            text=text,
            index=0,
        )
    ]


def chunk_pmc_by_jats_sections(
    sections: list[dict[str, Any]],
    *,
    doc_id: str,
    title: str,
) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    index = 0
    for section in sections:
        heading = section.get("heading") or section.get("title") or "Section"
        section_path = section.get("section_path") or [title, heading]
        text = section.get("text") or ""
        if not text:
            continue
        if estimate_tokens(text) <= TARGET_MAX_TOKENS:
            chunks.append(
                _chunk_record(
                    doc_id=doc_id,
                    title=title,
                    heading=heading,
                    section_path=section_path,
                    text=text,
                    index=index,
                )
            )
            index += 1
        else:
            split_chunks, index = _split_oversized_text(
                doc_id=doc_id,
                title=title,
                heading=heading,
                section_path=section_path,
                text=text,
                start_index=index,
            )
            chunks.extend(split_chunks)
    return chunks
