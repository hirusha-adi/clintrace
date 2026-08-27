from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from app.db.session import SessionLocal
from app.retrieval.service import RetrievalService

mcp = FastMCP("ClinTrace")


@mcp.tool()
def search_guidelines(
    question: str,
    jurisdiction: str = "AU",
    patient_group: str | None = None,
    max_results: int = 5,
) -> str:
    """Search current clinical guideline evidence."""
    with SessionLocal() as session:
        service = RetrievalService(session)
        results = service.retrieve(
            question,
            jurisdiction=jurisdiction,
            document_types=["clinical_guideline"],
            max_results=max_results,
        )
        if patient_group:
            for row in results:
                row["patient_group_filter"] = patient_group
        return json.dumps({"results": results}, ensure_ascii=False)


@mcp.tool()
def lookup_medicine(
    medicine: str,
    section: str | None = None,
    indication: str | None = None,
    jurisdiction: str = "AU",
    max_results: int = 5,
) -> str:
    """Return official medicine information passages."""
    query = medicine if not section else f"{medicine} {section}"
    if indication:
        query = f"{query} {indication}"
    with SessionLocal() as session:
        service = RetrievalService(session)
        results = service.retrieve(
            query,
            jurisdiction=jurisdiction,
            document_types=["medicine_label", "medicine_pi", "medicine_cmi"],
            max_results=max_results,
        )
        return json.dumps({"results": results}, ensure_ascii=False)


@mcp.tool()
def search_literature(
    question: str,
    pico: str | None = None,
    study_types: list[str] | None = None,
    since_year: int | None = None,
    max_results: int = 5,
    include_full_text: bool = False,
) -> str:
    """Search local PubMed/PMC literature."""
    query = question if not pico else f"{question} {pico}"
    doc_types = study_types or ["pubmed_article", "systematic_review", "rct", "pmc_article"]
    with SessionLocal() as session:
        service = RetrievalService(session)
        results = service.retrieve(query, document_types=doc_types, max_results=max_results)
        payload = {"results": results, "since_year": since_year, "include_full_text": include_full_text}
        return json.dumps(payload, ensure_ascii=False)


@mcp.tool()
def search_medical_overview(question: str, max_results: int = 5) -> str:
    """Search MDWiki and general medical background sources."""
    with SessionLocal() as session:
        service = RetrievalService(session)
        results = service.retrieve(
            question,
            document_types=["encyclopedia"],
            max_results=max_results,
        )
        return json.dumps({"results": results}, ensure_ascii=False)


@mcp.tool()
def get_source(document_id: str, chunk_id: str | None = None) -> str:
    """Return exact source metadata and passage."""
    with SessionLocal() as session:
        service = RetrievalService(session)
        result = service.get_source_passage(document_id, chunk_id)
        return json.dumps({"source": result}, ensure_ascii=False)


@mcp.tool()
def compare_evidence(question: str, jurisdiction: str = "AU") -> str:
    """Return separate evidence lanes without generating a medical conclusion."""
    with SessionLocal() as session:
        service = RetrievalService(session)
        payload = service.compare_evidence(question, jurisdiction=jurisdiction)
        return json.dumps(payload, ensure_ascii=False)


@mcp.tool()
def get_data_status() -> str:
    """Return installed sources, counts, and health status."""
    with SessionLocal() as session:
        service = RetrievalService(session)
        return json.dumps(service.data_status(), ensure_ascii=False)


def run_mcp(transport: str = "stdio") -> None:
    if transport == "stdio":
        mcp.run(transport="stdio")
    else:
        raise ValueError(f"Unsupported MCP transport: {transport}")
