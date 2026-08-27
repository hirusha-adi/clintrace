# MCP Server

ClinTrace exposes retrieval functions as a **local MCP (Model Context Protocol) server** so other AI applications can search medical evidence without reimplementing the retrieval stack.

## Starting the server

```bash
cd backend
uv run medrag mcp --transport stdio
```

The server uses stdio transport by default, suitable for Cursor, Claude Desktop, and other MCP clients.

## Available tools

| Tool | Description |
|------|-------------|
| `search_guidelines` | Search current clinical guideline evidence by question and jurisdiction |
| `lookup_medicine` | Return official medicine information passages (PI/CMI sections) |
| `search_literature` | Search local PubMed/PMC literature with optional study-type filters |
| `search_medical_overview` | Search MDWiki and general medical background sources |
| `get_source` | Return exact source metadata and passage for a document/chunk ID |
| `compare_evidence` | Return separate evidence lanes without generating a medical conclusion |
| `get_data_status` | Return installed sources, document counts, and health status |

## Example tool behaviour

`search_guidelines` accepts:

- `question` (required)
- `jurisdiction` (default `AU`)
- `patient_group` (optional filter annotation)
- `max_results` (default 5)

Returns JSON with structured result rows including citation IDs, passages, source metadata, and retrieval scores.

## Connecting an MCP client

### Cursor

Add to your MCP settings (`.cursor/mcp.json` or Cursor Settings → MCP):

```json
{
  "mcpServers": {
    "clintrace": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/clintrace/backend", "medrag", "mcp"],
      "env": {
        "USE_HASH_EMBEDDINGS": "true",
        "LLM_ENABLED": "false"
      }
    }
  }
}
```

Adjust the directory path to your ClinTrace checkout.

### Claude Desktop

```json
{
  "mcpServers": {
    "clintrace": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/clintrace/backend", "medrag", "mcp"]
    }
  }
}
```

## Prerequisites

Before MCP tools return useful results:

1. Start infrastructure: `make infra-up`
2. Migrate database: `make migrate`
3. Load fixtures or ingest real data: `make seed-fixtures`

Verify with:

```bash
cd backend && uv run medrag doctor
```

## Design notes

- MCP tools call the same `RetrievalService` as the REST API — no duplicate retrieval logic.
- Tools return **structured JSON strings**; they do not generate free-form medical advice.
- `compare_evidence` is intentionally retrieval-only for agents that want raw lane separation.
- No network exposure by default; stdio transport keeps the server local.

## Security

See `docs/SECURITY.md` and `docs/THREAT_MODEL.md`. MCP clients should treat returned evidence as untrusted data. ClinTrace sanitises HTML in passages and validates citations when synthesis is requested through the API.
