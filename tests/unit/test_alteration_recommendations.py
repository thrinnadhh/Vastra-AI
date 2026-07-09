"""Tests for deterministic alteration recommendation engine and API."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from app.core.config import Settings
from app.main import create_app
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient


@pytest_asyncio.fixture
async def test_app(test_settings: Settings) -> FastAPI:
    return create_app(test_settings)


@pytest_asyncio.fixture
async def auth_client(test_app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=test_app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"X-API-Key": "test-api-key"},
    ) as ac:
        yield ac


def alteration_payload(
    *,
    category: str = "MEN_SHIRT",
    target: dict[str, float] | None = None,
    actual: dict[str, float] | None = None,
    limits: dict[str, float] | None = None,
    fabric_stretch: str = "NONE",
    lining: dict[str, object] | None = None,
    embroidery: list[str] | None = None,
    zips: list[str] | None = None,
    pockets: list[str] | None = None,
    construction: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "fitPassport": {
            "source": "USER_REPORTED",
            "measurements": {"chest": 98.0, "waist": 82.0, "sleeve": 62.0},
        },
        "selectedVariant": {
            "variantId": "base-m",
            "labelSize": "M",
            "category": category,
        },
        "targetGarmentMeasurements": target or {"sleeve": 62.0},
        "actualGarmentMeasurements": actual or {"sleeve": 63.5},
        "alterationLimits": limits or {},
        "fabricStretch": fabric_stretch,
        "lining": lining or {"present": False, "regions": []},
        "embroideryPlacement": embroidery or [],
        "zipPlacement": zips or [],
        "pocketPlacement": pockets or [],
        "constructionMetadata": construction or {"seamAllowanceCm": {}},
    }


async def estimate(auth_client: AsyncClient, payload: dict[str, object]) -> dict[str, object]:
    response = await auth_client.post("/v1/alterations/estimate", json=payload)
    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
async def test_sleeve_shortening_by_1_5_cm(auth_client: AsyncClient) -> None:
    data = await estimate(auth_client, alteration_payload())

    operation = data["recommendedOperations"][0]
    assert operation["operation"] == "SLEEVE_SHORTEN"
    assert operation["region"] == "sleeve"
    assert operation["amountCm"] == 1.5
    assert operation["feasibility"] == "LIKELY"
    assert operation["tailorConfirmationRequired"] is False
    assert data["ruleVersion"] == "alteration-rules-v1.0"


@pytest.mark.asyncio
async def test_trouser_hemming(auth_client: AsyncClient) -> None:
    data = await estimate(
        auth_client,
        alteration_payload(
            category="TROUSERS",
            target={"inseam": 76.0},
            actual={"inseam": 79.0},
            limits={"lengthMin": -8.0},
        ),
    )

    operation = data["recommendedOperations"][0]
    assert operation["operation"] == "TROUSER_LENGTH_SHORTEN"
    assert operation["region"] == "inseam"
    assert operation["amountCm"] == 3.0


@pytest.mark.asyncio
async def test_waist_reduction(auth_client: AsyncClient) -> None:
    data = await estimate(
        auth_client,
        alteration_payload(
            category="TROUSERS",
            target={"waist": 80.0},
            actual={"waist": 83.0},
            limits={"waistMin": -4.0},
        ),
    )

    operation = data["recommendedOperations"][0]
    assert operation["operation"] == "WAIST_TAKE_IN"
    assert operation["region"] == "waist"
    assert operation["feasibility"] == "LIKELY"


@pytest.mark.asyncio
async def test_expansion_beyond_seam_allowance_is_not_supported(
    auth_client: AsyncClient,
) -> None:
    data = await estimate(
        auth_client,
        alteration_payload(
            category="TROUSERS",
            target={"waist": 84.0},
            actual={"waist": 80.0},
            limits={"waistMax": 5.0},
            construction={"seamAllowanceCm": {"waist": 2.0}},
        ),
    )

    operation = data["recommendedOperations"][0]
    assert operation["operation"] == "EXPAND"
    assert operation["feasibility"] == "NOT_SUPPORTED"
    assert operation["tailorConfirmationRequired"] is True
    assert any("seam allowance" in flag for flag in operation["flags"])


@pytest.mark.asyncio
async def test_embroidery_conflict_is_unlikely(auth_client: AsyncClient) -> None:
    data = await estimate(
        auth_client,
        alteration_payload(
            target={"sleeve": 62.0},
            actual={"sleeve": 64.0},
            embroidery=["sleeve"],
        ),
    )

    operation = data["recommendedOperations"][0]
    assert operation["feasibility"] == "UNLIKELY"
    assert operation["tailorConfirmationRequired"] is True
    assert any("Embroidery" in flag for flag in operation["flags"])


@pytest.mark.asyncio
async def test_lined_garment_is_uncertain(auth_client: AsyncClient) -> None:
    data = await estimate(
        auth_client,
        alteration_payload(
            target={"length": 70.0},
            actual={"length": 72.0},
            lining={"present": True, "regions": ["length"]},
        ),
    )

    operation = data["recommendedOperations"][0]
    assert operation["operation"] == "HEM"
    assert operation["feasibility"] == "UNCERTAIN"
    assert operation["tailorConfirmationRequired"] is True


@pytest.mark.asyncio
async def test_missing_construction_data_makes_expansion_uncertain(
    auth_client: AsyncClient,
) -> None:
    data = await estimate(
        auth_client,
        alteration_payload(
            category="TROUSERS",
            target={"waist": 81.5},
            actual={"waist": 80.0},
            limits={"waistMax": 3.0},
            construction={"seamAllowanceCm": {}},
        ),
    )

    operation = data["recommendedOperations"][0]
    assert operation["operation"] == "EXPAND"
    assert operation["feasibility"] == "UNCERTAIN"
    assert operation["tailorConfirmationRequired"] is True
    assert any("seam allowance is missing" in flag for flag in operation["flags"])


@pytest.mark.asyncio
async def test_no_alteration_required(auth_client: AsyncClient) -> None:
    data = await estimate(
        auth_client,
        alteration_payload(
            target={"sleeve": 62.0, "waist": 80.0},
            actual={"sleeve": 62.4, "waist": 80.3},
        ),
    )

    assert data["recommendedOperations"] == []
    assert data["noAlterationRequired"] is True


@pytest.mark.asyncio
async def test_multiple_alterations_are_deterministic(auth_client: AsyncClient) -> None:
    payload = alteration_payload(
        category="TROUSERS",
        target={"inseam": 76.0, "waist": 80.0, "thigh": 58.0},
        actual={"inseam": 79.0, "waist": 83.0, "thigh": 61.0},
        limits={"lengthMin": -8.0, "waistMin": -4.0},
    )

    first = await estimate(auth_client, payload)
    second = await estimate(auth_client, payload)

    first_operations = first["recommendedOperations"]
    assert first_operations == second["recommendedOperations"]
    assert [operation["operation"] for operation in first_operations] == [
        "TROUSER_LENGTH_SHORTEN",
        "WAIST_TAKE_IN",
        "TAPER",
    ]
