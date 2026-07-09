"""Unit tests for lighting detection."""

from app.validation.image_loader import decode_image_bytes
from app.validation.lighting import analyze_lighting
from tests.fixtures.image_factory import bright_image, dark_image


def test_bright_image_acceptable_lighting() -> None:
    image = decode_image_bytes(bright_image())
    result = analyze_lighting(image, min_brightness=45.0, max_brightness=220.0)
    assert result.is_low_light is False
    assert result.is_overexposed is False


def test_dark_image_low_light() -> None:
    image = decode_image_bytes(dark_image())
    result = analyze_lighting(image, min_brightness=45.0, max_brightness=220.0)
    assert result.is_low_light is True
