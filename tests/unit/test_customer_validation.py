"""Unit tests for customer image validation logic."""

from __future__ import annotations

from unittest.mock import MagicMock

from app.validation.customer_image import validate_customer_image_bytes
from app.validation.pose import (
    LEFT_ANKLE,
    LEFT_HIP,
    LEFT_SHOULDER,
    LEFT_WRIST,
    NOSE,
    RIGHT_ANKLE,
    RIGHT_HIP,
    RIGHT_SHOULDER,
    RIGHT_WRIST,
    PoseDetection,
    PoseEstimator,
    PoseLandmark,
)
from tests.fixtures.image_factory import (
    bright_image,
    dark_image,
    blurred_image,
    low_resolution_image,
)


def _landmark(x: float, y: float, visibility: float = 0.95) -> PoseLandmark:
    return PoseLandmark(x=x, y=y, visibility=visibility)


def _good_pose() -> PoseDetection:
    landmarks: list[PoseLandmark] = [_landmark(0.5, 0.5) for _ in range(33)]
    landmarks[NOSE] = _landmark(0.5, 0.12)
    landmarks[LEFT_SHOULDER] = _landmark(0.42, 0.22)
    landmarks[RIGHT_SHOULDER] = _landmark(0.58, 0.22)
    landmarks[LEFT_HIP] = _landmark(0.44, 0.52)
    landmarks[RIGHT_HIP] = _landmark(0.56, 0.52)
    landmarks[LEFT_ANKLE] = _landmark(0.45, 0.9)
    landmarks[RIGHT_ANKLE] = _landmark(0.55, 0.9)
    landmarks[LEFT_WRIST] = _landmark(0.32, 0.45)
    landmarks[RIGHT_WRIST] = _landmark(0.68, 0.45)
    return PoseDetection(landmarks=tuple(landmarks), pose_count=1)


def _mock_estimator(pose: PoseDetection | None) -> PoseEstimator:
    estimator = MagicMock(spec=PoseEstimator)
    estimator.detect.return_value = pose
    return estimator


def test_valid_customer_image_with_good_pose() -> None:
    result = validate_customer_image_bytes(
        bright_image(),
        pose_estimator=_mock_estimator(_good_pose()),
    )
    assert result.valid is True
    assert result.quality_score > 0.7
    assert result.errors == []


def test_low_light_rejected() -> None:
    result = validate_customer_image_bytes(
        dark_image(),
        pose_estimator=_mock_estimator(_good_pose()),
    )
    codes = {issue.code for issue in result.errors}
    assert "LOW_LIGHT" in codes
    assert result.valid is False


def test_blurred_image_rejected() -> None:
    result = validate_customer_image_bytes(
        blurred_image(),
        pose_estimator=_mock_estimator(_good_pose()),
    )
    codes = {issue.code for issue in result.errors}
    assert "IMAGE_BLURRED" in codes
    assert result.valid is False


def test_no_person_detected() -> None:
    result = validate_customer_image_bytes(
        bright_image(),
        pose_estimator=_mock_estimator(None),
    )
    assert result.valid is False
    assert any(issue.code == "CUSTOMER_IMAGE_INVALID" for issue in result.errors)


def test_multiple_people_detected() -> None:
    pose = _good_pose()
    pose = PoseDetection(landmarks=pose.landmarks, pose_count=2)
    result = validate_customer_image_bytes(
        bright_image(),
        pose_estimator=_mock_estimator(pose),
    )
    codes = {issue.code for issue in result.errors}
    assert "MULTIPLE_PEOPLE_DETECTED" in codes


def test_feet_not_visible() -> None:
    pose = _good_pose()
    landmarks = list(pose.landmarks)
    landmarks[LEFT_ANKLE] = _landmark(0.45, 0.9, visibility=0.1)
    landmarks[RIGHT_ANKLE] = _landmark(0.55, 0.9, visibility=0.1)
    pose = PoseDetection(landmarks=tuple(landmarks), pose_count=1)

    result = validate_customer_image_bytes(
        bright_image(),
        pose_estimator=_mock_estimator(pose),
    )
    codes = {issue.code for issue in result.errors}
    assert "FEET_NOT_VISIBLE" in codes


def test_low_resolution_rejected() -> None:
    result = validate_customer_image_bytes(
        low_resolution_image(),
        pose_estimator=_mock_estimator(_good_pose()),
    )
    assert result.valid is False
    assert any(issue.code == "CUSTOMER_IMAGE_INVALID" for issue in result.errors)
