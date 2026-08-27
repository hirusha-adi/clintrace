from __future__ import annotations

import logging
import sys
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")
query_id_ctx: ContextVar[str] = ContextVar("query_id", default="")
# Optional per-request callback for live UI / SSE pipeline events.
pipeline_listener_ctx: ContextVar[Any | None] = ContextVar("pipeline_listener", default=None)
# Module-level stack — reliable across threadpool iterator hops where ContextVar can drop.
_pipeline_listeners: list[Any] = []

_RESERVED = {
    "name",
    "msg",
    "args",
    "created",
    "filename",
    "funcName",
    "levelname",
    "levelno",
    "lineno",
    "module",
    "msecs",
    "message",
    "pathname",
    "process",
    "processName",
    "relativeCreated",
    "stack_info",
    "exc_info",
    "exc_text",
    "thread",
    "threadName",
    "taskName",
}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        import json
        from datetime import UTC, datetime

        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": request_id_ctx.get() or None,
            "query_id": query_id_ctx.get() or None,
        }
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        for key, value in record.__dict__.items():
            if key in _RESERVED or key.startswith("_"):
                continue
            if key not in payload and value is not None:
                payload[key] = value
        return json.dumps(payload, default=str)


def setup_logging(debug: bool = False) -> None:
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("opensearch").setLevel(logging.WARNING)
    logging.getLogger("opensearchpy").setLevel(logging.WARNING)


def new_request_id() -> str:
    rid = str(uuid.uuid4())
    request_id_ctx.set(rid)
    return rid


def set_query_id(query_id: str) -> None:
    query_id_ctx.set(query_id)


def clear_query_id() -> None:
    query_id_ctx.set("")


def set_pipeline_listener(listener: Any | None) -> None:
    pipeline_listener_ctx.set(listener)
    if listener is not None:
        _pipeline_listeners.append(listener)


def clear_pipeline_listener() -> None:
    current = pipeline_listener_ctx.get()
    pipeline_listener_ctx.set(None)
    if current is not None and _pipeline_listeners and _pipeline_listeners[-1] is current:
        _pipeline_listeners.pop()
    elif current is not None:
        try:
            _pipeline_listeners.remove(current)
        except ValueError:
            pass


def pipeline_log(
    logger: logging.Logger,
    stage: str,
    message: str,
    *,
    level: int = logging.INFO,
    latency_ms: float | None = None,
    **fields: Any,
) -> None:
    """Emit a structured pipeline stage log without dumping patient narratives."""
    extra: dict[str, Any] = {"stage": stage, **fields}
    if latency_ms is not None:
        extra["latency_ms"] = round(latency_ms, 2)
    logger.log(level, message, extra=extra)
    listeners = [pipeline_listener_ctx.get(), *(_pipeline_listeners[-1:] if _pipeline_listeners else [])]
    seen: set[int] = set()
    for listener in listeners:
        if listener is None:
            continue
        lid = id(listener)
        if lid in seen:
            continue
        seen.add(lid)
        try:
            payload = {
                "type": "log",
                "stage": stage,
                "message": message,
                "level": logging.getLevelName(level),
                "query_id": query_id_ctx.get() or None,
                **{k: v for k, v in fields.items() if k not in {"exc_info"}},
            }
            if latency_ms is not None:
                payload["latency_ms"] = round(latency_ms, 2)
            listener(payload)
        except Exception:
            # Never let UI fan-out break the pipeline.
            pass


@contextmanager
def pipeline_stage(
    logger: logging.Logger,
    stage: str,
    message: str | None = None,
    **fields: Any,
) -> Iterator[dict[str, Any]]:
    """Time a pipeline stage and log start + completion."""
    start = time.perf_counter()
    pipeline_log(
        logger,
        stage,
        message or f"{stage}.start",
        event="start",
        **fields,
    )
    ctx: dict[str, Any] = dict(fields)
    try:
        yield ctx
    except Exception as exc:
        pipeline_log(
            logger,
            stage,
            f"{stage}.failed",
            level=logging.ERROR,
            latency_ms=(time.perf_counter() - start) * 1000,
            event="failed",
            error=str(exc),
            **{k: v for k, v in ctx.items() if k not in fields or True},
        )
        raise
    else:
        pipeline_log(
            logger,
            stage,
            message or f"{stage}.complete",
            latency_ms=(time.perf_counter() - start) * 1000,
            event="complete",
            **ctx,
        )
