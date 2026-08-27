from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    app_name: str


class ComponentStatus(BaseModel):
    name: str
    status: str
    detail: str | None = None
    latency_ms: float | None = None


class StatusResponse(BaseModel):
    status: str
    components: list[ComponentStatus] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
    code: str | None = None
    request_id: str | None = None
