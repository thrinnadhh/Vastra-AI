"""Unit tests for upload security checks."""

import pytest
from app.core.config import Settings
from app.core.errors import AppError
from app.validation.image_loader import validate_image_security, verify_image_signature

# Create a small valid JPEG signature
VALID_JPEG = b"\xff\xd8\xff" + b"\x00" * 20
# Create a small valid PNG signature
VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
# Create a small valid WebP signature
VALID_WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 20
# Unsupported file data
UNSUPPORTED_DATA = b"unsupported_binary_format_data"


def test_verify_image_signature() -> None:
    assert verify_image_signature(VALID_JPEG) == "image/jpeg"
    assert verify_image_signature(VALID_PNG) == "image/png"
    assert verify_image_signature(VALID_WEBP) == "image/webp"
    assert verify_image_signature(UNSUPPORTED_DATA) is None


def test_validate_image_security_empty() -> None:
    settings = Settings()
    with pytest.raises(AppError) as exc_info:
        validate_image_security(b"", settings, "customer")
    assert exc_info.value.code == "CUSTOMER_IMAGE_INVALID"
    assert "empty" in exc_info.value.message


def test_validate_image_security_oversized_file() -> None:
    settings = Settings(max_upload_size=100)
    with pytest.raises(AppError) as exc_info:
        validate_image_security(VALID_JPEG + b"\x00" * 200, settings, "customer")
    assert exc_info.value.code == "IMAGE_TOO_LARGE"
    assert "size" in exc_info.value.message


def test_validate_image_security_unsupported_type() -> None:
    settings = Settings()
    with pytest.raises(AppError) as exc_info:
        validate_image_security(UNSUPPORTED_DATA, settings, "customer")
    assert exc_info.value.code == "UNSUPPORTED_IMAGE_TYPE"
    assert "type" in exc_info.value.message


def test_validate_image_security_corrupted() -> None:
    settings = Settings()
    # JPEG with correct signature but no valid pixel headers
    with pytest.raises(AppError) as exc_info:
        validate_image_security(VALID_JPEG, settings, "customer")
    assert exc_info.value.code == "CUSTOMER_IMAGE_INVALID"
    assert "corrupted or invalid" in exc_info.value.message
