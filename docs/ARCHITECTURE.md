# ClinTrace Architecture

ClinTrace is a **local-first, citation-first medical evidence retrieval and summarisation system**. It ingests permitted medical sources, indexes them in separate retrieval lanes, retrieves evidence dynamically, and exposes results through a web UI, REST API, and MCP server.

## Design principles

- **Separate retrieval lanes** — guidelines, medicines, literature, background (WikiMed), terminology, and clinical trials each have distinct OpenSearch indices/aliases. Treatment and dosing questions must not be answered from MDWiki alone.
- **Authority-aware fusion** — BM25 and dense-vector results are fused with reciprocal rank fusion (RRF), then re-ranked using source tier, jurisdiction, and freshness rules.
- **Citation-first output** — every material claim must map to retrieved passages with stable citation IDs (`S1`, `S2`, …).
- **Local by default** — embeddings and optional generation run locally (Ollama or OpenAI-compatible endpoints). No patient data is sent to external APIs by default.
- **Retrieval-only mode** — the system remains useful when no generative model is configured.

## High-level components

```text
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│  Frontend   │────▶│  FastAPI     │────▶│ QueryService    │
│  (React)    │     │  REST API    │     │ + Retrieval     │
└─────────────┘     └──────┬───────┘     └────────┬────────┘
                           │                      │
┌─────────────┐            │                      ▼
│ MCP clients │────────────┘              ┌─────────────────┐
└─────────────┘                           │ OpenSearch      │
                                          │ (BM25 + vector) │
┌─────────────┐     ┌──────────────┐     └────────┬────────┘
│ CLI medrag  │────▶│ Ingestion    │──────────────┘
└─────────────┘     │ adapters     │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │ PostgreSQL   │
                    │ (metadata)   │
                    └──────────────┘
```

## Backend modules

| Module | Responsibility |
|--------|----------------|
| `app/api` | REST endpoints: health, status, retrieve, query, documents, sources, ingestion jobs |
| `app/ingestion` | Source adapters (WikiMed ZIM, guidelines, PubMed, PMC, DailyMed, TGA, fixtures), chunking, normalisation |
| `app/retrieval` | Query routing, lane selection, BM25/vector search, RRF, reranking |
| `app/safety` | PII redaction, evidence sufficiency rules, citation validation, prompt-injection hardening, red-flag detection |
| `app/llm` | Provider abstraction (Ollama, OpenAI-compatible, disabled), synthesis with schema validation |
| `app/mcp` | MCP tools sharing the retrieval service layer |
| `app/services` | Query orchestration, indexing, embeddings, evaluation |
| `app/models` | SQLAlchemy entities: sources, documents, chunks, ingestion jobs, query records |

## Retrieval flow

1. **Redact** optional PII from the user query.
2. **Route** the query to a mode (`treatment`, `dosing`, `medicine`, …) and jurisdiction.
3. **Select lanes** based on mode (e.g. dosing → medicines + guidelines).
4. **Search** each lane independently (BM25 + vector when embeddings available).
5. **Fuse** rankings with RRF and apply authority/jurisdiction boosts.
6. **Assess sufficiency** — refuse unsupported conclusions when only background sources match.
7. **Optionally synthesise** via local LLM with delimited evidence blocks and citation validation.

## Index aliases (blue/green)

Stable alias names allow reindexing without downtime:

- `clinical_guidelines_au_current`
- `clinical_guidelines_international_current`
- `medicine_au_current`
- `medicine_international_current`
- `pubmed_current`, `pmc_current`
- `wikimed_current`
- `terminology_current`
- `clinicaltrials_current`

## Configuration

Settings are loaded from environment variables (see `.env.example`). Key flags:

- `USE_HASH_EMBEDDINGS=true` — deterministic hash vectors for CI/demo without downloading models.
- `LLM_ENABLED=false` — retrieval-only operation.
- `DEFAULT_JURISDICTION=AU` — prefer Australian sources when applicable.

## What ClinTrace is not

ClinTrace is **not** a diagnostic engine, prescribing system, or substitute for clinical judgement. It retrieves and summarises evidence for education and decision support.
