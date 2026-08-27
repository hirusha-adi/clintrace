from __future__ import annotations

from dataclasses import dataclass
from typing import Final

# Authority tiers (1 = highest).
TIER_AU_GUIDANCE = 1
TIER_INTL_GUIDANCE = 2
TIER_EVIDENCE_SYNTHESIS = 3
TIER_PRIMARY_RESEARCH = 4
TIER_BACKGROUND = 5

# Lane identifiers used in routing and evidence packages.
LANE_AU_GUIDELINES: Final = "australian_guidelines"
LANE_INTL_GUIDELINES: Final = "international_guidelines"
LANE_MEDICINES: Final = "medicines"
LANE_LITERATURE: Final = "literature"
LANE_BACKGROUND: Final = "background"
LANE_TERMINOLOGY: Final = "terminology"
LANE_CLINICAL_TRIALS: Final = "clinical_trials"

# OpenSearch alias names (stable blue-green targets).
ALIAS_GUIDELINES_AU: Final = "clinical_guidelines_au_current"
ALIAS_GUIDELINES_INTL: Final = "clinical_guidelines_international_current"
ALIAS_MEDICINE_AU: Final = "medicine_au_current"
ALIAS_MEDICINE_INTL: Final = "medicine_international_current"
ALIAS_PUBMED: Final = "pubmed_current"
ALIAS_PMC: Final = "pmc_current"
ALIAS_WIKIMED: Final = "wikimed_current"
ALIAS_TERMINOLOGY: Final = "terminology_current"
ALIAS_CLINICAL_TRIALS: Final = "clinicaltrials_current"

# Canonical source IDs.
SOURCE_WIKIMED: Final = "wikimed"
SOURCE_GUIDELINES_AU: Final = "guidelines_au"
SOURCE_GUIDELINES_INTL: Final = "guidelines_intl"
SOURCE_MEDICINE_AU: Final = "medicine_au"
SOURCE_MEDICINE_INTL: Final = "medicine_intl"
SOURCE_PUBMED: Final = "pubmed"
SOURCE_PMC: Final = "pmc"
SOURCE_RXNORM: Final = "rxnorm"
SOURCE_MESH: Final = "mesh"
SOURCE_CLINICALTRIALS: Final = "clinicaltrials"

LANE_TO_ALIASES: dict[str, list[str]] = {
    LANE_AU_GUIDELINES: [ALIAS_GUIDELINES_AU],
    LANE_INTL_GUIDELINES: [ALIAS_GUIDELINES_INTL],
    LANE_MEDICINES: [ALIAS_MEDICINE_AU, ALIAS_MEDICINE_INTL],
    LANE_LITERATURE: [ALIAS_PUBMED, ALIAS_PMC],
    LANE_BACKGROUND: [ALIAS_WIKIMED],
    LANE_TERMINOLOGY: [ALIAS_TERMINOLOGY],
    LANE_CLINICAL_TRIALS: [ALIAS_CLINICAL_TRIALS],
}

# Backward-compatible alias used elsewhere in the repo.
ALIAS_BY_LANE = LANE_TO_ALIASES

INDEX_ALIASES = [
    ALIAS_GUIDELINES_AU,
    ALIAS_GUIDELINES_INTL,
    ALIAS_MEDICINE_AU,
    ALIAS_MEDICINE_INTL,
    ALIAS_PUBMED,
    ALIAS_PMC,
    ALIAS_WIKIMED,
    ALIAS_TERMINOLOGY,
    ALIAS_CLINICAL_TRIALS,
]

SOURCE_TO_LANE: dict[str, str] = {
    SOURCE_GUIDELINES_AU: LANE_AU_GUIDELINES,
    SOURCE_GUIDELINES_INTL: LANE_INTL_GUIDELINES,
    SOURCE_MEDICINE_AU: LANE_MEDICINES,
    SOURCE_MEDICINE_INTL: LANE_MEDICINES,
    SOURCE_PUBMED: LANE_LITERATURE,
    SOURCE_PMC: LANE_LITERATURE,
    SOURCE_WIKIMED: LANE_BACKGROUND,
    SOURCE_RXNORM: LANE_TERMINOLOGY,
    SOURCE_MESH: LANE_TERMINOLOGY,
    SOURCE_CLINICALTRIALS: LANE_CLINICAL_TRIALS,
}

