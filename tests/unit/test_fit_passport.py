"""Unit and integration tests for the Fit Passport module."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.api.dependencies import get_db_session
from app.core.config import Settings
from app.main import create_app
from app.models.database import FitProfile, FitProfileVersion
from app.storage.database import Base
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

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


@pytest_asyncio.fixture
async def test_app(test_settings: Settings, test_db: async_sessionmaker[AsyncSession]) -> FastAPI:
    """Create a FastAPI application configured to use the test database."""
    app = create_app(test_settings)

    # Override get_db_session dependency
    async def override_db_session() -> AsyncGenerator[AsyncSession, None]:
        async with test_db() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db_session
    return app


@pytest_asyncio.fixture
async def auth_client(test_app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    """Client authenticated with the correct API key."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"X-API-Key": "test-api-key"},
    ) as ac:
        yield ac


@pytest_asyncio.fixture
async def unauth_client(test_app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    """Client with an invalid API key."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"X-API-Key": "wrong-key"},
    ) as ac:
        yield ac


@pytest.mark.asyncio
async def test_api_key_authentication(auth_client: AsyncClient, unauth_client: AsyncClient) -> None:
    """Ensure routes are secured by verify_api_key."""
    # Authenticated request
    resp = await auth_client.get("/v1/fit-passports/user123")
    assert resp.status_code == 404  # Profile doesn't exist but passes auth

    # Unauthenticated request
    resp = await unauth_client.get("/v1/fit-passports/user123")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_create_and_retrieve_passport(
    auth_client: AsyncClient, test_db: async_sessionmaker[AsyncSession]
) -> None:
    """Verify posting first version, creating version 2, and retrieving both."""
    payload = {
        "userId": "user-123",
        "source": "USER_REPORTED",
        "measurements": {
            "height": 180.0,
            "chest": 100.0,
            "waist": 85.0,
            "hip": 95.0,
            "shoulder": 45.0,
            "sleeve": 62.0,
        },
        "fitPreferences": {
            "defaultFit": "REGULAR",
            "categoryPreferences": {"MEN_SHIRT": "SLIM"},
        },
        "unit": "CM",
    }

    # 1. Create first version
    resp = await auth_client.post("/v1/fit-passports", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["userId"] == "user-123"
    assert data["latestVersion"] == 1
    assert data["profile"]["version"] == 1
    assert data["profile"]["measurements"]["height"] == 180.0
    assert data["profile"]["fitPreferences"]["defaultFit"] == "REGULAR"

    # Category requirements check: Complete measurements for MEN_SHIRT
    # (requires height, chest, shoulder, sleeve)
    assert "MEN_SHIRT" in data["completeCategories"]
    # SIMPLE_DRESS requires height, chest, waist, and hip.
    # All are present, so it should be complete too.
    assert "SIMPLE_DRESS" in data["completeCategories"]

    # 2. Get latest version
    resp = await auth_client.get("/v1/fit-passports/user-123")
    assert resp.status_code == 200
    assert resp.json()["latestVersion"] == 1

    # 3. Create a second version with new measurements
    v2_payload = {
        "source": "TAILOR_VERIFIED",
        "measurements": {
            "height": 180.0,
            "chest": 102.0,  # updated
            "waist": 84.0,  # updated
            "hip": 95.0,
            "shoulder": 45.0,
            "sleeve": 62.0,
        },
        "fitPreferences": {
            "defaultFit": "SLIM",
            "categoryPreferences": {"MEN_SHIRT": "SLIM"},
        },
        "unit": "CM",
    }
    resp = await auth_client.post("/v1/fit-passports/user-123/versions", json=v2_payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["latestVersion"] == 2
    assert data["profile"]["version"] == 2
    assert data["profile"]["measurements"]["chest"] == 102.0
    assert data["profile"]["fitPreferences"]["defaultFit"] == "SLIM"

    # 4. Get specific historical versions
    resp = await auth_client.get("/v1/fit-passports/user-123/versions/1")
    assert resp.status_code == 200
    assert resp.json()["profile"]["measurements"]["chest"] == 100.0

    resp = await auth_client.get("/v1/fit-passports/user-123/versions/2")
    assert resp.status_code == 200
    assert resp.json()["profile"]["measurements"]["chest"] == 102.0

    # 5. Get all versions list
    resp = await auth_client.get("/v1/fit-passports/user-123/versions")
    assert resp.status_code == 200
    versions = resp.json()
    assert len(versions) == 2
    assert versions[0]["version"] == 2
    assert versions[0]["source"] == "TAILOR_VERIFIED"
    assert versions[1]["version"] == 1
    assert versions[1]["source"] == "USER_REPORTED"


@pytest.mark.asyncio
async def test_invalid_measurements(auth_client: AsyncClient) -> None:
    """Ensure negative, zero, and unrealistic measurements are rejected."""
    base_payload = {
        "userId": "user-456",
        "source": "USER_REPORTED",
        "measurements": {"height": 180.0, "chest": 100.0},
        "fitPreferences": {"defaultFit": "REGULAR"},
    }

    # Negative value
    payload = dict(base_payload)
    payload["measurements"] = {"height": -10.0, "chest": 100.0}
    resp = await auth_client.post("/v1/fit-passports", json=payload)
    assert resp.status_code == 400
    res_data = resp.json()
    assert res_data["error"]["code"] == "INVALID_MEASUREMENTS"
    assert "positive" in res_data["error"]["message"]

    # Zero value
    payload = dict(base_payload)
    payload["measurements"] = {"height": 180.0, "chest": 0.0}
    resp = await auth_client.post("/v1/fit-passports", json=payload)
    assert resp.status_code == 400
    res_data = resp.json()
    assert res_data["error"]["code"] == "INVALID_MEASUREMENTS"
    assert "positive" in res_data["error"]["message"]

    # Unrealistic value (Height 400cm)
    payload = dict(base_payload)
    payload["measurements"] = {"height": 400.0, "chest": 100.0}
    resp = await auth_client.post("/v1/fit-passports", json=payload)
    assert resp.status_code == 400
    res_data = resp.json()
    assert res_data["error"]["code"] == "INVALID_MEASUREMENTS"
    assert "unrealistic" in res_data["error"]["message"]


@pytest.mark.asyncio
async def test_unit_conversion(auth_client: AsyncClient) -> None:
    """Ensure measurements in inches (IN) are correctly converted to centimeters (CM) internally."""
    payload = {
        "userId": "user-inch",
        "source": "USER_REPORTED",
        "measurements": {
            "height": 70.0,  # 70 * 2.54 = 177.8
            "chest": 40.0,  # 40 * 2.54 = 101.6
        },
        "fitPreferences": {"defaultFit": "REGULAR"},
        "unit": "IN",
    }
    resp = await auth_client.post("/v1/fit-passports", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    # Converted values must be returned in CM
    assert data["profile"]["measurements"]["height"] == 177.8
    assert data["profile"]["measurements"]["chest"] == 101.6


@pytest.mark.asyncio
async def test_anonymization_and_soft_delete(
    auth_client: AsyncClient, test_db: async_sessionmaker[AsyncSession]
) -> None:
    """Verify delete API soft-deletes profile and replaces user_id with tombstone."""
    payload = {
        "userId": "user-privacy",
        "source": "USER_REPORTED",
        "measurements": {"height": 175.0, "chest": 95.0},
        "fitPreferences": {"defaultFit": "REGULAR"},
    }

    # 1. Create profile
    resp = await auth_client.post("/v1/fit-passports", json=payload)
    assert resp.status_code == 201

    # 2. Delete/anonymize
    resp = await auth_client.delete("/v1/fit-passports/user-privacy")
    assert resp.status_code == 204

    # 3. Subsequent fetch should return 404
    resp = await auth_client.get("/v1/fit-passports/user-privacy")
    assert resp.status_code == 404

    # 4. Verify DB content directly
    async with test_db() as session:
        stmt = select(FitProfile).options(
            selectinload(FitProfile.versions).selectinload(FitProfileVersion.measurements)
        )
        res = await session.execute(stmt)
        profiles = res.scalars().all()

        # Should be exactly 1 profile (not physically deleted)
        assert len(profiles) == 1
        prof = profiles[0]
        assert prof.is_deleted is True
        assert prof.user_id.startswith("tombstone-")
        assert prof.user_id != "user-privacy"

        # Versions and measurements must still exist in DB for audit/statistical analysis
        assert len(prof.versions) == 1
        assert prof.versions[0].measurements.height == 175.0
