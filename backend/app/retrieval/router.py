from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.authority import lanes_for_mode, normalize_jurisdiction
from app.core.config import Settings, get_settings
from app.schemas.evidence import QueryEntities

QueryMode = str

MODE_GENERAL: QueryMode = "general_explanation"
MODE_SYMPTOMS: QueryMode = "symptoms"
MODE_DIAGNOSTIC: QueryMode = "diagnostic"
MODE_TREATMENT: QueryMode = "treatment"
MODE_MEDICINE: QueryMode = "medicine"
MODE_CONTRAINDICATION: QueryMode = "contraindication"
MODE_DOSING: QueryMode = "dosing"
MODE_EVIDENCE_REVIEW: QueryMode = "evidence_review"
MODE_CLINICAL_TRIAL: QueryMode = "clinical_trial"
MODE_TERMINOLOGY: QueryMode = "terminology"

ALL_MODES = {
    MODE_GENERAL,
    MODE_SYMPTOMS,
    MODE_DIAGNOSTIC,
    MODE_TREATMENT,
    MODE_MEDICINE,
    MODE_CONTRAINDICATION,
    MODE_DOSING,
    MODE_EVIDENCE_REVIEW,
    MODE_CLINICAL_TRIAL,
    MODE_TERMINOLOGY,
}

MEDICINE_PATTERN = re.compile(
    r"\b(?:metformin|paracetamol|acetaminophen|ibuprofen|aspirin|amoxicillin|"
    r"atorvastatin|omeprazole|salbutamol|insulin|warfarin|prednisolone|"
    r"sertraline|fluoxetine|amlodipine|losartan|levothyroxine|ramipril|apixaban)\b",
    re.IGNORECASE,
)

DOSE_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|mL|units?|iu|tablets?|capsules?)\b",
    re.IGNORECASE,
)

POPULATION_PATTERNS = {
    "pregnancy": re.compile(r"\b(pregnant|pregnancy|gestation|trimester)\b", re.IGNORECASE),
    "lactation": re.compile(r"\b(breastfeed|breastfeeding|lactation|nursing)\b", re.IGNORECASE),
    "paediatric": re.compile(
        r"\b(child|children|paediatric|pediatric|infant|neonate|adolescent)\b", re.IGNORECASE
    ),
    "elderly": re.compile(r"\b(elderly|geriatric|older adult)\b", re.IGNORECASE),
}

MODE_KEYWORDS: list[tuple[QueryMode, re.Pattern[str]]] = [
    (MODE_DOSING, re.compile(r"\b(dose|dosing|dosage|how much|mg/kg|titration)\b", re.IGNORECASE)),
    (
        MODE_CONTRAINDICATION,
        re.compile(
            r"\b(contraindicat|interaction|interact|avoid with|not recommended with)\b", re.IGNORECASE
        ),
    ),
    (
        MODE_CLINICAL_TRIAL,
        re.compile(r"\b(clinical trial|nct\d+|ongoing research|recruiting trial)\b", re.IGNORECASE),
    ),
    (
        MODE_EVIDENCE_REVIEW,
        re.compile(r"\b(systematic review|meta-analysis|evidence review|cochrane|rct)\b", re.IGNORECASE),
    ),
    (
        MODE_TERMINOLOGY,
        re.compile(r"\b(what does .+ mean|definition of|terminology|mesh term|rxnorm)\b", re.IGNORECASE),
    ),
    (MODE_DIAGNOSTIC, re.compile(r"\b(diagnos|differential|workup|investigation|criteria for)\b", re.IGNORECASE)),
    (MODE_TREATMENT, re.compile(r"\b(treat|management|therapy|first line|guideline recommends)\b", re.IGNORECASE)),
    (MODE_SYMPTOMS, re.compile(r"\b(symptom|signs of|presenting with|causes of)\b", re.IGNORECASE)),
    (MODE_MEDICINE, re.compile(r"\b(drug|medicine|medication|tablet|capsule|brand name)\b", re.IGNORECASE)),
]

CONDITION_HINTS = [
    "hypertension",
    "diabetes",
    "asthma",
    "copd",
    "heart failure",
    "pneumonia",
    "depression",
    "anxiety",
    "migraine",
    "stroke",
    "sepsis",
]


