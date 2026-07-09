"""Integration tests for validation API endpoints."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from app.validation.pose import PoseDetection, PoseEstimator, PoseLandmark
from httpx import AsyncClient
from tests.fixtures.image_factory import bright_image, garment_image

API_KEY = {"X-API-Key": "test-api-key"}


def _landmark(x: float, y: float, visibility: float = 0.95) -> PoseLandmark:
    return PoseLandmark(x=x, y=y, visibility=visibility)


def _good_pose() -> PoseDetection:
    landmarks: list[PoseLandmark] = [_landmark(0.5, 0.5) for _ in range(33)]
    landmarks[0] = _landmark(0.5, 0.12)
    landmarks[11] = _landmark(0.42, 0.22)
    landmarks[12] = _landmark(0.58, 0.22)
    landmarks[15] = _landmark(0.32, 0.45)
    landmarks[16] = _landmark(0.68, 0.45)
    landmarks[23] = _landmark(0.44, 0.52)
    landmarks[24] = _landmark(0.56, 0.52)
    landmarks[27] = _landmark(0.45, 0.9)
    landmarks[28] = _landmark(0.55, 0.9)
    return PoseDetection(landmarks=tuple(landmarks), pose_count=1)


@pytest.fixture
def mock_pose_estimator(monkeypatch: pytest.MonkeyPatch) -> None:
    estimator = MagicMock(spec=PoseEstimator)
    estimator.detect.return_value = _good_pose()
    monkeypatch.setattr(
        "app.validation.customer_image.get_pose_estimator",
        lambda: estimator,
    )


@pytest.mark.asyncio
async def test_customer_validate_requires_api_key(client: AsyncClient) -> None:
    response = await client.post("/v1/images/customer/validate")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_customer_validate_multipart(
    client: AsyncClient,
    mock_pose_estimator: None,
) -> None:
    files = {"file": ("customer.jpg", bright_image(), "image/jpeg")}
    response = await client.post(
        "/v1/images/customer/validate",
        headers=API_KEY,
        files=files,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True
    assert "qualityScore" in data


@pytest.mark.asyncio
async def test_customer_validate_json_with_image_id(
    client: AsyncClient,
    app,
    mock_pose_estimator: None,
) -> None:
    storage = app.state.storage
    await storage.put_object("images/customer/IMG-1", bright_image(), "image/jpeg")

    response = await client.post(
        "/v1/images/customer/validate",
        headers={**API_KEY, "Content-Type": "application/json"},
        json={"imageId": "IMG-1"},
    )
    assert response.status_code == 200
    assert response.json()["valid"] is True


@pytest.mark.asyncio
async def test_garment_validate_multipart(client: AsyncClient) -> None:
    files = {"file": ("garment.jpg", garment_image(), "image/jpeg")}
    data = {"category": "MEN_SHIRT"}
    response = await client.post(
        "/v1/images/garment/validate",
        headers=API_KEY,
        files=files,
        data=data,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["suppliedCategory"] == "MEN_SHIRT"
    assert body["validatedCategory"] == "MEN_SHIRT"
    assert body["detectedCategory"] is None


@pytest.mark.asyncio
async def test_garment_validate_unsupported_category(client: AsyncClient) -> None:
    files = {"file": ("garment.jpg", garment_image(), "image/jpeg")}
    data = {"category": "SAREE"}
    response = await client.post(
        "/v1/images/garment/validate",
        headers=API_KEY,
        files=files,
        data=data,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert any(err["code"] == "UNSUPPORTED_CATEGORY" for err in body["errors"])
