# Ingestion

ClinTrace ingests medical documents through source-specific adapters, normalises them into a canonical schema, chunks them, embeds them, and indexes them in OpenSearch.

## Pipeline overview

```text
Raw file / API / ZIM
        │
        ▼
  Source adapter (parse)
        │
        ▼
  Normalise → Document + metadata (PostgreSQL)
        │
        ▼
  Chunk (heading / semantic / section strategy)
        │
        ▼
  Embed (local model or hash fallback)
        │
        ▼
  Index (OpenSearch alias, batched)
```

## CLI commands

All ingestion is driven through the `medrag` CLI:

```bash
cd backend

# Seed bundled fixtures (recommended for first run)
uv run medrag seed fixtures

# WikiMed from local ZIM (streams; does not load entire ZIM into RAM)
uv run medrag ingest wikimed --zim /absolute/path/to/wikimed.zim

# Local clinical guidelines (PDF, DOCX, HTML)
uv run medrag ingest guidelines --path ./data/raw/guidelines

# TGA / Australian medicine labels
uv run medrag ingest tga --path ./data/raw/tga

# DailyMed SPL files
uv run medrag ingest dailymed --path ./data/raw/dailymed

# PubMed baseline / updates (configure NCBI_EMAIL in .env)
uv run medrag ingest pubmed-baseline --path ./data/raw/pubmed
uv run medrag ingest pubmed-updates

# PMC open-access subset
uv run medrag ingest pmc --path ./data/raw/pmc

# Terminology
uv run medrag ingest mesh --path ./data/raw/mesh
uv run medrag ingest rxnorm --path ./data/raw/rxnorm
```

## Chunking strategies

| Source type | Function | Strategy |
|-------------|----------|----------|
| WikiMed / MDWiki | `chunk_wikimed_by_headings` | Split by HTML heading structure, target 400–800 tokens |
| Clinical guidelines | `chunk_guideline_semantic` | Keep recommendation blocks with surrounding context |
| Medicine labels | `chunk_drug_label_by_sections` | One chunk per labelled section |
| PubMed abstracts | `chunk_pubmed_abstract` | Single abstract chunk |
| PMC JATS | `chunk_pmc_by_jats_sections` | Section-based with overflow splitting |

## Stable identifiers

Documents and chunks use deterministic IDs:

- Document: `{source_id}:{external_id}`
- Chunk: `{doc_id}:{section_slug}:{index:04d}`

Content hashes (SHA-256) prevent unnecessary reprocessing when source files are unchanged.

## Permitted ingest paths

Only paths under directories listed in `PERMITTED_INGEST_DIRS` (default: `./data/raw,./data/fixtures`) are accepted. The API `/ingestion/local` endpoint validates paths but defers full processing to the CLI.

## Checkpoints and resumability

WikiMed ZIM ingestion supports:

- `--resume` — continue from last checkpoint
- `--batch-size N` — control memory and indexing batch size
- `--dry-run` — parse without writing
- `--force` — reprocess even when content hash matches

Progress is logged with ingestion job IDs in PostgreSQL.

## Embedding and indexing

After documents are stored:

```bash
# Embed pending chunks (skipped when USE_HASH_EMBEDDINGS=true)
uv run medrag embed pending

# Rebuild / validate OpenSearch indices
uv run medrag index rebuild
uv run medrag index validate
```

For CI and quick demos, set `USE_HASH_EMBEDDINGS=true` in `.env` to avoid downloading `BAAI/bge-m3`.

## HTML cleaning

WikiMed and web-sourced HTML pass through `app.ingestion.html_clean` and `app.safety.prompt_injection.sanitize_html` to strip scripts, event handlers, and navigation chrome before chunking.

## Monitoring ingestion

```bash
uv run medrag source status
uv run medrag doctor
curl -s http://127.0.0.1:8000/api/v1/ingestion/jobs | python -m json.tool
```

## Adding a new local guideline

1. Place the licensed file under `./data/raw/guidelines/`.
2. Ensure the file extension is supported (PDF, DOCX, HTML).
3. Run `uv run medrag ingest guidelines --path ./data/raw/guidelines/your-file.pdf`.
4. Run `uv run medrag embed pending` and confirm indexing with `uv run medrag index validate`.
