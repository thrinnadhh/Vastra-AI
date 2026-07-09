"""Unit and integration tests for the Garment Measurement module."""

from __future__ import annotations

import io
from collections.abc import AsyncGenerator

import openpyxl
import pytest
import pytest_asyncio
from app.api.dependencies import get_db_session
from app.core.config import Settings
from app.main import create_app
from app.models.database import (
    Base,
)
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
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
    """Client with no authentication headers."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.anyio
async def test_auth_required(unauth_client: AsyncClient, auth_client: AsyncClient) -> None:
    """Verify that authentication is enforced on garment routes."""
    # Unauthorized request should get 401
    resp = await unauth_client.get("/v1/products/PROD-1/measurements")
    assert resp.status_code == 401

    # Authorized request to missing product should get 404
    resp = await auth_client.get("/v1/products/PROD-1/measurements")
    assert resp.status_code == 404


@pytest.mark.anyio
async def test_single_product_creation_and_retrieval(auth_client: AsyncClient) -> None:
    """Verify posting product measurements for a variant, and fetching them."""
    payload = {
        "category": "MEN_SHIRT",
        "variants": [
            {
                "variantId": "VAR-SHIRT-M",
                "labelSize": "M",
                "fitType": "REGULAR",
                "fabric": "Cotton 100%",
                "fabricStretch": "NONE",
                "merchantReference": "MERCH-M-1",
                "measurements": {
                    "chest": 104.0,
                    "waist": 98.0,
                    "shoulder": 46.0,
                    "sleeve": 63.5,
                    "length": 76.0,
                },
                "alterationLimits": {
                    "lengthMin": -2.0,
                    "lengthMax": 4.0,
                },
            }
        ],
    }

    # 1. POST single product variant
    resp = await auth_client.post("/v1/products/PROD-SHIRT-1/measurements", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert len(data) == 1
    assert data[0]["productId"] == "PROD-SHIRT-1"
    assert data[0]["variantId"] == "VAR-SHIRT-M"
    assert data[0]["version"] == 1
    assert data[0]["measurements"]["chest"] == 104.0
    assert data[0]["alterationLimits"]["lengthMin"] == -2.0

    # 2. GET product measurements
    resp_get = await auth_client.get("/v1/products/PROD-SHIRT-1/measurements")
    assert resp_get.status_code == 200
    get_data = resp_get.json()
    assert len(get_data) == 1
    assert get_data[0]["variantId"] == "VAR-SHIRT-M"

    # 3. GET specific variant measurements
    resp_var = await auth_client.get("/v1/products/PROD-SHIRT-1/variants/VAR-SHIRT-M/measurements")
    assert resp_var.status_code == 200
    var_data = resp_var.json()
    assert var_data["variantId"] == "VAR-SHIRT-M"
    assert var_data["measurements"]["chest"] == 104.0


@pytest.mark.anyio
async def test_multiple_variants_and_versioning(auth_client: AsyncClient) -> None:
    """Verify multiple size variants can be created and versioned individually."""
    payload = {
        "category": "TSHIRT",
        "variants": [
            {
                "variantId": "VAR-TEE-S",
                "labelSize": "S",
                "fitType": "SLIM",
                "fabricStretch": "MEDIUM",
                "measurements": {"chest": 96.0, "length": 68.0},
            },
            {
                "variantId": "VAR-TEE-L",
                "labelSize": "L",
                "fitType": "SLIM",
                "fabricStretch": "MEDIUM",
                "measurements": {"chest": 108.0, "length": 72.0},
            },
        ],
    }

    # Ingest product
    resp = await auth_client.post("/v1/products/PROD-TEE/measurements", json=payload)
    assert resp.status_code == 201
    assert len(resp.json()) == 2

    # Append a new version to variant VAR-TEE-S
    version_payload = {
        "source": "TAILOR_MEASURE",
        "measurements": {"chest": 97.0, "length": 68.5},
        "alterationLimits": {"waistMin": -1.0, "waistMax": 1.0},
    }
    resp_v2 = await auth_client.post(
        "/v1/products/PROD-TEE/variants/VAR-TEE-S/measurements/versions", json=version_payload
    )
    assert resp_v2.status_code == 201
    v2_data = resp_v2.json()
    assert v2_data["version"] == 2
    assert v2_data["measurements"]["chest"] == 97.0
    assert v2_data["source"] == "TAILOR_MEASURE"
    assert v2_data["verificationStatus"] == "TAILOR_VERIFIED"

    # Get latest measurements for product should show S (v2) and L (v1)
    resp_all = await auth_client.get("/v1/products/PROD-TEE/measurements")
    assert resp_all.status_code == 200
    all_items = sorted(resp_all.json(), key=lambda x: x["variantId"])
    assert all_items[0]["variantId"] == "VAR-TEE-L"
    assert all_items[0]["version"] == 1
    assert all_items[1]["variantId"] == "VAR-TEE-S"
    assert all_items[1]["version"] == 2


@pytest.mark.anyio
async def test_csv_import_success_and_conversions(
    auth_client: AsyncClient, test_db: async_sessionmaker[AsyncSession]
) -> None:
    """Verify importing from CSV succeeds, converts units (inches to cm), and flags warnings."""
    # CSV with 1 shirt in inches, and 1 trousers in cm
    csv_data = (
        "productId,variantId,labelSize,category,fitType,fabric,fabricStretch,unit,chest,waist,shoulder,sleeve,length,hip,inseam\n"
        "PROD-CSV-SHIRT,CSV-SHIRT-M,M,MEN_SHIRT,REGULAR,Cotton,NONE,IN,40.0,38.0,18.0,25.0,30.0,,\n"
        "PROD-CSV-PANT,CSV-PANT-32,32,TROUSERS,SLIM,Denim,LOW,CM,,82.0,,,100.0,102.0,80.0\n"
    )

    files = {"file": ("import.csv", csv_data.encode("utf-8"), "text/csv")}
    resp = await auth_client.post("/v1/products/measurements/import", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "COMPLETED"
    assert data["totalRows"] == 2
    assert data["successRows"] == 2
    assert data["errorRows"] == 0
    assert len(data["errors"]) == 0

    # Ensure measurements were converted: 40 inches -> 101.6 cm
    resp_shirt = await auth_client.get(
        "/v1/products/PROD-CSV-SHIRT/variants/CSV-SHIRT-M/measurements"
    )
    assert resp_shirt.status_code == 200
    shirt_data = resp_shirt.json()
    assert shirt_data["measurements"]["chest"] == 101.6  # 40.0 * 2.54 = 101.60

    # Ensure trousers measurements: waist 82 cm
    resp_pant = await auth_client.get(
        "/v1/products/PROD-CSV-PANT/variants/CSV-PANT-32/measurements"
    )
    assert resp_pant.status_code == 200
    pant_data = resp_pant.json()
    assert pant_data["measurements"]["waist"] == 82.0


@pytest.mark.anyio
async def test_excel_import_success(auth_client: AsyncClient) -> None:
    """Verify importing from Excel (.xlsx) parses headers and data correctly."""
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    # Add headers
    headers = [
        "productId",
        "variantId",
        "labelSize",
        "category",
        "fitType",
        "fabricStretch",
        "unit",
        "chest",
        "length",
    ]
    ws.append(headers)
    # Add valid upper-body row
    ws.append(["PROD-XL-SHIRT", "VAR-XL-S", "S", "TSHIRT", "SLIM", "HIGH", "CM", 92.0, 66.0])

    out = io.BytesIO()
    wb.save(out)
    excel_bytes = out.getvalue()

    files = {
        "file": (
            "import.xlsx",
            excel_bytes,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }
    resp = await auth_client.post("/v1/products/measurements/import", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "COMPLETED"
    assert data["successRows"] == 1
    assert data["errorRows"] == 0


@pytest.mark.anyio
async def test_import_validation_failures(auth_client: AsyncClient) -> None:
    """Verify row-level errors and progression warnings are captured correctly in imports."""
    # 1. Missing required field (missing product ID / fitType / fabricStretch)
    # 2. Impossible values (chest = 900 cm)
    # 3. Duplicate variant in same file
    # 4. Non-monotonic sizes warning (XL smaller than L)
    # 5. Missing critical measurement (missing chest for upper-body)
    csv_data = (
        "productId,variantId,labelSize,category,fitType,fabric,fabricStretch,unit,chest,length\n"
        # missing variantId:
        "PROD-BAD,,M,MEN_SHIRT,REGULAR,Cotton,NONE,CM,100,75\n"
        # chest 950 cm (impossible):
        "PROD-IMPOSSIBLE,VAR-IMP,M,MEN_SHIRT,REGULAR,Cotton,NONE,CM,950,75\n"
        "PROD-DUP,VAR-D,S,TSHIRT,REGULAR,Cotton,NONE,CM,92,68\n"
        # duplicate variantId VAR-D in same file:
        "PROD-DUP,VAR-D,M,TSHIRT,REGULAR,Cotton,NONE,CM,96,70\n"
        "PROD-PROG,VAR-L,L,TSHIRT,REGULAR,Cotton,NONE,CM,104,74\n"
        # XL chest (98) smaller than L (104):
        "PROD-PROG,VAR-XL,XL,TSHIRT,REGULAR,Cotton,NONE,CM,98,76\n"
        # missing chest for upper-body:
        "PROD-MISSING,VAR-MIS,M,MEN_SHIRT,REGULAR,Cotton,NONE,CM,,75\n"
    )

    files = {"file": ("import.csv", csv_data.encode("utf-8"), "text/csv")}
    resp = await auth_client.post("/v1/products/measurements/import", files=files)
    assert resp.status_code == 200
    data = resp.json()

    # Errors check
    errors = data["errors"]
    assert len(errors) >= 4  # VariantId, Impossible chest, Duplicate variant, Missing chest

    # Verify duplicate variant row number identification
    dup_err = [e for e in errors if "Duplicate variant" in e["message"]][0]
    assert dup_err["row"] == 5  # Second instance of VAR-D is on row 5

    # Warnings check (size progression XL smaller than L)
    warnings = data["warnings"]
    assert len(warnings) >= 1
    prog_warn = [w for w in warnings if "Non-monotonic size progression" in w["message"]][0]
    assert "PROD-PROG" in prog_warn["message"]


@pytest.mark.anyio
async def test_direct_product_measurement_rejects_impossible_values(
    auth_client: AsyncClient,
) -> None:
    """Direct JSON ingestion must enforce the same hard bounds as bulk import."""
    payload = {
        "category": "MEN_SHIRT",
        "variants": [
            {
                "variantId": "BAD-M",
                "labelSize": "M",
                "fitType": "REGULAR",
                "fabricStretch": "NONE",
                "measurements": {"chest": 950.0},
            }
        ],
    }

    resp = await auth_client.post("/v1/products/PROD-BAD-DIRECT/measurements", json=payload)

    assert resp.status_code == 400
    data = resp.json()
    assert data["error"]["code"] == "INVALID_GARMENT_MEASUREMENTS"
    assert "impossible value" in data["error"]["message"]


@pytest.mark.anyio
async def test_direct_product_measurement_rejects_missing_required_measurement(
    auth_client: AsyncClient,
) -> None:
    """Direct JSON ingestion must reject category-critical missing measurements."""
    payload = {
        "category": "MEN_SHIRT",
        "variants": [
            {
                "variantId": "NO-CHEST-M",
                "labelSize": "M",
                "fitType": "REGULAR",
                "fabricStretch": "NONE",
                "measurements": {"length": 74.0},
            }
        ],
    }

    resp = await auth_client.post("/v1/products/PROD-MISSING-DIRECT/measurements", json=payload)

    assert resp.status_code == 400
    data = resp.json()
    assert data["error"]["code"] == "INVALID_GARMENT_MEASUREMENTS"
    assert "Missing required measurement 'chest'" in data["error"]["message"]


@pytest.mark.anyio
async def test_variant_ids_are_scoped_to_product(auth_client: AsyncClient) -> None:
    """Merchant-local variant IDs like M can repeat across products."""
    payload = {
        "category": "TSHIRT",
        "variants": [
            {
                "variantId": "M",
                "labelSize": "M",
                "fitType": "REGULAR",
                "fabricStretch": "NONE",
                "measurements": {"chest": 102.0},
            }
        ],
    }

    first = await auth_client.post("/v1/products/PROD-LOCAL-A/measurements", json=payload)
    second = await auth_client.post("/v1/products/PROD-LOCAL-B/measurements", json=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()[0]["variantId"] == "M"
    assert second.json()[0]["variantId"] == "M"


@pytest.mark.anyio
async def test_persisted_verification_status_can_raise_confidence(
    auth_client: AsyncClient,
) -> None:
    """Stored product measurements can carry tailor verification metadata."""
    payload = {
        "category": "MEN_SHIRT",
        "variants": [
            {
                "variantId": "VERIFIED-M",
                "labelSize": "M",
                "fitType": "REGULAR",
                "fabricStretch": "NONE",
                "verificationStatus": "TAILOR_VERIFIED",
                "measurements": {"chest": 106.0},
            }
        ],
    }

    resp = await auth_client.post("/v1/products/PROD-VERIFIED/measurements", json=payload)

    assert resp.status_code == 201
    assert resp.json()[0]["verificationStatus"] == "TAILOR_VERIFIED"
