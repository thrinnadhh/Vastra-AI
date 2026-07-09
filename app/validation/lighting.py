"""Lighting quality checks from luminance histogram."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    msg = "opencv-python-headless is required for lighting detection"
    raise RuntimeError(msg) from exc


@dataclass(frozen=True)
class LightingResult:
    mean_brightness: float
    is_low_light: bool
    is_overexposed: bool


def analyze_lighting(
    image: np.ndarray,
    min_brightness: float,
    max_brightness: float,
) -> LightingResult:
    """Estimate lighting quality from average luminance."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    mean_brightness = float(np.mean(gray))
    return LightingResult(
        mean_brightness=mean_brightness,
        is_low_light=mean_brightness < min_brightness,
        is_overexposed=mean_brightness > max_brightness,
    )