SOURCE_TO_ALIAS: dict[str, str] = {
    SOURCE_GUIDELINES_AU: ALIAS_GUIDELINES_AU,
    SOURCE_GUIDELINES_INTL: ALIAS_GUIDELINES_INTL,
    SOURCE_MEDICINE_AU: ALIAS_MEDICINE_AU,
    SOURCE_MEDICINE_INTL: ALIAS_MEDICINE_INTL,
    SOURCE_PUBMED: ALIAS_PUBMED,
    SOURCE_PMC: ALIAS_PMC,
    SOURCE_WIKIMED: ALIAS_WIKIMED,
    SOURCE_RXNORM: ALIAS_TERMINOLOGY,
    SOURCE_MESH: ALIAS_TERMINOLOGY,
    SOURCE_CLINICALTRIALS: ALIAS_CLINICAL_TRIALS,
}

TIER_LABELS: dict[int, str] = {
    1: "Australian government guidance / TGA / current AU clinical guidelines",
    2: "WHO / NICE / reputable national guidelines / official international medicine labels",
    3: "Systematic reviews / meta-analyses / evidence syntheses",
    4: "RCTs / cohort studies / peer-reviewed clinical research / trial results",
    5: "MDWiki / general reference / trial registrations without results",
}

DEFAULT_SOURCE_AUTHORITY: dict[str, int] = {
    SOURCE_GUIDELINES_AU: TIER_AU_GUIDANCE,
    SOURCE_MEDICINE_AU: TIER_AU_GUIDANCE,
    SOURCE_GUIDELINES_INTL: TIER_INTL_GUIDANCE,
    SOURCE_MEDICINE_INTL: TIER_INTL_GUIDANCE,
    SOURCE_PUBMED: TIER_PRIMARY_RESEARCH,
    SOURCE_PMC: TIER_PRIMARY_RESEARCH,
    SOURCE_RXNORM: TIER_BACKGROUND,
    SOURCE_MESH: TIER_BACKGROUND,
    SOURCE_WIKIMED: TIER_BACKGROUND,
    SOURCE_CLINICALTRIALS: TIER_PRIMARY_RESEARCH,
}

DEFAULT_SOURCE_TYPES: dict[str, str] = {
    SOURCE_WIKIMED: "encyclopedia",
    SOURCE_GUIDELINES_AU: "clinical_guideline",
    SOURCE_GUIDELINES_INTL: "clinical_guideline",
    SOURCE_MEDICINE_AU: "medicine_label",
    SOURCE_MEDICINE_INTL: "medicine_label",
    SOURCE_PUBMED: "literature",
    SOURCE_PMC: "full_text",
    SOURCE_RXNORM: "terminology",
    SOURCE_MESH: "terminology",
    SOURCE_CLINICALTRIALS: "trial_registry",
}

JURISDICTION_ALIASES: dict[str, str] = {
    "au": "AU",
    "australia": "AU",
    "australian": "AU",
    "us": "US",
    "usa": "US",
    "united states": "US",
    "uk": "UK",
    "gb": "UK",
    "international": "international",
    "intl": "international",
    "global": "international",
}

