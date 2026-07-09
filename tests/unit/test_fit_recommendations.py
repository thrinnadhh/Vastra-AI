"""Tests for deterministic fit recommendation engine and API."""

from __future__ import annotations

import time
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.api.dependencies import get_db_session
from app.core.config import Settings
from app.fit.recommendation_engine import (
    FitInput,
    FitRecommendationEngine,
    VariantInput,
)
from app.main import create_app
from app.models.database import Base
from app.models.domain import FitPreferenceType, GarmentCategory, MeasurementSource
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    engine = create_async_engine(DATABASE_URL)
    async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield async_session
    await engine.dispose()


@pytest_asyncio.fixture
async def test_app(test_settings: Settings, test_db: async_sessionmaker[AsyncSession]) -> FastAPI:
    app = create_app(test_settings)

    async def override_db_session() -> AsyncGenerator[AsyncSession, None]:
        async with test_db() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db_session
    return app


@pytest_asyncio.fixture
async def auth_client(test_app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=test_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"X-API-Key": "test-api-key"},
    ) as ac:
        yield ac


def shirt_payload(
    *,
    source: str = "USER_REPORTED",
    fit_preference: str = "REGULAR",
    chest: float | None = 98.0,
    shoulder: float | None = None,
    variants: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    if variants is None:
        variants = [
            {"variantId": "shirt-m", "labelSize": "M", "measurements": {"chest": 101.0}},
            {"variantId": "shirt-l", "labelSize": "L", "measurements": {"chest": 106.0}},
            {"variantId": "shirt-xl", "labelSize": "XL", "measurements": {"chest": 112.0}},
        ]
    measurements: dict[str, float] = {}
    if chest is not None:
        measurements["chest"] = chest
    if shoulder is not None:
        measurements["shoulder"] = shoulder
    return {
        "fitPreference": fit_preference,
        "fitPassport": {
            "source": source,
            "measurements": measurements,
            "fitPreferences": {"defaultFit": "REGULAR"},
        },
        "garment": {
            "category": "MEN_SHIRT",
            "variants": [
                {
                    "fitType": "REGULAR",
                    "fabricStretch": "NONE",
                    "verificationStatus": "MERCHANT_REPORTED",
                    **variant,
                }
                for variant in variants
            ],
        },
    }


@pytest.mark.asyncio
async def test_regular_chest_ease_recommends_l(auth_client: AsyncClient) -> None:
    """98 cm body chest + 8 cm regular ease targets 106 cm, so L wins."""
    response = await auth_client.post("/v1/fit/recommendations", json=shirt_payload())

    assert response.status_code == 200
    data = response.json()
    assert data["code"] == "RECOMMENDED"
    assert data["recommendedLabelSize"] == "L"
    assert data["recommendedVariant"] == "shirt-l"
    assert data["perRegionStatus"]["chest"]["targetGarmentMeasurement"] == 106.0
    assert data["perRegionStatus"]["chest"]["difference"] == 0.0
    assert data["ruleVersion"] == "fit-rules-v1.0"


@pytest.mark.asyncio
async def test_shirt_shoulder_mismatch_prevents_recommendation(auth_client: AsyncClient) -> None:
    variants = [
        {
            "variantId": "shirt-m",
            "labelSize": "M",
            "measurements": {"chest": 106.0, "shoulder": 43.0},
        },
        {
            "variantId": "shirt-l",
            "labelSize": "L",
            "measurements": {"chest": 110.0, "shoulder": 44.0},
        },
    ]
    response = await auth_client.post(
        "/v1/fit/recommendations",
        json=shirt_payload(shoulder=46.0, variants=variants),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["code"] == "NO_COMPATIBLE_SIZE"
    assert data["recommendedVariant"] is None
    assert data["rankedAlternatives"][0]["perRegionStatus"]["shoulder"] in {
        "VERY_TIGHT",
        "TIGHT",
    }


@pytest.mark.asyncio
async def test_trouser_waist_mismatch_recommends_closest_waist(auth_client: AsyncClient) -> None:
    payload = {
        "fitPreference": "REGULAR",
        "fitPassport": {
            "source": "USER_REPORTED",
            "measurements": {"waist": 80.0},
            "fitPreferences": {"defaultFit": "REGULAR"},
        },
        "garment": {
            "category": "TROUSERS",
            "variants": [
                {
                    "variantId": "trouser-30",
                    "labelSize": "30",
                    "fitType": "REGULAR",
                    "fabricStretch": "LOW",
                    "measurements": {"waist": 78.0},
                },
                {
                    "variantId": "trouser-32",
                    "labelSize": "32",
                    "fitType": "REGULAR",
                    "fabricStretch": "LOW",
                    "measurements": {"waist": 82.0},
                },
            ],
        },
    }
    response = await auth_client.post("/v1/fit/recommendations", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert data["recommendedLabelSize"] == "32"
    assert data["perRegionStatus"]["waist"]["status"] == "GOOD"


@pytest.mark.asyncio
async def test_missing_required_measurement_returns_no_compatible_size(
    auth_client: AsyncClient,
) -> None:
    response = await auth_client.post(
        "/v1/fit/recommendations",
        json=shirt_payload(chest=None),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["code"] == "NO_COMPATIBLE_SIZE"
    assert "Required customer measurement missing: chest." in data["missingDataWarnings"]


@pytest.mark.asyncio
async def test_variant_missing_required_garment_measurement_is_not_recommended(
    auth_client: AsyncClient,
) -> None:
    variants = [
        {"variantId": "shirt-too-small", "labelSize": "S", "measurements": {"chest": 100.0}},
        {"variantId": "shirt-unknown", "labelSize": "M", "measurements": {"length": 74.0}},
    ]
    response = await auth_client.post(
        "/v1/fit/recommendations",
        json=shirt_payload(variants=variants),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["code"] == "NO_COMPATIBLE_SIZE"
    assert data["recommendedVariant"] is None
    assert any(
        "shirt-unknown missing required garment measurement: chest" in warning
        for warning in data["missingDataWarnings"]
    )
    unknown = [item for item in data["rankedAlternatives"] if item["variantId"] == "shirt-unknown"][
        0
    ]
    assert unknown["violatesCriticalRegion"] is True


@pytest.mark.asyncio
async def test_all_sizes_too_small_returns_no_compatible_size(auth_client: AsyncClient) -> None:
    variants = [
        {"variantId": "shirt-s", "labelSize": "S", "measurements": {"chest": 100.0}},
        {"variantId": "shirt-m", "labelSize": "M", "measurements": {"chest": 102.0}},
        {"variantId": "shirt-l", "labelSize": "L", "measurements": {"chest": 104.0}},
    ]
    response = await auth_client.post(
        "/v1/fit/recommendations",
        json=shirt_payload(variants=variants),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["code"] == "NO_COMPATIBLE_SIZE"
    assert data["recommendedLabelSize"] is None


@pytest.mark.asyncio
async def test_relaxed_preference_uses_relaxed_ease(auth_client: AsyncClient) -> None:
    variants = [
        {"variantId": "shirt-m", "labelSize": "M", "measurements": {"chest": 106.0}},
        {"variantId": "shirt-l", "labelSize": "L", "measurements": {"chest": 110.0}},
        {"variantId": "shirt-xl", "labelSize": "XL", "measurements": {"chest": 114.0}},
    ]
    response = await auth_client.post(
        "/v1/fit/recommendations",
        json=shirt_payload(fit_preference="RELAXED", variants=variants),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["recommendedLabelSize"] == "L"
    assert data["perRegionStatus"]["chest"]["targetGarmentMeasurement"] == 110.0


@pytest.mark.asyncio
async def test_tailor_verified_confidence_higher_than_user_reported(
    auth_client: AsyncClient,
) -> None:
    user_response = await auth_client.post(
        "/v1/fit/recommendations",
        json=shirt_payload(source="USER_REPORTED"),
    )
    tailor_response = await auth_client.post(
        "/v1/fit/recommendations",
        json=shirt_payload(source="TAILOR_VERIFIED"),
    )

    assert user_response.status_code == 200
    assert tailor_response.status_code == 200
    assert tailor_response.json()["confidence"] > user_response.json()["confidence"]


@pytest.mark.asyncio
async def test_ranked_alternatives_are_deterministic(auth_client: AsyncClient) -> None:
    response = await auth_client.post("/v1/fit/recommendations", json=shirt_payload())

    assert response.status_code == 200
    data = response.json()
    ranked_sizes = [item["labelSize"] for item in data["rankedAlternatives"]]
    assert ranked_sizes == ["L", "XL", "M"]
    assert all(item["reasons"] for item in data["rankedAlternatives"])


@pytest.mark.asyncio
async def test_existing_passport_and_product_references(auth_client: AsyncClient) -> None:
    passport_payload = {
        "userId": "fit-ref-user",
        "source": "TAILOR_VERIFIED",
        "measurements": {"chest": 98.0},
        "fitPreferences": {"defaultFit": "REGULAR"},
    }
    passport_response = await auth_client.post("/v1/fit-passports", json=passport_payload)
    assert passport_response.status_code == 201

    product_payload = {
        "category": "MEN_SHIRT",
        "variants": [
            {
                "variantId": "stored-m",
                "labelSize": "M",
                "fitType": "REGULAR",
                "fabricStretch": "NONE",
                "measurements": {"chest": 101.0},
            },
            {
                "variantId": "stored-l",
                "labelSize": "L",
                "fitType": "REGULAR",
                "fabricStretch": "NONE",
                "measurements": {"chest": 106.0},
            },
        ],
    }
    product_response = await auth_client.post(
        "/v1/products/FIT-REF-SHIRT/measurements",
        json=product_payload,
    )
    assert product_response.status_code == 201

    response = await auth_client.post(
        "/v1/fit/recommendations",
        json={
            "fitPassportRef": {"userId": "fit-ref-user", "version": 1},
            "productRef": {"productId": "FIT-REF-SHIRT", "version": 1},
        },
    )

    assert response.status_code == 200
    assert response.json()["recommendedVariant"] == "stored-l"


def test_engine_completes_typical_request_under_200_ms() -> None:
    engine = FitRecommendationEngine()
    fit = FitInput(
        source=MeasurementSource.USER_REPORTED,
        measurements={"chest": 98.0, "shoulder": 45.0, "waist": 82.0},
        default_fit=FitPreferenceType.REGULAR,
    )
    variants = [
        VariantInput(
            variant_id=f"shirt-{index}",
            label_size=str(index),
            fit_type=FitPreferenceType.REGULAR,
            fabric_stretch="NONE",
            measurements={"chest": 96.0 + index, "shoulder": 43.0 + (index * 0.1)},
            verification_status="MERCHANT_REPORTED",
        )
        for index in range(1, 31)
    ]

    start = time.perf_counter()
    result = engine.recommend(
        category=GarmentCategory.MEN_SHIRT,
        fit=fit,
        variants=variants,
    )
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert result["code"] == "RECOMMENDED"
    assert elapsed_ms < 200
