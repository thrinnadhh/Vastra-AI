"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from app.core.config import Settings
from app.main import create_app
from app.storage.object_storage import LocalObjectStorage
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Settings configured for isolated tests."""
    return Settings(
        environment="test",
        debug=True,
        log_json=False,
        log_level="WARNING",
        database_url="postgresql+asyncpg://vastra:vastra@localhost:5432/vastra_ai_test",
        redis_url="redis://localhost:6379/15",
        storage_backend="local",
        storage_local_path=str(tmp_path / "storage"),
        api_key="test-api-key",
    )


@pytest_asyncio.fixture
async def app(test_settings: Settings):
    """FastAPI app with mocked external dependencies."""
    mock_engine = MagicMock()
    mock_redis = AsyncMock()
    mock_redis.ping = AsyncMock(return_value=True)
    mock_redis.close = AsyncMock()
    mock_engine.dispose = AsyncMock()

    storage = LocalObjectStorage(base_path=Path(test_settings.storage_local_path))

    with (
        patch("app.main.create_engine", return_value=mock_engine),
        patch("app.main.create_redis_client", return_value=mock_redis),
        patch("app.main.create_object_storage", return_value=storage),
        patch(
            "app.api.routes.health.check_database_connection",
            new_callable=AsyncMock,
            return_value=True,
        ),
        patch(
            "app.api.routes.health.check_redis_connection",
            new_callable=AsyncMock,
            return_value=True,
        ),
    ):
        application = create_app(test_settings)
        async with application.router.lifespan_context(application):
            yield application


@pytest_asyncio.fixture
async def client(app) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