SOURCE_DEFAULTS: dict[str, dict[str, object]] = {
    SOURCE_WIKIMED: {
        "name": "MDWiki / WikiMed",
        "organisation": "Wiki Project Med Foundation",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_WIKIMED],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_WIKIMED],
        "licence": "CC BY-SA",
        "lane": LANE_BACKGROUND,
        "alias": ALIAS_WIKIMED,
    },
    SOURCE_GUIDELINES_AU: {
        "name": "Australian Clinical Guidelines",
        "organisation": "Australian Health Authorities",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_GUIDELINES_AU],
        "jurisdiction": "AU",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_GUIDELINES_AU],
        "licence": "varies",
        "lane": LANE_AU_GUIDELINES,
        "alias": ALIAS_GUIDELINES_AU,
    },
    SOURCE_GUIDELINES_INTL: {
        "name": "International Clinical Guidelines",
        "organisation": "National / WHO / NICE",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_GUIDELINES_INTL],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_GUIDELINES_INTL],
        "licence": "varies",
        "lane": LANE_INTL_GUIDELINES,
        "alias": ALIAS_GUIDELINES_INTL,
    },
    SOURCE_MEDICINE_AU: {
        "name": "Australian Medicine Information",
        "organisation": "TGA / local",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_MEDICINE_AU],
        "jurisdiction": "AU",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_MEDICINE_AU],
        "licence": "varies",
        "lane": LANE_MEDICINES,
        "alias": ALIAS_MEDICINE_AU,
    },
    SOURCE_MEDICINE_INTL: {
        "name": "International Medicine Information",
        "organisation": "DailyMed / FDA",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_MEDICINE_INTL],
        "jurisdiction": "US",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_MEDICINE_INTL],
        "licence": "public domain / varies",
        "lane": LANE_MEDICINES,
        "alias": ALIAS_MEDICINE_INTL,
    },
    SOURCE_PUBMED: {
        "name": "PubMed",
        "organisation": "NCBI / NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_PUBMED],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_PUBMED],
        "licence": "metadata terms of use",
        "lane": LANE_LITERATURE,
        "alias": ALIAS_PUBMED,
    },
    SOURCE_PMC: {
        "name": "PubMed Central",
        "organisation": "NCBI / NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_PMC],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_PMC],
        "licence": "per-article",
        "lane": LANE_LITERATURE,
        "alias": ALIAS_PMC,
    },
    SOURCE_RXNORM: {
        "name": "RxNorm",
        "organisation": "NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_RXNORM],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_RXNORM],
        "licence": "UMLS / RxNorm terms",
        "lane": LANE_TERMINOLOGY,
        "alias": ALIAS_TERMINOLOGY,
    },
    SOURCE_MESH: {
        "name": "MeSH",
        "organisation": "NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_MESH],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_MESH],
        "licence": "UMLS / MeSH terms",
        "lane": LANE_TERMINOLOGY,
        "alias": ALIAS_TERMINOLOGY,
    },
    SOURCE_CLINICALTRIALS: {
        "name": "ClinicalTrials.gov",
        "organisation": "NIH / NLM",
        "source_type": DEFAULT_SOURCE_TYPES[SOURCE_CLINICALTRIALS],
        "jurisdiction": "international",
        "authority_tier": DEFAULT_SOURCE_AUTHORITY[SOURCE_CLINICALTRIALS],
        "licence": "public data",
        "lane": LANE_CLINICAL_TRIALS,
        "alias": ALIAS_CLINICAL_TRIALS,
    },
}


@dataclass(frozen=True)
class AuthorityTier:
    tier: int
    label: str


@dataclass(frozen=True)
class LanePriority:
    lane: str
    prefer_jurisdiction: str | None = None


def normalize_jurisdiction(value: str | None, default: str = "AU") -> str:
    if not value or not value.strip():
        return default
    key = value.strip().lower()
    return JURISDICTION_ALIASES.get(key, value.strip().upper())


def get_authority_tier(source_id: str, override: int | None = None) -> int:
    if override is not None:
        return max(1, min(5, override))
    return DEFAULT_SOURCE_AUTHORITY.get(source_id, TIER_BACKGROUND)


def is_official_medicine_source(source_id: str) -> bool:
    return source_id in {SOURCE_MEDICINE_AU, SOURCE_MEDICINE_INTL}


def is_guideline_source(source_id: str) -> bool:
    return source_id in {SOURCE_GUIDELINES_AU, SOURCE_GUIDELINES_INTL}


