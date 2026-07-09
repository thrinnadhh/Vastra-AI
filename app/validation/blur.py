"""Blur detection using Laplacian variance."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    msg = "opencv-python-headless is required for blur detection"
    raise RuntimeError(msg) from exc


@dataclass(frozen=True)
class BlurResult:
    variance: float
    is_blurred: bool


def detect_blur(image: np.ndarray, threshold: float) -> BlurResult:
    """Return blur metrics for a BGR image."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    return BlurResult(variance=variance, is_blurred=variance < threshold)
