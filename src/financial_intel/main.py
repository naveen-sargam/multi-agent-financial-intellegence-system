"""FastAPI application factory."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from financial_intel.api.dependencies import init_dependencies
from financial_intel.api.middleware import LoggingMiddleware
from financial_intel.api.routes.analyze import router as analyze_router
from financial_intel.config import get_settings
from financial_intel.logging_config import configure_logging
from financial_intel.models.api import ErrorResponse

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("startup", env=settings.app_env, llm_provider=settings.llm_provider)
    init_dependencies()
    logger.info("pipeline.ready")
    yield
    logger.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Multi-Agent Financial Intelligence System",
        description=(
            "A pipeline of three specialized AI agents — intent parsing, market data retrieval, "
            "and insight synthesis — built to be modular and production-ready."
        ),
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # Rate limiting
    limiter = Limiter(key_func=get_remote_address, default_limits=[f"{settings.rate_limit_per_minute}/minute"])
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]

    # Middleware
    app.add_middleware(LoggingMiddleware)

    # Routers
    app.include_router(analyze_router)

    # Static files (chat UI)
    import os

    static_dir = os.path.join(os.path.dirname(__file__), "static")
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/health", tags=["ops"])
    async def health() -> dict:
        return {"status": "ok", "version": "0.1.0"}

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index() -> HTMLResponse:
        index_path = os.path.join(static_dir, "index.html")
        with open(index_path) as f:
            # Avoid stale cached UI in Brave/Chrome while iterating on static assets
            return HTMLResponse(
                f.read(),
                headers={
                    "Cache-Control": "no-cache, no-store, must-revalidate",
                    "Pragma": "no-cache",
                },
            )

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        trace_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        logger.error("unhandled_exception", error=str(exc), exc_info=exc)
        error = ErrorResponse(trace_id=trace_id, error="Internal server error", detail=str(exc))
        return JSONResponse(status_code=500, content=error.model_dump())

    return app


app = create_app()
