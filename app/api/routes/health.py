"""Health and readiness endpoints."""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field

from app.core.metrics import HEALTH_CHECK_COUNT
from app.storage.database import check_database_connection
from app.storage.redis_client import check_redis_connection

router = APIRouter(tags=["health"])

_pose_model_verified = False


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
async def ready(request: Request, response: Response) -> ReadinessResponse:
    """Readiness probe — verifies PostgreSQL, Redis, Object Storage, and Pose Model."""
    global _pose_model_verified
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

    async def _check_storage() -> DependencyStatus:
        start = time.perf_counter()
        try:
            storage = request.app.state.storage
            ok = await asyncio.wait_for(storage.check_connection(), timeout=timeout)
            latency = (time.perf_counter() - start) * 1000
            if ok:
                HEALTH_CHECK_COUNT.labels(check="storage", status="ok").inc()
                return DependencyStatus(name="storage", status="ok", latency_ms=round(latency, 2))
            else:
                raise RuntimeError("Storage check_connection returned False")
        except Exception as exc:
            HEALTH_CHECK_COUNT.labels(check="storage", status="fail").inc()
            return DependencyStatus(name="storage", status="fail", message=str(exc))

    async def _check_pose_model() -> DependencyStatus:
        global _pose_model_verified
        start = time.perf_counter()
        try:
            import hashlib

            import anyio

            from app.validation.pose import POSE_MODEL_SHA256, _default_model_path

            model_path = _default_model_path()
            if not model_path.exists():
                _pose_model_verified = False
                raise FileNotFoundError("Model file does not exist")

            if not _pose_model_verified:

                def check_hash() -> None:
                    sha256 = hashlib.sha256()
                    with open(model_path, "rb") as f:
                        while chunk := f.read(8192):
                            sha256.update(chunk)
                    if sha256.hexdigest() != POSE_MODEL_SHA256:
                        raise ValueError("Checksum mismatch")

                await anyio.to_thread.run_sync(check_hash)
                _pose_model_verified = True

            latency = (time.perf_counter() - start) * 1000
            HEALTH_CHECK_COUNT.labels(check="pose_model", status="ok").inc()
            return DependencyStatus(name="pose_model", status="ok", latency_ms=round(latency, 2))
        except Exception as exc:
            _pose_model_verified = False
            HEALTH_CHECK_COUNT.labels(check="pose_model", status="fail").inc()
            return DependencyStatus(name="pose_model", status="fail", message=str(exc))

    check_results = await asyncio.gather(
        _check_db(),
        _check_redis(),
        _check_storage(),
        _check_pose_model(),
    )
    checks = list(check_results)

    all_ok = all(c.status == "ok" for c in checks)
    HEALTH_CHECK_COUNT.labels(check="readiness", status="ok" if all_ok else "fail").inc()

    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ok" if all_ok else "degraded",
        checks=checks,
    )