def is_background_only_source(source_id: str) -> bool:
    return source_id == SOURCE_WIKIMED


def jurisdiction_priority(source_jurisdiction: str, query_jurisdiction: str) -> int:
    """Lower score = higher priority for the query jurisdiction."""
    src = normalize_jurisdiction(source_jurisdiction, "international")
    qry = normalize_jurisdiction(query_jurisdiction, "AU")
    if src == qry:
        return 0
    if src == "international":
        return 1
    return 2


def lane_for_source(source_id: str) -> str:
    return SOURCE_TO_LANE.get(source_id, LANE_BACKGROUND)


def alias_for_source(source_id: str, jurisdiction: str | None = None) -> str:
    if source_id in {SOURCE_MEDICINE_AU, SOURCE_MEDICINE_INTL} and jurisdiction:
        prefs = medicine_alias_preference(jurisdiction)
        return prefs[0] if source_id == SOURCE_MEDICINE_AU else prefs[-1]
    return SOURCE_TO_ALIAS.get(source_id, ALIAS_WIKIMED)


def medicine_alias_preference(jurisdiction: str) -> list[str]:
    if jurisdiction.upper() == "AU":
        return [ALIAS_MEDICINE_AU, ALIAS_MEDICINE_INTL]
    return [ALIAS_MEDICINE_INTL, ALIAS_MEDICINE_AU]


def lanes_for_mode(mode: str, jurisdiction: str = "AU", include_background: bool = True) -> list[str]:
    """Select retrieval lanes for a query mode.

    MDWiki / background is always included so general encyclopaedic context is
    available alongside higher-authority lanes. Guidelines and medicines still
    outrank it during synthesis via authority tiers.
    """
    mapping: dict[str, list[str]] = {
        "general_explanation": [LANE_BACKGROUND, LANE_AU_GUIDELINES, LANE_INTL_GUIDELINES],
        "symptoms": [LANE_AU_GUIDELINES, LANE_INTL_GUIDELINES, LANE_BACKGROUND, LANE_LITERATURE],
        "diagnostic": [LANE_AU_GUIDELINES, LANE_INTL_GUIDELINES, LANE_BACKGROUND, LANE_LITERATURE],
        "treatment": [LANE_AU_GUIDELINES, LANE_INTL_GUIDELINES, LANE_BACKGROUND, LANE_LITERATURE],
        "medicine": [LANE_MEDICINES, LANE_AU_GUIDELINES, LANE_BACKGROUND],
        "contraindication": [LANE_MEDICINES, LANE_BACKGROUND],
        "dosing": [LANE_MEDICINES, LANE_AU_GUIDELINES, LANE_INTL_GUIDELINES, LANE_BACKGROUND],
        "evidence_review": [LANE_LITERATURE, LANE_AU_GUIDELINES, LANE_INTL_GUIDELINES, LANE_BACKGROUND],
        "clinical_trial": [LANE_CLINICAL_TRIALS, LANE_LITERATURE, LANE_BACKGROUND],
        "terminology": [LANE_TERMINOLOGY, LANE_BACKGROUND],
    }
    lanes = list(mapping.get(mode, [LANE_BACKGROUND, LANE_AU_GUIDELINES, LANE_INTL_GUIDELINES]))
    # MDWiki is mandatory for every query (background lane).
    if LANE_BACKGROUND not in lanes:
        lanes.append(LANE_BACKGROUND)
    if jurisdiction.upper() != "AU":
        if LANE_INTL_GUIDELINES in lanes and LANE_AU_GUIDELINES in lanes:
            lanes.remove(LANE_INTL_GUIDELINES)
            idx = lanes.index(LANE_AU_GUIDELINES)
            lanes.insert(idx, LANE_INTL_GUIDELINES)
    seen: set[str] = set()
    ordered: list[str] = []
    for lane in lanes:
        if lane not in seen:
            seen.add(lane)
            ordered.append(lane)
    return ordered
