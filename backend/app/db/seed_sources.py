from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.authority import (
    DEFAULT_SOURCE_AUTHORITY,
    DEFAULT_SOURCE_TYPES,
    SOURCE_CLINICALTRIALS,
    SOURCE_GUIDELINES_AU,
    SOURCE_GUIDELINES_INTL,
    SOURCE_MEDICINE_AU,
    SOURCE_MEDICINE_INTL,
    SOURCE_MESH,
    SOURCE_PMC,
    SOURCE_PUBMED,
    SOURCE_RXNORM,
    SOURCE_WIKIMED,
)
from app.models.entities import Source

CANONICAL_SOURCES: list[dict[str, str | int | bool | None]] = [
    {
        "id": SOURCE_WIKIMED,
        "name": "MDWiki / WikiMed",
        "organisation": "WikiProject Medicine",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_WIKIMED],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_WIKIMED],
        "base_url": "https://mdwiki.org/",
        "licence": "CC BY-SA",
        "enabled": True,
    },
    {
        "id": SOURCE_GUIDELINES_AU,
        "name": "Australian Clinical Guidelines",
        "organisation": "Australian health authorities",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_GUIDELINES_AU],
        "jurisdiction": "AU",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_GUIDELINES_AU],
        "base_url": None,
        "licence": "varies",
        "enabled": True,
    },
    {
        "id": SOURCE_GUIDELINES_INTL,
        "name": "International Clinical Guidelines",
        "organisation": "WHO / NICE / international authorities",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_GUIDELINES_INTL],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_GUIDELINES_INTL],
        "base_url": None,
        "licence": "varies",
        "enabled": True,
    },
    {
        "id": SOURCE_MEDICINE_AU,
        "name": "Australian Medicine Information",
        "organisation": "TGA / ARTG",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_MEDICINE_AU],
        "jurisdiction": "AU",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_MEDICINE_AU],
        "base_url": "https://www.tga.gov.au/",
        "licence": "Crown / product information",
        "enabled": True,
    },
    {
        "id": SOURCE_MEDICINE_INTL,
        "name": "International Medicine Labels",
        "organisation": "FDA DailyMed and other regulators",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_MEDICINE_INTL],
        "jurisdiction": "US",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_MEDICINE_INTL],
        "base_url": "https://dailymed.nlm.nih.gov/",
        "licence": "public domain / label terms",
        "enabled": True,
    },
    {
        "id": SOURCE_PUBMED,
        "name": "PubMed",
        "organisation": "NCBI / NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_PUBMED],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_PUBMED],
        "base_url": "https://pubmed.ncbi.nlm.nih.gov/",
        "licence": "PubMed metadata terms",
        "enabled": True,
    },
    {
        "id": SOURCE_PMC,
        "name": "PubMed Central",
        "organisation": "NCBI / NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_PMC],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_PMC],
        "base_url": "https://www.ncbi.nlm.nih.gov/pmc/",
        "licence": "PMC licence varies by article",
        "enabled": True,
    },
    {
        "id": SOURCE_RXNORM,
        "name": "RxNorm",
        "organisation": "NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_RXNORM],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_RXNORM],
        "base_url": "https://www.nlm.nih.gov/research/umls/rxnorm/",
        "licence": "UMLS terms",
        "enabled": True,
    },
    {
        "id": SOURCE_MESH,
        "name": "MeSH",
        "organisation": "NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_MESH],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_MESH],
        "base_url": "https://www.nlm.nih.gov/mesh/",
        "licence": "public domain",
        "enabled": True,
    },
    {
        "id": SOURCE_CLINICALTRIALS,
        "name": "ClinicalTrials.gov",
        "organisation": "NIH",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_CLINICALTRIALS],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_CLINICALTRIALS],
        "base_url": "https://clinicaltrials.gov/",
        "licence": "public domain",
        "enabled": True,
    },
]


def seed_sources(db: Session) -> int:
    """Upsert canonical Source rows. Returns number of sources upserted."""
    count = 0
    for row in CANONICAL_SOURCES:
        source_id = str(row["id"])
        existing = db.get(Source, source_id)
        if existing is None:
            db.add(
                Source(
                    id=source_id,
                    name=str(row["name"]),
                    organisation=str(row["organisation"]),
                    source_type=str(row["source_type"]),
                    jurisdiction=str(row["jurisdiction"]),
                    authority_tier=int(row["authority_tier"]),
                    base_url=row.get("base_url"),  # type: ignore[arg-type]
                    licence=row.get("licence"),  # type: ignore[arg-type]
                    enabled=bool(row.get("enabled", True)),
                )
            )
        else:
            existing.name = str(row["name"])
            existing.organisation = str(row["organisation"])
            existing.source_type = str(row["source_type"])
            existing.jurisdiction = str(row["jurisdiction"])
            existing.authority_tier = int(row["authority_tier"])
            existing.base_url = row.get("base_url")  # type: ignore[assignment]
            existing.licence = row.get("licence")  # type: ignore[assignment]
            existing.enabled = bool(row.get("enabled", True))
        count += 1
    db.commit()
    return count
