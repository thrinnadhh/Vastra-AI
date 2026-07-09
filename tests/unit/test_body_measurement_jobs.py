"""Tests for still-image body measurement PoC jobs."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator

import numpy as np
import pytest
import pytest_asyncio
from app.core.config import Settings
from app.main import create_app
from app.measurements.estimator import (
    BodyMeasurementEstimator,
    BodyMeasurementModelUnavailableError,
    ImageInput,
    MeasurementResult,
)
from app.measurements.job_service import measurement_job_service
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from tests.fixtures.image_factory import encode_image

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    msg = "opencv-python-headless is required for measurement job tests"
    raise RuntimeError(msg) from exc

API_KEY = {"X-API-Key": "test-api-key"}


class SlowEstimator(BodyMeasurementEstimator):
    async def estimate(
        self,
        front_image: ImageInput,
        side_image: ImageInput,
        verified_height_cm: float,
    ) -> MeasurementResult:
        await asyncio.sleep(30)
        raise AssertionError("Slow estimator should be cancelled before completion")


class UnavailableEstimator(BodyMeasurementEstimator):
    async def estimate(
        self,
        front_image: ImageInput,
        side_image: ImageInput,
        verified_height_cm: float,
    ) -> MeasurementResult:
        raise BodyMeasurementModelUnavailableError()


@pytest.fixture(autouse=True)
def reset_measurement_jobs():
    original_estimator = measurement_job_service.estimator
    measurement_job_service._jobs.clear()
    yield
    measurement_job_service.estimator = original_estimator
    measurement_job_service._jobs.clear()


@pytest_asyncio.fixture
async def test_app(test_settings: Settings) -> FastAPI:
    return create_app(test_settings)


@pytest_asyncio.fixture
async def auth_client(test_app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test", headers=API_KEY) as ac:
        yield ac


def person_image(
    *,
    width: int = 720,
    height: int = 1080,
    person_width: int = 240,
    person_height: int = 860,
) -> bytes:
    image = np.full((height, width, 3), 230, dtype=np.uint8)
    x_center = width // 2
    y_top = (height - person_height) // 2
    y_bottom = y_top + person_height
    body_left = x_center - person_width // 2
    body_right = x_center + person_width // 2
    head_width = max(20, int(person_width * 0.18))
    head_height = max(28, int(person_height * 0.06))
    arm_offset = max(18, int(person_width * 0.2))
    arm_thickness = max(12, int(person_width * 0.08))
    leg_half_width = max(12, int(person_width * 0.18))
    cv2.ellipse(
        image,
        (x_center, y_top + head_height),
        (head_width, head_height),
        0,
        0,
        360,
        (65, 80, 170),
        -1,
    )
    cv2.rectangle(image, (body_left, y_top + 95), (body_right, y_bottom - 135), (55, 70, 155), -1)
    cv2.line(
        image,
        (body_left - arm_offset, y_top + 150),
        (body_left - arm_offset, y_bottom - 210),
        (55, 70, 155),
        arm_thickness,
    )
    cv2.line(
        image,
        (body_right + arm_offset, y_top + 150),
        (body_right + arm_offset, y_bottom - 210),
        (55, 70, 155),
        arm_thickness,
    )
    cv2.rectangle(
        image,
        (x_center - leg_half_width, y_bottom - 135),
        (x_center - 4, y_bottom),
        (55, 70, 155),
        -1,
    )
    cv2.rectangle(
        image,
        (x_center + 4, y_bottom - 135),
        (x_center + leg_half_width, y_bottom),
        (55, 70, 155),
        -1,
    )
    return encode_image(image)


def consent() -> str:
    return json.dumps(
        {
            "consentGiven": True,
            "consentVersion": "test-v1",
            "capturePurpose": "body_measurement_poc",
        }
    )


def job_files(
    front: bytes | None = None, side: bytes | None = None
) -> dict[str, tuple[str, bytes, str]]:
    files: dict[str, tuple[str, bytes, str]] = {}
    if front is not None:
        files["frontImage"] = ("front.jpg", front, "image/jpeg")
    if side is not None:
        files["sideImage"] = ("side.jpg", side, "image/jpeg")
    return files


async def wait_for_terminal(client: AsyncClient, job_id: str) -> dict[str, object]:
    for _ in range(30):
        response = await client.get(f"/v1/measurements/jobs/{job_id}")
        assert response.status_code == 200
        data = response.json()
        if data["status"] in {"SUCCESS", "FAILED", "CANCELLED"}:
            return data
        await asyncio.sleep(0.01)
    raise AssertionError("Measurement job did not reach a terminal state")


@pytest.mark.asyncio
async def test_valid_front_and_side_images_generate_uncertain_measurements(
    auth_client: AsyncClient,
) -> None:
    response = await auth_client.post(
        "/v1/measurements/jobs",
        files=job_files(
            front=person_image(person_width=260),
            side=person_image(person_width=135),
        ),
        data={"verifiedHeightCm": "178", "consentMetadata": consent()},
    )

    assert response.status_code == 202
    data = await wait_for_terminal(auth_client, response.json()["jobId"])
    assert data["status"] == "SUCCESS"
    assert "tailor" in data["disclaimer"].lower()
    measurements = data["result"]["measurements"]
    for name in (
        "height",
        "shoulder",
        "chest_or_bust",
        "waist",
        "hip",
        "neck",
        "sleeve",
        "arm_length",
        "inseam",
        "outseam",
        "thigh",
    ):
        estimate = measurements[name]
        assert estimate["value"] > 0
        assert 0 <= estimate["confidence"] <= 1
        assert estimate["lowerBound"] <= estimate["value"] <= estimate["upperBound"]
        assert estimate["source"] == "GEOMETRIC_STILL_IMAGE_POC"
        assert estimate["modelVersion"] == "geometric-body-poc-v0.1"


@pytest.mark.asyncio
async def test_missing_side_image_is_rejected(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/v1/measurements/jobs",
        files=job_files(front=person_image()),
        data={"verifiedHeightCm": "178", "consentMetadata": consent()},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_height_missing_is_rejected(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/v1/measurements/jobs",
        files=job_files(front=person_image(), side=person_image(person_width=130)),
        data={"consentMetadata": consent()},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_pose_mismatch_between_images_fails_job(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/v1/measurements/jobs",
        files=job_files(front=person_image(person_width=240), side=person_image(person_width=235)),
        data={"verifiedHeightCm": "178", "consentMetadata": consent()},
    )

    assert response.status_code == 202
    data = await wait_for_terminal(auth_client, response.json()["jobId"])
    assert data["status"] == "FAILED"
    assert data["error"]["code"] == "POSE_MISMATCH"


@pytest.mark.asyncio
async def test_different_people_detected_fails_job(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/v1/measurements/jobs",
        files=job_files(
            front=person_image(person_width=250, person_height=860),
            side=person_image(person_width=120, person_height=620),
        ),
        data={"verifiedHeightCm": "178", "consentMetadata": consent()},
    )

    assert response.status_code == 202
    data = await wait_for_terminal(auth_client, response.json()["jobId"])
    assert data["status"] == "FAILED"
    assert data["error"]["code"] == "DIFFERENT_PEOPLE_DETECTED"


@pytest.mark.asyncio
async def test_low_confidence_output_is_labelled(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/v1/measurements/jobs",
        files=job_files(
            front=person_image(person_width=110, person_height=430),
            side=person_image(person_width=55, person_height=430),
        ),
        data={"verifiedHeightCm": "178", "consentMetadata": consent()},
    )

    assert response.status_code == 202
    data = await wait_for_terminal(auth_client, response.json()["jobId"])
    assert data["status"] == "SUCCESS"
    assert data["result"]["quality"] == "LOW"
    assert data["result"]["measurements"]["waist"]["confidence"] < 0.5


@pytest.mark.asyncio
async def test_job_cancellation(auth_client: AsyncClient) -> None:
    measurement_job_service.estimator = SlowEstimator()
    response = await auth_client.post(
        "/v1/measurements/jobs",
        files=job_files(front=person_image(), side=person_image(person_width=130)),
        data={"verifiedHeightCm": "178", "consentMetadata": consent()},
    )

    assert response.status_code == 202
    cancel_response = await auth_client.delete(f"/v1/measurements/jobs/{response.json()['jobId']}")

    assert cancel_response.status_code == 200
    assert cancel_response.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_model_unavailable_fails_job(auth_client: AsyncClient) -> None:
    measurement_job_service.estimator = UnavailableEstimator()
    response = await auth_client.post(
        "/v1/measurements/jobs",
        files=job_files(front=person_image(), side=person_image(person_width=130)),
        data={"verifiedHeightCm": "178", "consentMetadata": consent()},
    )

    assert response.status_code == 202
    data = await wait_for_terminal(auth_client, response.json()["jobId"])
    assert data["status"] == "FAILED"
    assert data["error"]["code"] == "BODY_MEASUREMENT_MODEL_UNAVAILABLE"
