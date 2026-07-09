"""Health and readiness endpoints."""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.metrics import HEALTH_CHECK_COUNT
from app.storage.database import check_database_connection
from app.storage.redis_client import check_redis_connection

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str
    version: str
    environment: str


class DependencyStatus(BaseModel):
    name: str
    status: str
    latency_ms: float | None = None
    message: str | None = None


class ReadinessResponse(BaseModel):
    status: str
    checks: list[DependencyStatus] = Field(default_factory=list)


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    """Liveness probe — returns immediately if the process is running."""
    settings = request.app.state.settings
    HEALTH_CHECK_COUNT.labels(check="liveness", status="ok").inc()
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


@router.get("/ready", response_model=ReadinessResponse)
async def ready(request: Request) -> ReadinessResponse:
    """Readiness probe — verifies PostgreSQL and Redis connectivity."""
    settings = request.app.state.settings
    timeout = settings.health_check_timeout

    async def _check_db() -> DependencyStatus:
        start = time.perf_counter()
        try:
            engine = request.app.state.engine
            await asyncio.wait_for(check_database_connection(engine), timeout=timeout)
            latency = (time.perf_counter() - start) * 1000
            HEALTH_CHECK_COUNT.labels(check="postgres", status="ok").inc()
            return DependencyStatus(name="postgres", status="ok", latency_ms=round(latency, 2))
        except Exception as exc:
            HEALTH_CHECK_COUNT.labels(check="postgres", status="fail").inc()
            return DependencyStatus(name="postgres", status="fail", message=str(exc))

    async def _check_redis() -> DependencyStatus:
        start = time.perf_counter()
        try:
            redis_client = request.app.state.redis
            await asyncio.wait_for(check_redis_connection(redis_client), timeout=timeout)
            latency = (time.perf_counter() - start) * 1000
            HEALTH_CHECK_COUNT.labels(check="redis", status="ok").inc()
            return DependencyStatus(name="redis", status="ok", latency_ms=round(latency, 2))
        except Exception as exc:
            HEALTH_CHECK_COUNT.labels(check="redis", status="fail").inc()
            return DependencyStatus(name="redis", status="fail", message=str(exc))

    check_results = await asyncio.gather(_check_db(), _check_redis())
    checks = list(check_results)

    all_ok = all(c.status == "ok" for c in checks)
    HEALTH_CHECK_COUNT.labels(check="readiness", status="ok" if all_ok else "fail").inc()

    return ReadinessResponse(
        status="ok" if all_ok else "degraded",
        checks=checks,
    )
