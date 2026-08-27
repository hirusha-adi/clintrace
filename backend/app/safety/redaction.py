"""PII redaction for user queries before logging or retrieval.

Limitations
-----------
- Pattern-based only; will miss uncommon name forms, misspellings, and narratives
  that do not match high-risk identifier patterns.
- Not a compliance-grade de-identification tool.
- Bare dates are redacted only when other PII was already detected.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(r"\b(?:\+?61|0)(?:\s?-?\d){8,10}\b")
_DOB = re.compile(
    r"\b(?:dob|date of birth|born)\s*[:\-]?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
    re.I,
)
_DATE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")
_MEDICARE = re.compile(r"\b\d{4}\s?\d{5}\s?\d{1}\b")
_MRN = re.compile(r"\b(?:MRN|medical record(?: number)?|UR)\s*[:#]?\s*[A-Za-z0-9-]{4,}\b", re.I)
_ADDRESS = re.compile(
    r"\b\d{1,5}\s+[A-Za-z]+(?:\s+[A-Za-z]+)?\s+"
    r"(?:St|Street|Rd|Road|Ave|Avenue|Dr|Drive|Cres|Crescent|Blvd|Lane|Ln)\b",
    re.I,
)
_NAME_LABEL = re.compile(r"\b(?:patient|name)\s*[:\-]\s*[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b")


@dataclass
class RedactionResult:
    text: str
    redaction_types: list[str] = field(default_factory=list)

    @property
    def redactions(self) -> list[str]:
        return self.redaction_types

    @property
    def redacted(self) -> bool:
        return bool(self.redaction_types)


def redact_pii(text: str) -> RedactionResult:
    if not text:
        return RedactionResult(text="")
    out = text
    found: list[str] = []

    def _sub(pattern: re.Pattern[str], label: str, replacement: str) -> None:
        nonlocal out
        if pattern.search(out):
            found.append(label)
            out = pattern.sub(replacement, out)

    _sub(_EMAIL, "email", "[REDACTED_EMAIL]")
    _sub(_PHONE, "phone", "[REDACTED_PHONE]")
    _sub(_DOB, "date_of_birth", "[REDACTED_DOB]")
    _sub(_MEDICARE, "medicare_like", "[REDACTED_MEDICARE]")
    _sub(_MRN, "mrn", "[REDACTED_MRN]")
    _sub(_ADDRESS, "address", "[REDACTED_ADDRESS]")
    _sub(_NAME_LABEL, "name", "[REDACTED_NAME]")
    if found and _DATE.search(out):
        found.append("exact_date")
        out = _DATE.sub("[REDACTED_DATE]", out)
    return RedactionResult(text=out, redaction_types=sorted(set(found)))
