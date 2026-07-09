"""Unit tests for blur detection."""

from app.validation.blur import detect_blur
from app.validation.image_loader import decode_image_bytes
from tests.fixtures.image_factory import blurred_image, bright_image


def test_sharp_image_not_blurred() -> None:
    image = decode_image_bytes(bright_image())
    result = detect_blur(image, threshold=45.0)
    assert result.is_blurred is False


def test_blurred_image_detected() -> None:
    image = decode_image_bytes(blurred_image())
    result = detect_blur(image, threshold=80.0)
    assert result.is_blurred is True
