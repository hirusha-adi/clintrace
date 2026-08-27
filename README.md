# ClinTrace

**Citation-first medical evidence assistant for education and decision support.**

ClinTrace is a private, local-first medical evidence retrieval and summarisation system. It ingests permitted medical sources (including MDWiki/WikiMed from a local Kiwix ZIM file), retrieves evidence through separate authority-aware lanes, and exposes results via a web UI, REST API, and MCP server.

> ClinTrace is **not** a doctor, diagnostic engine, or prescribing system. It retrieves and summarises evidence; clinical decisions require qualified professional judgement.

## What it does

- Ingests MDWiki/WikiMed, clinical guidelines, medicine labels, PubMed/PMC, and terminology sources
- Maintains **separate retrieval lanes** (guidelines, medicines, literature, background, terminology, trials)
- Retrieves with BM25 + vector search, fused via reciprocal rank fusion (RRF)
- Returns structured **evidence packages** with citation IDs, provenance, and freshness metadata
- Optionally synthesises answers via **local Ollama** (or any OpenAI-compatible endpoint)
- Validates citations and refuses unsupported treatment/dosing conclusions
- Exposes retrieval through **REST API**, **React UI**, and **MCP tools**
- Runs entirely on your machine — embeddings and generation stay local by default

## What it does not do

- Diagnose conditions or replace a clinician
- Direct patients to start, stop, or change medication
- Guarantee completeness or correctness of medical information
- Download proprietary datasets (Therapeutic Guidelines, AMH, etc.) automatically
- Send patient queries to external APIs by default

## Architecture overview

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for component diagrams and retrieval flow. Separate OpenSearch indices per lane prevent MDWiki from outranking clinical guidelines on embedding similarity alone.

## System requirements

