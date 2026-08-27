from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.ingestion.chunking import chunk_wikimed_by_headings
from app.ingestion.html_clean import clean_html, sections_to_dicts
from app.ingestion.ids import stable_chunk_id, stable_document_id
from app.core.logging import pipeline_log

logger = logging.getLogger(__name__)

SOURCE_ID = "wikimed"


@lru_cache(maxsize=1)
def _archive_for(path: str):
    from libzim.reader import Archive

    return Archive(path)


def resolve_zim_path(settings: Settings | None = None) -> Path | None:
    settings = settings or get_settings()
    candidates = [
        settings.mdwiki_zim_path,
        settings.data_dir / "raw" / "mdwiki_en_all_maxi_2025-11.zim",
        settings.data_dir.parent / "mdwiki_en_all_maxi_2025-11.zim",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).expanduser().exists():
            return Path(candidate).expanduser().resolve()
    return None


def zim_available(settings: Settings | None = None) -> bool:
    try:
        import libzim  # noqa: F401
    except ImportError:
        return False
    return resolve_zim_path(settings) is not None


def search_mdwiki_zim(
    query: str,
    *,
    max_results: int = 5,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Full-text search the local MDWiki ZIM and return chunk-like hit dicts."""
    settings = settings or get_settings()
    zim_path = resolve_zim_path(settings)
    if zim_path is None:
        pipeline_log(
            logger,
            "retrieve.mdwiki_zim",
            "MDWiki ZIM not found",
            event="skipped",
            reason="missing_file",
        )
        return []

    try:
        from libzim.search import Query, Searcher
    except ImportError:
        pipeline_log(
            logger,
            "retrieve.mdwiki_zim",
            "libzim search unavailable",
            event="skipped",
            reason="import_error",
        )
        return []

    archive = _archive_for(str(zim_path))
    searcher = Searcher(archive)
    result = searcher.search(Query().set_query(query))
    estimated = int(result.getEstimatedMatches())
    paths = list(result.getResults(0, max(max_results * 3, 10)))
    pipeline_log(
        logger,
        "retrieve.mdwiki_zim",
        "MDWiki ZIM fulltext search",
        event="complete",
        estimated_matches=estimated,
        paths_returned=len(paths),
        zim=str(zim_path.name),
    )

    hits: list[dict[str, Any]] = []
    for path in paths:
        if len(hits) >= max_results:
            break
        try:
            entry = archive.get_entry_by_path(path)
            if entry.is_redirect:
                entry = entry.get_redirect_entry()
            item = entry.get_item()
            mimetype = (item.mimetype or "").lower()
            if "html" not in mimetype:
                continue
            title = entry.title or path.replace("_", " ")
            html = bytes(item.content).decode("utf-8", errors="ignore")
            flat, sections = clean_html(html, title=title)
            if len(flat.split()) < 30:
                continue
            external_id = (entry.path or title).replace(" ", "_")
            doc_id = stable_document_id(SOURCE_ID, external_id)
            section_dicts = sections_to_dicts(sections, title)
            chunks = chunk_wikimed_by_headings(title, section_dicts, doc_id=doc_id)
            if not chunks:
                # Fallback single chunk from flattened text
                text = flat[:3500]
                chunks = [
                    {
                        "id": stable_chunk_id(doc_id, "body", 0),
                        "chunk_index": 0,
                        "section_path": [title],
                        "heading": title,
                        "text": text,
                        "token_count": max(1, int(len(text.split()) / 0.75)),
                        "content_checksum": "",
                    }
                ]
            # Prefer the most query-relevant chunk: first heading chunk or longest
            best = max(chunks[:5], key=lambda c: len(c.get("text") or ""))
            hits.append(
                {
                    "chunk_id": best["id"],
                    "document_id": doc_id,
                    "source_id": SOURCE_ID,
                    "source_name": "MDWiki",
                    "organisation": "Wiki Project Med Foundation",
                    "title": title,
                    "heading": best.get("heading") or title,
                    "text": best.get("text") or flat[:3500],
                    "section_path": best.get("section_path") or [title],
                    "jurisdiction": "international",
                    "document_type": "encyclopedia",
                    "evidence_type": "background_reference",
                    "source_tier": 5,
                    "authority_tier": 5,
                    "status": "active",
                    "retracted": False,
                    "superseded": False,
                    "source_url": f"https://mdwiki.org/wiki/{external_id}",
                    "licence": "CC BY-SA",
                    "version": zim_path.stem,
                    "_score": float(max(1, estimated - len(hits))),
                    "_zim_live": True,
                }
            )
        except Exception as exc:
            logger.warning("mdwiki_zim_entry_failed path=%s err=%s", path, exc)
            continue
    return hits
