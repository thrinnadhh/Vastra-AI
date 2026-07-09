"""Decode image bytes into OpenCV matrices."""

from __future__ import annotations

import numpy as np

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    msg = "opencv-python-headless is required for image validation"
    raise RuntimeError(msg) from exc


def decode_image_bytes(data: bytes) -> np.ndarray:
    """Decode image bytes to a BGR numpy array."""
    buffer = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        msg = "Unable to decode image bytes"
        raise ValueError(msg)
    return image


def image_dimensions(image: np.ndarray) -> tuple[int, int]:
    height, width = image.shape[:2]
    return width, height
