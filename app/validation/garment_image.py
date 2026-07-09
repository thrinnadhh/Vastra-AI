"""Garment catalogue image validation."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from app.validation.blur import detect_blur
from app.validation.image_loader import decode_image_bytes, image_dimensions
from app.validation.lighting import analyze_lighting
from app.validation.rules import GarmentValidationResult, ValidationIssue, get_garment_rules

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    msg = "opencv-python-headless is required for garment validation"
    raise RuntimeError(msg) from exc


@lru_cache(maxsize=1)
def _enabled_categories() -> set[str]:
    config_path = Path(__file__).resolve().parents[2] / "configs" / "categories.yaml"
    with config_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    categories = data.get("categories", {}) if isinstance(data, dict) else {}
    enabled = {
        name
        for name, meta in categories.items()
        if isinstance(meta, dict) and meta.get("enabled", False)
    }
    return enabled


def validate_garment_image_bytes(
    data: bytes,
    category_hint: str | None = None,
) -> GarmentValidationResult:
    """Validate a garment catalogue image."""
    rules = get_garment_rules()
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []
    score_parts: list[float] = []

    enabled = _enabled_categories()
    detected_category = None

    if category_hint and category_hint not in enabled:
        errors.append(
            ValidationIssue(
                code="UNSUPPORTED_CATEGORY",
                message=f"Category '{category_hint}' is not supported in this version.",
            )
        )
        return GarmentValidationResult(
            valid=False,
            quality_score=0.0,
            detected_category=None,
            errors=errors,
        )

    try:
        image = decode_image_bytes(data)
    except ValueError:
        return GarmentValidationResult(
            valid=False,
            quality_score=0.0,
            detected_category=detected_category,
            errors=[
                ValidationIssue(
                    code="GARMENT_IMAGE_INVALID",
                    message="The uploaded file is not a readable image.",
                )
            ],
        )

    width, height = image_dimensions(image)
    min_width = int(rules.get("min_width", 400))
    min_height = int(rules.get("min_height", 400))
    if width < min_width or height < min_height:
        errors.append(
            ValidationIssue(
                code="GARMENT_IMAGE_INVALID",
                message=(
                    f"Image resolution is too low ({width}x{height}). "
                    f"Use at least {min_width}x{min_height}."
                ),
            )
        )
        score_parts.append(0.2)
    else:
        score_parts.append(1.0)

    blur = detect_blur(image, threshold=float(rules.get("blur_variance_threshold", 60.0)))
    if blur.is_blurred:
        errors.append(
            ValidationIssue(
                code="IMAGE_BLURRED",
                message="The garment image is too blurry to capture colour and detail.",
            )
        )
        score_parts.append(0.2)
    else:
        score_parts.append(0.9)

    lighting = analyze_lighting(image, min_brightness=35.0, max_brightness=230.0)
    if lighting.is_low_light:
        errors.append(
            ValidationIssue(
                code="LOW_LIGHT",
                message="Use brighter, even lighting so garment details are visible.",
            )
        )
        score_parts.append(0.3)
    else:
        score_parts.append(1.0)

    garment_metrics = _analyze_garment_region(image, rules)
    if garment_metrics["area_ratio"] < float(rules.get("min_garment_area_ratio", 0.15)):
        errors.append(
            ValidationIssue(
                code="GARMENT_IMAGE_INVALID",
                message="The garment is too small or heavily cropped in the image.",
            )
        )
        score_parts.append(0.2)
    else:
        score_parts.append(0.9)

    if garment_metrics["edge_touch_ratio"] > float(rules.get("max_edge_touch_ratio", 0.85)):
        errors.append(
            ValidationIssue(
                code="GARMENT_IMAGE_INVALID",
                message="The garment appears cropped at the image edges.",
            )
        )
        score_parts.append(0.2)
    else:
        score_parts.append(0.9)

    if garment_metrics["background_edge_density"] > float(
        rules.get("max_background_edge_density", 0.12)
    ):
        warnings.append(
            ValidationIssue(
                code="BUSY_BACKGROUND",
                message="Use a plainer background so the garment is easier to isolate.",
            )
        )
        score_parts.append(0.6)
    else:
        score_parts.append(1.0)

    if garment_metrics["color_variance"] < float(rules.get("min_color_variance", 200.0)):
        warnings.append(
            ValidationIssue(
                code="LOW_COLOR_VARIANCE",
                message="The garment lacks color variation; ensure details are clearly visible.",
            )
        )
        score_parts.append(0.6)
    else:
        score_parts.append(1.0)

    if garment_metrics["component_count"] > 3:
        errors.append(
            ValidationIssue(
                code="GARMENT_IMAGE_INVALID",
                message="The image appears to contain multiple overlapping products.",
            )
        )
        score_parts.append(0.1)
    else:
        score_parts.append(1.0)

    if garment_metrics["edge_density"] > 0.22:
        warnings.append(
            ValidationIssue(
                code="GARMENT_FOLDED",
                message="Lay the garment flat with minimal folds for better validation.",
            )
        )
        score_parts.append(0.7)
    else:
        score_parts.append(0.9)

    quality_score = round(sum(score_parts) / max(len(score_parts), 1), 2)
    return GarmentValidationResult(
        valid=len(errors) == 0,
        quality_score=quality_score,
        detected_category=detected_category,
        errors=errors,
        warnings=warnings,
    )


def _analyze_garment_region(image: np.ndarray, rules: dict[str, Any]) -> dict[str, float]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)

    _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    if not contours:
        return {
            "area_ratio": 0.0,
            "edge_touch_ratio": 1.0,
            "background_edge_density": 1.0,
            "color_variance": 0.0,
            "component_count": 0.0,
            "edge_density": 1.0,
        }

    largest = max(contours, key=cv2.contourArea)
    area_ratio = float(cv2.contourArea(largest) / (width * height))

    x, y, w, h = cv2.boundingRect(largest)
    touches_edge = int(x <= 2 or y <= 2 or (x + w) >= width - 2 or (y + h) >= height - 2)
    edge_touch_ratio = 1.0 if touches_edge and area_ratio > 0.5 else area_ratio

    margin = max(int(min(width, height) * 0.08), 8)
    border_mask = np.zeros_like(edges, dtype=np.uint8)
    border_mask[:margin, :] = 1
    border_mask[-margin:, :] = 1
    border_mask[:, :margin] = 1
    border_mask[:, -margin:] = 1
    border_edges = edges[border_mask == 1]
    background_edge_density = float(np.count_nonzero(border_edges) / max(border_edges.size, 1))

    garment_mask = np.zeros_like(gray, dtype=np.uint8)
    cv2.drawContours(garment_mask, [largest], -1, 255, thickness=-1)
    garment_pixels = image[garment_mask == 255]
    color_variance = 0.0 if garment_pixels.size == 0 else float(np.var(garment_pixels))

    min_area_ratio = float(rules.get("min_component_area_ratio", 0.015))
    significant = [c for c in contours if cv2.contourArea(c) > (width * height * min_area_ratio)]
    component_count = float(len(significant))
    edge_density = float(np.count_nonzero(edges) / edges.size)

    return {
        "area_ratio": area_ratio,
        "edge_touch_ratio": edge_touch_ratio,
        "background_edge_density": background_edge_density,
        "color_variance": color_variance,
        "component_count": component_count,
        "edge_density": edge_density,
    }
