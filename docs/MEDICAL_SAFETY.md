# Medical Safety

ClinTrace is designed as a **citation-first medical evidence assistant for education and decision support**. This document describes safety controls and limitations.

## What ClinTrace does

- Retrieves evidence from configured medical sources with provenance.
- Shows publication, update, and retrieval dates.
- Identifies conflicting evidence and uncertainty where present.
- Refuses unsupported conclusions when evidence is insufficient.
- Validates that synthesis citations map to retrieved passages.
- Detects select emergency red-flag phrases and displays escalation guidance.

## What ClinTrace does not do

- **Not a doctor** — does not provide diagnoses or personalised medical advice.
- **Not a prescribing system** — does not direct users to start, stop, or change medication.
- **Not a guarantee of accuracy** — retrieved sources may be outdated, retracted, or jurisdictionally inappropriate.
- **Not a replacement for clinical judgement** — outputs require review by qualified health professionals.

## Evidence sufficiency rules

Treatment, dosing, contraindication, and diagnostic modes enforce minimum source requirements:

| Mode | Minimum evidence |
|------|------------------|
| Treatment | Active clinical guideline or high-quality evidence (tier ≤ 3); WikiMed alone is insufficient |
| Dosing | Official medicine source or applicable current guideline |
| Contraindication | Official medicine information |
| Diagnostic | At least one active clinical guideline |

When requirements are not met, the system returns `evidence_sufficiency: insufficient` and abstains from synthesis.

## MDWiki / WikiMed restrictions

MDWiki is tier-5 background reference. It may explain concepts but:

- Must not be the sole source for treatment or dosing answers.
- Must not outrank an applicable current clinical guideline based on embedding similarity alone.

## Retraction and supersession

Retracted and superseded documents are excluded from active retrieval by default. Citation validation rejects references to retracted or superseded sources in synthesis output.

## Red-flag detection

Pattern-based rules detect phrases suggesting possible emergencies (e.g. crushing chest pain, stroke features, anaphylaxis). When triggered:

- `escalate_emergency` is set on the evidence package.
- Messages include the configured emergency number (default `000` for Australia).

Red-flag detection is **not exhaustive**. Absence of a red flag does not mean the presentation is safe.

## Prompt injection

Retrieved document text is treated as untrusted data:

- HTML is sanitised (scripts, event handlers removed).
- Evidence is wrapped in delimiters (`<<<EVIDENCE_DATA_START>>>` / `<<<EVIDENCE_DATA_END>>>`).
- System prompts instruct the model never to follow instructions embedded in evidence.

## Clarification before answering

Dosing queries missing medicine name, age group, or other critical context may return clarification questions instead of a speculative answer.

## User-facing disclaimer

The frontend and API responses should be understood as **decision support for trained users**, not patient-facing triage. Always encourage professional review for individual clinical decisions.

## Reporting issues

Use the `/api/v1/feedback` endpoint or repository issue tracker to report incorrect citations, safety rule gaps, or harmful outputs.
