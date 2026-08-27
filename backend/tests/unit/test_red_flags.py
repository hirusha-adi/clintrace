"""Unit tests for emergency red-flag detection."""

from __future__ import annotations

from app.safety.red_flags import detect_red_flags


def test_crushing_chest_pain_escalates() -> None:
    result = detect_red_flags("Patient reports crushing chest pain radiating to the arm.")
    assert result.escalate is True
    assert "chest_pain_acs" in result.rule_ids
    assert any("emergency" in msg.lower() for msg in result.messages)


def test_vague_headache_does_not_escalate() -> None:
    result = detect_red_flags("I have had a mild headache for two days.")
    assert result.escalate is False
    assert result.rule_ids == []
    assert result.messages == []
