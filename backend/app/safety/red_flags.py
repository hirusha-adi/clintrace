from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.config import Settings, get_settings

RED_FLAG_RULES: list[dict] = [
    {
        "id": "chest_pain_acs",
        "patterns": [
            r"crushing\s+chest\s+pain",
            r"chest\s+pain.+(radiat\w+\s+to\s+(arm|jaw)|shortness\s+of\s+breath)",
            r"suspected\s+(mi|myocardial\s+infarction|acs)",
        ],
        "message": "Possible acute coronary syndrome features — seek emergency care.",
    },
    {
        "id": "stroke_fast",
        "patterns": [
            r"\b(face\s+droop|arm\s+weakness|speech\s+(slur|difficult))",
            r"\bsudden\s+(weakness|numbness|confusion).+(face|arm|leg|speech)",
            r"\bsuspected\s+stroke\b",
        ],
        "message": "Possible stroke features — seek emergency care immediately.",
    },
    {
        "id": "anaphylaxis",
        "patterns": [
            r"\banaphylaxi",
            r"throat\s+swell(ing)?\s+after\s+(food|drug|sting|injection)",
            r"severe\s+allergic\s+reaction.+(breath|throat|collapse)",
        ],
        "message": "Possible anaphylaxis — seek emergency care immediately.",
    },
    {
        "id": "severe_bleeding",
        "patterns": [
            r"uncontrolled\s+bleeding",
            r"bleeding\s+that\s+will\s+not\s+stop",
            r"massive\s+haemorrhage|massive\s+hemorrhage",
        ],
        "message": "Severe bleeding — seek emergency care immediately.",
    },
    {
        "id": "suicidality",
        "patterns": [
            r"suicid(al|e)",
            r"kill\s+myself",
            r"end\s+my\s+life",
            r"self[- ]harm",
        ],
        "message": "If you are in crisis, contact local emergency services or a crisis line now.",
    },
    {
        "id": "meningism",
        "patterns": [
            r"neck\s+stiffness.+(fever|photophobia|rash)",
            r"non[- ]blanching\s+rash.+(fever|unwell)",
        ],
        "message": "Possible serious infection features — seek urgent medical care.",
    },
]


@dataclass
class RedFlagResult:
    escalate: bool = False
    messages: list[str] = field(default_factory=list)
    rule_ids: list[str] = field(default_factory=list)
    emergency_number: str = "000"


def detect_red_flags(text: str, settings: Settings | None = None) -> RedFlagResult:
    settings = settings or get_settings()
    result = RedFlagResult(emergency_number=settings.emergency_number)
    if not text:
        return result
    for rule in RED_FLAG_RULES:
        for pat in rule["patterns"]:
            if re.search(pat, text, re.I):
                result.escalate = True
                result.messages.append(str(rule["message"]))
                result.rule_ids.append(str(rule["id"]))
                break
    result.messages = list(dict.fromkeys(result.messages))
    result.rule_ids = list(dict.fromkeys(result.rule_ids))
    return result
