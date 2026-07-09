"""Decode image bytes into OpenCV matrices."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image

from app.core.config import Settings
from app.core.errors import AppError

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    msg = "opencv-python-headless is required for image validation"
    raise RuntimeError(msg) from exc


def verify_image_signature(data: bytes) -> str | None:
    """Verify file signature (magic bytes) to determine true MIME type."""
    if len(data) < 12:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_image_security(data: bytes, settings: Settings, asset_type: str) -> None:
    """Perform security and sanity checks on uploaded image bytes."""
    code = "CUSTOMER_IMAGE_INVALID" if asset_type == "customer" else "GARMENT_IMAGE_INVALID"

    # 1. Empty files
    if not data:
        raise AppError(
            code=code,
            message="Uploaded image file is empty.",
        )

    # 2. Maximum file size check
    if len(data) > settings.max_upload_size:
        raise AppError(
            code="IMAGE_TOO_LARGE",
            message=(
                f"Uploaded file size ({len(data)} bytes) exceeds the maximum limit "
                f"of {settings.max_upload_size} bytes."
            ),
        )

    # 3. File signature check
    detected_mime = verify_image_signature(data)
    if not detected_mime or detected_mime not in settings.allowed_mime_types:
        raise AppError(
            code="UNSUPPORTED_IMAGE_TYPE",
            message=(
                "Unsupported or invalid image type. "
                f"Allowed types: {', '.join(settings.allowed_mime_types)}"
            ),
        )

    # 4. Decompression bomb and size check (lazy header inspection)
    try:
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
            if width > settings.max_decoded_width or height > settings.max_decoded_height:
                raise AppError(
                    code="IMAGE_TOO_LARGE",
                    message=(
                        f"Image dimensions ({width}x{height}) exceed maximum allowed limit "
                        f"of {settings.max_decoded_width}x{settings.max_decoded_height}."
                    ),
                )
            total_pixels = width * height
            if total_pixels > settings.max_total_pixels:
                raise AppError(
                    code="IMAGE_TOO_LARGE",
                    message=(
                        f"Image total pixels ({total_pixels}) exceed maximum allowed limit "
                        f"of {settings.max_total_pixels} pixels."
                    ),
                )
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            code=code,
            message="The uploaded image is corrupted or invalid.",
        ) from exc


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