- **OS:** Linux (tested on Arch Linux), macOS, or WSL2
- **Docker** — for PostgreSQL and OpenSearch
- **Python 3.12+** with [uv](https://docs.astral.sh/uv/)
- **Node.js 22+** and npm — for the frontend
- **Optional:** Ollama for local generation; Kiwix ZIM file for WikiMed ingestion
- **CPU-only operation supported**; CUDA used automatically when available

## Quick start (Arch Linux + Docker)

```bash
# Install prerequisites (Arch)
sudo pacman -S docker uv nodejs npm
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"   # log out/in for group to apply

# Clone and configure
git clone https://github.com/hirusha-adi/clintrace.git
cd clintrace
cp .env.example .env
# USE_HASH_EMBEDDINGS=true is set by default for demo/CI without model downloads

# Install dependencies
make install

# Start PostgreSQL + OpenSearch, migrate, load fixtures
make demo

# Terminal 1 — API
make backend

# Terminal 2 — UI
make frontend
```

Open http://127.0.0.1:5173 · API health: http://127.0.0.1:8000/api/v1/health

## Demo retrieval

With the API running:

```bash
chmod +x scripts/demo_retrieve.sh
./scripts/demo_retrieve.sh
```

Or manually:

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/retrieve \
  -H "Content-Type: application/json" \
  -d '{"query":"first-line treatment for hypertension","mode":"treatment","jurisdiction":"AU"}' \
  | python -m json.tool | head -c 2000
```

## Production-style local start

```bash
make infra-up
make migrate
make seed-fixtures
make backend    # bind 127.0.0.1:8000
make frontend   # bind 127.0.0.1:5173
```

Set `REQUIRE_API_KEY=true` and `API_KEY=<secret>` in `.env` before exposing beyond localhost.

## WikiMed ingestion

Obtain a WikiMed ZIM file from [Kiwix](https://library.kiwix.org/) or your mirror. Do **not** commit the ZIM to git.

```bash
make infra-up
make migrate
make ingest-wikimed ZIM=/absolute/path/to/wikimed_en_all.zim
# equivalent:
cd backend && uv run medrag ingest wikimed --zim /absolute/path/to/wikimed_en_all.zim
cd backend && uv run medrag embed pending
```

Ingestion streams articles in batches — the full ZIM is not loaded into RAM.

## Adding local guidelines

Place licensed PDF/DOCX/HTML files under `./data/raw/guidelines/`:

```bash
cd backend
uv run medrag ingest guidelines --path ../data/raw/guidelines/your-guideline.pdf
uv run medrag embed pending
uv run medrag index validate
```

See [docs/INGESTION.md](docs/INGESTION.md) and [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

## Ollama configuration (qwen3:8b)

```bash
# Install and start Ollama (Arch: ollama package or upstream installer)
ollama pull qwen3:8b
ollama serve   # default http://127.0.0.1:11434
```

In `.env`:

```env
LLM_PROVIDER=ollama
LLM_MODEL=qwen3:8b
LLM_BASE_URL=http://127.0.0.1:11434
LLM_ENABLED=true
```

Query with synthesis:

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"query":"first-line treatment for hypertension in AU adults","jurisdiction":"AU","synthesize":true}' \
  | python -m json.tool | head -c 3000
```

## Running without a generative model

Set in `.env`:

```env
LLM_ENABLED=false
```

Retrieval, source browsing, ingestion, MCP tools, and evidence display continue to work. Use `/api/v1/retrieve` or `"synthesize": false` on `/api/v1/query`.

## MCP server

```bash
cd backend
uv run medrag mcp --transport stdio
```

Connect from Cursor (`.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "clintrace": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/clintrace/backend", "medrag", "mcp"],
      "env": { "USE_HASH_EMBEDDINGS": "true", "LLM_ENABLED": "false" }
    }
  }
}
```

Tools: `search_guidelines`, `lookup_medicine`, `search_literature`, `search_medical_overview`, `get_source`, `compare_evidence`, `get_data_status`. See [docs/MCP.md](docs/MCP.md).

## Tests

```bash
# All backend tests + frontend typecheck
make test

# Unit tests only (no live services required)
make test-unit

# With hash embeddings (default in conftest / CI)
cd backend && USE_HASH_EMBEDDINGS=true uv run pytest -q tests/unit
```

## Evaluation

```bash
make demo          # ensure fixtures indexed
make backend       # separate terminal
make evaluate
# or
cd backend && uv run medrag evaluate --dataset ../evaluation/datasets/smoke.yaml
```

Reports: `evaluation/reports/`. See [docs/EVALUATION.md](docs/EVALUATION.md).

## Updating data

```bash
cd backend
uv run medrag ingest wikimed --zim /path/to/new.zim --resume
uv run medrag ingest pubmed-updates
uv run medrag embed pending
uv run medrag index rebuild
uv run medrag source status
```

## Backup

Back up these paths regularly:

- PostgreSQL volume (`clintrace_pgdata` Docker volume) or `pg_dump`
- OpenSearch volume (`clintrace_osdata`)
- `./data/raw/` and `./data/normalized/`
- `.env` (secrets — store securely, not in git)

```bash
docker compose exec postgres pg_dump -U clintrace clintrace > backup.sql
```

## Known limitations

- Pattern-based PII redaction is not compliance-grade de-identification
- Red-flag detection covers common emergency phrases only, not all presentations
- Hash embeddings (`USE_HASH_EMBEDDINGS=true`) are for CI/demo; use real embeddings for production retrieval quality
- Proprietary guideline corpora must be licensed and ingested manually
- Reranker disabled by default; enable with `RERANKER_ENABLED=true` when GPU/CPU resources allow

## Medical safety

See [docs/MEDICAL_SAFETY.md](docs/MEDICAL_SAFETY.md). Treatment questions cannot be answered from MDWiki alone. Retracted and superseded sources are excluded by default.

## Documentation

| Document | Topic |
|----------|-------|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design |
| [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) | Sources and licences |
| [docs/INGESTION.md](docs/INGESTION.md) | Ingestion pipeline |
| [docs/MCP.md](docs/MCP.md) | MCP server |
| [docs/MEDICAL_SAFETY.md](docs/MEDICAL_SAFETY.md) | Safety rules |
| [docs/PRIVACY.md](docs/PRIVACY.md) | Privacy controls |
| [docs/SECURITY.md](docs/SECURITY.md) | Security controls |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Evaluation harness |
| [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) | Threat model |

## Licence considerations

- **ClinTrace code:** MIT — see [LICENSE](LICENSE)
- **MDWiki/WikiMed:** CC BY-SA — attribution required
- **DailyMed / NLM:** public domain / NLM terms; attribute accordingly
- **PMC:** licence varies per article
- **PubMed metadata:** NCBI terms of use; full-text rights vary
- **Therapeutic Guidelines / AMH / NICE:** require appropriate licences — not bundled

Users are responsible for ensuring their intended use complies with each source licence.

## Makefile reference

```text
make install          # uv sync + npm install
make infra-up         # start PostgreSQL + OpenSearch
make infra-down       # stop containers
make migrate          # alembic upgrade head
make backend          # uvicorn API
make frontend         # Vite dev server
make demo             # infra + migrate + seed fixtures
make test             # pytest + frontend typecheck
make test-unit        # unit tests only
make lint / format / typecheck
make ingest-wikimed ZIM=/path/to/file.zim
make evaluate
make doctor           # dependency and connectivity checks
```

## Developer setup

```bash
pre-commit install
make lint
make doctor
```

---

**ClinTrace** — retrieve evidence, cite sources, stay local.
