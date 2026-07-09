"""Synthetic image helpers for tests — no production photos."""

from __future__ import annotations

import numpy as np

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    msg = "opencv-python-headless is required for test image generation"
    raise RuntimeError(msg) from exc


def _add_sharp_detail(image: np.ndarray) -> np.ndarray:
    """Increase high-frequency detail so blur detection treats the image as sharp."""
    noise = np.random.default_rng(42).integers(0, 24, image.shape, dtype=np.uint8)
    detailed = cv2.add(image, noise)
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    return cv2.filter2D(detailed, -1, kernel)


def encode_image(image: np.ndarray, ext: str = ".jpg") -> bytes:
    success, buffer = cv2.imencode(ext, image)
    if not success:
        msg = "Failed to encode synthetic image"
        raise RuntimeError(msg)
    return buffer.tobytes()


def bright_image(width: int = 720, height: int = 1080) -> bytes:
    image = np.full((height, width, 3), 200, dtype=np.uint8)
    cv2.rectangle(image, (200, 100), (520, 980), (80, 70, 180), thickness=-1)
    for y in range(120, 960, 40):
        cv2.line(image, (210, y), (510, y), (120, 110, 220), 1)
    image = _add_sharp_detail(image)
    return encode_image(image)


def dark_image(width: int = 720, height: int = 1080) -> bytes:
    image = np.full((height, width, 3), 20, dtype=np.uint8)
    cv2.rectangle(image, (200, 100), (520, 980), (40, 35, 90), thickness=-1)
    return encode_image(image)


def blurred_image(width: int = 720, height: int = 1080) -> bytes:
    image = np.full((height, width, 3), 180, dtype=np.uint8)
    cv2.rectangle(image, (220, 120), (500, 960), (90, 120, 60), thickness=-1)
    image = cv2.GaussianBlur(image, (31, 31), 0)
    return encode_image(image)


def low_resolution_image() -> bytes:
    image = np.full((320, 240, 3), 180, dtype=np.uint8)
    cv2.rectangle(image, (60, 40), (180, 300), (100, 80, 160), thickness=-1)
    return encode_image(image)


def garment_image(width: int = 800, height: int = 800) -> bytes:
    image = np.full((height, width, 3), 245, dtype=np.uint8)
    cv2.rectangle(image, (180, 120), (620, 700), (30, 90, 200), thickness=-1)
    cv2.rectangle(image, (300, 120), (500, 260), (25, 80, 190), thickness=-1)
    for x in range(190, 610, 25):
        cv2.line(image, (x, 130), (x, 690), (20, 70, 170), 1)
    image = _add_sharp_detail(image)
    return encode_image(image)


def busy_garment_scene(width: int = 800, height: int = 800) -> bytes:
    image = np.full((height, width, 3), 245, dtype=np.uint8)
    cv2.rectangle(image, (280, 140), (520, 680), (30, 90, 200), thickness=-1)
    extra_products = ((40, 60), (620, 80), (80, 620), (640, 640))
    for idx, offset in enumerate(extra_products):
        color = (15 + idx * 20, 40 + idx * 10, 120 + idx * 15)
        cv2.rectangle(
            image,
            offset,
            (offset[0] + 110, offset[1] + 110),
            color,
            thickness=-1,
        )
    image = _add_sharp_detail(image)
    return encode_image(image)
