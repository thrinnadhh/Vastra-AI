"""Integration tests for health and readiness endpoints."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "vastra-ai-service"
    assert data["version"] == "0.1.0"
    assert data["environment"] == "test"


@pytest.mark.asyncio
async def test_ready_endpoint(client: AsyncClient) -> None:
    response = await client.get("/ready")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "ok"
    assert len(data["checks"]) == 4

    check_names = {c["name"] for c in data["checks"]}
    assert check_names == {"postgres", "redis", "storage", "pose_model"}

    for check in data["checks"]:
        assert check["status"] == "ok"
        assert check["latency_ms"] is not None


@pytest.mark.asyncio
async def test_ready_endpoint_degraded(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Force postgres check to fail
    from unittest.mock import AsyncMock

    monkeypatch.setattr(
        "app.api.routes.health.check_database_connection",
        AsyncMock(side_effect=RuntimeError("DB Connection Lost")),
    )

    response = await client.get("/ready")
    assert response.status_code == 503

    data = response.json()
    assert data["status"] == "degraded"
    checks = {c["name"]: c for c in data["checks"]}
    assert checks["postgres"]["status"] == "fail"
    assert "DB Connection Lost" in checks["postgres"]["message"]


@pytest.mark.asyncio
async def test_metrics_endpoint(client: AsyncClient) -> None:
    await client.get("/health")

    response = await client.get("/metrics")
    assert response.status_code == 200
    assert "vastra_http_requests_total" in response.text or "# HELP" in response.text


@pytest.mark.asyncio
async def test_trace_id_header(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"X-Trace-Id": "trace-test-123"})
    assert response.status_code == 200
    assert response.headers.get("X-Trace-Id") == "trace-test-123"


@pytest.mark.asyncio
async def test_openapi_docs_available(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "Vastra AI Fashion Engine"
    assert "/health" in schema["paths"]
