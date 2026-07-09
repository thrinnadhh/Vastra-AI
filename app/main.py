"""Vastra AI Fashion Engine — FastAPI application entry point."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import Response as StarletteResponse

from app import __version__
from app.api.routes import (
    alterations,
    fit,
    fit_passport,
    garment_routes,
    health,
    measurements,
    tryon,
    validation,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError, app_error_handler, unhandled_error_handler
from app.core.logging import get_logger, setup_logging
from app.core.metrics import REQUEST_COUNT, REQUEST_LATENCY
from app.storage.database import create_engine, create_session_factory
from app.storage.object_storage import create_object_storage
from app.storage.redis_client import create_redis_client

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown."""
    settings: Settings = app.state.settings
    setup_logging(settings)
    logger.info(
        "application_starting",
        version=settings.app_version,
        environment=settings.environment,
    )

    engine = create_engine(settings)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)

    redis_client = create_redis_client(settings)
    app.state.redis = redis_client

    app.state.storage = create_object_storage(settings)

    logger.info("application_started")
    yield

    logger.info("application_shutting_down")
    await redis_client.close()
    await engine.dispose()
    logger.info("application_stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory."""
    resolved_settings = settings or get_settings()

    app = FastAPI(
        title="Vastra AI Fashion Engine",
        description=(
            "Independent AI microservice for image validation, body measurements, "
            "fit recommendations, alterations, and virtual try-on."
        ),
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.state.settings = resolved_settings

    if resolved_settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=resolved_settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def trace_and_metrics_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        trace_id = request.headers.get("X-Trace-Id") or request.headers.get("X-Request-Id")
        if not trace_id:
            trace_id = f"trace-{uuid.uuid4().hex[:12]}"
        request.state.trace_id = trace_id

        start = time.perf_counter()
        response: Response = await call_next(request)
        duration = time.perf_counter() - start

        endpoint = request.url.path
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=endpoint,
            status=str(response.status_code),
        ).inc()
        REQUEST_LATENCY.labels(method=request.method, endpoint=endpoint).observe(duration)

        response.headers["X-Trace-Id"] = trace_id
        return response

    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_error_handler)

    # Health (no auth required)
    app.include_router(health.router)

    # Versioned API routes (stubs for future milestones)
    api_prefix = resolved_settings.api_prefix
    app.include_router(validation.customer_router, prefix=api_prefix)
    app.include_router(validation.garment_router, prefix=api_prefix)
    app.include_router(measurements.router, prefix=api_prefix)
    app.include_router(fit.router, prefix=api_prefix)
    app.include_router(alterations.router, prefix=api_prefix)
    app.include_router(fit_passport.router, prefix=api_prefix)
    app.include_router(garment_routes.router, prefix=api_prefix)
    app.include_router(tryon.router, prefix=api_prefix)

    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics() -> StarletteResponse:
        """Prometheus metrics scrape endpoint."""
        from app.core.metrics import metrics_response

        payload, content_type = metrics_response()
        return StarletteResponse(content=payload, media_type=content_type)

    return app


app = create_app()
