"""Shared pytest configuration for ClinTrace backend tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure the backend package root is importable as ``app``.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# CI-friendly defaults: avoid downloading embedding models during unit tests.
os.environ.setdefault("USE_HASH_EMBEDDINGS", "true")
os.environ.setdefault("SKIP_EMBEDDINGS", "false")
os.environ.setdefault("LLM_ENABLED", "false")
os.environ.setdefault("QUERY_LOGGING_ENABLED", "false")
