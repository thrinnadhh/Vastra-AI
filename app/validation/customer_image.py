"""Customer full-body image validation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.validation.blur import detect_blur
from app.validation.image_loader import decode_image_bytes, image_dimensions
from app.validation.lighting import analyze_lighting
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
    get_pose_estimator,
    landmark_visible,
)
from app.validation.rules import CustomerValidationResult, ValidationIssue, get_customer_rules

if TYPE_CHECKING:
    pass


def validate_customer_image_bytes(
    data: bytes,
    pose_estimator: PoseEstimator | None = None,
) -> CustomerValidationResult:
    """Validate a customer photograph for measurement and try-on readiness."""
    rules = get_customer_rules()
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []
    score_parts: list[float] = []

    try:
        image = decode_image_bytes(data)
    except ValueError:
        return CustomerValidationResult(
            valid=False,
            quality_score=0.0,
            errors=[
                ValidationIssue(
                    code="CUSTOMER_IMAGE_INVALID",
                    message="The uploaded file is not a readable image.",
                )
            ],
        )

    width, height = image_dimensions(image)
    min_width = int(rules.get("min_width", 480))
    min_height = int(rules.get("min_height", 720))
    if width < min_width or height < min_height:
        errors.append(
            ValidationIssue(
                code="CUSTOMER_IMAGE_INVALID",
                message=(
                    f"Image resolution is too low ({width}x{height}). "
                    f"Use at least {min_width}x{min_height}."
                ),
            )
        )
        score_parts.append(0.2)
    else:
        score_parts.append(1.0)

    blur_threshold = float(rules.get("blur_variance_threshold", 80.0))
    blur = detect_blur(image, blur_threshold)
    if blur.is_blurred:
        errors.append(
            ValidationIssue(
                code="IMAGE_BLURRED",
                message="Hold the camera steady and retake the photo in sharper focus.",
            )
        )
        score_parts.append(0.2)
    else:
        score_parts.append(min(1.0, blur.variance / (blur_threshold * 3)))

    lighting = analyze_lighting(
        image,
        min_brightness=float(rules.get("min_brightness", 45.0)),
        max_brightness=float(rules.get("max_brightness", 220.0)),
    )
    if lighting.is_low_light:
        errors.append(
            ValidationIssue(
                code="LOW_LIGHT",
                message="Move to a brighter location.",
            )
        )
        score_parts.append(0.3)
    elif lighting.is_overexposed:
        warnings.append(
            ValidationIssue(
                code="HIGH_LIGHT",
                message="Reduce direct light on the subject to preserve detail.",
            )
        )
        score_parts.append(0.6)
    else:
        score_parts.append(1.0)

    estimator = pose_estimator or get_pose_estimator()
    pose = estimator.detect(image)
    min_visibility = float(rules.get("min_visibility", 0.5))

    if pose is None:
        errors.append(
            ValidationIssue(
                code="CUSTOMER_IMAGE_INVALID",
                message="No person was detected. Stand in frame with a plain background.",
            )
        )
        return _finalize(errors, warnings, score_parts)

    if pose.pose_count > 1:
        errors.append(
            ValidationIssue(
                code="MULTIPLE_PEOPLE_DETECTED",
                message="Only one person should be visible in the photo.",
            )
        )
        score_parts.append(0.0)

    pose_errors, pose_warnings, pose_score = _validate_pose_geometry(pose, rules, min_visibility)
    errors.extend(pose_errors)
    warnings.extend(pose_warnings)
    score_parts.append(pose_score)

    return _finalize(errors, warnings, score_parts)


def _validate_pose_geometry(
    pose: PoseDetection,
    rules: dict[str, Any],
    min_visibility: float,
) -> tuple[list[ValidationIssue], list[ValidationIssue], float]:
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []
    checks_passed = 0
    total_checks = 8

    landmarks = pose.landmarks
    required = {
        "head": landmarks[NOSE],
        "left_shoulder": landmarks[LEFT_SHOULDER],
        "right_shoulder": landmarks[RIGHT_SHOULDER],
        "left_hip": landmarks[LEFT_HIP],
        "right_hip": landmarks[RIGHT_HIP],
        "left_ankle": landmarks[LEFT_ANKLE],
        "right_ankle": landmarks[RIGHT_ANKLE],
    }

    if not all(landmark_visible(lm, min_visibility) for lm in required.values()):
        errors.append(
            ValidationIssue(
                code="BODY_CROPPED",
                message="The full body is not visible. Include your head and both feet.",
            )
        )
    else:
        checks_passed += 1

    head = landmarks[NOSE]
    if not landmark_visible(head, min_visibility):
        errors.append(
            ValidationIssue(
                code="BODY_CROPPED",
                message="Your head is not visible. Step back and keep your head in frame.",
            )
        )
    else:
        checks_passed += 1

    left_ankle = landmarks[LEFT_ANKLE]
    right_ankle = landmarks[RIGHT_ANKLE]
    if not landmark_visible(left_ankle, min_visibility) or not landmark_visible(
        right_ankle, min_visibility
    ):
        errors.append(
            ValidationIssue(
                code="FEET_NOT_VISIBLE",
                message="Move farther from the camera so both feet are visible.",
            )
        )
    else:
        checks_passed += 1

    ys = [lm.y for lm in landmarks if landmark_visible(lm, min_visibility * 0.8)]
    if ys:
        body_height = max(ys) - min(ys)
        min_ratio = float(rules.get("min_person_height_ratio", 0.55))
        max_ratio = float(rules.get("max_person_height_ratio", 0.95))
        if body_height < min_ratio:
            errors.append(
                ValidationIssue(
                    code="CUSTOMER_IMAGE_INVALID",
                    message=(
                        "You are too far from the camera. Move closer so your body fills the frame."
                    ),
                )
            )
        elif body_height > max_ratio:
            warnings.append(
                ValidationIssue(
                    code="CUSTOMER_TOO_CLOSE",
                    message="Step slightly back so your full body fits comfortably in frame.",
                )
            )
        else:
            checks_passed += 1

    left_shoulder = landmarks[LEFT_SHOULDER]
    right_shoulder = landmarks[RIGHT_SHOULDER]
    if landmark_visible(left_shoulder, min_visibility) and landmark_visible(
        right_shoulder, min_visibility
    ):
        shoulder_delta = abs(left_shoulder.y - right_shoulder.y)
        max_delta = float(rules.get("front_facing_shoulder_delta_max", 0.18))
        nose_between_shoulders = (
            min(left_shoulder.x, right_shoulder.x)
            <= head.x
            <= max(left_shoulder.x, right_shoulder.x)
        )
        if shoulder_delta > max_delta or not nose_between_shoulders:
            errors.append(
                ValidationIssue(
                    code="CUSTOMER_IMAGE_INVALID",
                    message="Stand facing the camera directly with shoulders level.",
                )
            )
        else:
            checks_passed += 1

    if _arms_covering_torso(landmarks, float(rules.get("torso_arm_overlap_max", 0.35))):
        errors.append(
            ValidationIssue(
                code="CUSTOMER_IMAGE_INVALID",
                message="Keep arms slightly away from your torso.",
            )
        )
    else:
        checks_passed += 1

    visible_count = sum(1 for lm in landmarks if landmark_visible(lm, min_visibility))
    if visible_count < 18:
        errors.append(
            ValidationIssue(
                code="BODY_CROPPED",
                message="Parts of the body appear obstructed. Use a clear, unobstructed pose.",
            )
        )
    else:
        checks_passed += 1

    hip_center_x = (landmarks[LEFT_HIP].x + landmarks[RIGHT_HIP].x) / 2
    shoulder_center_x = (landmarks[LEFT_SHOULDER].x + landmarks[RIGHT_SHOULDER].x) / 2
    if abs(hip_center_x - shoulder_center_x) > 0.12:
        warnings.append(
            ValidationIssue(
                code="POSE_LEANING",
                message="Stand upright and centered for best measurement accuracy.",
            )
        )
    else:
        checks_passed += 1

    score = checks_passed / total_checks
    return errors, warnings, score


def _arms_covering_torso(landmarks: tuple[PoseLandmark, ...], overlap_max: float) -> bool:
    left_shoulder = landmarks[LEFT_SHOULDER]
    right_shoulder = landmarks[RIGHT_SHOULDER]
    left_hip = landmarks[LEFT_HIP]
    right_hip = landmarks[RIGHT_HIP]
    left_wrist = landmarks[LEFT_WRIST]
    right_wrist = landmarks[RIGHT_WRIST]

    torso_left = min(left_shoulder.x, left_hip.x)
    torso_right = max(right_shoulder.x, right_hip.x)
    torso_top = min(left_shoulder.y, right_shoulder.y)
    torso_bottom = max(left_hip.y, right_hip.y)

    for wrist in (left_wrist, right_wrist):
        if torso_top <= wrist.y <= torso_bottom and torso_left <= wrist.x <= torso_right:
            overlap = (wrist.x - torso_left) / max(torso_right - torso_left, 1e-6)
            if overlap_max < overlap < (1 - overlap_max):
                return True
    return False


def _finalize(
    errors: list[ValidationIssue],
    warnings: list[ValidationIssue],
    score_parts: list[float],
) -> CustomerValidationResult:
    quality_score = round(sum(score_parts) / max(len(score_parts), 1), 2)
    return CustomerValidationResult(
        valid=len(errors) == 0,
        quality_score=quality_score,
        errors=errors,
        warnings=warnings,
    )
