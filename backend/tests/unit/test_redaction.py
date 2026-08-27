"""Unit tests for PII redaction."""

from __future__ import annotations

from app.safety.redaction import redact_pii


def test_redacts_email() -> None:
    text = "Contact the patient at jane.doe@example.org for follow-up."
    result = redact_pii(text)
    assert "[REDACTED_EMAIL]" in result.text
    assert "jane.doe@example.org" not in result.text
    assert "email" in result.redaction_types


def test_redacts_australian_phone() -> None:
    text = "Callback number is 0412 345 678."
    result = redact_pii(text)
    assert "[REDACTED_PHONE]" in result.text
    assert "0412 345 678" not in result.text
    assert "phone" in result.redaction_types


def test_redacts_medicare_like_number() -> None:
    text = "Medicare number 1234 56789 0 on file."
    result = redact_pii(text)
    assert "[REDACTED_MEDICARE]" in result.text
    assert "1234 56789 0" not in result.text
    assert "medicare_like" in result.redaction_types


def test_no_redaction_for_clean_clinical_query() -> None:
    text = "What is first-line treatment for hypertension?"
    result = redact_pii(text)
    assert result.text == text
    assert result.redacted is False
