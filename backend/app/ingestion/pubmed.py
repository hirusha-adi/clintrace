from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx
from defusedxml import ElementTree as DefusedET
from sqlalchemy.orm import Session
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.ingestion.base import IngestionReport, ensure_source, persist_document_and_chunks
from app.ingestion.chunking import chunk_pubmed_abstract
from app.ingestion.ids import stable_document_id
from app.models.entities import Document
from app.services.indexing import build_opensearch_client

SOURCE_ID = "pubmed"
EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def redact_pii(text: str) -> str:
    text = re.sub(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "[REDACTED_EMAIL]", text, flags=re.I)
    text = re.sub(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b", "[REDACTED_PHONE]", text)
    text = re.sub(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", "[REDACTED_DATE]", text)
    return text


class PubMedClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.cache_dir = self.settings.cache_dir / "pubmed"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.last_request = 0.0

    def _rate_limit(self) -> None:
        delay = 0.34 if self.settings.ncbi_api_key else 1.0
        elapsed = time.time() - self.last_request
        if elapsed < delay:
            time.sleep(delay - elapsed)
        self.last_request = time.time()

    def _cache_key(self, endpoint: str, params: dict[str, Any]) -> Path:
        raw = json.dumps({"endpoint": endpoint, "params": params}, sort_keys=True)
        return self.cache_dir / f"{hashlib.sha256(raw.encode()).hexdigest()}.json"

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
    def _request(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        cache_path = self._cache_key(endpoint, params)
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))
        self._rate_limit()
        query_params = dict(params)
        if self.settings.ncbi_api_key:
            query_params["api_key"] = self.settings.ncbi_api_key
        if self.settings.ncbi_email:
            query_params["email"] = self.settings.ncbi_email
        url = f"{EUTILS_BASE}/{endpoint}"
        with httpx.Client(timeout=30) as client:
            response = client.get(url, params=query_params)
            response.raise_for_status()
        payload = {"text": response.text, "status_code": response.status_code}
        cache_path.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def search(self, query: str, *, retmax: int = 20) -> list[str]:
        safe_query = redact_pii(query)
        payload = self._request(
            "esearch.fcgi",
            {"db": "pubmed", "term": safe_query, "retmax": retmax, "retmode": "json"},
        )
        data = json.loads(payload["text"])
        return data.get("esearchresult", {}).get("idlist", [])


def parse_pubmed_article(xml_text: str) -> dict[str, Any] | None:
    root = DefusedET.fromstring(xml_text)
    article = root.find(".//PubmedArticle")
    if article is None:
        return None
    pmid_node = article.find(".//PMID")
    pmid = pmid_node.text if pmid_node is not None else None
    title_node = article.find(".//ArticleTitle")
    title = title_node.text if title_node is not None else "Untitled"
    abstract_parts = []
    for node in article.findall(".//AbstractText"):
        label = node.get("Label")
        text = "".join(node.itertext()).strip()
        if label:
            abstract_parts.append(f"{label}: {text}")
        elif text:
            abstract_parts.append(text)
    abstract = "\n".join(abstract_parts)
    pub_types = [node.text for node in article.findall(".//PublicationType") if node.text]
    retracted = any((t or "").lower().startswith("retracted") for t in pub_types)
    doi_node = article.find(".//ArticleId[@IdType='doi']")
    return {
        "pmid": pmid,
        "title": title,
        "abstract": abstract,
        "publication_types": pub_types,
        "retracted": retracted,
        "doi": doi_node.text if doi_node is not None else None,
        "evidence_type": "systematic_review"
        if any("systematic review" in (t or "").lower() for t in pub_types)
        else "rct"
        if any("randomized controlled trial" in (t or "").lower() for t in pub_types)
        else "pubmed_article",
        "document_type": "systematic_review"
        if any("systematic review" in (t or "").lower() for t in pub_types)
        else "rct"
        if any("randomized controlled trial" in (t or "").lower() for t in pub_types)
        else "pubmed_article",
    }


def ingest_pubmed_fixture_xml(
    path: Path,
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    source = ensure_source(
        session,
        {
            "id": SOURCE_ID,
            "name": "PubMed",
            "organisation": "NLM",
            "source_type": "literature",
            "jurisdiction": "international",
            "authority_tier": 3,
            "licence": "PubMed metadata terms",
            "enabled": True,
        },
    )
    report = IngestionReport(source_id=SOURCE_ID, job_type="pubmed_fixture")
    client = None if dry_run else build_opensearch_client()
    xml_text = path.read_text(encoding="utf-8")
    parsed = parse_pubmed_article(xml_text)
    if parsed is None or not parsed.get("pmid"):
        report.errors_count += 1
        report.errors.append("Unable to parse PubMed XML fixture")
        report.finish()
        return report
    pmid = parsed["pmid"]
    existing = session.query(Document).filter_by(pmid=pmid).first()
    if existing:
        report.records_skipped += 1
        report.finish()
        return report
    doc_id = stable_document_id(SOURCE_ID, pmid)
    chunks = chunk_pubmed_abstract(parsed["title"], parsed["abstract"], doc_id=doc_id)
    if not dry_run:
        document_payload = {
            "id": doc_id,
            "external_id": pmid,
            "title": parsed["title"],
            "document_type": parsed["document_type"],
            "jurisdiction": "international",
            "evidence_type": parsed["evidence_type"],
            "pmid": pmid,
            "doi": parsed.get("doi"),
            "retracted": parsed.get("retracted", False),
            "status": "active",
            "source_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "metadata_json": {"publication_types": parsed.get("publication_types", [])},
        }
        persist_document_and_chunks(
            session,
            source=source,
            document_payload=document_payload,
            chunk_payloads=chunks,
            opensearch=client,
        )
        session.commit()
    report.documents_created += 1
    report.chunks_created += len(chunks)
    report.records_scanned += 1
    report.finish()
    return report


def ingest_pubmed_baseline(
    directory: str | Path,
    *,
    session: Session,
    dry_run: bool = False,
) -> IngestionReport:
    root = Path(directory)
    report = IngestionReport(source_id=SOURCE_ID, job_type="pubmed_baseline")
    for path in sorted(root.rglob("*.xml")):
        sub = ingest_pubmed_fixture_xml(path, session=session, dry_run=dry_run)
        report.records_scanned += sub.records_scanned
        report.documents_created += sub.documents_created
        report.chunks_created += sub.chunks_created
        report.records_skipped += sub.records_skipped
        report.errors_count += sub.errors_count
        report.errors.extend(sub.errors)
    report.finish()
    return report


def ingest_pubmed_updates(*args: Any, **kwargs: Any) -> IngestionReport:
    report = ingest_pubmed_baseline(*args, **kwargs)
    report.job_type = "pubmed_updates"
    return report
