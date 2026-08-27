from __future__ import annotations

from pathlib import Path

from fastapi import Depends, Header, HTTPException

from app.core.config import Settings, get_settings


def verify_api_key_if_required(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_settings),
) -> None:
    if not settings.require_api_key and settings.bind_host in {"127.0.0.1", "localhost", "::1"}:
        return
    if not settings.require_api_key:
        if settings.bind_host not in {"127.0.0.1", "localhost", "::1"}:
            if not settings.api_key:
                raise HTTPException(status_code=503, detail="API key required but not configured")
            if x_api_key != settings.api_key:
                raise HTTPException(status_code=401, detail="Invalid or missing API key")
        return
    if not settings.api_key or x_api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def resolve_permitted_path(relative_path: str, settings: Settings | None = None) -> Path:
    """Resolve a user-supplied relative path only inside permitted ingest directories."""
    settings = settings or get_settings()
    if Path(relative_path).is_absolute() or ".." in Path(relative_path).parts:
        raise HTTPException(status_code=400, detail="Path must be relative and may not contain ..")
    for root in settings.permitted_ingest_path_list:
        root = root.resolve()
        try:
            target = (root / relative_path).resolve()
        except OSError as exc:
            raise HTTPException(status_code=400, detail="Invalid path") from exc
        if target == root or root in target.parents:
            if not target.exists():
                raise HTTPException(status_code=404, detail="Path not found in permitted directories")
            return target
    raise HTTPException(status_code=403, detail="Path outside permitted ingest directories")


def safe_extract_join(base: Path, member: str) -> Path:
    """Zip-slip safe join for archive extraction."""
    base_resolved = base.resolve()
    target = (base_resolved / member).resolve()
    if base_resolved not in target.parents and target != base_resolved:
        raise ValueError(f"Unsafe archive path: {member}")
    return target
