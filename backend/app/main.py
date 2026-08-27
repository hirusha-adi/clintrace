from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.config import get_settings
from app.core.logging import new_request_id, setup_logging
from app.retrieval.service import RetrievalUnavailableError


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    setup_logging(debug=settings.debug_mode)
    for path in (
        settings.data_dir,
        settings.raw_dir,
        settings.normalized_dir,
        settings.cache_dir,
        settings.fixtures_dir,
        settings.manifests_dir,
    ):
        Path(path).mkdir(parents=True, exist_ok=True)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Citation-first medical evidence assistant for education and decision support. "
            "Not a doctor, diagnostic engine, or prescribing system."
        ),
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or new_request_id()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response

    @application.exception_handler(RetrievalUnavailableError)
    async def retrieval_unavailable_handler(_request: Request, exc: RetrievalUnavailableError):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    application.include_router(router)
    return application


app = create_app()
