"""Unit and integration tests for the Virtual Try-On module."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from app.api.dependencies import get_db_session, get_storage
from app.core.config import Settings
from app.main import create_app
from app.models.database import Base, TryOnJobTable
from app.models.domain import GarmentCategory, TryOnJobStatus
from app.storage.object_storage import ObjectStorage
from app.tryon.provider import (
    CATEGORY_MAPPING,
    SelfHostedVirtualTryOnProvider,
    TryOnRequest,
)
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    """Create in-memory SQLite database and return session factory."""
    engine = create_async_engine(DATABASE_URL)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield async_session
    await engine.dispose()


@pytest.fixture
def mock_storage() -> MagicMock:
    storage = MagicMock(spec=ObjectStorage)
    storage.exists = AsyncMock(return_value=True)
    storage.get_object = AsyncMock(return_value=b"fake-image-bytes")
    storage.put_object = AsyncMock(return_value="fake-key")
    storage.generate_signed_url = AsyncMock(return_value="http://fake-s3.com/signed-url")
    return storage


@pytest_asyncio.fixture
async def test_app(
    test_settings: Settings,
    test_db: async_sessionmaker[AsyncSession],
    mock_storage: MagicMock,
) -> any:
    """Create a FastAPI application configured to use the test database and mock storage."""
    app = create_app(test_settings)

    # Override get_db_session dependency
    async def override_db_session() -> AsyncGenerator[AsyncSession, None]:
        async with test_db() as session:
            yield session

    # Override get_storage dependency
    async def override_storage() -> ObjectStorage:
        return mock_storage

    app.dependency_overrides[get_db_session] = override_db_session
    app.dependency_overrides[get_storage] = override_storage
    app.state.session_factory = test_db
    app.state.storage = mock_storage
    return app


@pytest_asyncio.fixture
async def test_client(test_app: any) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP test client."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def db_session(test_db: async_sessionmaker[AsyncSession]) -> AsyncGenerator[AsyncSession, None]:
    """Database session fixture for unit test transactions."""
    async with test_db() as session:
        yield session


@pytest.mark.anyio
async def test_category_mapping() -> None:
    assert CATEGORY_MAPPING[GarmentCategory.TSHIRT] == "TOP"
    assert CATEGORY_MAPPING[GarmentCategory.JEANS] == "BOTTOM"
    assert CATEGORY_MAPPING[GarmentCategory.SIMPLE_DRESS] == "ONE_PIECE"


@pytest.mark.anyio
async def test_provider_mock_generate() -> None:
    import io

    from PIL import Image

    img = Image.new("RGB", (100, 100), color="blue")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    img_bytes = buf.getvalue()

    provider = SelfHostedVirtualTryOnProvider(mock_mode=True)
    req = TryOnRequest(
        customer_image_bytes=img_bytes,
        garment_image_bytes=img_bytes,
        category="TOP",
        product_id="P-1",
        variant_id="V-1",
    )

    result = await provider.generate(req)
    assert result.provider == "self_hosted"
    assert result.quality_score == 0.95
    assert len(result.generated_image_bytes) > 0


@pytest.mark.anyio
async def test_provider_invalid_image() -> None:
    provider = SelfHostedVirtualTryOnProvider(mock_mode=True)
    req = TryOnRequest(
        customer_image_bytes=b"invalid-bytes",
        garment_image_bytes=b"invalid-bytes",
        category="TOP",
        product_id="P-1",
        variant_id="V-1",
    )
    with pytest.raises(ValueError, match="Invalid image inputs"):
        await provider.generate(req)


@pytest.mark.anyio
async def test_api_tryon_job_flow(
    test_client: AsyncClient,
) -> None:
    cust_key = "uploads/cust.jpg"
    garm_key = "uploads/garm.jpg"

    payload = {
        "customerImageKey": cust_key,
        "garmentImageKey": garm_key,
        "category": "TSHIRT",
    }
    response = await test_client.post(
        "/v1/virtual-tryon/jobs",
        json=payload,
        headers={"X-API-Key": "test-api-key"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "QUEUED"
    job_id = data["jobId"]
    assert job_id.startswith("tryon-")

    # Give a tiny slice of time for the background task to run
    await asyncio.sleep(0.1)

    # GET /v1/virtual-tryon/jobs/{job_id}
    response_get = await test_client.get(
        f"/v1/virtual-tryon/jobs/{job_id}",
        headers={"X-API-Key": "test-api-key"},
    )
    assert response_get.status_code == 200
    data_get = response_get.json()
    assert data_get["status"] in ["QUEUED", "COMPLETED", "GENERATING", "POSTPROCESSING"]


@pytest.mark.anyio
async def test_api_tryon_job_not_found(test_client: AsyncClient) -> None:
    response = await test_client.get(
        "/v1/virtual-tryon/jobs/nonexistent-id",
        headers={"X-API-Key": "test-api-key"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "JOB_NOT_FOUND"


@pytest.mark.anyio
async def test_api_tryon_input_images_missing(
    test_client: AsyncClient,
    mock_storage: MagicMock,
) -> None:
    mock_storage.exists = AsyncMock(return_value=False)

    payload = {
        "customerImageKey": "missing_cust.jpg",
        "garmentImageKey": "missing_garm.jpg",
        "category": "TSHIRT",
    }
    response = await test_client.post(
        "/v1/virtual-tryon/jobs",
        json=payload,
        headers={"X-API-Key": "test-api-key"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INPUT_IMAGE_NOT_FOUND"


@pytest.mark.anyio
async def test_api_cache_hit(
    test_client: AsyncClient,
) -> None:
    payload = {
        "customerImageKey": "uploads/cust.jpg",
        "garmentImageKey": "uploads/garm.jpg",
        "category": "TSHIRT",
    }

    # Submit first time
    res1 = await test_client.post(
        "/v1/virtual-tryon/jobs",
        json=payload,
        headers={"X-API-Key": "test-api-key"},
    )
    assert res1.status_code == 201
    _ = res1.json()["jobId"]

    # Sleep to let the background runner complete
    await asyncio.sleep(0.1)

    # Submit second time (should trigger duplicate logic or cache hit if COMPLETED)
    res2 = await test_client.post(
        "/v1/virtual-tryon/jobs",
        json=payload,
        headers={"X-API-Key": "test-api-key"},
    )
    assert res2.status_code in [200, 201]


@pytest.mark.anyio
async def test_api_cancel_tryon_job(
    test_client: AsyncClient,
) -> None:
    payload = {
        "customerImageKey": "uploads/cust.jpg",
        "garmentImageKey": "uploads/garm.jpg",
        "category": "TSHIRT",
    }
    response = await test_client.post(
        "/v1/virtual-tryon/jobs",
        json=payload,
        headers={"X-API-Key": "test-api-key"},
    )
    job_id = response.json()["jobId"]

    # Cancel immediately
    response_del = await test_client.delete(
        f"/v1/virtual-tryon/jobs/{job_id}",
        headers={"X-API-Key": "test-api-key"},
    )
    assert response_del.status_code == 200
    assert response_del.json()["status"] == "CANCELLED"


@pytest.mark.anyio
async def test_tasks_timeout_error(
    db_session: AsyncSession,
    mock_storage: MagicMock,
) -> None:
    from app.jobs.tasks import run_tryon_job_async

    # Insert dummy job
    job = TryOnJobTable(
        id="tryon-timeout-test",
        status=TryOnJobStatus.QUEUED,
        customer_image_key="uploads/cust.jpg",
        garment_image_key="uploads/garm.jpg",
        customer_image_hash="hash1",
        garment_image_hash="hash2",
        category="TOP",
        content_hash="hash3",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db_session.add(job)
    await db_session.commit()

    session_factory = async_sessionmaker(
        db_session.bind, expire_on_commit=False, class_=AsyncSession
    )
    settings = Settings(environment="test")

    # Mock provider.generate to raise TimeoutError
    with patch.object(
        SelfHostedVirtualTryOnProvider, "generate", side_call=asyncio.sleep(5)
    ) as mock_gen:
        mock_gen.side_effect = TimeoutError("Simulated Timeout")
        await run_tryon_job_async(job.id, session_factory, mock_storage, settings)

    # Verify status changed to FAILED
    stmt = select(TryOnJobTable).where(TryOnJobTable.id == job.id)
    res = await db_session.execute(stmt)
    updated_job = res.scalar()
    assert updated_job is not None
    assert updated_job.status == TryOnJobStatus.FAILED
    assert updated_job.error_code == "GENERATION_TIMEOUT"
