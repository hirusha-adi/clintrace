# Privacy

ClinTrace is built for environments where medical questions may contain sensitive information. This document describes privacy controls and their limits.

## Default posture

- **Local-first** — embeddings and optional generation run on your machine by default.
- **No external query logging** — `QUERY_LOGGING_ENABLED=false` by default.
- **No telemetry** — the application does not phone home.
- **Optional external APIs** — PubMed/PMC/ClinicalTrials adapters are disabled by default and require explicit configuration.

## PII redaction

When `REDACT_PII=true` (default), user queries are passed through a pattern-based redactor before logging or external literature searches.

Detected patterns include:

- Email addresses
- Australian phone numbers
- Medicare-like numbers (`XXXX XXXXX X`)
- Medical record numbers (MRN/UR labels)
- Labelled patient names (`Patient: Jane Smith`)
- Street addresses
- Labelled dates of birth
- Exact dates (only when other PII was already detected)

Redacted placeholders: `[REDACTED_EMAIL]`, `[REDACTED_PHONE]`, etc.

### Limitations

The redactor is **not** a compliance-grade de-identification tool. It will miss:

- Unlabelled names and nicknames
- Misspellings and non-standard formats
- Indirect identifiers in free-text narratives
- Non-Australian phone/ID formats

Do not rely on redaction alone for HIPAA, APP, or GDPR compliance. See `app/safety/redaction.py` module docstring.

## Query logging

When `QUERY_LOGGING_ENABLED=true`, redacted queries may be stored in PostgreSQL for audit and evaluation. Full raw queries are not logged by default.

Enable only in controlled environments with appropriate access controls.

## Debug mode

`DEBUG_MODE=true` may include additional diagnostic detail in responses and logs. Keep disabled in production or shared deployments.

## Patient context

The API accepts optional `patient_context` JSON for routing hints. This data:

- Is not sent to external APIs by default.
- Should not contain identifiable information unless the deployment is appropriately secured.
- Is processed in memory for the request lifecycle unless query logging is enabled.

## Data residency

All indexed medical content and metadata remain on your infrastructure (PostgreSQL + OpenSearch volumes). Backup and access control are the operator's responsibility.

## External API use

If you enable PubMed or other NCBI APIs:

- Configure `NCBI_EMAIL` and optionally `NCBI_API_KEY`.
- Redacted queries are used where the redaction service is invoked before the HTTP request.
- Review NCBI terms of use for automated access.

## Recommendations for operators

1. Run ClinTrace bound to `127.0.0.1` unless explicitly exposing to a trusted network.
2. Set `REQUIRE_API_KEY=true` and a strong `API_KEY` for any non-local deployment.
3. Keep `QUERY_LOGGING_ENABLED=false` unless you have a documented retention policy.
4. Encrypt PostgreSQL and OpenSearch volumes at rest where required by policy.
5. Train users not to paste identifiable patient details into queries.
