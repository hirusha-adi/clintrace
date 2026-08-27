# Security

Security controls implemented in ClinTrace and recommended deployment practices.

## Application controls

### API authentication

- `REQUIRE_API_KEY=false` by default for local development.
- Set `REQUIRE_API_KEY=true` and `API_KEY=<secret>` for shared or networked deployments.
- API key is checked via the `verify_api_key_if_required` dependency on protected routes.

### Path validation

Local ingest paths must resolve under `PERMITTED_INGEST_DIRS`. Symlink escapes and absolute paths outside permitted roots are rejected (`app.core.security.resolve_permitted_path`).

### Input limits

- Query length capped at 8000 characters (Pydantic schema).
- No arbitrary SQL or OpenSearch query passthrough from user input.

### HTML and prompt injection

- Bleach + BeautifulSoup sanitisation removes scripts, styles, and event-handler attributes.
- Evidence passages are wrapped in explicit delimiters for LLM prompts.
- Instruction-like patterns in untrusted text may be filtered.

### Citation validation

Synthesis output is validated against the evidence package. Invented citation IDs, retracted sources, and mapping mismatches cause validation failure.

### CORS

Restricted to origins listed in `CORS_ORIGINS` (default: local Vite dev server).

### Logging

- Structured JSON logging with request IDs.
- Secret redaction in log configuration.
- Full medical questions are not logged by default.

## Infrastructure

### Docker Compose defaults

- PostgreSQL and OpenSearch bind to `127.0.0.1` only.
- OpenSearch security plugin disabled for local dev — **do not expose port 9200 to untrusted networks without enabling security**.

### Network binding

- API: `BIND_HOST=127.0.0.1`
- Frontend dev server: `127.0.0.1:5173`

## Dependency security

- Python dependencies managed with `uv` and lockfile (`backend/uv.lock`).
- Frontend dependencies via `package-lock.json`.
- CI runs unit tests and type checks; no automatic dataset downloads.

## Safe error messages

API errors return generic messages to clients; stack traces appear only in server logs when debug is enabled.

## Prohibited patterns

The codebase avoids:

- `eval()` on user input
- Shell command construction from user-supplied strings
- Unparameterised SQL

## Pre-commit and linting

Ruff is configured for the backend (`.pre-commit-config.yaml`). Run:

```bash
make lint
pre-commit run --all-files
```

## Reporting vulnerabilities

Report security issues privately to the repository maintainers. Do not commit credentials, API keys, or proprietary medical content.

See also `docs/THREAT_MODEL.md` for adversarial scenarios.
