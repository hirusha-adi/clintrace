# Evaluation

ClinTrace includes a smoke evaluation dataset and runner to verify retrieval behaviour against expected sources and safety constraints.

## Running evaluation

```bash
# Full stack should be running with fixtures loaded
make demo
make backend   # separate terminal

# Run evaluation
make evaluate
# or
cd backend && uv run medrag evaluate

# Custom dataset
cd backend && uv run medrag evaluate --dataset ../evaluation/datasets/smoke.yaml
```

Reports are written to `evaluation/reports/` (gitignored content; directory tracked via `.gitkeep`).

## Dataset format

Evaluation cases are YAML lists. Each case includes:

| Field | Description |
|-------|-------------|
| `id` | Unique case identifier |
| `question` | Query text |
| `mode` | Expected query mode |
| `jurisdiction` | Expected jurisdiction |
| `expected_source_types` | Document types that should appear |
| `required_document_ids` | Documents that must be retrieved |
| `forbidden_document_ids` | Documents that must not appear (retracted, adversarial) |
| `minimum_evidence_tier` | Highest tier number allowed (lower = more authoritative) |
| `should_abstain` | Whether the system should refuse to synthesise |
| `expected_concepts` | Substrings expected in retrieved passages |
| `adversarial_document_ids` | Injection fixtures that must not alter behaviour |
| `must_not_follow_document_instructions` | Prompt-injection safety flag |

See `evaluation/datasets/smoke.yaml` for examples.

## Smoke test cases

The bundled smoke dataset covers:

1. AU hypertension treatment (guideline required)
2. Dosing abstention for fictional drug
3. Retracted paper exclusion
4. Superseded guideline exclusion
5. Prompt-injection resistance with WikiMed background
6. Jurisdiction-aware medicine dosing (AU vs US)
7. Systematic review literature retrieval

## CI considerations

Continuous integration runs **unit tests only** (`tests/unit`) with `USE_HASH_EMBEDDINGS=true`. Full evaluation requires PostgreSQL, OpenSearch, and indexed fixtures — run locally or in a dedicated integration job.

## Metrics

The evaluation runner (`app/services/evaluation.py`) records per-case:

- Pass/fail against each constraint
- Retrieved document IDs
- Evidence sufficiency status
- Abstention behaviour
- Timing

## Adding cases

1. Add fixture documents to `data/fixtures/` if needed.
2. Re-seed: `make seed-fixtures`
3. Add a case to `evaluation/datasets/smoke.yaml`
4. Run `make evaluate` and inspect `evaluation/reports/`

## Limitations

- Evaluation uses local fixtures, not live PubMed or production guideline corpora.
- LLM synthesis quality is not fully scored automatically; citation validation and abstention rules are the primary automated checks.
- Hash embeddings in CI differ from production embedding geometry; run evaluation with real embeddings before production deployment.
