"""Unit tests for garment image validation."""

from app.validation.garment_image import validate_garment_image_bytes
from tests.fixtures.image_factory import bright_image, busy_garment_scene, garment_image


def test_valid_garment_image() -> None:
    result = validate_garment_image_bytes(garment_image(), category_hint="MEN_SHIRT")
    assert result.valid is True
    assert result.detected_category == "MEN_SHIRT"
    assert result.quality_score > 0.6


def test_unsupported_category_rejected() -> None:
    result = validate_garment_image_bytes(garment_image(), category_hint="SAREE")
    assert result.valid is False
    assert any(issue.code == "UNSUPPORTED_CATEGORY" for issue in result.errors)


def test_multiple_products_rejected() -> None:
    result = validate_garment_image_bytes(busy_garment_scene(), category_hint="MEN_SHIRT")
    assert result.valid is False
    assert any(issue.code == "GARMENT_IMAGE_INVALID" for issue in result.errors)


def test_invalid_bytes_rejected() -> None:
    result = validate_garment_image_bytes(b"not-an-image", category_hint="MEN_SHIRT")
    assert result.valid is False
    assert any(issue.code == "GARMENT_IMAGE_INVALID" for issue in result.errors)


def test_low_resolution_garment_rejected() -> None:
    from tests.fixtures.image_factory import low_resolution_image

    result = validate_garment_image_bytes(low_resolution_image(), category_hint="TSHIRT")
    assert result.valid is False
