from __future__ import annotations

import hashlib
import re
from pathlib import Path


def stable_document_id(source: str, external_id: str) -> str:
    """Deterministic document identifier: ``{source}:{external_id}``."""
    safe_external = external_id.strip()
    return f"{source}:{safe_external}"


def slugify_section(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "section"


def stable_chunk_id(doc_id: str, section_slug: str, index: int) -> str:
    """Deterministic chunk identifier with zero-padded index."""
    return f"{doc_id}:{section_slug}:{index:04d}"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def estimate_tokens(text: str) -> int:
    """Rough token estimate: words / 0.75."""
    words = len(text.split())
    return max(1, int(words / 0.75))
