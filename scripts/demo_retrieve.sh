#!/usr/bin/env bash
# Sample retrieval request against a running ClinTrace API.
set -euo pipefail

API_URL="${CLINTRACE_API_URL:-http://127.0.0.1:8000/api/v1/retrieve}"

curl -sS -X POST "${API_URL}" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is first-line treatment for hypertension in Australian adults?",
    "mode": "treatment",
    "jurisdiction": "AU",
    "include_background": true
  }' | python -m json.tool | head -c 4000

echo ""