@dataclass
class RouteResult:
    mode: QueryMode
    jurisdiction: str
    entities: QueryEntities = field(default_factory=QueryEntities)
    lanes: list[str] = field(default_factory=list)
    clarification_required: bool = False
    clarification_questions: list[str] = field(default_factory=list)
    confidence: str = "rule_based"


def extract_entities(query: str) -> QueryEntities:
    entities = QueryEntities()
    lower = query.lower()

    for name, pattern in POPULATION_PATTERNS.items():
        if pattern.search(query):
            entities.population[name] = True

    entities.medicines = sorted({m.lower() for m in MEDICINE_PATTERN.findall(query)})

    for condition in CONDITION_HINTS:
        if condition in lower:
            entities.conditions.append(condition)

    symptom_hits = re.findall(
        r"\b(pain|fever|cough|rash|nausea|vomiting|headache|dyspnoea|dyspnea)\b", lower
    )
    entities.symptoms = sorted(set(symptom_hits))

    if DOSE_PATTERN.search(query):
        entities.raw["dose_mentioned"] = True

    age_match = re.search(r"\b(\d{1,3})\s*(?:year|yr|yo|month|week)s?\s*old\b", lower)
    if age_match:
        entities.age_group = age_match.group(0)

    if re.search(r"\b(male|female|man|woman)\b", lower):
        entities.sex = "specified"

    return entities


def classify_mode(query: str, requested_mode: str = "auto") -> QueryMode:
    if requested_mode != "auto" and requested_mode in ALL_MODES:
        return requested_mode

    scores: dict[QueryMode, int] = dict.fromkeys(ALL_MODES, 0)
    for mode, pattern in MODE_KEYWORDS:
        if pattern.search(query):
            scores[mode] += 2

    if MEDICINE_PATTERN.search(query):
        scores[MODE_MEDICINE] += 1
    if DOSE_PATTERN.search(query):
        scores[MODE_DOSING] += 2

    best_mode = max(scores, key=lambda m: scores[m])
    if scores[best_mode] == 0:
        return MODE_GENERAL
    return best_mode


def _dosing_clarifications(query: str, entities: QueryEntities) -> list[str]:
    questions: list[str] = []
    if not entities.medicines and not re.search(r"\b(medicine|drug|medication)\b", query, re.IGNORECASE):
        questions.append("Which medicine or active ingredient are you asking about?")
    if not entities.age_group and not entities.population:
        questions.append("What is the patient's age or relevant population (e.g. adult, child, elderly)?")
    if "pregnancy" not in entities.population and re.search(r"\b(pregnan|lactat)\b", query, re.IGNORECASE):
        questions.append("Is the patient pregnant or breastfeeding?")
    if not entities.raw.get("dose_mentioned") and "adjust" in query.lower():
        questions.append("What dose or formulation is currently being used?")
    return questions


def route_query(
    query: str,
    mode: str = "auto",
    jurisdiction: str | None = None,
    include_background: bool = True,
    settings: Settings | None = None,
) -> RouteResult:
    settings = settings or get_settings()
    resolved_jurisdiction = normalize_jurisdiction(jurisdiction, settings.default_jurisdiction)
    entities = extract_entities(query)
    resolved_mode = classify_mode(query, mode)
    selected_lanes = lanes_for_mode(resolved_mode, resolved_jurisdiction, include_background=True)
    # Always search MDWiki / background regardless of caller flags.
    from app.core.authority import LANE_BACKGROUND

    if LANE_BACKGROUND not in selected_lanes:
        selected_lanes = [*selected_lanes, LANE_BACKGROUND]

    clarification_questions: list[str] = []
    if resolved_mode == MODE_DOSING:
        clarification_questions = _dosing_clarifications(query, entities)

    return RouteResult(
        mode=resolved_mode,
        jurisdiction=resolved_jurisdiction,
        entities=entities,
        lanes=selected_lanes,
        clarification_required=bool(clarification_questions),
        clarification_questions=clarification_questions,
    )


def classify_query(query: str, jurisdiction: str = "AU", mode: str = "auto") -> RouteResult:
    """Backward-compatible alias."""
    return route_query(query, mode=mode, jurisdiction=jurisdiction)
